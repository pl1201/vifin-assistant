# Nguồn tham chiếu

Kiểm tra ngày 04/12/2026. Phiên bản thư viện là ảnh chụp metadata upstream tại thời điểm rà soát. Giai đoạn 0 chỉ dùng các checkpoint và runtime được ghi trong cấu hình phép đo. Ghim các phụ thuộc triển khai sau khi kiểm thử tương thích.

## Mô hình

| Nguồn | Revision đã đối chiếu | License khai báo | Vai trò |
| --- | --- | --- | --- |
| [Qwen3-VL-2B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct/tree/89644892e4d85e24eaac8bacfd4f463576704203) | `89644892e4d85e24eaac8bacfd4f463576704203` | Apache-2.0 | Model gốc 2B |
| [Qwen3-VL-4B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct/tree/ebb281ec70b05090aa6165b016eac8ec08e71b17) | `ebb281ec70b05090aa6165b016eac8ec08e71b17` | Apache-2.0 | Model gốc 4B |
| [Qwen3-VL-2B-AWQ](https://huggingface.co/cyankiwi/Qwen3-VL-2B-Instruct-AWQ-4bit/tree/185a892e36df22e886683eb9c3f215086a8818ca) | `185a892e36df22e886683eb9c3f215086a8818ca` | Apache-2.0 | Lượng tử hóa W4A16 do cyankiwi phát hành; ứng viên spike |
| [Qwen3-VL-4B-AWQ](https://huggingface.co/cyankiwi/Qwen3-VL-4B-Instruct-AWQ-4bit/tree/cb916a2964d9fadfc7f623f47525da9c69ea2cd3) | `cb916a2964d9fadfc7f623f47525da9c69ea2cd3` | Apache-2.0 | Lượng tử hóa W4A16 do cyankiwi phát hành; ứng viên spike |
| [Qwen3-4B-AWQ](https://huggingface.co/Qwen/Qwen3-4B-AWQ/tree/74d4bd2bd4bff9cafc9345221320bffb08b406a3) | `74d4bd2bd4bff9cafc9345221320bffb08b406a3` | Apache-2.0 | Ứng viên text nếu cần tách workload |
| [BGE-M3](https://huggingface.co/BAAI/bge-m3/tree/5617a9f61b028005a4858fdac845db406aefb181) | `5617a9f61b028005a4858fdac845db406aefb181` | MIT | Dense và sparse retrieval |
| [bge-reranker-v2-m3](https://huggingface.co/BAAI/bge-reranker-v2-m3/tree/953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e) | `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e` | Apache-2.0 | Reranker đối chứng |
| [AITeamVN/Vietnamese_Reranker](https://huggingface.co/AITeamVN/Vietnamese_Reranker/tree/f536976248403314225d7fdfdbc87f0e9516a54e) | `f536976248403314225d7fdfdbc87f0e9516a54e` | Apache-2.0 | Reranker tiếng Việt để so sánh trên cùng tập test |

Hai checkpoint lượng tử hóa do cộng đồng phát hành. Đọc cấu hình lượng tử hóa, chỉ tải weights và cấu hình ở revision đã ghim, dùng safetensors và chạy với remote code tắt. Kết quả spike chỉ áp dụng cho checkpoint được chạy.

## Thư viện và runtime

| Thành phần | Phiên bản quan sát | License | Tài liệu chính |
| --- | --- | --- | --- |
| vLLM | 0.34.0 upstream, 0.33.0 đã chạy spike | Apache-2.0 | [Release 0.34.0](https://github.com/vllm-project/vllm/releases/tag/v0.34.0), [ngân sách bộ nhớ 0.33.0](https://docs.vllm.ai/en/v0.33.0/configuration/conserving_memory/), [Qwen3-VL](https://docs.vllm.ai/projects/recipes/en/stable/Qwen/Qwen3-VL.html), [tool calling](https://docs.vllm.ai/en/latest/features/tool_calling/), [structured outputs](https://docs.vllm.ai/en/latest/features/structured_outputs/) |
| LangGraph | 1.2.25 | MIT | [Interrupt và resume](https://docs.langchain.com/oss/python/langgraph/interrupts) |
| MCP Python SDK | 2.3.0 | MIT | [SDK](https://github.com/modelcontextprotocol/python-sdk) |
| langchain-mcp-adapters | 0.3.2 | MIT | [PyPI](https://pypi.org/project/langchain-mcp-adapters/0.3.2/) |
| RAGAS | 0.4.4 | Apache-2.0 | [License upstream](https://github.com/vibrantlabsai/ragas/blob/main/LICENSE), [Metrics](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/) |
| Unsloth | 2026.12.3 | Apache-2.0 | [Hướng dẫn Qwen3-VL](https://unsloth.ai/docs/models/qwen3-vl-how-to-run-and-fine-tune) |
| qdrant-client | 1.20.0 | Apache-2.0 | [PyPI](https://pypi.org/project/qdrant-client/1.20.0/) |
| FastAPI | 0.165.1 | MIT | [PyPI](https://pypi.org/project/fastapi/0.165.1/) |
| Gradio | 6.33.0 | Apache-2.0 | [PyPI](https://pypi.org/project/gradio/6.33.0/) |
| PyVi | 0.1.1 | MIT | [PyPI](https://pypi.org/project/pyvi/0.1.1/) |
| Underthesea | 9.5.0 | Apache-2.0 | [PyPI](https://pypi.org/project/underthesea/9.5.0/) |

## Repo nền và dữ liệu

| Nguồn | Bằng chứng đã kiểm tra | Cách dùng |
| --- | --- | --- |
| [agentic-rag-for-dummies](https://github.com/GiovanniPasq/agentic-rag-for-dummies/tree/c1b339b54f0927bd0b469fcce70f3cd5de4e918d) | `c1b339b54f0927bd0b469fcce70f3cd5de4e918d`, GitHub nhận diện MIT | Tham khảo graph và bước hỏi lại. Đọc LICENSE tại revision trước khi sao chép. |
| [document-qa-rag](https://github.com/Melios22/document-qa-rag/tree/28c19cc044c72526fe8e77c5cf7fcc3e26bc547b) | `28c19cc044c72526fe8e77c5cf7fcc3e26bc547b`, GitHub không nhận diện license | Chỉ tham khảo thiết kế hybrid và RRF. |
| [MC-OCR repository](https://github.com/manhph2211/MC-OCR/tree/fcd43082817b447403a28ecfe085a5006b61f2af) | `fcd43082817b447403a28ecfe085a5006b61f2af`, GitHub không nhận diện license | Chỉ tham khảo. Quyền đối với dữ liệu phải kiểm tra riêng. |
| [RIVF 2021 MC-OCR](https://www.rivf2021-mc-ocr.vietnlp.com/dataset) | Dataset dùng cho nghiên cứu, cần ký và gửi thỏa thuận trước khi truy cập. [Challenge](https://www.rivf2021-mc-ocr.vietnlp.com/challenge) công bố bốn trường trích xuất. | Dùng fixture tổng hợp trước khi xác nhận quyền truy cập và cách lưu trữ. |
| [qwen2vl-receipt-lora](https://huggingface.co/chai1me/qwen2vl-receipt-lora/tree/75fd440cfa06e8ad9ba99d9b790615249c34ecfe) | `75fd440cfa06e8ad9ba99d9b790615249c34ecfe`, card ghi Apache-2.0, Qwen2-VL-2B và CORD-v2. Quyền và nguồn dữ liệu huấn luyện chưa được kiểm tra độc lập. | Tham khảo cách fine-tune. Baseline dùng tài liệu Unsloth và model gốc; không đưa adapter vào phép đo. |
| [SpendSnap](https://github.com/Kusagra9308/SpendSnap) | Chưa xác nhận license ở revision cố định | Chỉ tham khảo ý tưởng về luồng ghi chi tiêu. |

Giai đoạn 0 chưa chép code bên thứ ba. Nếu đưa code vào giai đoạn sau, chỉ dùng MIT hoặc Apache-2.0 đã xác minh và ghi repo, commit, tên file, license trong `THIRD_PARTY.md`.

## Văn bản pháp luật

Đã tìm thấy bản gốc, bản sửa đổi hoặc bản hợp nhất tại các địa chỉ dưới đây. Đây là danh mục dự kiến cho pipeline. Trước khi nạp một văn bản, đối chiếu hiệu lực và sửa đổi theo từng Điều, ghi ngày kiểm tra, `valid_from`, `valid_to` nếu có, số hiệu nguồn và SHA-256 của bản tải. Duyệt bản có hiệu lực tại ngày được hỏi trước khi tạo gold hoặc lập chỉ mục. Văn bản hợp nhất giúp đọc nội dung theo phiên bản, còn điều khoản chuyển tiếp và ngày hiệu lực lấy từ văn bản ban hành hoặc sửa đổi.

| Chủ đề | Văn bản đã đối chiếu | Việc cần xác nhận trước khi nạp |
| --- | --- | --- |
| Thanh toán không dùng tiền mặt | [52/2024/NĐ-CP, bản gốc VBPL](https://vbpl.vn/FileData/TW/Lists/vbpq/Attachments/167087/VanBanGoc_Ngh%E1%BB%8B%20%C4%91%E1%BB%8Bnh%2052-2024-N%C4%90-CP.pdf), hiệu lực ban đầu 01/07/2024 | Sửa đổi, thay thế và tình trạng từng Điều |
| Dịch vụ trung gian thanh toán | [76/VBHN-NHNN, Công báo](https://congbao.chinhphu.vn/van-ban/van-ban-hop-nhat-so-76-vbhn-nhnn-469885.htm), [22/2026/TT-NHNN](https://congbao.chinhphu.vn/van-ban/thong-tu-so-22-2026-tt-nhnn-469607/65298.htm) | Đối chiếu 40/2024, 41/2025, 22/2026 và mọi thay đổi sau bản hợp nhất |
| Tài khoản thanh toán | [21/VBHN-NHNN, Công báo](https://congbao.chinhphu.vn/tai-ve-van-ban-so-21-vbhn-nhnn-46281-59099?format=pdf), hợp nhất 17/2024 và 25/2025 | Đối chiếu cập nhật sau bản hợp nhất và các mốc hiệu lực |
| Hoạt động thẻ ngân hàng | [30/VBHN-NHNN, Công báo](https://congbao.chinhphu.vn/tai-ve-van-ban-so-30-vbhn-nhnn-46882-60450?format=pdf), hợp nhất 18/2024 và 45/2025 | Đối chiếu cập nhật sau bản hợp nhất và các mốc hiệu lực |
| Hóa đơn và chứng từ điện tử | [254/2026/NĐ-CP, bản ký, Điều 43–44](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/7/254-ndcp.signed.pdf#page=46) và [91/2026/TT-BTC, Cổng Chính phủ](https://vanban.chinhphu.vn/?classid=1&docid=219006&orggroupid=4&pageid=27160), cùng hiệu lực 01/07/2026. | Dùng 254/2026 và văn bản hướng dẫn cho truy vấn sau mốc hiệu lực, kiểm tra Điều 44 cho các đối tượng chuyển tiếp. |
| Hóa đơn và chứng từ trước 01/07/2026 | [123/2020/NĐ-CP, Công báo](https://congbao.chinhphu.vn/tai-ve-van-ban-so-123-2020-nd-cp-32290-32999), [70/2025/NĐ-CP, Cổng Chính phủ](https://vanban.chinhphu.vn/?classid=1&docid=213179&pageid=27160&typegroupid=4), [25/VBHN-BTC, Công báo](https://congbao.chinhphu.vn/tai-ve-van-ban-so-25-vbhn-btc-38133-42238?format=pdf). | Điều 43 của 254/2026 chấm dứt hiệu lực 123/2020, Điều 1 của 41/2022 và 70/2025 từ 01/07/2026. Giữ phiên bản có ngày kết thúc cho truy vấn lịch sử. Bản hợp nhất 25/VBHN-BTC có trước 70/2025. |

Mốc 01/07/2026 và quy định chuyển tiếp về biên lai giấy tại Điều 44 của 254/2026 là hai trường hợp kiểm thử riêng. Một quy định chuyển tiếp có thể còn áp dụng cho một nhóm chứng từ trong thời hạn cụ thể dù văn bản cũ đã hết hiệu lực. [Bản ký 254/2026, trang 46–47](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/7/254-ndcp.signed.pdf#page=46).

## Phiên bản chạy Giai đoạn 1

Đối chiếu metadata gói cài ngày 04/12/2026. Python và các phụ thuộc của ứng dụng được tái lập từ pyproject.toml và uv.lock. Gradio 6.33.0 gắn vào FastAPI 0.165.1 qua mount_gradio_app, dùng auth_dependency để kiểm session trước khi tải workspace. [Gradio mount_gradio_app](https://www.gradio.app/docs/gradio/mount_gradio_app)

| Gói | Phiên bản | License trong metadata | Vai trò |
| --- | --- | --- | --- |
| [SQLAlchemy](https://pypi.org/project/SQLAlchemy/2.0.58/) | 2.0.58 | MIT | Câu lệnh có tham số và pool kết nối |
| [Alembic](https://pypi.org/project/alembic/1.20.1/) | 1.20.1 | MIT | Migration trước khi API nhận request |
| [Psycopg](https://pypi.org/project/psycopg/3.3.9/) | 3.3.9 | LGPL-3.0-only | Driver PostgreSQL |
| [argon2-cffi](https://pypi.org/project/argon2-cffi/25.1.0/) | 25.1.0 | MIT | Băm và xác minh mật khẩu thử nghiệm |
| [Prometheus Python Client](https://pypi.org/project/prometheus-client/0.26.0/) | 0.26.0 | Apache-2.0 AND BSD-2-Clause | Bộ đếm HTTP và histogram độ trễ |

## Văn bản đã nạp vào kho quy định (05/12/2026)

Bản chữ từ Công báo. SHA-256 và mốc hiệu lực nằm trong [vifin/rag/sources.toml](../vifin/rag/sources.toml), quy tắc áp dụng nằm trong [rag-releases.md](rag-releases.md).

| Văn bản | File Công báo | SHA-256 | Ghi chú |
| --- | --- | --- | --- |
| 123/2020/NĐ-CP | [Số 1011 + 1012](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2020/10/32290/32999-1-20201011-1012123-2020-nd-cp.pdf) | `62fb1da8…ad36` | Phần thân, 61 Điều. Phụ lục ở số 1013 + 1014 chưa nạp |
| 41/2022/NĐ-CP | [Số 487 + 488](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2022/6/37387/40913-1-2022487-48841-2022-nd-cp.pdf) | `e9fcaa41…c6cb` | Điều 1 chỉ sửa Mẫu 01/TB-SSĐT Phụ lục IB; ghi nhận, không lập chỉ mục |
| 70/2025/NĐ-CP | [Số 613 + 614](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2025/3/44623/55799-1-2025613-61470-2025-nd-cp.pdf) | `f8df7fef…0f52` | 3 Điều, 40 khoản sửa đổi tại Điều 1 |
| 254/2026/NĐ-CP | [Số 402](https://congbaocdn.chinhphu.vn/180507251028987904/2026/7/16/469957-1784171406_v1_1784174327_signed.pdf) | `9aa30852…4ba7` | Bản ký số trên datafiles.chinhphu.vn là ảnh quét, nên dùng bản Công báo |

| Gói | Phiên bản | License | Vai trò |
| --- | --- | --- | --- |
| [pypdfium2](https://pypi.org/project/pypdfium2/5.15.2/) | 5.15.2 | Apache-2.0 hoặc BSD-3-Clause; PDFium BSD-3-Clause | Trích lớp chữ của PDF Công báo |
