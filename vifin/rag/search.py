"""Date-aware regulation search over one published corpus release.

A request reads the active release pointer once and uses that release for every step, so a publish that
happens during the request cannot mix two releases. Chunks are filtered to the requested date before they
are ranked. The search refuses when no indexed document applies on that date (`no_coverage`) or when the best
passage shares too few query phrases (`low_support`). A refusal still names the documents worth reading.

There is no generative model in this step. The answer quotes the best-matching paragraph and cites the
deepest provision that contains it. The citation guard then checks the cited IDs against the retrieved set.
"""

import json
import re
from dataclasses import dataclass, field
from datetime import date
from threading import Lock

from sqlalchemy import Engine, select

from vifin.guard.citations import check_citations
from vifin.rag.bm25 import BM25, bigram_support
from vifin.schema import (
    corpus_amendments,
    corpus_chunks,
    corpus_documents,
    corpus_pointer,
    corpus_provisions,
    corpus_releases,
)

MIN_SUPPORT = 0.5  # provisional; chosen on the release checks only (docs/rag-releases.md)
CORPUS = "hoa-don"
DISCLAIMER = "Trích dẫn văn bản để tham khảo, không phải tư vấn pháp lý."
PARTIAL_KINDS = {"partial", "wording", "repeal_part"}
KIND_LABELS = {
    "partial": "sửa đổi, bổ sung một phần",
    "wording": "thay cụm từ",
    "repeal_part": "bãi bỏ một phần",
    "replace_article": "thay toàn bộ",
    "repeal_article": "bãi bỏ",
    "insert_article": "bổ sung Điều mới",
}


class CorpusUnavailable(RuntimeError):
    pass


def in_force(valid_from: date, valid_to: date | None, on: date) -> bool:
    return valid_from <= on and (valid_to is None or on < valid_to)


def vn_date(value: date | None) -> str | None:
    return f"{value:%d/%m/%Y}" if value else None


def _ranges(numbers: list[int]) -> str:
    numbers = sorted(set(numbers))
    groups, start = [], numbers[0]
    for previous, current in zip(numbers, numbers[1:] + [None]):
        if current != previous + 1:
            groups.append(str(start) if start == previous else f"{start}–{previous}")
            start = current
    return ", ".join(groups)


QUOTE_WORDS = 90
SENTENCE = re.compile(r"[^\n]+?(?:[.;:](?=\s)|”|$)", re.MULTILINE)


def best_passage(query: str, text: str, allowed: list[tuple[int, int]] | None = None) -> tuple[int, int]:
    """Span of the paragraph that best matches the query; long paragraphs are narrowed to sentences.

    `allowed` holds spans (relative to `text`) of the provisions inside the chunk. A paragraph that starts
    outside all of them, such as a chapter heading carried between two articles, is never quoted, because
    no provision could be cited for it.
    """
    paragraphs = list(re.finditer(r"[^\n]+", text))
    if allowed:
        paragraphs = [m for m in paragraphs if any(s <= m.start() < e for s, e in allowed)] or paragraphs
    best = max(paragraphs, key=lambda m: (bigram_support(query, m.group()), -m.start()))
    if len(best.group().split()) <= QUOTE_WORDS:
        return best.span()
    sentences = [m for m in SENTENCE.finditer(text, best.start(), best.end()) if m.group().strip()]
    first = max(range(len(sentences)), key=lambda i: (bigram_support(query, sentences[i].group()), -i))
    last = first
    while last + 1 < len(sentences) and len(text[sentences[first].start():sentences[last + 1].end()].split()) <= QUOTE_WORDS:
        last += 1
    return sentences[first].start(), sentences[last].end()


