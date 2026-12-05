import argparse
import json
import subprocess
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener
from uuid import uuid4

from manage import compose_exec, settings

QUESTION_FIXED_YEAR = "Tháng 11/2026 tôi tiêu bao nhiêu cho ăn uống?"


class BrowserSession:
    def __init__(self, origin: str):
        self.origin = origin
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))

    def request(self, path: str, *, payload: dict | None = None, status: int = 200, headers=None) -> dict:
        req = Request(
            self.origin + path,
            data=json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None,
            headers={"Content-Type": "application/json", "Origin": self.origin, **(headers or {})},
        )
        try:
            with self.opener.open(req, timeout=20) as result:
                actual_status = result.status
                body = json.load(result)
        except HTTPError as error:
            actual_status = error.code
            body = json.load(error)
        assert actual_status == status, (path, actual_status, status)
        return body


def run_psql(env: dict, target: str, sql: str) -> str:
    """Run SQL as the owner inside the database container: Compose service or the Kubernetes pod."""
    psql = ["psql", "-U", env["POSTGRES_USER"], "-d", env["POSTGRES_DB"], "-v", "ON_ERROR_STOP=1", "-At", "-F", "|", "-c", sql]
    if target == "k8s":
        command = ["kubectl", "--context", "kind-vifin", "-n", "vifin", "exec", "postgres-0", "--", *psql]
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout
    return compose_exec("postgres", *psql, capture_output=True, text=True).stdout


def sql_totals(env: dict, target: str = "compose") -> dict[str, int]:
    sql = """
        SELECT p.username, CAST(sum(t.amount_vnd) AS bigint)
        FROM transactions t JOIN profiles p ON p.id = t.profile_id
        WHERE t.category = 'food'
          AND t.spent_on >= DATE '2026-11-01' AND t.spent_on < DATE '2026-12-01'
        GROUP BY p.username ORDER BY p.username
    """
    report = run_psql(env, target, sql)
    return {name: int(amount) for name, amount in (line.split("|") for line in report.splitlines())}


REGULATION_QUESTION = "Thời điểm lập hóa đơn đối với cung cấp dịch vụ"
REGULATION_EXPECTED = {
    "2024-03-01": "[Điều 9, Khoản 2, 123/2020/NĐ-CP]",
    "2025-09-01": "[Điều 1, Khoản 6, 70/2025/NĐ-CP]",
    "2026-08-01": "[Điều 9, Khoản 2, 254/2026/NĐ-CP]",
}


def regulation_checks(client: BrowserSession) -> dict:
    """The same question must cite the provision in force on each date; out-of-range dates are refused."""
    release = client.request("/api/regulations/release")
    cited = {}
    for as_of, citation in REGULATION_EXPECTED.items():
        result = client.request("/api/regulations/search", payload={"query": REGULATION_QUESTION, "as_of": as_of})
        assert result["status"] == "answered" and result["release_id"] == release["release_id"], result["reason"]
        assert result["answer"].startswith(f"Theo {citation}"), (as_of, result["answer"][:80])
        assert result["citation_check"]["ok"]
        cited[as_of] = citation
    early = client.request("/api/regulations/search", payload={"query": REGULATION_QUESTION, "as_of": "2021-05-01"})
    assert (early["status"], early["reason"]) == ("refused", "no_coverage")
    return {"release_id": release["release_id"], "cited": cited, "refused_before_2022_07_01": True}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--writes", action="store_true", help="Insert one synthetic December expense to check replay.")
    parser.add_argument("--regulations", action="store_true", help="Check date-aware regulation search.")
    parser.add_argument("--target", choices=["compose", "k8s"], default="compose", help="Where the database runs.")
    parser.add_argument("--origin", help="Public origin to test; defaults to VIFIN_PUBLIC_ORIGIN from .env.")
    args = parser.parse_args()
    env = settings()
    origin = (args.origin or env["VIFIN_PUBLIC_ORIGIN"]).rstrip("/")
    an, binh = (BrowserSession(origin) for _ in range(2))
    an.request("/readyz")
    an.request("/api/assistant/spending", payload={"question": QUESTION_FIXED_YEAR}, status=401)
    an.request("/auth/login", payload={"username": "an-demo", "password": env["VIFIN_DEMO_AN_PASSWORD"]})
    binh.request("/auth/login", payload={"username": "binh-demo", "password": env["VIFIN_DEMO_BINH_PASSWORD"]})
    oracle = sql_totals(env, args.target)
    assert oracle == {"an-demo": 579_000, "binh-demo": 360_000}
    for client, username in ((an, "an-demo"), (binh, "binh-demo")):
        assert client.request("/api/me")["username"] == username
        result = client.request("/api/assistant/spending", payload={"question": QUESTION_FIXED_YEAR})
        assert result["amount_vnd"] == oracle[username]
        assert result["period"] == {"start": "2026-11-01", "end": "2026-12-01", "category": "food"}
        assert any(row["spent_on"] == "2026-11-30" for row in result["recent"])
        client.request("/api/assistant/spending", payload={"question": "Tôi đã chi bao nhiêu?"}, status=422)
    sample = an.request(
        "/api/transactions/search",
        payload={"start": "2026-11-01", "end": "2026-12-01", "category": "food"},
    )["items"][0]
    an.request(f"/api/transactions/{sample['id']}")
    binh.request(f"/api/transactions/{sample['id']}", status=404)
    regulations = regulation_checks(an) if args.regulations else None
    an.request("/auth/logout", payload={}, status=403, headers={"Origin": "https://other.example"})
    if args.writes:
        payload = {
            "spent_on": "2026-12-29", "category": "other", "merchant": "Giao dịch kiểm thử", "amount_vnd": 1000,
        }
        headers = {"Idempotency-Key": str(uuid4())}
        created = binh.request("/api/transactions", payload=payload, headers=headers, status=201)
        replay = binh.request("/api/transactions", payload=payload, headers=headers)
        assert created == replay
        binh.request("/api/transactions", payload={**payload, "amount_vnd": 1001}, headers=headers, status=409)
        an.request(f"/api/transactions/{created['id']}", status=404)
    an.request("/auth/logout", payload={})
    an.request("/api/me", status=401)
    print(json.dumps({"target": args.target, "origin": origin, "sql_totals_vnd": oracle, "profile_isolation": True, "idempotency_checked": args.writes,
                      "regulations": regulations}, ensure_ascii=False))


if __name__ == "__main__":
    main()
