# Luồng ViFin Assistant

Các đường dẫn mã dưới đây là vị trí dự kiến. Chúng phục vụ review thiết kế Giai đoạn 0.

## F1 Đọc hóa đơn và xác nhận lưu

```mermaid
flowchart LR
  A[Upload ảnh] --> B[Kiểm kích thước và định dạng]
  B --> C[Queue và worker VLM]
  C --> D[JSON và trạng thái từng trường]
  D --> E{Có trường thiếu hoặc nghi ngờ}
  E -->|Có| F[Hỏi và cập nhật draft]
  F --> G[Hiện bản xem trước]
  E -->|Không| G
  G --> H{Người dùng xác nhận revision hiện tại}
  H -->|Có| I[Ghi một giao dịch và trả ID]
  H -->|Không| J[Giữ draft hoặc hủy]
```

1. API kiểm tải lên, chỉ chấp nhận ảnh đã giải mã hợp lệ và gắn ảnh với session. `api/`, `mcp_server/`.
2. Worker nhận `image_id`, gọi VLM và chuẩn hóa bốn trường. Nếu thiếu token logprobs hoặc không ánh xạ đúng trường, đánh dấu chưa có điểm hiệu chỉnh và đưa vào hàng duyệt. `extract/`, `serving/`.
3. LangGraph hỏi đúng trường còn thiếu, rồi hiện draft. Backend kiểm token dùng một lần gắn với user, draft và revision. `agent/`, PostgreSQL.

## F2 Hỏi chi tiêu

```mermaid
flowchart LR
  U[Câu hỏi] --> P[Tham số có kiểu]
  P --> Q[query_transactions]
  Q --> S[SQL theo chủ sở hữu]
  S --> C[calculate khi cần]
  C --> G[Kiểm số và đơn vị]
  G --> A[Trả kết quả]
```

1. Router yêu cầu làm rõ khi kỳ hoặc danh mục còn mơ hồ. Backend chuyển kỳ đã xác định như “tháng này” thành khoảng thời gian theo múi giờ ứng dụng, bao gồm start và loại trừ end. `agent/`, `mcp_server/`.
2. Server lấy `user_id` từ session, chạy query tham số hóa, chỉ dùng phép gộp hỗ trợ. Phép tính bổ sung đi qua `calculate`. `mcp_server/`, `api/`.
3. Câu trả lời giữ danh mục, kỳ và số tiền theo tool; kiểm guard trước khi trả. `guard/numeric.py` do chủ repo viết.

## F3 Hỏi quy định

```mermaid
flowchart LR
  A[Câu hỏi và ngày áp dụng] --> B[Chuẩn hóa câu hỏi]
  B --> C[Chọn revision đúng hiệu lực]
  C --> D[BM25 + Dense]
  D --> E[RRF + Rerank]
  E --> F[Trả lời kèm Điều Khoản]
  F --> G{Nguồn hỗ trợ?}
  G -->|Có| H[Hiện dẫn nguồn và mốc văn bản]
  G -->|Thiếu| I[Từ chối phần thiếu nguồn]
```

1. Giữ câu hỏi gốc, chuẩn hóa tiếng Việt, ràng buộc phạm vi và ngày áp dụng. Retrieval chỉ xét revision phù hợp. `rag/`.
2. Dùng BM25 và dense, gộp theo ID nguồn ổn định, rerank và giữ metadata cấp Điều/Khoản. `rag/`, `mcp_server/`.
3. Guard xác thực trích dẫn và loại phần thiếu hỗ trợ. Câu trả lời nêu mốc văn bản và “không phải tư vấn pháp lý”. `agent/`, `guard/`.

## F4 Hỏi kết hợp

```mermaid
flowchart LR
  Q[Câu hỏi] --> S[F2: Tổng chi tiêu]
  Q --> R[F3: Điều khoản áp dụng]
  S --> J[Ghép kết quả theo kỳ và đơn vị]
  R --> J
  J --> H[Hiện số liệu của bạn và quy định]
```

1. F2 và F3 có phạm vi dữ liệu riêng, cùng mốc thời gian do người dùng cho hoặc đã xác nhận. `agent/`.
2. Chỉ đối chiếu hạn mức khi biết loại giao dịch, đơn vị, kỳ áp dụng và đoạn nguồn. Có thể trả lời phần số liệu riêng khi thiếu căn cứ cho phần quy định. `agent/`, `guard/`.

## F5 Nhập tài liệu quy định

```mermaid
flowchart LR
  A[Nguồn nhà nước] --> B[Manifest và SHA-256]
  B --> C[Parse giữ nguyên cấu trúc]
  C --> D[Map hiệu lực và sửa đổi]
  D --> E[Chunk giữ vị trí]
  E --> F[Index staging]
  F --> G[Đối chiếu trước khi kích hoạt]
```

1. Tải DOCX hoặc PDF từ nguồn chính thức, ghi ngày tải, checksum, số hiệu và mối quan hệ sửa đổi/hợp nhất. `rag/ingest/`.
2. Parser kiểm tra mục lục, bảng, phụ lục và vị trí. So chunker với hai baseline bằng cùng nguồn và revision. `rag/chunking/legal.py` do chủ repo viết.
3. Đối chiếu mẫu Điều/Khoản với bản gốc rồi kích hoạt index có revision. Không ghi đè bản cũ có thể cần cho câu hỏi lịch sử. `rag/`, `deploy/`.

## F6 Đánh giá offline

```mermaid
flowchart LR
  A[Config, seed và split cố định] --> B[Chạy trên mẫu ghép cặp]
  B --> C[JSON từng mẫu và metadata]
  C --> D[CI 95 phần trăm và Holm]
  D --> E[Render báo cáo từ JSON]
```

1. Đóng băng phiên bản corpus, model, split, danh sách câu hỏi và metric. Báo riêng các trường hợp không có đáp án. `eval/`.
2. Ghi từng mẫu, kết quả aggregate, phần cứng, commit và số lượt lỗi. Tính paired bootstrap 10.000 lần và Holm khi so nhiều cấu hình. `eval/stats.py` do chủ repo viết.
3. Bảng kết quả sinh từ JSON. Lượt CPU CI chỉ là kiểm tra khói và hợp đồng. `results/`, `reports/`, `.github/`.

## F7 Triển khai

```mermaid
flowchart LR
  A[Commit đã review] --> B[CI và kiểm secret]
  B --> C[Build image]
  C --> D[Compose local gpu]
  C --> E[Demo CPU dùng kết quả tính sẵn]
  D --> F[Metrics, backup và restore]
```

1. CI chạy kiểm mã, test và eval rút gọn. Kiểm soát request, giới hạn ảnh và không mở port dịch vụ nội bộ ra ngoài. `.github/`, `deploy/`.
2. Profile GPU chạy app chính. Profile CPU chỉ hiển thị kết quả tính sẵn và ghi rõ cách hoạt động. Không xuất log chứa dữ liệu hóa đơn. `deploy/`.
