"""Build an in-memory corpus release from verified source files.

Validity model (documented in docs/rag-releases.md):

- The base decree applies from its effective date until the replacing decree takes effect.
- An article that an amendment rewrites or repeals as a whole stops applying on the amendment's date. Its new
  wording lives in the amending provision, which carries the amendment's validity.
- An article changed only in part keeps applying. Search attaches the amending provisions that are in force on
  the requested date, so the reader sees the original text and the change together.
- Documents are cut into segments of consecutive articles with one validity interval before chunking. A chunk
  therefore never mixes text that applies on different dates.
"""

import hashlib
import os
import secrets
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

from vifin.rag.amendments import Amendment, amendment_map
from vifin.rag.chunking import Chunker, Segment
from vifin.rag.parse import ParsedDocument, Provision, parse_text
from vifin.rag.sources import Catalogue, SourceDocument, extractor_version, file_sha256, pdf_text

PARSER_VERSION = "vifin.rag.parse/1"
WHOLE_ARTICLE = {"replace_article", "repeal_article"}
FAULTS = {"drop-tail": "Drop the last 30% of body lines of the replacing decree (release-gate drill)."}


@dataclass
class DocumentRecord:
    key: str
    title: str
    role: str
    valid_from: date
    valid_to: date | None
    source_url: str
    page_url: str
    source_sha256: str
    text: str
    text_sha256: str


@dataclass
class ProvisionRecord:
    doc_key: str
    provision_id: str
    article: str
    clause: int | None
    point: str | None
    heading: str
    chapter: str | None
    start_char: int
    end_char: int
    valid_from: date
    valid_to: date | None


@dataclass
class ChunkRecord:
    chunk_no: int
    doc_key: str
    start_char: int
    end_char: int
    text: str
    valid_from: date
    valid_to: date | None
    provision_ids: list[str]


@dataclass
class BuiltRelease:
    id: str
    corpus: str
    manifest: dict
    documents: list[DocumentRecord] = field(default_factory=list)
    provisions: list[ProvisionRecord] = field(default_factory=list)
    amendments: list[Amendment] = field(default_factory=list)
    chunks: list[ChunkRecord] = field(default_factory=list)


