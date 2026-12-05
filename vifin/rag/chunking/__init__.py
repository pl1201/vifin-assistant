"""Chunkers turn one validity segment of a parsed document into character spans.

Every chunker receives the same input: a `ParsedDocument` and a `Segment`, which is a run of consecutive
articles that share one validity interval. Releases cut documents into segments before chunking, so no chunk
mixes text that applies on different dates. Baselines ignore provision structure inside the segment; the
structure-aware chunker in `legal.py` is written by the repository owner.
"""

import re
from dataclasses import dataclass
from typing import Protocol

from vifin.rag.parse import ParsedDocument, Provision

WORD = re.compile(r"\S+")


@dataclass(frozen=True)
class Segment:
    start: int
    end: int
    articles: tuple[Provision, ...]


class Chunker(Protocol):
    name: str
    max_words: int

    def split(self, document: ParsedDocument, segment: Segment) -> list[tuple[int, int]]: ...


def word_count(text: str) -> int:
    return len(WORD.findall(text))


def get_chunker(name: str, max_words: int) -> Chunker:
    from vifin.rag.chunking.baseline import FixedSizeChunker, RecursiveChunker
    from vifin.rag.chunking.legal import StructureChunker

    chunkers = {"fixed": FixedSizeChunker, "recursive": RecursiveChunker, "legal": StructureChunker}
    if name not in chunkers:
        raise ValueError(f"Unknown chunker {name!r}; choose one of {sorted(chunkers)}")
    return chunkers[name](max_words=max_words)
