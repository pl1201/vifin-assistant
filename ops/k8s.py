"""Run ViFin on a local kind cluster with Helm: the ops lab next to the Compose preview.

    python ops/k8s.py up        # cluster, image, secrets, postgres, app, first corpus release
    python ops/k8s.py smoke     # ops/smoke.py against http://127.0.0.1:7870
    python ops/k8s.py drill     # bad release rolled back, network policy checks -> results/ops-k8s-drill/
    python ops/k8s.py status
    python ops/k8s.py down

Secrets come from the same .env as Compose (python ops/manage.py init) and reach the cluster through stdin,
never a command line. Compose keeps running on 7860; the cluster answers on 7870.
"""

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from manage import settings

ROOT = Path(__file__).resolve().parent.parent
CLUSTER = "vifin"
CONTEXT = f"kind-{CLUSTER}"
NAMESPACE = "vifin"
ORIGIN = "http://127.0.0.1:7870"
IMAGE = "vifin-assistant"
RESULTS = ROOT / "results" / "ops-k8s-drill"


def tool(name: str) -> str:
    """Find a CLI on PATH, else in the WinGet package folder (winget adds PATH only for new shells)."""
    found = shutil.which(name)
    if found:
        return found
    packages = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    for pattern in (f"*/{name}.exe", f"*/*/{name}.exe", f"*/{name}-windows-amd64.exe"):
        matches = glob.glob(str(packages / pattern))
        if matches:
            return matches[0]
    sys.exit(f"{name} not found: install it (see docs/ops-kubernetes.md)")


def run(*args: str, check: bool = True, capture: bool = False, **kwargs) -> subprocess.CompletedProcess:
    print("+", " ".join(args[:6]), "..." if len(args) > 6 else "", flush=True)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    return subprocess.run(args, cwd=ROOT, check=check, text=True, encoding="utf-8", errors="replace",
                          capture_output=capture, env=env, **kwargs)


def kubectl(*args: str, **kwargs) -> subprocess.CompletedProcess:
    return run(tool("kubectl"), "--context", CONTEXT, "-n", NAMESPACE, *args, **kwargs)


def helm(*args: str, **kwargs) -> subprocess.CompletedProcess:
    return run(tool("helm"), "--kube-context", CONTEXT, "-n", NAMESPACE, *args, **kwargs)


def git_commit() -> str:
    head = run("git", "-c", f"safe.directory={ROOT.as_posix()}", "rev-parse", "HEAD", capture=True).stdout.strip()
    dirty = run("git", "-c", f"safe.directory={ROOT.as_posix()}", "status", "--porcelain", "--untracked-files=no",
                capture=True).stdout.strip()
    return head + ("-dirty" if dirty else "")


def image_tag(commit: str) -> str:
    return commit[:12] + ("-dirty" if commit.endswith("-dirty") else "")


def cluster_exists() -> bool:
    return CLUSTER in run(tool("kind"), "get", "clusters", capture=True).stdout.split()


def apply_secrets() -> None:
    env = settings()
    secrets = {
        "vifin-db": {key: env[key] for key in (
            "POSTGRES_PASSWORD", "VIFIN_APP_DB_PASSWORD", "VIFIN_DEMO_AN_PASSWORD", "VIFIN_DEMO_BINH_PASSWORD")},
        "vifin-app": {"VIFIN_APP_DB_PASSWORD": env["VIFIN_APP_DB_PASSWORD"]},
    }
    manifest = {
        "apiVersion": "v1",
        "kind": "List",
        "items": [
            {"apiVersion": "v1", "kind": "Secret", "type": "Opaque",
             "metadata": {"name": name, "labels": {"app.kubernetes.io/part-of": "vifin"}}, "stringData": data}
            for name, data in secrets.items()
        ],
    }
    kubectl("apply", "-f", "-", input=json.dumps(manifest), capture=True)


def deploy(tag: str, commit: str, *extra: str, timeout: str = "5m", check: bool = True):
    return helm(
        "upgrade", "--install", "vifin", "deploy/helm/vifin",
        "--rollback-on-failure", "--wait", "--timeout", timeout,
        "--set", f"image.tag={tag}", "--set", f"gitCommit={commit}",
        "--set-file", "edge.config=ops/nginx.conf",
        *extra, check=check, capture=not check,
    )


def first_corpus_release() -> None:
    job = f"corpus-{int(time.time())}"
    kubectl("create", "job", job, "--from=cronjob/corpus")
    kubectl("wait", f"job/{job}", "--for=condition=complete", "--timeout=900s")
    print(kubectl("logs", f"job/{job}", "--tail=5", capture=True).stdout)


def up(args) -> None:
    if not cluster_exists():
        run(tool("kind"), "create", "cluster", "--config", "deploy/kind/cluster.yaml", "--wait", "120s")
    commit = git_commit()
    tag = image_tag(commit)
    run("docker", "build", "-q", "-t", f"{IMAGE}:{tag}", "--label", f"org.opencontainers.image.revision={commit}", ".")
    run(tool("kind"), "load", "docker-image", f"{IMAGE}:{tag}", "--name", CLUSTER)
    run(tool("kubectl"), "--context", CONTEXT, "create", "namespace", NAMESPACE, check=False, capture=True)
    apply_secrets()
    helm("upgrade", "--install", "postgres", "deploy/helm/postgres", "--wait", "--timeout", "3m")
    deploy(tag, commit)
    if not args.skip_corpus:
        first_corpus_release()
    status(args)


def smoke(_args) -> None:
    run(sys.executable, "ops/smoke.py", "--target", "k8s", "--origin", ORIGIN, "--regulations")


def status(_args) -> None:
    helm("list")
    kubectl("get", "pods,svc,cronjob,networkpolicy", "-o", "wide")