@dataclass
class RegulationIndex:
    release: dict
    documents: dict[str, dict]
    provisions: dict[tuple[str, str], dict]
    amendments: list[dict]
    chunks: list[dict]
    bm25: BM25 = field(init=False)

    def __post_init__(self) -> None:
        self.bm25 = BM25([c["text"] for c in self.chunks])
        self.by_provision: dict[tuple[str, str], list[int]] = {}
        for position, chunk in enumerate(self.chunks):
            for pid in chunk["provision_ids"]:
                self.by_provision.setdefault((chunk["doc_key"], pid), []).append(position)

    @classmethod
    def load(cls, engine: Engine, release_id: str) -> "RegulationIndex":
        with engine.connect() as conn:
            release = conn.execute(
                select(corpus_releases).where(corpus_releases.c.id == release_id)
            ).mappings().one()
            documents = {
                r["doc_key"]: dict(r)
                for r in conn.execute(
                    select(corpus_documents).where(corpus_documents.c.release_id == release_id)
                ).mappings()
            }
            provisions = {
                (r["doc_key"], r["provision_id"]): dict(r)
                for r in conn.execute(
                    select(corpus_provisions).where(corpus_provisions.c.release_id == release_id)
                ).mappings()
            }
            amendments = [
                dict(r) for r in conn.execute(
                    select(corpus_amendments).where(corpus_amendments.c.release_id == release_id)
                ).mappings()
            ]
            chunks = [
                {**dict(r), "provision_ids": json.loads(r["provision_ids"])}
                for r in conn.execute(
                    select(corpus_chunks)
                    .where(corpus_chunks.c.release_id == release_id)
                    .order_by(corpus_chunks.c.chunk_no)
                ).mappings()
            ]
        return cls(dict(release), documents, provisions, amendments, chunks)

    # ----- citations -------------------------------------------------------------------------------------

    def citation(self, doc_key: str, article: str, clauses: list[int] | None) -> str:
        clause = f", Khoản {_ranges(clauses)}" if clauses else ""
        return f"[Điều {article}{clause}, {doc_key}]"

    def chunk_citations(self, chunk: dict) -> list[dict]:
        doc_key = chunk["doc_key"]
        articles: dict[str, list[int]] = {}
        for pid in chunk["provision_ids"]:
            p = self.provisions[(doc_key, pid)]
            articles.setdefault(p["article"], [])
            if p["clause"] is not None and p["point"] is None:
                articles[p["article"]].append(p["clause"])
        result = []
        for article, clauses in articles.items():
            whole = self.provisions[(doc_key, f"D{article}")]
            covers_all = chunk["start_char"] <= whole["start_char"] and chunk["end_char"] >= whole["end_char"]
            result.append({
                "doc_key": doc_key, "article": article, "heading": whole["heading"],
                "clauses": [] if covers_all else sorted(set(clauses)),
                "label": self.citation(doc_key, article, None if covers_all or not clauses else clauses),
            })
        return result

    def deepest(self, doc_key: str, position: int, candidates: list[str]) -> dict:
        inside = [
            self.provisions[(doc_key, pid)] for pid in candidates
            if self.provisions[(doc_key, pid)]["start_char"] <= position < self.provisions[(doc_key, pid)]["end_char"]
        ]
        if not inside:  # text between provisions: cite the nearest provision that starts before it
            before = [self.provisions[(doc_key, pid)] for pid in candidates
                      if self.provisions[(doc_key, pid)]["start_char"] <= position]
            inside = [max(before, key=lambda p: p["start_char"])] if before else [
                self.provisions[(doc_key, candidates[0])]]
        return max(inside, key=lambda p: p["provision_id"].count("."))

    # ----- amendments ------------------------------------------------------------------------------------

    def amendment_notes(self, doc_key: str, article: str, on: date) -> list[dict]:
        notes = []
        for change in self.amendments:
            if change["target_doc"] != doc_key or change["target_article"] != article:
                continue
            source = self.documents.get(change["source_doc"])
            if change["kind"] not in PARTIAL_KINDS or source is None:
                continue
            if not in_force(change["effective_from"], source["valid_to"], on):
                continue
            src = self.provisions[(change["source_doc"], change["source_provision"])]
            label = self.citation(change["source_doc"], src["article"], [src["clause"]] if src["clause"] else None)
            notes.append({
                "kind": change["kind"], "source": label, "source_doc": change["source_doc"],
                "source_provision": change["source_provision"],
                "text": f"Điều {article} {doc_key} đã được {KIND_LABELS[change['kind']]} bởi {label} "
                        f"từ ngày {vn_date(change['effective_from'])}.",
            })
        return notes

    def amends(self, doc_key: str, provision_id: str) -> list[str]:
        root = ".".join(provision_id.split(".")[:2])
        return [
            f"{KIND_LABELS[a['kind']].capitalize()} Điều {a['target_article']} {a['target_doc']}"
            for a in self.amendments
            if a["source_doc"] == doc_key and a["source_provision"] in {provision_id, root}
        ]

    # ----- search ----------------------------------------------------------------------------------------

    def in_force_documents(self, on: date) -> list[dict]:
        return [
            {"key": d["doc_key"], "title": d["title"], "role": d["role"],
             "valid_from": vn_date(d["valid_from"]), "valid_to": vn_date(d["valid_to"]), "page_url": d["page_url"]}
            for d in sorted(self.documents.values(), key=lambda d: d["valid_from"])
            if in_force(d["valid_from"], d["valid_to"], on)
        ]

    def hit(self, position: int, score: float, query: str, on: date, companion: bool = False) -> dict:
        chunk = self.chunks[position]
        doc = self.documents[chunk["doc_key"]]
        allowed = [
            (self.provisions[(chunk["doc_key"], pid)]["start_char"] - chunk["start_char"],
             self.provisions[(chunk["doc_key"], pid)]["end_char"] - chunk["start_char"])
            for pid in chunk["provision_ids"]
        ]
        best = best_passage(query, chunk["text"], allowed)
        anchor = self.deepest(chunk["doc_key"], chunk["start_char"] + best[0], chunk["provision_ids"])
        clause_level = anchor if anchor["point"] is None else self.provisions[
            (chunk["doc_key"], anchor["provision_id"].rsplit(".", 1)[0])
        ]
        quote_citation = self.citation(
            chunk["doc_key"], anchor["article"], [clause_level["clause"]] if clause_level["clause"] else None
        )
        citations = self.chunk_citations(chunk)
        notes = [n for c in citations for n in self.amendment_notes(chunk["doc_key"], c["article"], on)]
        return {
            "chunk_no": chunk["chunk_no"], "score": round(score, 3),
            "support": round(bigram_support(query, chunk["text"]), 3),
            "doc_key": chunk["doc_key"], "doc_title": doc["title"], "page_url": doc["page_url"],
            "source_url": doc["source_url"],
            "valid_from": vn_date(chunk["valid_from"]), "valid_to": vn_date(chunk["valid_to"]),
            "citations": citations, "quote": chunk["text"][best[0]:best[1]].strip(), "quote_citation": quote_citation,
            "amends": self.amends(chunk["doc_key"], anchor["provision_id"]),
            "notes": notes, "companion": companion, "text": chunk["text"],
        }

    def rank(self, query: str, on: date, k: int, scores: dict[int, float] | None = None) -> list[tuple[float, int]]:
        """Top-k (score, chunk position) among chunks in force on `on`. No refusal logic: evaluation uses this."""
        scores = self.bm25.scores(query) if scores is None else scores
        return sorted(
            (
                (score, position) for position, score in scores.items()
                if in_force(self.chunks[position]["valid_from"], self.chunks[position]["valid_to"], on)
            ),
            key=lambda item: (-item[0], item[1]),
        )[:k]

    def retrieved(self, hits: list[dict]) -> set[tuple[str, str, str | None]]:
        """(doc_key, article, clause) for every provision inside the returned chunks: what a citation may name."""
        result = set()
        for h in hits:
            for pid in self.chunks[h["chunk_no"]]["provision_ids"]:
                p = self.provisions[(h["doc_key"], pid)]
                result.add((h["doc_key"], p["article"], str(p["clause"]) if p["clause"] else None))
        return result

    def search(self, query: str, on: date, k: int = 5) -> dict:
        documents = self.in_force_documents(on)
        base = {
            "query": query, "as_of": on.isoformat(), "as_of_label": vn_date(on),
            "release_id": self.release["id"], "corpus": self.release["corpus"],
            "in_force": documents, "disclaimer": DISCLAIMER,
        }
        if not documents:
            return {**base, "status": "refused", "reason": "no_coverage", "hits": [], "suggestions": [],
                    "answer": f"Kho chưa có văn bản về hóa đơn, chứng từ có hiệu lực ngày {vn_date(on)}. "
                              "Không trả lời ngoài phạm vi văn bản đã xác minh."}
        scores = self.bm25.scores(query)
        ranked = self.rank(query, on, k, scores)
        hits = [self.hit(position, score, query, on) for score, position in ranked]
        top_support = hits[0]["support"] if hits else 0.0
        if top_support < MIN_SUPPORT:
            return {**base, "status": "refused", "reason": "low_support", "hits": [],
                    "top_support": top_support,
                    "suggestions": list(dict.fromkeys(h["doc_key"] for h in hits))[:3],
                    "answer": "Không tìm thấy đoạn văn bản đủ khớp để trả lời câu hỏi này. "
                              "Bạn có thể đọc trực tiếp các văn bản gợi ý."}
        seen = {h["chunk_no"] for h in hits}
        for h in list(hits):
            for note in h["notes"]:
                related = [
                    p for p in self.by_provision.get((note["source_doc"], note["source_provision"]), [])
                    if in_force(self.chunks[p]["valid_from"], self.chunks[p]["valid_to"], on)
                ]
                if related and not seen & {self.chunks[p]["chunk_no"] for p in related}:
                    best = max(related, key=lambda p: (scores.get(p, 0.0), -p))
                    seen.add(self.chunks[best]["chunk_no"])
                    hits.append(self.hit(best, scores.get(best, 0.0), query, on, companion=True))
        lead = hits[0]
        sources = {(n["source_doc"], n["source_provision"]) for n in lead["notes"]}
        amending = [
            h for h in hits
            if any((h["doc_key"], pid) in sources for pid in self.chunks[h["chunk_no"]]["provision_ids"])
        ]
        if amending and (best := max(amending, key=lambda h: h["support"]))["support"] >= lead["support"] - 0.1:
            target = "; ".join(best["amends"]) or "Sửa đổi văn bản gốc"
            target = target[0].lower() + target[1:]
            answer = (
                f"Theo {best['quote_citation']} ({target}, có hiệu lực tại ngày {vn_date(on)}): "
                f"“{best['quote']}” Văn bản gốc: {lead['quote_citation']}."
            )
        else:
            answer = f"Theo {lead['quote_citation']} (có hiệu lực tại ngày {vn_date(on)}): “{lead['quote']}”"
            if lead["notes"]:
                answer += " Lưu ý: " + " ".join(n["text"] for n in lead["notes"])
        guard = check_citations(answer, self.retrieved(hits))
        return {**base, "status": "answered", "reason": None, "hits": hits, "top_support": top_support,
                "answer": answer, "citation_check": {
                    "ok": guard.ok, "cited": [c.label() for c in guard.citations],
                    "unsupported": [c.label() for c in guard.unsupported]}}


