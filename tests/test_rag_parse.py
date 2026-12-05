from datetime import date

import pytest

from tests.rag_fixtures import AMENDMENT, BASE
from vifin.guard.citations import check_citations, extract_citations
from vifin.rag.amendments import amendment_map
from vifin.rag.bm25 import BM25, bigram_support, syllables
from vifin.rag.chunking import Segment, get_chunker, word_count
from vifin.rag.parse import body_lines, parse_text


@pytest.fixture
def base():
    return parse_text("1/2030/NĐ-CP", BASE, "Chương I", "TM. CHÍNH PHỦ")


@pytest.fixture
def amendment():
    return parse_text("2/2032/NĐ-CP", AMENDMENT, "Điều 1.", "TM. CHÍNH PHỦ")


def test_body_drops_headers_and_cuts_markers():
    lines = body_lines(BASE, "Chương I", "TM. CHÍNH PHỦ")
    assert lines[0] == "Chương I"
    assert not any("CÔNG BÁO" in line for line in lines)
    assert not any(line.startswith("TM.") for line in lines)


def test_articles_clauses_points_are_consecutive(base):
    assert [a.article for a in base.articles()] == ["1", "2", "3", "4"]
    assert [p.id for p in base.children(base.article("2"))] == ["D2.K1", "D2.K2"]
    assert [p.id for p in base.children(base.provision("D3.K1"))] == ["D3.K1.a", "D3.K1.b", "D3.K1.c"]


def test_wrapped_numbering_stays_inside_the_paragraph(base):
    clause = base.provision("D2.K2")
    text = base.text[clause.start:clause.end]
    assert "2. dòng này bị ngắt từ PDF" in text
    assert "\n" not in text


def test_spans_are_trimmed_and_nested(base):
    for provision in base.provisions:
        span = base.text[provision.start:provision.end]
        assert span == span.strip() and span
    article = base.article("3")
    for child in base.children(article):
        assert article.start <= child.start < child.end <= article.end


def test_quoted_replacement_text_is_not_structure(amendment):
    assert [a.article for a in amendment.articles()] == ["1", "2", "3"]
    items = amendment.children(amendment.article("1"))
    assert [p.id for p in items] == ["D1.K1", "D1.K2", "D1.K3"]
    assert "Điều 3a." in amendment.text[items[2].start:items[2].end]


def test_amendment_map_kinds(amendment):
    records, items = amendment_map(amendment, "1/2030/NĐ-CP", date(2032, 1, 1))
    kinds = {(r.source_provision, r.target_article, r.kind) for r in records}
    assert items == 3
    assert kinds == {
        ("D1.K1", "2", "replace_article"),
        ("D1.K2", "3", "partial"),
        ("D1.K3", "3a", "insert_article"),
        ("D2.K1", "1", "wording"),
        ("D2.K1", "3", "wording"),
        ("D2.K2", "3", "repeal_part"),
        ("D2.K2", "4", "repeal_article"),
    }


@pytest.mark.parametrize("name", ["fixed", "recursive"])
@pytest.mark.parametrize("max_words", [8, 20, 400])
def test_baseline_chunkers_cover_segment_within_budget(base, name, max_words):
    articles = tuple(base.articles())
    segment = Segment(articles[0].start, articles[-1].end, articles)
    spans = get_chunker(name, max_words).split(base, segment)
    assert spans == sorted(spans)
    assert all(segment.start <= a < b <= segment.end for a, b in spans)
    assert all(word_count(base.text[a:b]) <= max_words for a, b in spans)
    assert sum(word_count(base.text[a:b]) for a, b in spans) == word_count(base.text[segment.start:segment.end])
    assert all(b <= c for (_, b), (c, _) in zip(spans, spans[1:]))


def test_unknown_chunker_is_rejected():
    with pytest.raises(ValueError):
        get_chunker("semantic", 100)


def test_bm25_prefers_phrase_and_support_counts_bigrams():
    texts = ["thời điểm lập hóa đơn dịch vụ", "hóa đơn điện tử có mã", "lãi suất tiền gửi"]
    scores = BM25(texts).scores("thời điểm lập hóa đơn")
    assert max(scores, key=scores.get) == 0
    assert 2 not in scores
    assert bigram_support("lập hóa đơn", texts[0]) == 1.0
    assert bigram_support("lãi suất", texts[0]) == 0.0
    assert syllables("Hóa Đơn, 2026!") == ["hóa", "đơn", "2026"]


def test_citation_guard_accepts_retrieved_and_flags_unknown():
    answer = "Theo [Điều 9, Khoản 2, 254/2026/NĐ-CP] và [Điều 99, 254/2026/NĐ-CP]."
    assert [c.label() for c in extract_citations(answer)] == [
        "[Điều 9, Khoản 2, 254/2026/NĐ-CP]", "[Điều 99, 254/2026/NĐ-CP]"
    ]
    report = check_citations(answer, {("254/2026/NĐ-CP", "9", "2")})
    assert not report.ok
    assert [c.article for c in report.unsupported] == ["99"]
    assert check_citations("Không có trích dẫn.", set()).ok is False


def test_citation_guard_requires_the_cited_clause_itself():
    retrieved = {("254/2026/NĐ-CP", "9", None), ("254/2026/NĐ-CP", "9", "1")}
    assert check_citations("Theo [Điều 9, 254/2026/NĐ-CP].", retrieved).ok
    assert check_citations("Theo [Điều 9, Khoản 1, 254/2026/NĐ-CP].", retrieved).ok
    report = check_citations("Theo [Điều 9, Khoản 5, 254/2026/NĐ-CP].", retrieved)
    assert [c.label() for c in report.unsupported] == ["[Điều 9, Khoản 5, 254/2026/NĐ-CP]"]
