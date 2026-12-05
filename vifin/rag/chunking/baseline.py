"""Fixed-size and recursive baselines measured in whitespace-separated syllables."""

import re
from dataclasses import dataclass

from vifin.rag.chunking import WORD, Segment
from vifin.rag.parse import ParsedDocument

SEPARATORS = ("\n", r"(?<=[.;:])\s", r"(?<=,)\s", r"\s")


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


@dataclass
class FixedSizeChunker:
    """Consecutive windows of `max_words` syllables without overlap."""

    max_words: int = 300
    name: str = "fixed"

    def split(self, document: ParsedDocument, segment: Segment) -> list[tuple[int, int]]:
        words = list(WORD.finditer(document.text, segment.start, segment.end))
        spans = []
        for index in range(0, len(words), self.max_words):
            window = words[index:index + self.max_words]
            spans.append((window[0].start(), window[-1].end()))
        return spans


@dataclass
class RecursiveChunker:
    """Split on paragraph, sentence, comma, then word boundaries and pack pieces up to `max_words`."""

    max_words: int = 300
    name: str = "recursive"

    def split(self, document: ParsedDocument, segment: Segment) -> list[tuple[int, int]]:
        return [
            span
            for start, end in self._split(document.text, segment.start, segment.end, 0)
            if (span := _trim(document.text, start, end))[1] > span[0]
        ]

    def _count(self, text: str, start: int, end: int) -> int:
        return sum(1 for _ in WORD.finditer(text, start, end))

    def _split(self, text: str, start: int, end: int, level: int) -> list[tuple[int, int]]:
        if self._count(text, start, end) <= self.max_words:
            return [(start, end)]
        if level >= len(SEPARATORS):
            words = list(WORD.finditer(text, start, end))
            return [
                (words[i].start(), words[min(i + self.max_words, len(words)) - 1].end())
                for i in range(0, len(words), self.max_words)
            ]
        cuts = [m.end() for m in re.finditer(SEPARATORS[level], text[start:end])]
        bounds = [start, *(start + cut for cut in cuts), end]
        pieces = [(a, b) for a, b in zip(bounds, bounds[1:]) if b > a]
        spans: list[tuple[int, int]] = []
        current: tuple[int, int] | None = None
        for piece in pieces:
            if self._count(text, *piece) > self.max_words:
                if current:
                    spans.append(current)
                    current = None
                spans.extend(self._split(text, piece[0], piece[1], level + 1))
            elif current and self._count(text, current[0], piece[1]) <= self.max_words:
                current = (current[0], piece[1])
            else:
                if current:
                    spans.append(current)
                current = piece
        if current:
            spans.append(current)
        return spans
