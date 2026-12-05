"""Okapi BM25 over Vietnamese syllables, with optional syllable bigrams as a light word-segmentation proxy.

Vietnamese words often span two syllables ("hóa đơn", "dịch vụ"). Bigrams let BM25 reward the phrase
without a segmenter dependency. Whether bigrams or a real segmenter such as PyVi help is an ablation for the
evaluation phase, not an assumption here.
"""

import math
import re
import unicodedata
from collections import Counter

TOKEN = re.compile(r"\w+", re.UNICODE)


def syllables(text: str) -> list[str]:
    return TOKEN.findall(unicodedata.normalize("NFC", text).lower())


def bigrams(tokens: list[str]) -> list[str]:
    return [f"{a}_{b}" for a, b in zip(tokens, tokens[1:])]


def terms(text: str, use_bigrams: bool = True) -> list[str]:
    tokens = syllables(text)
    return tokens + bigrams(tokens) if use_bigrams else tokens


class BM25:
    def __init__(self, texts: list[str], *, k1: float = 1.2, b: float = 0.75, use_bigrams: bool = True):
        self.k1, self.b, self.use_bigrams = k1, b, use_bigrams
        self.lengths: list[int] = []
        self.postings: dict[str, list[tuple[int, int]]] = {}
        for index, text in enumerate(texts):
            counts = Counter(terms(text, use_bigrams))
            self.lengths.append(sum(counts.values()))
            for term, count in counts.items():
                self.postings.setdefault(term, []).append((index, count))
        self.size = len(texts)
        self.average = sum(self.lengths) / self.size if self.size else 0.0

    def idf(self, term: str) -> float:
        frequency = len(self.postings.get(term, ()))
        return math.log(1 + (self.size - frequency + 0.5) / (frequency + 0.5))

    def scores(self, query: str) -> dict[int, float]:
        result: dict[int, float] = {}
        for term in set(terms(query, self.use_bigrams)):
            idf = self.idf(term)
            for index, count in self.postings.get(term, ()):
                norm = count + self.k1 * (1 - self.b + self.b * self.lengths[index] / self.average)
                result[index] = result.get(index, 0.0) + idf * count * (self.k1 + 1) / norm
        return result


def bigram_support(query: str, passage: str) -> float:
    """Share of the query's distinct syllable bigrams that occur in the passage (0 when none exist)."""
    wanted = set(bigrams(syllables(query)))
    if not wanted:
        return 0.0
    return len(wanted & set(bigrams(syllables(passage)))) / len(wanted)
