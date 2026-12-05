"""Contract tests for the owner-written structure-aware chunker (vifin/rag/chunking/legal.py).

They skip while `StructureChunker.split` raises NotImplementedError and run automatically once the owner
implements it. The five synthetic documents follow SPEC §4: nested points, an amended article with quoted
replacement text, an appendix reference, a table and a form template.
"""

import re

import pytest

from vifin.rag.chunking import Segment, word_count
from vifin.rag.chunking.legal import StructureChunker
from vifin.rag.parse import parse_text

NESTED = """Chương I
Điều 1. Điều có khoản lồng điểm
Phần dẫn của Điều 1 trước khoản 1.
1. Khoản một gồm các điểm sau:
a) điểm a của khoản một với nhiều chữ để vượt ngân sách nhỏ của bài kiểm tra;
b) điểm b của khoản một với nhiều chữ để vượt ngân sách nhỏ của bài kiểm tra;
c) điểm c của khoản một với nhiều chữ để vượt ngân sách nhỏ của bài kiểm tra.
2. Khoản hai ngắn.
Điều 2. Điều ngắn
Nội dung ngắn.
TM. CHÍNH PHỦ
"""

AMENDED = """Điều 1. Sửa đổi, bổ sung một số điều
1. Sửa đổi, bổ sung Điều 5 như sau:
“Điều 5. Điều được thay thế
1. Khoản một trong ngoặc kép.
2. Khoản hai trong ngoặc kép.”
2. Bãi bỏ Điều 6.
Điều 2. Hiệu lực thi hành
Văn bản giả lập có hiệu lực từ ngày 01 tháng 01 năm 2030.
TM. CHÍNH PHỦ
"""

APPENDIX = """Chương I
Điều 1. Tham chiếu phụ lục
1. Danh mục thực hiện theo Phụ lục I ban hành kèm theo văn bản giả lập này.
2. Mẫu biểu tại Phụ lục II áp dụng từ ngày có hiệu lực.
TM. CHÍNH PHỦ
Phụ lục I
DANH MỤC GIẢ LẬP
"""

TABLE = """Chương I
Điều 1. Bảng mức phí giả lập
1. Mức phí như sau:
| STT | Nội dung | Mức phí |
| 1 | Lưu trữ 5 năm | 10.000 đồng |
| 2 | Lưu trữ 10 năm | 18.000 đồng |
2. Phí được nộp theo năm.
TM. CHÍNH PHỦ
"""

FORM = """Chương I
Điều 1. Mẫu tờ khai giả lập
1. Tờ khai có dạng sau:
Mẫu số 01/GL
TỜ KHAI GIẢ LẬP
Tên người khai: ........................
Ngày khai: ......./......./.......
2. Tờ khai được nộp điện tử.
TM. CHÍNH PHỦ
"""

FIXTURES = {
    "nested": (NESTED, "Chương I"),
    "amended": (AMENDED, "Điều 1."),
    "appendix": (APPENDIX, "Chương I"),
    "table": (TABLE, "Chương I"),
    "form": (FORM, "Chương I"),
}


def run(name: str, max_words: int):
    text, marker = FIXTURES[name]
    document = parse_text(name, text, marker, "TM. CHÍNH PHỦ")
    articles = tuple(document.articles())
    segment = Segment(articles[0].start, articles[-1].end, articles)
    try:
        spans = StructureChunker(max_words=max_words).split(document, segment)
    except NotImplementedError:
        pytest.skip("Owner implementation of StructureChunker.split is pending (SPEC §4).")
    return document, segment, spans


@pytest.mark.parametrize("name", sorted(FIXTURES))
@pytest.mark.parametrize("max_words", [12, 30, 500])
def test_contract(name, max_words):
    document, segment, spans = run(name, max_words)
    text = document.text
    assert spans == sorted(spans)
    assert all(segment.start <= a < b <= segment.end for a, b in spans)
    assert all(text[a:b] == text[a:b].strip() for a, b in spans)
    assert all(b <= c for (_, b), (c, _) in zip(spans, spans[1:]))
    for article in segment.articles:
        inside = [(a, b) for a, b in spans if a < article.end and article.start < b]
        assert all(article.start <= a and b <= article.end for a, b in inside), "span crosses an article"
        covered = sum(word_count(text[a:b]) for a, b in inside)
        assert covered == word_count(text[article.start:article.end]), "article text lost"
        if word_count(text[article.start:article.end]) <= max_words:
            assert inside == [(article.start, article.end)]


def test_long_article_splits_at_clause_boundaries():
    document, _, spans = run("nested", 30)
    clause_starts = {p.start for p in document.provisions if p.level == "clause"}
    article = document.article("1")
    starts = [a for a, _ in spans if article.start <= a < article.end]
    assert starts[0] == article.start, "lead-in stays with the first clause"
    assert all(a in clause_starts or re.match(r"[a-zđ]\)", document.text[a:]) for a in starts[1:])


def test_quoted_article_is_not_split_on_quoted_numbers():
    document, _, spans = run("amended", 500)
    item = document.provision("D1.K1")
    assert any(a <= item.start and item.end <= b for a, b in spans)
