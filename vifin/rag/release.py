"""Write-Audit-Publish for regulation corpus releases.

1. **Write**: `stage` stores a built release under its own ID with status `staged`. Serving never reads it.
2. **Audit**: `audit` reloads the release from the database, the same way the API will, and runs every check.
   Status becomes `passed` or `failed`, and each check is stored with the release.
3. **Publish**: `publish` moves the corpus pointer to a `passed` release in one transaction and remembers
   the previous release. `rollback` moves the pointer back to that release.

Every step writes a row to `corpus_events`, so blocked publications and rollbacks leave evidence.
"""

import json
import tomllib
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import Engine, insert, select, update

from vifin.rag.build import BuiltRelease
from vifin.rag.search import RegulationIndex, in_force
from vifin.rag.sources import Catalogue, file_sha256
from vifin.schema import (
    corpus_amendments,
    corpus_chunks,
    corpus_documents,
    corpus_events,
    corpus_pointer,
    corpus_provisions,
    corpus_releases,
)

CHECKS = Path(__file__).with_name("release_checks.toml")


class ReleaseError(RuntimeError):
    pass


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str


def _now() -> datetime:
    return datetime.now(UTC)


def log_event(conn, corpus: str, release_id: str | None, event: str, detail: dict | None = None) -> None:
    conn.execute(insert(corpus_events).values(
        corpus=corpus, release_id=release_id, event=event, at=_now(),
        detail=json.dumps(detail, ensure_ascii=False) if detail else None,
    ))


def stage(engine: Engine, release: BuiltRelease) -> str:
    with engine.begin() as conn:
        conn.execute(insert(corpus_releases).values(
            id=release.id, corpus=release.corpus, status="staged", created_at=_now(),
            manifest=json.dumps(release.manifest, ensure_ascii=False),
        ))
        conn.execute(insert(corpus_documents), [
            {**{k: v for k, v in asdict(d).items() if k != "key"}, "doc_key": d.key, "release_id": release.id}
            for d in release.documents
        ])
        conn.execute(insert(corpus_provisions), [{**asdict(p), "release_id": release.id} for p in release.provisions])
        if release.amendments:
            conn.execute(insert(corpus_amendments), [
                {**asdict(a), "release_id": release.id} for a in release.amendments
            ])
        conn.execute(insert(corpus_chunks), [
            {**asdict(c), "release_id": release.id, "provision_ids": json.dumps(c.provision_ids)}
            for c in release.chunks
        ])
        log_event(conn, release.corpus, release.id, "staged", release.manifest["counts"])
    return release.id


# ----- audit ---------------------------------------------------------------------------------------------


def _hit_has(hit: dict, index: RegulationIndex, target: str) -> bool:
    doc_key, provision_id = target.split(":", 1)
    if hit["doc_key"] != doc_key:
        return False
    ids = index.chunks[hit["chunk_no"]]["provision_ids"]
    return any(pid == provision_id or pid.startswith(provision_id + ".") for pid in ids)


def run_release_cases(index: RegulationIndex, cases_path: Path = CHECKS) -> list[CheckResult]:
    cases = tomllib.loads(cases_path.read_text(encoding="utf-8"))["cases"]
    results = []
    for case in cases:
        on: date = case["as_of"]
        outcome = index.search(case["query"], on, k=5)
        problems = []
        if case["expect"] == "refuse":
            if outcome["status"] != "refused" or outcome["reason"] != case.get("reason", outcome["reason"]):
                problems.append(f"expected refusal {case.get('reason')}, got {outcome['status']}/{outcome['reason']}")
        else:
            if outcome["status"] != "answered":
                problems.append(f"refused with {outcome['reason']} (support {outcome.get('top_support')})")
            hits = outcome["hits"]
            if (target := case.get("expect_provision")) and not any(_hit_has(h, index, target) for h in hits):
                problems.append(f"{target} not in results")
            for doc_key in case.get("forbid_docs", []):
                if any(h["doc_key"] == doc_key for h in hits):
                    problems.append(f"returned {doc_key}, which does not apply on {on}")
            for target in case.get("forbid_provisions", []):
                if any(_hit_has(h, index, target) for h in hits):
                    problems.append(f"returned repealed {target}")
            if outcome.get("citation_check") and not outcome["citation_check"]["ok"]:
                problems.append(f"citation guard: {outcome['citation_check']}")
        for h in outcome["hits"]:
            chunk = index.chunks[h["chunk_no"]]
            if not in_force(chunk["valid_from"], chunk["valid_to"], on):
                problems.append(f"chunk {h['chunk_no']} is not in force on {on}")
        results.append(CheckResult(f"case:{case['id']}", not problems, "; ".join(problems) or case["why"]))
    return results


