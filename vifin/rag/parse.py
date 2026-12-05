"""Turn gazette text into a normalized body with Chương/Mục/Điều/Khoản/Điểm spans.

Parsing is not chunking: this module only records where each provision starts and ends. Chunkers decide how
to group that text into retrieval units (see `vifin.rag.chunking`).

Gazette PDFs wrap lines at the page width, so the parser rebuilds paragraphs. A line starts a new paragraph
only when it opens the next expected provision: Điều N+1, Khoản K+1 or the next Vietnamese point letter.
Numbering must be consecutive, which rejects wrapped lines that happen to begin with "2." or "b)".
Text inside “quotation marks” is never structural. Amending decrees quote whole replacement articles, and
those quotes carry their own numbering.
"""

import re
import unicodedata
from dataclasses import dataclass, field

POINT_LETTERS = "a b c d đ e g h i k l m n o p q r s t u v x y".split()
HEADER = re.compile(r"^(?:\d+\s+)?CÔNG BÁO/Số\b.*$")
ARTICLE = re.compile(r"^Điều\s+(\d+)\.\s*(.*)$")
CLAUSE = re.compile(r"^(\d+)\.\s+\S")
POINT = re.compile(r"^([a-zđ])\)\s+\S")
CHAPTER = re.compile(r"^(Chương\s+[IVXLC]+|Mục\s+\d+)\s*$")


@dataclass
class Provision:
    """One Điều, Khoản or Điểm with character offsets into `ParsedDocument.text`."""

    id: str
    article: str
    clause: int | None
    point: str | None
    heading: str
    start: int
    end: int
    chapter: str | None = None

    @property
    def level(self) -> str:
        return "point" if self.point else "clause" if self.clause else "article"


@dataclass
class ParsedDocument:
    key: str
    text: str
    provisions: list[Provision] = field(default_factory=list)

    def articles(self) -> list[Provision]:
        return [p for p in self.provisions if p.level == "article"]

    def article(self, number: str) -> Provision | None:
        return next((p for p in self.articles() if p.article == number), None)

    def provision(self, provision_id: str) -> Provision | None:
        return next((p for p in self.provisions if p.id == provision_id), None)

    def children(self, parent: Provision) -> list[Provision]:
        prefix = parent.id + "."
        depth = parent.id.count(".") + 1
        return [p for p in self.provisions if p.id.startswith(prefix) and p.id.count(".") == depth]


def clean_line(line: str) -> str:
    return " ".join(unicodedata.normalize("NFC", line).split())


def body_lines(raw: str, start_marker: str, end_marker: str) -> list[str]:
    """Drop gazette running headers and keep the lines from `start_marker` up to `end_marker`."""
    lines = [clean_line(line) for line in raw.splitlines()]
    lines = [line for line in lines if line and not HEADER.match(line)]
    try:
        first = next(i for i, line in enumerate(lines) if line.startswith(start_marker))
    except StopIteration as error:
        raise ValueError(f"Body start {start_marker!r} not found") from error
    last = next((i for i in range(first, len(lines)) if lines[i].startswith(end_marker)), len(lines))
    return lines[first:last]


def _quote_delta(line: str) -> int:
    return line.count("“") - line.count("”")


def parse_lines(key: str, lines: list[str]) -> ParsedDocument:
    pieces: list[str] = []
    length = 0
    provisions: list[Provision] = []
    open_article: Provision | None = None
    open_clause: Provision | None = None
    open_point: Provision | None = None
    next_article = 1
    next_clause = 1
    next_point = 0
    quote_depth = 0
    chapter: str | None = None

    def close(provision: Provision | None, at: int) -> None:
        if provision is not None:
            provision.end = at

    for line in lines:
        boundary = None
        if quote_depth == 0:
            if CHAPTER.match(line):
                boundary = "chapter"
            elif (m := ARTICLE.match(line)) and int(m.group(1)) == next_article:
                boundary = "article"
            elif open_article and (m := CLAUSE.match(line)) and int(m.group(1)) == next_clause:
                boundary = "clause"
            elif (
                open_article
                and (m := POINT.match(line))
                and next_point < len(POINT_LETTERS)
                and m.group(1) == POINT_LETTERS[next_point]
            ):
                boundary = "point"

        if boundary and pieces:
            separator = "\n"
        elif pieces:
            separator = " "
        else:
            separator = ""
        start = length + len(separator)

        if boundary in {"chapter", "article"}:
            for provision in (open_point, open_clause, open_article):
                close(provision, length)
            open_point = open_clause = open_article = None
            if boundary == "chapter":
                chapter = line if line.startswith("Chương") else f"{chapter or ''} · {line}".strip(" ·")
            else:
                number = ARTICLE.match(line).group(1)
                open_article = Provision(
                    id=f"D{number}", article=number, clause=None, point=None,
                    heading=ARTICLE.match(line).group(2).strip(), start=start, end=start, chapter=chapter,
                )
                provisions.append(open_article)
                next_article += 1
                next_clause = 1
                next_point = 0
        elif boundary == "clause":
            close(open_point, length)
            close(open_clause, length)
            open_point = None
            number = int(CLAUSE.match(line).group(1))
            open_clause = Provision(
                id=f"{open_article.id}.K{number}", article=open_article.article, clause=number, point=None,
                heading=line[:120], start=start, end=start, chapter=chapter,
            )
            provisions.append(open_clause)
            next_clause += 1
            next_point = 0
        elif boundary == "point":
            close(open_point, length)
            letter = POINT.match(line).group(1)
            parent = open_clause or open_article
            open_point = Provision(
                id=f"{parent.id}.{letter}", article=open_article.article,
                clause=open_clause.clause if open_clause else None, point=letter,
                heading=line[:120], start=start, end=start, chapter=chapter,
            )
            provisions.append(open_point)
            next_point += 1

        pieces.append(separator + line)
        length += len(separator) + len(line)
        quote_depth = max(0, quote_depth + _quote_delta(line))

    for provision in (open_point, open_clause, open_article):
        close(provision, length)
    text = "".join(pieces)
    for provision in provisions:
        while provision.end > provision.start and text[provision.end - 1].isspace():
            provision.end -= 1
    return ParsedDocument(key=key, text=text, provisions=provisions)


def parse_text(key: str, raw: str, start_marker: str, end_marker: str) -> ParsedDocument:
    return parse_lines(key, body_lines(raw, start_marker, end_marker))
