"""Corpus release command line.

    python -m vifin.rag fetch                      # download and verify the sources
    python -m vifin.rag release [--publish]        # write, audit and optionally publish a release
    python -m vifin.rag publish <release_id>
    python -m vifin.rag rollback
    python -m vifin.rag status
    python -m vifin.rag search "câu hỏi" --as-of 2026-08-01
    python -m vifin.rag drill --output results/phase2-corpus-drill/result.json

Writes use the database owner role (`POSTGRES_PASSWORD`). Pass `--database-url sqlite:///...` to try the
pipeline without PostgreSQL.
"""

import argparse
import json
import platform
import sys
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from vifin.rag import release as releases
from vifin.rag.build import FAULTS, build_release, git_commit
from vifin.rag.chunking import get_chunker
from vifin.rag.search import RegulationService
from vifin.rag.sources import RAW_DIR, fetch, load_catalogue


def engine_for(url: str | None):
    if url:
        engine = create_engine(make_url(url))
        if engine.dialect.name == "sqlite":
            from vifin.schema import metadata

            metadata.create_all(engine)
        return engine
    from vifin.settings import database_url

    return create_engine(database_url(admin=True))


def emit(payload) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


def run_release(engine, args, fault: str | None = None) -> dict:
    catalogue = load_catalogue()
    built = build_release(catalogue, args.raw_dir, get_chunker(args.chunker, args.max_words), fault=fault)
    releases.stage(engine, built)
    checks = releases.audit(engine, built.id, catalogue, args.raw_dir)
    outcome = {"release_id": built.id, "counts": built.manifest["counts"], "fault": fault,
               "passed": all(c.passed for c in checks), "checks": [asdict(c) for c in checks]}
    if getattr(args, "publish", False):
        try:
            outcome["publish"] = releases.publish(engine, built.id)
        except releases.ReleaseError as error:
            outcome["publish"] = {"blocked": str(error)}
    return outcome


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m vifin.rag")
    parser.add_argument("--database-url")
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--corpus", default="hoa-don")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch")
    build = commands.add_parser("release")
    build.add_argument("--chunker", default="recursive", choices=["fixed", "recursive", "legal"])
    build.add_argument("--max-words", type=int, default=300)
    build.add_argument("--publish", action="store_true")
    build.add_argument("--fault", choices=sorted(FAULTS))
    publish = commands.add_parser("publish")
    publish.add_argument("release_id")
    commands.add_parser("rollback")
    commands.add_parser("status")
    search = commands.add_parser("search")
    search.add_argument("query")
    search.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    search.add_argument("-k", type=int, default=5)
    drill = commands.add_parser("drill", help="Stage a faulty release, check the gate blocks it, then roll back")
    drill.add_argument("--chunker", default="recursive")
    drill.add_argument("--max-words", type=int, default=300)
    drill.add_argument("--output", type=Path)
    args = parser.parse_args(argv)

    if args.command == "fetch":
        emit(fetch(load_catalogue(), args.raw_dir))
        return 0
    engine = engine_for(args.database_url)
    try:
        if args.command == "release":
            outcome = run_release(engine, args, args.fault)
            emit(outcome)
            return 0 if outcome["passed"] else 2
        if args.command == "publish":
            emit(releases.publish(engine, args.release_id))
        elif args.command == "rollback":
            emit(releases.rollback(engine, args.corpus))
        elif args.command == "status":
            emit(releases.status(engine, args.corpus))
        elif args.command == "search":
            result = RegulationService(engine, args.corpus).search(args.query, args.as_of, args.k)
            for hit in result["hits"]:
                hit.pop("text")
            emit(result)
        elif args.command == "drill":
            emit(run_drill(engine, args))
    except releases.ReleaseError as error:
        emit({"error": str(error)})
        return 1
    finally:
        engine.dispose()
    return 0


def run_drill(engine, args) -> dict:
    """Good release → publish; faulty release → blocked; second good release → publish; rollback."""
    started = datetime.now(UTC)
    args.publish = True
    good = run_release(engine, args)
    before = releases.status(engine, args.corpus)["active"]
    faulty = run_release(engine, args, fault="drop-tail")
    after_fault = releases.status(engine, args.corpus)["active"]
    second = run_release(engine, args)
    rolled = releases.rollback(engine, args.corpus)
    service = RegulationService(engine, args.corpus)
    probe = service.search("Thời điểm lập hóa đơn đối với cung cấp dịch vụ", date(2026, 8, 1))
    report = {
        "experiment": "phase2-corpus-drill",
        "at_utc": started.isoformat(),
        "git_commit": git_commit(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "database": engine.dialect.name,
        "steps": {
            "good_release": {k: good[k] for k in ("release_id", "passed", "counts")} | {
                "publish": good.get("publish")},
            "faulty_release": {
                "release_id": faulty["release_id"], "fault": faulty["fault"], "passed": faulty["passed"],
                "failed_checks": [c for c in faulty["checks"] if not c["passed"]],
                "publish": faulty.get("publish"),
                "active_before": before, "active_after": after_fault,
                "pointer_unchanged": before == after_fault,
            },
            "second_release": {k: second[k] for k in ("release_id", "passed")} | {"publish": second.get("publish")},
            "rollback": rolled,
            "probe_after_rollback": {
                "release_id": probe["release_id"], "status": probe["status"],
                "first_citation": probe["hits"][0]["quote_citation"] if probe["hits"] else None,
            },
        },
    }
    report["passed"] = (
        good["passed"] and not faulty["passed"] and before == after_fault
        and rolled["active"] == good["release_id"] and probe["release_id"] == good["release_id"]
    )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n",
                               encoding="utf-8")
    return report


if __name__ == "__main__":
    raise SystemExit(main())