def structural_checks(index: RegulationIndex, catalogue: Catalogue, raw_dir: Path) -> list[CheckResult]:
    manifest = json.loads(index.release["manifest"])
    results: list[CheckResult] = []

    problems = []
    for doc in catalogue.documents:
        path = raw_dir / doc.file
        if not path.exists():
            problems.append(f"{doc.key}: file {doc.file} missing")
        elif file_sha256(path) != doc.sha256:
            problems.append(f"{doc.key}: checksum differs from catalogue")
    for key, row in index.documents.items():
        if row["source_sha256"] != catalogue.document(key).sha256:
            problems.append(f"{key}: staged checksum differs from catalogue")
    results.append(CheckResult("sources_checksum", not problems, "; ".join(problems) or
                               f"{len(catalogue.documents)} files match sources.toml"))

    problems = []
    for entry in manifest["documents"]:
        if not entry["indexed"]:
            continue
        articles = sorted(
            (p for (d, _), p in index.provisions.items() if d == entry["key"] and p["clause"] is None
             and p["point"] is None),
            key=lambda p: p["start_char"],
        )
        numbers = [int(p["article"]) for p in articles]
        if numbers != list(range(1, entry["expected_articles"] + 1)):
            problems.append(f"{entry['key']}: parsed {len(numbers)} articles, expected {entry['expected_articles']}")
        if entry["expected_amendment_items"] and entry["parsed_amendment_items"] != entry["expected_amendment_items"]:
            problems.append(
                f"{entry['key']}: {entry['parsed_amendment_items']} amendment items, "
                f"expected {entry['expected_amendment_items']}"
            )
    results.append(CheckResult("structure", not problems, "; ".join(problems) or "article counts match"))

    problems = []
    for chunk in index.chunks:
        text = index.documents[chunk["doc_key"]]["text"]
        if text[chunk["start_char"]:chunk["end_char"]] != chunk["text"] or not chunk["provision_ids"]:
            problems.append(f"chunk {chunk['chunk_no']} span or provisions invalid")
    for (doc_key, pid), p in index.provisions.items():
        if p["clause"] is None and p["point"] is None:
            body = index.documents[doc_key]["text"][p["start_char"]:p["end_char"]]
            covered = sum(len(c["text"].split()) for c in index.chunks
                          if c["doc_key"] == doc_key and c["start_char"] >= p["start_char"]
                          and c["end_char"] <= p["end_char"])
            spanning = any(c["doc_key"] == doc_key and c["start_char"] < p["end_char"] and p["start_char"] < c["end_char"]
                           and (c["start_char"] < p["start_char"] or c["end_char"] > p["end_char"])
                           for c in index.chunks)
            if not spanning and covered != len(body.split()):
                problems.append(f"{doc_key} Điều {p['article']}: {covered}/{len(body.split())} words in chunks")
    results.append(CheckResult("chunk_coverage", not problems, "; ".join(problems[:5]) or
                               f"{len(index.chunks)} chunks match document text and cover every article"))

    problems = []
    for chunk in index.chunks:
        if chunk["valid_to"] is not None and chunk["valid_to"] <= chunk["valid_from"]:
            problems.append(f"chunk {chunk['chunk_no']} has an empty validity interval")
        for pid in chunk["provision_ids"]:
            p = index.provisions[(chunk["doc_key"], pid)]
            if (p["valid_from"], p["valid_to"]) != (chunk["valid_from"], chunk["valid_to"]):
                problems.append(f"chunk {chunk['chunk_no']} mixes validity with {pid}")
                break
    roles = {d["role"]: d for d in index.documents.values()}
    if "base" in roles and "replacement" in roles and roles["base"]["valid_to"] != roles["replacement"]["valid_from"]:
        problems.append("base decree does not end when the replacement starts")
    for a in index.amendments:
        if (a["target_doc"], f"D{a['target_article']}") not in index.provisions and a["kind"] != "insert_article":
            problems.append(f"amendment target {a['target_doc']} Điều {a['target_article']} missing")
    results.append(CheckResult("validity", not problems, "; ".join(problems[:5]) or
                               "intervals are consistent and amendment targets exist"))
    return results


