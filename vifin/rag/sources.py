"""Source catalogue, download with checksum verification, and PDF text extraction."""

import hashlib
import shutil
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

CATALOGUE = Path(__file__).with_name("sources.toml")
RAW_DIR = Path("data/raw/legal")
USER_AGENT = "vifin-corpus-fetch/0.2 (local research build)"


@dataclass(frozen=True)
class SourceDocument:
    key: str
    title: str
    role: str
    issued_on: date
    effective_from: date
    url: str
    page_url: str
    file: str
    sha256: str
    effective_to: date | None = None
    indexed: bool = True
    effective_basis: str = ""
    ended_by: str = ""
    body_start: str = ""
    body_end: str = ""
    expected_articles: int = 0
    expected_amendment_items: int = 0
    amends: str = ""
    replaces: str = ""
    note: str = ""


@dataclass(frozen=True)
class Catalogue:
    corpus: str
    title: str
    checked_on: date
    documents: tuple[SourceDocument, ...]
    path: Path

    def document(self, key: str) -> SourceDocument:
        return next(doc for doc in self.documents if doc.key == key)

    def indexed(self) -> list[SourceDocument]:
        return [doc for doc in self.documents if doc.indexed]

    def sha256(self) -> str:
        return hashlib.sha256(self.path.read_bytes()).hexdigest()


def load_catalogue(path: Path = CATALOGUE) -> Catalogue:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    documents = tuple(SourceDocument(**entry) for entry in data["documents"])
    return Catalogue(data["corpus"], data["title"], data["checked_on"], documents, path)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(catalogue: Catalogue, raw_dir: Path = RAW_DIR) -> list[dict]:
    """Download missing files and verify every file against the catalogue checksum."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    report = []
    for doc in catalogue.documents:
        target = raw_dir / doc.file
        downloaded = False
        if not target.exists():
            partial = target.with_suffix(".part")
            request = Request(doc.url, headers={"User-Agent": USER_AGENT})
            with urlopen(request, timeout=120) as response, partial.open("wb") as stream:
                shutil.copyfileobj(response, stream)
            partial.replace(target)
            downloaded = True
        actual = file_sha256(target)
        if actual != doc.sha256:
            raise ValueError(f"{doc.key}: sha256 {actual} differs from the catalogue {doc.sha256}")
        report.append({"key": doc.key, "file": str(target), "sha256": actual, "downloaded": downloaded})
    return report


def pdf_text(path: Path) -> str:
    import pypdfium2

    document = pypdfium2.PdfDocument(str(path))
    try:
        return "\n".join(document[index].get_textpage().get_text_range() for index in range(len(document)))
    finally:
        document.close()


def extractor_version() -> str:
    from importlib.metadata import version

    return f"pypdfium2=={version('pypdfium2')}"