def down(_args) -> None:
    run(tool("kind"), "delete", "cluster", "--name", CLUSTER)


class Prober(threading.Thread):
    """Calls /readyz through the edge every 250 ms and counts the answers, to measure availability."""

    def __init__(self):
        super().__init__(daemon=True)
        self.stop = threading.Event()
        self.ok = 0
        self.failed = 0

    def run(self) -> None:
        while not self.stop.is_set():
            try:
                with urllib.request.urlopen(ORIGIN + "/readyz", timeout=2) as response:
                    self.ok += response.status == 200
                    self.failed += response.status != 200
            except Exception:
                self.failed += 1
            time.sleep(0.25)


def history() -> list[dict]:
    return json.loads(helm("history", "vifin", "-o", "json", capture=True).stdout)


def reach(target: str, port: int, *, db_client: bool) -> bool:
    """Start a throwaway pod from the app image and try one TCP connection to target:port."""
    name = f"probe-{target}-{'client' if db_client else 'other'}-{int(time.time())}"
    labels = "vifin.dev/db-client=true" if db_client else "app.kubernetes.io/component=probe"
    tag = json.loads(helm("get", "values", "vifin", "-o", "json", capture=True).stdout)["image"]["tag"]
    code = (
        "import socket,sys\n"
        f"try: socket.create_connection(('{target}', {port}), timeout=4); print('open')\n"
        "except OSError as e: print('blocked', e); sys.exit(1)\n"
    )
    result = kubectl(
        "run", name, "--rm", "-i", "--restart=Never", "--quiet", f"--image={IMAGE}:{tag}",
        "--image-pull-policy=IfNotPresent", f"--labels={labels}", "--command", "--", "python", "-c", code,
        check=False, capture=True,
    )
    print(" ", target, port, "db_client" if db_client else "unlabelled", "->", result.stdout.strip())
    return result.returncode == 0


def drill(_args) -> None:
    started = datetime.now(UTC)
    before = history()
    good = next(r for r in reversed(before) if r["status"] == "deployed")
    values = json.loads(helm("get", "values", "vifin", "-o", "json", capture=True).stdout)
    tag, commit = values["image"]["tag"], values.get("gitCommit", "")

    # 1. A release with a wrong database password: pods start (liveness ok) but never become Ready.
    prober = Prober()
    prober.start()
    t0 = time.monotonic()
    bad = deploy(
        tag, commit,
        "--set", "api.extraEnv[0].name=VIFIN_DATABASE_URL",
        "--set", "api.extraEnv[0].value=postgresql+psycopg://vifin_app:wrong-password@postgres:5432/vifin",
        timeout="90s", check=False,
    )
    seconds = round(time.monotonic() - t0, 1)
    time.sleep(3)
    prober.stop.set()
    prober.join()
    after = history()
    current = next(r for r in reversed(after) if r["status"] == "deployed")
    bad_release = {
        "helm_exit_code": bad.returncode,
        "helm_message": (bad.stderr or bad.stdout).strip().splitlines()[-1:],
        "seconds_until_rolled_back": seconds,
        "revisions": [{k: r[k] for k in ("revision", "status", "description")} for r in after if r["revision"] > good["revision"]],
        "serving_revision_after": current["revision"],
        "serving_matches_previous_values": json.loads(
            helm("get", "values", "vifin", "-o", "json", capture=True).stdout) == values,
        "readyz_through_edge_during_release": {"ok": prober.ok, "failed": prober.failed},
    }
    assert bad.returncode != 0, "the faulty release was accepted"
    assert bad_release["serving_matches_previous_values"], "rollback did not restore the previous values"

    # 2. Network policy: who may open a TCP connection to the database and to the API.
    policy = {
        "postgres:5432 from db-client pod": reach("postgres", 5432, db_client=True),
        "postgres:5432 from unlabelled pod": reach("postgres", 5432, db_client=False),
        "api:8000 from unlabelled pod": reach("api", 8000, db_client=False),
        "edge:8080 from unlabelled pod": reach("edge", 8080, db_client=False),
    }
    expected = {
        "postgres:5432 from db-client pod": True,
        "postgres:5432 from unlabelled pod": False,
        "api:8000 from unlabelled pod": False,
        "edge:8080 from unlabelled pod": True,
    }

    # 3. The app still answers end to end after the drill.
    smoke_run = run(sys.executable, "ops/smoke.py", "--target", "k8s", "--origin", ORIGIN, "--regulations",
                    capture=True, check=False)

    versions = {
        "kind": run(tool("kind"), "version", capture=True).stdout.strip(),
        "helm": run(tool("helm"), "version", "--short", capture=True).stdout.strip(),
        "kubernetes_server": json.loads(run(tool("kubectl"), "--context", CONTEXT, "version", "-o", "json",
                                            capture=True).stdout)["serverVersion"]["gitVersion"],
    }
    result = {
        "started": started.isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "image_tag": tag,
        "versions": versions,
        "faulty_release": bad_release,
        "network_policy": {"observed": policy, "expected": expected},
        "smoke_after_drill": json.loads(smoke_run.stdout.strip().splitlines()[-1]) if smoke_run.returncode == 0 else
        {"failed": (smoke_run.stderr or "").strip().splitlines()[-3:]},
        "passed": bad.returncode != 0 and bad_release["serving_matches_previous_values"] and policy == expected
        and smoke_run.returncode == 0,
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["passed"]:
        sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("up")
    start.add_argument("--skip-corpus", action="store_true", help="Do not run the first corpus release.")
    for name in ("smoke", "drill", "status", "down"):
        commands.add_parser(name)
    args = parser.parse_args()
    {"up": up, "smoke": smoke, "drill": drill, "status": status, "down": down}[args.command](args)


if __name__ == "__main__":
    main()