def git_commit() -> str | None:
    if commit := os.environ.get("VIFIN_GIT_COMMIT"):
        return commit
    try:
        root = Path(__file__).resolve().parents[2]
        # safe.directory: the checkout may belong to another OS user (Docker volume, Windows ACLs).
        result = subprocess.run(
            ["git", "-c", f"safe.directory={root.as_posix()}", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=5, check=True,
        )
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def parse_source(doc: SourceDocument, raw_dir: Path, fault: str | None = None) -> ParsedDocument:
    raw = pdf_text(raw_dir / doc.file)
    if fault == "drop-tail" and doc.role == "replacement":
        lines = raw.splitlines()
        raw = "\n".join(lines[: int(len(lines) * 0.7)])
    return parse_text(doc.key, raw, doc.body_start, doc.body_end)


def segments(document: ParsedDocument, validity: dict[str, tuple[date, date | None]]) -> list[Segment]:
    result: list[Segment] = []
    run: list[Provision] = []
    for article in document.articles():
        if run and validity[run[-1].article] != validity[article.article]:
            result.append(Segment(run[0].start, run[-1].end, tuple(run)))
            run = []
        run.append(article)
    if run:
        result.append(Segment(run[0].start, run[-1].end, tuple(run)))
    return result


def build_release(
    catalogue: Catalogue,
    raw_dir: Path,
    chunker: Chunker,
    *,
    parsed: dict[str, ParsedDocument] | None = None,
    fault: str | None = None,
    now: datetime | None = None,
) -> BuiltRelease:
    """Parse, attach validity, chunk. `parsed` lets tests inject documents without PDF files."""
    now = now or datetime.now(UTC)
    if fault is not None and fault not in FAULTS:
        raise ValueError(f"Unknown fault {fault!r}")
    parsed = dict(parsed or {})
    for doc in catalogue.indexed():
        if doc.key not in parsed:
            parsed[doc.key] = parse_source(doc, raw_dir, fault)

    amendments: list[Amendment] = []
    amendment_items: dict[str, int] = {}
    for doc in catalogue.indexed():
        if doc.role == "amendment" and doc.amends:
            records, items = amendment_map(parsed[doc.key], doc.amends, doc.effective_from)
            amendments.extend(records)
            amendment_items[doc.key] = items

    documents, provisions, chunks = [], [], []
    for doc in catalogue.indexed():
        document = parsed[doc.key]
        validity = {a.article: (doc.effective_from, doc.effective_to) for a in document.articles()}
        for change in amendments:
            if change.target_doc == doc.key and change.kind in WHOLE_ARTICLE and change.target_article in validity:
                start, _ = validity[change.target_article]
                validity[change.target_article] = (start, change.effective_from)
        source_path = raw_dir / doc.file
        documents.append(
            DocumentRecord(
                key=doc.key, title=doc.title, role=doc.role, valid_from=doc.effective_from,
                valid_to=doc.effective_to, source_url=doc.url, page_url=doc.page_url,
                source_sha256=file_sha256(source_path) if source_path.exists() else doc.sha256,
                text=document.text, text_sha256=hashlib.sha256(document.text.encode()).hexdigest(),
            )
        )
        for p in document.provisions:
            valid_from, valid_to = validity[p.article]
            provisions.append(
                ProvisionRecord(
                    doc.key, p.id, p.article, p.clause, p.point, p.heading[:300], p.chapter,
                    p.start, p.end, valid_from, valid_to,
                )
            )
        for segment in segments(document, validity):
            valid_from, valid_to = validity[segment.articles[0].article]
            for start, end in chunker.split(document, segment):
                covered = [p.id for p in document.provisions if p.start < end and start < p.end]
                chunks.append(
                    ChunkRecord(
                        len(chunks), doc.key, start, end, document.text[start:end],
                        valid_from, valid_to, covered,
                    )
                )

    text_digest = hashlib.sha256("".join(d.text_sha256 for d in documents).encode()).hexdigest()
    release_id = f"{catalogue.corpus}-{now:%Y%m%dT%H%M%S}-{text_digest[:6]}-{secrets.token_hex(2)}"
    manifest = {
        "release_id": release_id,
        "corpus": catalogue.corpus,
        "created_at": now.isoformat(),
        "catalogue": {"path": "vifin/rag/sources.toml", "sha256": catalogue.sha256(),
                      "checked_on": catalogue.checked_on.isoformat()},
        "git_commit": git_commit(),
        "extractor": _extractor(),
        "parser": PARSER_VERSION,
        "chunker": {"name": chunker.name, "max_words": chunker.max_words},
        "fault": fault,
        "documents": [
            {
                "key": doc.key, "role": doc.role, "indexed": doc.indexed, "file": doc.file,
                "expected_sha256": doc.sha256, "effective_from": doc.effective_from.isoformat(),
                "effective_to": doc.effective_to.isoformat() if doc.effective_to else None,
                "effective_basis": doc.effective_basis, "ended_by": doc.ended_by, "note": doc.note,
                "expected_articles": doc.expected_articles,
                "parsed_articles": len(parsed[doc.key].articles()) if doc.key in parsed else None,
                "expected_amendment_items": doc.expected_amendment_items,
                "parsed_amendment_items": amendment_items.get(doc.key),
            }
            for doc in catalogue.documents
        ],
        "counts": {
            "documents": len(documents), "provisions": len(provisions),
            "amendments": len(amendments), "chunks": len(chunks),
        },
    }
    return BuiltRelease(release_id, catalogue.corpus, manifest, documents, provisions, amendments, chunks)


def _extractor() -> str | None:
    try:
        return extractor_version()
    except Exception:  # noqa: BLE001 - metadata only; package missing in a test environment
        return None


def record_dict(record) -> dict:
    return asdict(record)
