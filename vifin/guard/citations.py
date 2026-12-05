"""Citation guard: every citation in an answer must point at a provision that retrieval returned.

Citations use the SPEC §8.3 form `[Điều X, Khoản Y, <số hiệu>]`; Khoản is optional. A matching ID proves
only that the passage was retrieved. Whether the passage supports the sentence is checked by human review.
"""

import re
from dataclasses import dataclass

CITATION = re.compile(r"\[Điều (\d+[a-z]?)(?:, Khoản (\d+[a-z]?))?, ([^\]\[]+?)\]")


@dataclass(frozen=True)
class Citation:
    article: str
    clause: str | None
    doc_key: str

    def label(self) -> str:
        clause = f", Khoản {self.clause}" if self.clause else ""
        return f"[Điều {self.article}{clause}, {self.doc_key}]"


@dataclass(frozen=True)
class CitationReport:
    citations: tuple[Citation, ...]
    unsupported: tuple[Citation, ...]

    @property
    def ok(self) -> bool:
        return bool(self.citations) and not self.unsupported


def extract_citations(answer: str) -> list[Citation]:
    return [Citation(a, c or None, d.strip()) for a, c, d in CITATION.findall(answer)]


def check_citations(answer: str, retrieved: set[tuple[str, str, str | None]]) -> CitationReport:
    """`retrieved` holds (doc_key, article, clause) tuples for every provision inside the returned chunks;
    clause None stands for the article itself, present when any part of it was returned.

    A citation of an article passes when some part of that article was retrieved. A citation of a clause
    passes only when that clause was retrieved: a model that saw Khoản 1 of Điều 9 may not cite Khoản 5.
    """
    citations = extract_citations(answer)
    unsupported = tuple(c for c in citations if (c.doc_key, c.article, c.clause) not in retrieved)
    return CitationReport(tuple(citations), unsupported)
