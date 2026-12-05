# Kho quy định có phiên bản

Mốc này đưa luồng F5 (nạp văn bản) và phần truy hồi của F3 (hỏi quy định) vào chạy thật trên một corpus nhỏ: hóa đơn, chứng từ. Cùng một câu hỏi trả về văn bản khác nhau theo **ngày áp dụng**. Mỗi câu trả lời dẫn đến Điều/Khoản, số hiệu văn bản và **phiên bản kho**. Một phiên bản kho chỉ được phục vụ sau khi qua bộ kiểm tra. Phiên bản lỗi bị chặn, phiên bản đang chạy giữ nguyên và có thể rollback.

![Ba ngày, ba căn cứ](images/validity-timeline.png)

## Văn bản trong kho

Mọi file tải từ Công báo, đối chiếu SHA-256 trong [vifin/rag/sources.toml](../vifin/rag/sources.toml), kiểm tra ngày 05/12/2026. Ngày hiệu lực lấy từ chính điều khoản hiệu lực của từng văn bản.

| Văn bản | Vai trò | Hiệu lực trong kho | Căn cứ | Lập chỉ mục |
| --- | --- | --- | --- | --- |
| [123/2020/NĐ-CP](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-123-2020-nd-cp-32290.htm) | Văn bản gốc | 01/07/2022 → 01/07/2026 | Khoản 1 Điều 59; điểm a khoản 2 Điều 43 Nghị định 254/2026 | 61 Điều, phần thân |
| [41/2022/NĐ-CP](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-41-2022-nd-cp-37387.htm) | Sửa đổi | 20/06/2022 → 01/07/2026 | Điều 3 | Không. Điều 1 chỉ sửa Mẫu 01/TB-SSĐT ở Phụ lục IB |
| [70/2025/NĐ-CP](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-70-2025-nd-cp-44623.htm) | Sửa đổi | 01/06/2025 → 01/07/2026 | Khoản 1 Điều 3; điểm c khoản 2 Điều 43 Nghị định 254/2026 | 3 Điều, 40 khoản sửa đổi |
| [254/2026/NĐ-CP](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-254-2026-nd-cp-469957/66826.htm) | Thay thế | từ 01/07/2026 | Khoản 1 Điều 43 | 45 Điều |

Bản ký số của 254/2026 trên datafiles.chinhphu.vn là ảnh quét không có lớp chữ. Kho dùng bản đăng Công báo số 402, có lớp chữ. Phụ lục mẫu biểu chưa được lập chỉ mục.

## Mô hình hiệu lực

| Trường hợp | Cách xử lý | Ví dụ |
| --- | --- | --- |
| Văn bản gốc | Áp dụng từ ngày hiệu lực đến khi văn bản thay thế có hiệu lực | 123/2020: 01/07/2022 → 01/07/2026 |
| Thay toàn bộ hoặc bãi bỏ một Điều | Điều cũ hết áp dụng từ ngày văn bản sửa đổi có hiệu lực. Nội dung mới nằm trong khoản sửa đổi | 10 Điều bị thay, Điều 37 và 51 bị bãi bỏ từ 01/06/2025 |
| Sửa một phần, thay cụm từ, bãi bỏ một phần | Điều cũ vẫn áp dụng. Kết quả gắn ghi chú và kèm khoản sửa đổi đang có hiệu lực | Khoản 6 Điều 1 Nghị định 70/2025 sửa khoản 1, 2 Điều 9 Nghị định 123/2020 |
| Bổ sung Điều mới | Chỉ có trong văn bản sửa đổi | Điều 22a, 32a, 34a, 34b, 57a |
| Chưa có văn bản nào áp dụng | Từ chối với lý do `no_coverage` | Câu hỏi cho ngày 01/05/2021 |

Bản đồ sửa đổi được đọc từ phần dẫn trước dấu ngoặc kép của từng khoản trong Điều 1 và Điều 2 của 70/2025, cho ra 57 bản ghi ([amendments.py](../vifin/rag/amendments.py)). Bước kiểm tra xác nhận đủ 40 khoản và mọi Điều đích đều tồn tại. Kho chưa tự hợp nhất văn bản. Với Điều bị sửa một phần, người đọc thấy bản gốc và khoản sửa đổi cạnh nhau.

