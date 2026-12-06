"""Build the static Hugging Face Space for ViFin into space/dist.

    uv run --locked python space/build.py          # needs data/raw/legal (python -m vifin.rag fetch)

1. Builds a corpus release from the verified gazette files, stages it in an in-memory SQLite database and
   runs the same audit as production. The build stops if any check fails.
2. Exports the audited index to corpus.json and the synthetic spending rows to transactions.json.
3. Copies the repository modules the browser imports, unchanged, plus the page, and writes manifest.json
   with the commit, release ID and audit result so the page can show where its answers come from.
"""

import json
import shutil
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402

from vifin.rag import release as releases  # noqa: E402
from vifin.rag.build import build_release, git_commit  # noqa: E402
from vifin.rag.chunking import get_chunker  # noqa: E402
from vifin.rag.search import RegulationIndex  # noqa: E402
from vifin.rag.sources import RAW_DIR, load_catalogue  # noqa: E402
from vifin.schema import metadata  # noqa: E402

SPACE = Path(__file__).resolve().parent
DIST = SPACE / "dist"
PYODIDE = "314.0.8"
# Modules imported in the browser, copied byte for byte from the repository.
MODULES = [
    "vifin/__init__.py", "vifin/schema.py", "vifin/periods.py",
    "vifin/guard/__init__.py", "vifin/guard/citations.py",
    "vifin/rag/__init__.py", "vifin/rag/search.py", "vifin/rag/bm25.py",
]
PAGE = ["index.html", "app.js", "style.css", "demo.py"]
DOCUMENT_FIELDS = ["doc_key", "title", "role", "valid_from", "valid_to", "source_url", "page_url", "source_sha256"]


def plain(value):
    return value.isoformat() if isinstance(value, (date, datetime)) else value


def export_index(index: RegulationIndex) -> dict:
    """Everything `RegulationIndex` reads, as JSON. Document full text is dropped: chunks carry the text."""
    return {
        "release": {k: plain(v) for k, v in index.release.items() if k != "manifest"},
        "documents": [{k: plain(d[k]) for k in DOCUMENT_FIELDS} for d in index.documents.values()],
        "provisions": [{k: plain(v) for k, v in p.items() if k != "release_id"} for p in index.provisions.values()],
        "amendments": [{k: plain(v) for k, v in a.items() if k != "release_id"} for a in index.amendments],
        "chunks": [{k: plain(v) for k, v in c.items() if k != "release_id"} for c in index.chunks],
    }


def audited_index() -> tuple[RegulationIndex, list]:
    catalogue = load_catalogue()
    built = build_release(catalogue, RAW_DIR, get_chunker("recursive", 300))
    engine = create_engine("sqlite://")
    metadata.create_all(engine)
    releases.stage(engine, built)
    checks = releases.audit(engine, built.id, catalogue, RAW_DIR)
    if failed := [c for c in checks if not c.passed]:
        sys.exit(f"audit failed, nothing exported: {[c.name for c in failed]}")
    index = RegulationIndex.load(engine, built.id)
    engine.dispose()
    return index, checks


def synthetic_transactions() -> list[dict]:
    from vifin.seed import PROFILES, seed_rows

    rows = []
    for user_index, (username, display, _) in enumerate(PROFILES):
        for r in seed_rows(uuid5(NAMESPACE_URL, f"vifin:{username}"), user_index):
            rows.append({"profile": username, "display": display, "spent_on": r["spent_on"].isoformat(),
                         "category": r["category"], "merchant": r["merchant"], "amount_vnd": r["amount_vnd"]})
    return rows


def write_json(path: Path, payload) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main() -> None:
    index, checks = audited_index()
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    write_json(DIST / "corpus.json", export_index(index))
    write_json(DIST / "transactions.json", synthetic_transactions())
    for module in MODULES:
        target = DIST / "py" / module
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / module, target)
    for name in PAGE:
        shutil.copyfile(SPACE / name, DIST / name)
    shutil.copyfile(SPACE / "SPACE_README.md", DIST / "README.md")
    manifest = {
        "built_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "repository": "https://github.com/pl1201/vifin-assistant",
        "pyodide": PYODIDE,
        "release_id": index.release["id"],
        "audit": {"passed": len(checks), "failed": 0},
        "counts": {"documents": len(index.documents), "provisions": len(index.provisions),
                   "amendments": len(index.amendments), "chunks": len(index.chunks)},
        "files": [f"py/{m}" for m in MODULES] + ["demo.py"],
    }
    write_json(DIST / "manifest.json", manifest)
    size = sum(f.stat().st_size for f in DIST.rglob("*") if f.is_file())
    print(json.dumps(manifest | {"dist_bytes": size}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
