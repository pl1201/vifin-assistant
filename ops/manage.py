import argparse
import json
import os
import secrets
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env"
SECRET_KEYS = (
    "POSTGRES_PASSWORD",
    "VIFIN_APP_DB_PASSWORD",
    "VIFIN_DEMO_AN_PASSWORD",
    "VIFIN_DEMO_BINH_PASSWORD",
    "VIFIN_GRAFANA_PASSWORD",
)


def settings() -> dict[str, str]:
    return dict(
        line.split("=", 1)
        for line in ENV.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#") and "=" in line
    )


def init() -> None:
    if ENV.exists():
        print("Existing .env kept.")
        return
    template = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    generated = {name: secrets.token_urlsafe(24) for name in SECRET_KEYS}
    with ENV.open("x", encoding="utf-8") as file:
        for line in template:
            key = line.partition("=")[0]
            file.write((f"{key}={generated[key]}" if key in generated else line) + "\n")
    print("Created local .env with generated passwords.")


def compose_exec(service: str, *args: str, environment: dict[str, str] | None = None, **kwargs):
    injected = [arg for key, value in (environment or {}).items() for arg in ("-e", f"{key}={value}")]
    return subprocess.run(
        ["docker", "compose", "exec", "-T", *injected, service, *args], cwd=ROOT, check=True, **kwargs
    )


def backup() -> Path:
    env = settings()
    folder = ROOT / "backups"
    folder.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    target = folder / f"vifin-{stamp}-{secrets.token_hex(3)}.dump"
    with tempfile.NamedTemporaryFile(dir=folder, delete=False, suffix=".part") as file:
        pending = Path(file.name)
        try:
            compose_exec("postgres", "pg_dump", "-U", env["POSTGRES_USER"], "-d", env["POSTGRES_DB"],
                         "--format=custom", "--no-owner", "--no-privileges", stdout=file)
        except BaseException:
            file.close()
            pending.unlink(missing_ok=True)
            raise
    os.replace(pending, target)
    print(target)
    return target


def restore_check(source: Path) -> None:
    env = settings()
    user = env["POSTGRES_USER"]
    destination = "vifin_restore_" + secrets.token_hex(8)
    started = datetime.now(UTC)
    with source.open("rb") as stream:
        compose_exec("postgres", "createdb", "-U", user, destination)
        try:
            compose_exec("postgres", "pg_restore", "-U", user, "-d", destination,
                         "--no-owner", "--no-privileges", "--exit-on-error", stdin=stream)
            sql = """
                SELECT json_build_object('profiles', (SELECT count(*) FROM profiles),
                    'november_food', (
                        SELECT coalesce(sum(t.amount_vnd), 0)
                        FROM transactions t JOIN profiles p ON p.id = t.profile_id
                        WHERE p.username = 'an-demo' AND t.category = 'food'
                        AND t.spent_on >= DATE '2026-11-01' AND t.spent_on < DATE '2026-12-01'
                    ),
                    'entries', (SELECT count(*) FROM transactions)
                )
            """
            checks = {}
            for label, db in (("restored", destination), ("current", env["POSTGRES_DB"])):
                check = compose_exec(
                    "postgres", "psql", "-U", user, "-d", db, "-At", "-v", "ON_ERROR_STOP=1", "-c", sql,
                    capture_output=True, text=True,
                )
                checks[label] = json.loads(check.stdout)
            if checks["restored"] != checks["current"]:
                raise RuntimeError("The restored snapshot differs from the current isolated demo database.")
            compose_exec(
                "postgres", "psql", "-U", user, "-d", destination, "-v", "ON_ERROR_STOP=1",
                "-c", "GRANT SELECT ON profiles, transactions TO vifin_app", capture_output=True,
            )
            f2 = """
from sqlalchemy import select
from vifin.periods import parse_question
from vifin.schema import profiles
from vifin.settings import database_url
from vifin.store import Store

store = Store(database_url())
with store.engine.connect() as conn:
    profile = conn.execute(select(profiles.c.id).where(profiles.c.username == "an-demo")).scalar_one()
period = parse_question("Tháng 11/2026 tôi tiêu bao nhiêu cho ăn uống?")
print(store.spending(profile, period)["amount_vnd"])
"""
            rerun = compose_exec(
                "api", "python", "-", environment={"POSTGRES_DB": destination},
                input=f2.encode(), capture_output=True,
            )
            if int(rerun.stdout) != checks["restored"]["november_food"]:
                raise RuntimeError("F2 on the restored database disagrees with the SQL aggregate.")
        finally:
            compose_exec("postgres", "dropdb", "-U", user, destination)
    report = {
        "at_utc": datetime.now(UTC).isoformat(),
        "backup": source.name,
        "duration_seconds": round((datetime.now(UTC) - started).total_seconds(), 2),
        "restored_f2_verified": True,
        **checks,
    }
    (ROOT / "backups" / "last-restore-check.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False))


def corpus(*args: str) -> None:
    """Run a corpus command in the one-off `corpus` container (owner DB role, sources mounted)."""
    commit = subprocess.run(
        ["git", "-c", f"safe.directory={ROOT.as_posix()}", "describe", "--always", "--dirty", "--abbrev=40"],
        cwd=ROOT, capture_output=True, text=True,
    ).stdout.strip()
    (ROOT / "data" / "raw" / "legal").mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["docker", "compose", "--profile", "corpus", "run", "--rm", "-e", f"VIFIN_GIT_COMMIT={commit}",
         "corpus", "python", "-m", "vifin.rag", *args],
        cwd=ROOT, check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    commands.add_parser("credentials")
    commands.add_parser("backup")
    verify = commands.add_parser("restore-check")
    verify.add_argument("archive", nargs="?", type=Path)
    commands.add_parser("corpus-fetch", help="Download and verify the legal sources")
    commands.add_parser("corpus-release", help="Write, audit and publish a regulation corpus release")
    commands.add_parser("corpus-status")
    commands.add_parser("corpus-rollback")
    commands.add_parser("corpus-drill", help="Prove a faulty release is blocked and rollback works")
    args = parser.parse_args()
    if args.command == "init":
        init()
    elif args.command == "credentials":
        env = settings()
        print("an-demo:", env["VIFIN_DEMO_AN_PASSWORD"])
        print("binh-demo:", env["VIFIN_DEMO_BINH_PASSWORD"])
    elif args.command == "backup":
        backup()
    elif args.command == "corpus-fetch":
        corpus("fetch")
    elif args.command == "corpus-release":
        corpus("release", "--publish")
    elif args.command == "corpus-status":
        corpus("status")
    elif args.command == "corpus-rollback":
        corpus("rollback")
    elif args.command == "corpus-drill":
        corpus("drill", "--output", "results/phase2-corpus-drill/result.json")
    else:
        restore_check(args.archive or backup())


if __name__ == "__main__":
    main()