class RegulationService:
    """Reads the pointer per request and caches one index per release ID."""

    def __init__(self, engine: Engine, corpus: str = CORPUS):
        self.engine, self.corpus = engine, corpus
        self._cache: dict[str, RegulationIndex] = {}
        self._lock = Lock()

    def active_release_id(self) -> str:
        with self.engine.connect() as conn:
            release_id = conn.execute(
                select(corpus_pointer.c.release_id).where(corpus_pointer.c.corpus == self.corpus)
            ).scalar()
        if release_id is None:
            raise CorpusUnavailable("Kho quy định chưa có phiên bản được công bố.")
        return release_id

    def index(self, release_id: str | None = None) -> RegulationIndex:
        release_id = release_id or self.active_release_id()
        with self._lock:
            if release_id not in self._cache:
                self._cache = {release_id: RegulationIndex.load(self.engine, release_id)}
            return self._cache[release_id]

    def search(self, query: str, on: date, k: int = 5) -> dict:
        return self.index().search(query, on, k)

    def answer(self, query: str, on: date, k: int = 5, answerer=None) -> dict:
        """`search`, then an optional grounded rewrite (`vifin.rag.answer.GroundedAnswerer`) on one index."""
        index = self.index()
        result = index.search(query, on, k)
        return answerer(result, index) if answerer else result

    def describe(self) -> dict:
        index = self.index()
        manifest = json.loads(index.release["manifest"])
        return {
            "release_id": index.release["id"], "corpus": index.release["corpus"],
            "audited_at": index.release["audited_at"].isoformat() if index.release["audited_at"] else None,
            "chunker": manifest["chunker"], "counts": manifest["counts"],
            "documents": [
                {"key": d["doc_key"], "title": d["title"], "role": d["role"],
                 "valid_from": vn_date(d["valid_from"]), "valid_to": vn_date(d["valid_to"]),
                 "page_url": d["page_url"]}
                for d in sorted(index.documents.values(), key=lambda d: d["valid_from"])
            ],
        }
