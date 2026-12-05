"""Synthetic legal texts for tests. They imitate gazette layout but are NOT real law and are never indexed."""

import hashlib
from datetime import date
from pathlib import Path

from vifin.rag.sources import Catalogue, SourceDocument

BASE = """\
CÔNG BÁO/Số 1/Ngày 01-01-2030 3
CHÍNH PHỦ
Số: 1/2030/NĐ-CP (GIẢ LẬP)
Chương I
QUY ĐỊNH CHUNG
Điều 1. Phạm vi điều chỉnh
Nghị định giả lập này quy định việc lập phiếu thu mẫu khi bán hàng hóa,
cung cấp dịch vụ trong bộ kiểm thử.
Điều 2. Thời điểm lập phiếu thu mẫu
1. Thời điểm lập phiếu thu mẫu đối với bán hàng hóa là thời điểm chuyển giao
quyền sở hữu hàng hóa cho người mua.
2. Thời điểm lập phiếu thu mẫu đối với cung cấp dịch vụ là thời điểm hoàn thành
dịch vụ, theo khoản 1 Điều này và
2. dòng này bị ngắt từ PDF, không phải khoản mới.
4 CÔNG BÁO/Số 1/Ngày 01-01-2030
Điều 3. Nội dung phiếu thu mẫu
1. Phiếu thu mẫu có các nội dung sau:
a) Tên người bán mẫu;
b) Tổng tiền thanh toán mẫu;
đ) dòng này không phải điểm tiếp theo vì thiếu điểm c và d.
c) Ngày lập phiếu thu mẫu.
2. Bảng phí lưu trữ phiếu thu mẫu:
| Thời hạn | Phí |
| 5 năm | 10.000 đồng |
Điều 4. Hiệu lực thi hành
Nghị định giả lập này có hiệu lực từ ngày 01 tháng 01 năm 2031.
TM. CHÍNH PHỦ
"""

AMENDMENT = """\
CÔNG BÁO/Số 2/Ngày 01-01-2032 1
Số: 2/2032/NĐ-CP (GIẢ LẬP)
Điều 1. Sửa đổi, bổ sung một số điều của Nghị định số 1/2030/NĐ-CP
1. Sửa đổi, bổ sung Điều 2 như sau:
“Điều 2. Thời điểm lập phiếu thu mẫu
1. Thời điểm lập phiếu thu mẫu điện tử là thời điểm hoàn thành giao dịch mẫu.
2. Thời điểm lập phiếu thu mẫu đối với cung cấp dịch vụ là thời điểm thu tiền mẫu.”
2. Bổ sung điểm d vào khoản 1 Điều 3 như sau:
“d) Mã tra cứu phiếu thu mẫu.”
3. Bổ sung Điều 3a vào sau Điều 3 như sau:
“Điều 3a. Lưu trữ phiếu thu mẫu điện tử
Phiếu thu mẫu điện tử được lưu trữ trong 10 năm.”
Điều 2. Bãi bỏ một số quy định của Nghị định số 1/2030/NĐ-CP
1. Thay thế cụm từ “người bán mẫu” bằng cụm từ “bên bán mẫu” tại Điều 1, Điều 3 Nghị định số 1/2030/NĐ-CP.
2. Bãi bỏ khoản 2 Điều 3; Điều 4.
Điều 3. Hiệu lực thi hành
Nghị định giả lập này có hiệu lực từ ngày 01 tháng 01 năm 2032.
TM. CHÍNH PHỦ
"""

REPLACEMENT = """\
Số: 3/2034/NĐ-CP (GIẢ LẬP)
Chương I
QUY ĐỊNH CHUNG
Điều 1. Thời điểm lập phiếu thu điện tử mẫu
1. Thời điểm lập phiếu thu điện tử mẫu đối với cung cấp dịch vụ là ngày cuối cùng của tháng
dịch vụ mẫu.
Điều 2. Xử lý chuyển tiếp
1. Phiếu thu giấy mẫu chưa sử dụng hết được dùng đến hết ngày 31 tháng 12 năm 2034.
TM. CHÍNH PHỦ
"""

TEXTS = {"1/2030/NĐ-CP": BASE, "2/2032/NĐ-CP": AMENDMENT, "3/2034/NĐ-CP": REPLACEMENT}

CHECKS = """\
[[cases]]
id = "base"
query = "Thời điểm lập phiếu thu mẫu đối với cung cấp dịch vụ"
as_of = 2031-06-01
expect = "answer"
expect_provision = "1/2030/NĐ-CP:D2"
why = "base"

[[cases]]
id = "amended"
query = "Thời điểm lập phiếu thu mẫu đối với cung cấp dịch vụ"
as_of = 2033-06-01
expect = "answer"
expect_provision = "2/2032/NĐ-CP:D1.K1"
forbid_provisions = ["1/2030/NĐ-CP:D2"]
why = "Điều 2 replaced"

[[cases]]
id = "replaced"
query = "Thời điểm lập phiếu thu điện tử mẫu đối với cung cấp dịch vụ"
as_of = 2035-01-01
expect = "answer"
expect_provision = "3/2034/NĐ-CP:D1"
forbid_docs = ["1/2030/NĐ-CP", "2/2032/NĐ-CP"]
why = "replacement"

[[cases]]
id = "before"
query = "Thời điểm lập phiếu thu mẫu"
as_of = 2029-01-01
expect = "refuse"
reason = "no_coverage"
why = "before coverage"
"""


def write_sources(raw_dir: Path, *, base_articles: int = 4) -> Catalogue:
    """Write fixture files and return a catalogue whose checksums match them."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    specs = [
        ("1/2030/NĐ-CP", "base", date(2031, 1, 1), date(2034, 1, 1), "Chương I", base_articles, 0, ""),
        ("2/2032/NĐ-CP", "amendment", date(2032, 1, 1), date(2034, 1, 1), "Điều 1.", 3, 3, "1/2030/NĐ-CP"),
        ("3/2034/NĐ-CP", "replacement", date(2034, 1, 1), None, "Chương I", 2, 0, ""),
    ]
    documents = []
    for key, role, start, end, marker, articles, items, amends in specs:
        name = key.split("/")[0] + ".txt"
        data = TEXTS[key].encode("utf-8")
        (raw_dir / name).write_bytes(data)
        documents.append(SourceDocument(
            key=key, title=f"Văn bản giả lập {key}", role=role, issued_on=start, effective_from=start,
            effective_to=end, url=f"https://example.invalid/{name}", page_url="https://example.invalid/",
            file=name, sha256=hashlib.sha256(data).hexdigest(), body_start=marker, body_end="TM. CHÍNH PHỦ",
            expected_articles=articles, expected_amendment_items=items, amends=amends,
        ))
    catalogue_path = raw_dir / "sources.toml"
    catalogue_path.write_text("corpus = 'mau'\n", encoding="utf-8")
    return Catalogue("mau", "Giả lập", date(2030, 1, 1), tuple(documents), catalogue_path)