def audit(engine: Engine, release_id: str, catalogue: Catalogue, raw_dir: Path,
          cases_path: Path = CHECKS) -> list[CheckResult]:
    with engine.connect() as conn:
        status = conn.execute(select(corpus_releases.c.status).where(corpus_releases.c.id == release_id)).scalar()
    if status != "staged":
        raise ReleaseError(f"Release {release_id} is {status}; only staged releases are audited.")
    index = RegulationIndex.load(engine, release_id)
    results = structural_checks(index, catalogue, raw_dir)
    try:
        results += run_release_cases(index, cases_path)
    except Exception as error:  # noqa: BLE001 - a crash in a case is a failed check, not a pass
        results.append(CheckResult("release_cases", False, f"{type(error).__name__}: {error}"))
    passed = all(r.passed for r in results)
    with engine.begin() as conn:
        conn.execute(update(corpus_releases).where(corpus_releases.c.id == release_id).values(
            status="passed" if passed else "failed", audited_at=_now(),
            checks=json.dumps([asdict(r) for r in results], ensure_ascii=False),
        ))
        log_event(conn, index.release["corpus"], release_id, "audit_passed" if passed else "audit_failed",
                  {"failed": [r.name for r in results if not r.passed]})
    return results


# ----- publish and rollback ------------------------------------------------------------------------------


def _set_pointer(conn, corpus: str, release_id: str, previous: str | None) -> None:
    current = conn.execute(
        select(corpus_pointer.c.release_id).where(corpus_pointer.c.corpus == corpus).with_for_update()
    ).first()
    values = {"release_id": release_id, "previous_release_id": previous, "published_at": _now()}
    if current is None:
        conn.execute(insert(corpus_pointer).values(corpus=corpus, **values))
    else:
        conn.execute(update(corpus_pointer).where(corpus_pointer.c.corpus == corpus).values(**values))


def publish(engine: Engine, release_id: str) -> dict:
    with engine.begin() as conn:
        release = conn.execute(
            select(corpus_releases.c.corpus, corpus_releases.c.status).where(corpus_releases.c.id == release_id)
        ).first()
        if release is None:
            raise ReleaseError(f"Release {release_id} does not exist.")
        blocked = release.status != "passed"
        if not blocked:
            current = conn.execute(
                select(corpus_pointer.c.release_id).where(corpus_pointer.c.corpus == release.corpus)
                .with_for_update()
            ).scalar()
            if current != release_id:
                _set_pointer(conn, release.corpus, release_id, current)
                log_event(conn, release.corpus, release_id, "published", {"previous": current})
    if blocked:
        with engine.begin() as conn:
            log_event(conn, release.corpus, release_id, "publish_blocked", {"status": release.status})
        raise ReleaseError(f"Release {release_id} is {release.status}; only passed releases are published.")
    changed = current != release_id
    return {"corpus": release.corpus, "active": release_id, "previous": current if changed else None,
            "changed": changed}


def rollback(engine: Engine, corpus: str) -> dict:
    with engine.begin() as conn:
        pointer = conn.execute(
            select(corpus_pointer).where(corpus_pointer.c.corpus == corpus).with_for_update()
        ).mappings().first()
        if pointer is None or pointer["previous_release_id"] is None:
            raise ReleaseError("No previous release to roll back to.")
        target = pointer["previous_release_id"]
        status = conn.execute(select(corpus_releases.c.status).where(corpus_releases.c.id == target)).scalar()
        if status != "passed":
            raise ReleaseError(f"Previous release {target} is {status}; refusing to roll back to it.")
        _set_pointer(conn, corpus, target, pointer["release_id"])
        log_event(conn, corpus, target, "rolled_back", {"from": pointer["release_id"]})
    return {"corpus": corpus, "active": target, "previous": pointer["release_id"]}


def status(engine: Engine, corpus: str, limit: int = 10) -> dict:
    with engine.connect() as conn:
        pointer = conn.execute(select(corpus_pointer).where(corpus_pointer.c.corpus == corpus)).mappings().first()
        releases = conn.execute(
            select(corpus_releases.c.id, corpus_releases.c.status, corpus_releases.c.created_at,
                   corpus_releases.c.checks)
            .where(corpus_releases.c.corpus == corpus)
            .order_by(corpus_releases.c.created_at.desc()).limit(limit)
        ).mappings().all()
        events = conn.execute(
            select(corpus_events.c.at, corpus_events.c.event, corpus_events.c.release_id, corpus_events.c.detail)
            .where(corpus_events.c.corpus == corpus).order_by(corpus_events.c.id.desc()).limit(limit)
        ).mappings().all()
    return {
        "corpus": corpus,
        "active": pointer["release_id"] if pointer else None,
        "previous": pointer["previous_release_id"] if pointer else None,
        "releases": [
            {"id": r["id"], "status": r["status"], "created_at": r["created_at"].isoformat(),
             "failed_checks": [c["name"] for c in json.loads(r["checks"] or "[]") if not c["passed"]]}
            for r in releases
        ],
        "events": [{**dict(e), "at": e["at"].isoformat()} for e in events],
    }
