"""Structure-aware chunker for Vietnamese normative documents. OWNER-WRITTEN.

The repository owner writes the body of `StructureChunker.split` (CLAUDE.md, "Owner-written work"; SPEC §4).
Agents may change the interface, docstrings and tests, but not the implementation. Releases keep using the
`recursive` baseline until this method is implemented. Pass `--chunker legal` to `python -m vifin.rag release`
to use it.

Contract checked by `tests/test_legal_chunker.py`:

1. Return `(start, end)` character spans into `document.text`, sorted, non-overlapping, inside
   `[segment.start, segment.end)`, with no leading or trailing whitespace.
2. The spans cover every non-whitespace character of every article in `segment.articles`.
3. A span never crosses an article (Điều) boundary.
4. An article of at most `max_words` syllables is exactly one span. A longer article is split at clause
   (Khoản) boundaries, packing consecutive clauses up to `max_words`. If one clause is still too long,
   split at point (Điểm) boundaries, and only then by sentence.
5. The article lead-in before Khoản 1 stays with the first clause span of that article.
6. Text inside quotation marks, such as a replacement article quoted by an amending decree, is split only at
   the provisions that `vifin.rag.parse` recorded. The parser ignores quoted numbering.

Owner notes: the ICAI paper's B5 strategy packs Khoản up to L tokens. This interface measures length in
syllables (`vifin.rag.chunking.word_count`) so all chunkers share one unit.
"""

from dataclasses import dataclass

from vifin.rag.chunking import Segment
from vifin.rag.parse import ParsedDocument


@dataclass
class StructureChunker:
    max_words: int = 300
    name: str = "legal"

    def split(self, document: ParsedDocument, segment: Segment) -> list[tuple[int, int]]:
        """Return structure-aligned spans for one validity segment (see the module contract)."""
        raise NotImplementedError("Owner-written: implement StructureChunker.split (SPEC §4).")
