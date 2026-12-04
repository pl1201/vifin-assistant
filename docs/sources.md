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
| vLLM | 0.34.0 | Apache-2.0 | [Release](https://github.com/vllm-project/vllm/releases/tag/v0.34.0), [Qwen3-VL](https://docs.vllm.ai/projects/recipes/en/stable/Qwen/Qwen3-VL.html), [tool calling](https://docs.vllm.ai/en/latest/features/tool_calling/), [structured outputs](https://docs.vllm.ai/en/latest/features/structured_outputs/) |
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
| [qwen2vl-receipt-lora](https://huggingface.co/chai1me/qwen2vl-receipt-lora) | Chưa xác nhận được quyền tái sử dụng adapter và dữ liệu huấn luyện | Tham chiếu trong spec. Baseline được thiết kế từ tài liệu Unsloth và model gốc. |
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
| Hóa đơn và chứng từ | [25/VBHN-BTC, Công báo](https://congbao.chinhphu.vn/tai-ve-van-ban-so-25-vbhn-btc-38133-42238?format=pdf), tham chiếu lịch sử của 123/2020. [70/2025/NĐ-CP, Cổng Chính phủ](https://vanban.chinhphu.vn/?classid=1&docid=213179&pageid=27160&typegroupid=4) sửa 123/2020, hiệu lực 01/06/2025. | Dùng văn bản sửa đổi cùng bản gốc, kiểm tra thay thế và chuyển tiếp năm 2026 |