**Phân đoạn theo hiệu lực trước khi chunk.** Mỗi văn bản được cắt thành các đoạn liền nhau gồm những Điều có cùng khoảng hiệu lực. Chunker chỉ hoạt động trong từng đoạn đó, nên một chunk không bao giờ trộn văn bản áp dụng ở hai thời điểm khác nhau. Quy tắc này áp dụng như nhau cho fixed-size, recursive và chunker cấu trúc của chủ repo.

## Write-Audit-Publish

![Write-Audit-Publish](images/wap-flow.png)

| Bước | Mã | Ghi vào |
| --- | --- | --- |
| Tải, đối chiếu SHA-256 | [sources.py](../vifin/rag/sources.py) | `data/raw/legal/` (Git bỏ qua) |
| Parse Chương/Mục/Điều/Khoản/Điểm, bỏ qua số thứ tự trong ngoặc kép | [parse.py](../vifin/rag/parse.py) | bộ nhớ |
| Bản đồ sửa đổi, hiệu lực, phân đoạn, chunk | [build.py](../vifin/rag/build.py), [chunking/](../vifin/rag/chunking/) | bộ nhớ, manifest |
| **Write** | `release.stage` | `corpus_releases` (staged), `corpus_documents`, `corpus_provisions`, `corpus_amendments`, `corpus_chunks` |
| **Audit**: nạp lại từ DB đúng như API | `release.audit` | `corpus_releases.status/checks`, `corpus_events` |
| **Publish / rollback** trong một transaction | `release.publish`, `release.rollback` | `corpus_pointer`, `corpus_events` |

Các kiểm tra của audit:

| Kiểm tra | Chặn khi |
| --- | --- |
| `sources_checksum` | File thiếu hoặc SHA-256 khác catalogue |
| `structure` | Số Điều parse được khác `expected_articles`, hoặc số khoản sửa đổi khác 40 |
| `chunk_coverage` | Một chunk lệch khỏi văn bản gốc, hoặc chữ của một Điều không nằm trọn trong chunk |
| `validity` | Khoảng hiệu lực rỗng, chunk trộn hiệu lực, văn bản gốc không kết thúc đúng ngày văn bản thay thế bắt đầu, hoặc Điều đích của sửa đổi không tồn tại |
| `case:*` | Một trong 7 tình huống trong [release_checks.toml](../vifin/rag/release_checks.toml) sai. Mọi tình huống đều kiểm thêm: kết quả chỉ chứa đoạn có hiệu lực tại ngày hỏi, và bộ kiểm trích dẫn đạt |

Bảy tình huống là **kiểm tra phát hành**, không phải benchmark. Agent viết chúng từ văn bản. Chất lượng truy hồi sẽ đo trên bộ khoảng 150 câu do chủ repo duyệt (SPEC §7.4), kèm khoảng tin cậy.

## Tra cứu theo ngày

![Luồng một yêu cầu](images/search-sequence.png)

[search.py](../vifin/rag/search.py) đọc con trỏ một lần cho mỗi yêu cầu rồi dùng đúng phiên bản đó, nên publish chạy song song không làm trộn hai phiên bản. Các bước:

1. Xếp hạng bằng BM25 trên âm tiết và cụm hai âm tiết.
2. Lọc theo hiệu lực tại `as_of`.
3. Trích đoạn khớp nhất và dẫn đến Khoản sâu nhất chứa đoạn đó.
4. Nếu Điều được trích đã bị sửa một phần, ưu tiên trích khoản sửa đổi và dẫn kèm bản gốc.
5. Từ chối khi đoạn tốt nhất khớp dưới 50% cụm hai âm tiết của câu hỏi. Ngưỡng này **tạm thời**, mới chọn trên các tình huống kiểm tra phát hành.
6. Bộ kiểm trích dẫn ([guard/citations.py](../vifin/guard/citations.py)) xác nhận mọi `[Điều X, Khoản Y, số hiệu]` trong câu trả lời đều thuộc tập đã truy xuất.

Bước này chưa dùng model sinh. Câu trả lời là đoạn trích nguyên văn có trích dẫn.

| Ngày áp dụng | Câu trả lời mở đầu bằng | Ảnh |
| --- | --- | --- |
| 01/03/2024 | `[Điều 9, Khoản 2, 123/2020/NĐ-CP]` | [ảnh](images/ui-regulations-2024-03-01.png) |
| 01/09/2025 | `[Điều 1, Khoản 6, 70/2025/NĐ-CP]`, kèm văn bản gốc Điều 9 Nghị định 123/2020 | [ảnh](images/ui-regulations-2025-09-01.png) |
| 01/08/2026 | `[Điều 9, Khoản 2, 254/2026/NĐ-CP]` | [ảnh](images/ui-regulations-2026-08-01.png) |
| 01/05/2021 | Từ chối, `no_coverage` | [ảnh](images/ui-regulations-2021-05-01.png) |

![Tab Tra quy định ngày 01/09/2025](images/ui-regulations-2025-09-01.png)

## Chạy và diễn tập

```powershell
python ops/manage.py init                  # lần đầu
docker compose --profile ops up -d --build --wait
python ops/manage.py corpus-fetch          # tải 4 file Công báo, kiểm SHA-256
python ops/manage.py corpus-release        # write, audit, publish
python ops/manage.py corpus-status         # con trỏ, 10 release và sự kiện gần nhất
python ops/smoke.py --regulations          # F2 + tra quy định ba ngày qua Nginx
python ops/manage.py corpus-drill          # chặn release lỗi, rollback, ghi results/
```

Không có PostgreSQL thì chạy cùng pipeline trên SQLite: `uv run python -m vifin.rag --database-url sqlite:///corpus.db release --publish`.

Bài diễn tập ngày 05/12/2026 chạy trên PostgreSQL 17.6 của stack Compose. Kết quả lưu ở [results/phase2-corpus-drill/result.json](../results/phase2-corpus-drill/result.json).

1. Release đầu đạt và được publish.
2. Release lỗi `drop-tail` bỏ 30% dòng cuối của 254/2026 và bị chặn ở hai kiểm tra:
   - `structure`: 31/45 Điều.
   - `case:paper-receipts-transition`: không còn Điều 44.
3. Con trỏ giữ nguyên.
4. Release thứ hai đạt và được publish. Lệnh rollback đưa con trỏ về release đầu.
5. Truy vấn sau rollback trả `[Điều 9, Khoản 2, 254/2026/NĐ-CP]` từ đúng release đó.

Số liệu của release: 3 văn bản lập chỉ mục, 1.018 Điều/Khoản/Điểm, 57 bản ghi sửa đổi, 354 chunk, chunker `recursive`, tối đa 300 âm tiết mỗi chunk.

## Giới hạn đã biết

- **Chunker cấu trúc là phần chủ repo tự viết.** [legal.py](../vifin/rag/chunking/legal.py) có hợp đồng và [17 test](../tests/test_legal_chunker.py), các test này hiện tự bỏ qua. Release mặc định dùng `recursive`. Khi chủ repo viết xong, chạy `python -m vifin.rag release --chunker legal`.
- **Chỉ có BM25.** Dense BGE-M3 với Qdrant, RRF và rerank sẽ thêm khi có bộ câu hỏi đã duyệt để so sánh ablation. Không đoán trước bên nào tốt hơn.
- **Câu hỏi không dấu bị từ chối**, ví dụ "hoa don dien tu". Cần bước khôi phục dấu trước khi tìm, như phát hiện của bài ICAI.
- **Chưa hợp nhất văn bản.** Điều bị sửa một phần được hiển thị cùng khoản sửa đổi, không ghép thành bản hợp nhất. Thông tư hướng dẫn (32/2025/TT-BTC, 91/2026/TT-BTC) chưa có trong kho.
- **Ngưỡng từ chối 0,5 là tạm thời.** Chỉ được khóa sau khi đo trên tập phát triển, và không bao giờ chỉnh trên tập test.
