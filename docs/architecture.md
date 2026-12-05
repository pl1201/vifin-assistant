# ViFin Assistant kiến trúc Giai đoạn 0

Thiết kế để duyệt. Phạm vi gồm trích xuất hóa đơn tổng hợp, hỏi chi tiêu giả, đọc quy định công khai có dẫn nguồn và câu hỏi kết hợp. Môi trường chạy mục tiêu là Windows + Docker Linux trên WSL2 với một GPU danh nghĩa 8 GB. Không có tài khoản hay giao dịch ngân hàng thật trong mô hình dữ liệu.

**Giai đoạn 1 đã chạy luồng F2.** Nginx đưa trình duyệt vào Gradio gắn trong FastAPI. Cả Gradio và API xác định hồ sơ từ phiên đăng nhập, giải kỳ bằng backend và truy vấn PostgreSQL qua cùng lớp dịch vụ. Compose có profile riêng cho giám sát, truy hồi và GPU. [Runbook Giai đoạn 1](phase1.md)

**Bản đồ toàn hệ thống** ở [architecture-map.md](architecture-map.md): ba lớp, phần đang chạy kèm file chứng minh và phần kế hoạch theo giai đoạn.

## Sơ đồ thành phần

```mermaid
flowchart LR
  U[Gradio] --> API[FastAPI: identity, file validation, request limits]
  API --> A[LangGraph: route, checkpoint, interrupt]
  A --> M[MCP client and MCP server]
  A --> V[vLLM: role of agent model]
  M --> Q[Redis receipt queue]
  Q --> W[Receipt worker]
  W --> V
  M --> PG[(PostgreSQL: drafts and ledger)]
  M --> R[Regulation retrieval]
  R --> I[(Qdrant and BM25)]
  R --> RR[Rerank on CPU initially]
  A --> G[Numeric and citation checks]
  G --> API
```

Agent chỉ định tuyến, chọn công cụ và diễn giải đầu ra đã kiểm chứng. Tầng công cụ kiểm tra cấu trúc tham số và giới hạn dữ liệu. Backend thực hiện truy vấn, tính toán và ghi cơ sở dữ liệu. Ảnh hóa đơn, văn bản truy xuất và output model là dữ liệu đầu vào; chúng không thay đổi quyền công cụ.

## Ngân sách GPU và quyết định model

| Hạng mục | Phương án thử | Điều kiện quyết định |
| --- | --- | --- |
| A dùng chung model | Qwen3-VL Instruct 2B và 4B, ứng viên W4A16 của bên thứ ba, ghim revision vào spike | Nhận đúng fixture ảnh, sinh tool call đúng, chạy được context 8.192 token và 4 yêu cầu đồng thời không OOM |
| B chia thời gian | VLM nhỏ cho ảnh, model text 4-bit cho agent, dùng một bộ điều phối để chỉ một engine giữ GPU tại một thời điểm | Xem xét khi không có ứng viên A đạt yêu cầu hoặc chất lượng tác vụ dưới ngưỡng đã duyệt; đo cả thời gian chuyển model |
| Embedding và rerank | BGE-M3 xây chỉ mục offline. Đo truy vấn và rerank top-20 trên CPU trước | Dùng GPU cho retrieval chỉ khi phép đo xác nhận phần VRAM dư và lợi ích p95 |
| Engine dự phòng | llama.cpp server dùng GGUF và projector tương ứng | So chất lượng ảnh, tool call, 8K và tải đồng thời trên engine này nếu vLLM không vượt qua spike; không gộp số giữa hai runtime |

Hardware Windows quan sát được trong preflight: **RTX 5060 Laptop, 8.151 MiB**, driver **610.88**. Một mẫu ban đầu dùng **3.090 MiB** khi chưa chạy dịch vụ dự án. Đây là mẫu VRAM toàn thiết bị, không phải bộ nhớ của model. Docker Desktop 29.7.2 cung cấp Linux Engine, WSL2 chỉ có distro nội bộ `docker-desktop`. Không cài các thư viện vào distro nội bộ. Đo trong container từ image official và giữ lại cả baseline trước khi load engine.

| Cấu hình đã đo | VRAM đỉnh toàn GPU | Context và tải đồng thời | Kết quả tác vụ |
| --- | --- | --- | --- |
| [2B, ảnh giới hạn, KV mặc định](../results/phase0-2b-a3/result.json) | 6.457 MiB | 8.075 token đầu vào, hoàn tất bốn lượt ngắn. KV cache 20.768 token. | Hóa đơn 1/4 trường. Gọi đúng tool, sai mốc kết thúc. |
| [2B, ảnh giới hạn, KV FP8, GPU 0,72](../results/phase0-2b-a4/result.json) | 7.860 MiB | Hoàn tất bốn lượt text gần 8K. KV cache 62.416 token. | Hóa đơn 1/4 trường. Gọi đúng tool, sai mốc kết thúc. |
| [4B, ảnh giới hạn, KV mặc định, GPU 0,74](../results/phase0-4b-a1/result.json) | 7.727 MiB | 8.075 token đầu vào, hoàn tất bốn lượt ngắn. KV cache 10.000 token. | Hóa đơn 3/4 trường, thiếu giờ. Gọi đúng tool, sai mốc kết thúc. |

Xem [giao thức và độ trễ từng phép đo](spike-vram.md). Ngưỡng chất lượng tool calling trên **30 kịch bản** do chủ repo duyệt sau khi xem baseline. Cấu hình FP8 đã đo đạt tải text gần 8K, nhưng VRAM nền cao hơn có thể khiến engine thiếu bộ nhớ khi khởi động. Cần tính ngân sách tải có ảnh và mức nhiều người dùng trước khi đặt cấu hình mặc định.

## Hợp đồng dữ liệu và ranh giới bảo mật

| Thành phần | Quy tắc thiết kế |
| --- | --- |
| Receipt draft | `seller`, `seller_address`, `issued_at`, `total_vnd`; động tác đổi field làm tăng revision. Lưu trữ ảnh tạm cục bộ, mã file sinh bởi server, TTL cấu hình ở triển khai. Trường khả nghi hoặc thiếu có trạng thái riêng. Cấm trích raw OCR ra log. |
| Ghi giao dịch | `user_id` lấy từ session xác thực; có draft ID, revision, xác nhận có hạn, token dùng một lần và idempotency key. Transaction database bảo đảm gửi lại không tạo hai giao dịch. Agent chỉ đề xuất. |
| Đọc chi tiêu | Backend ánh xạ kỳ chuẩn như “tháng 11/2026” thành khoảng nửa mở `[2026-11-01, 2026-12-01)` theo múi giờ ứng dụng. Dữ liệu giới hạn theo `user_id`. Tiền là số nguyên VND. Filter có whitelist, giới hạn kích thước và SQL tham số hóa. `calculate` chỉ chấp nhận cú pháp số học giới hạn. |
| Nguồn quy định | Mỗi chunk mang số hiệu, revision, hiệu lực, chương/mục/điều/khoản/điểm, khoảng ký tự và URL chính thức. Chọn bản theo `as_of` trước khi xếp hạng. Nguồn không đủ hoặc trạng thái chưa rõ thì trả lời theo phạm vi đã xác minh. |
| Số liệu và trích dẫn | Kiểm tra số cùng đơn vị và vai trò, ví dụ hạn mức theo tháng khác số chi tiêu tháng này. Khớp ID trích dẫn chỉ xác minh truy xuất; đánh giá thủ công xác minh đoạn trích thực sự hỗ trợ phát biểu. Cho sinh lại một lần rồi bỏ phần thiếu nguồn. |

## Thử lại bài học từ ICAI

Trong bài trước, BM25 + chunk theo cấu trúc dẫn trên **quy định học vụ** ở cấu hình được báo cáo, chủ yếu do nhóm VNU có nhãn Điều. Trên bộ **pháp luật Zalo**, nhiều mô hình dense dẫn BM25. Đây là dữ liệu tham chiếu cho thiết kế phép thử, không phải kết quả của ViFin. Trên miền mới, so fixed-size, recursive và legal structure với cùng tài liệu, model, kích thước chunk và ngân sách ngữ cảnh. Tách kết quả theo nhãn Điều và đoạn bằng chứng, theo câu không đáp án và phiên bản văn bản. Thử BM25 có/không tách từ, dense, RRF và rerank trên cùng bộ câu. Giữ công thức RRF và ngưỡng từ chối theo tập phát triển trước khi đo test.

## Điểm cần duyệt trước Giai đoạn 1

- Kết quả spike và ADR-001. Phân biệt 4 lượt text đồng thời với tải có ảnh. Ghi rõ profile nào đã đo.
- Quyết định phiên bản, license và độ an toàn của checkpoint để dùng trong triển khai. Chỉ dùng remote model code nếu được review riêng.
- Nguồn MC-OCR và quyền sử dụng. Dùng ảnh tổng hợp tự sinh để mở luồng minh họa trong khi chờ làm rõ quyền.
- Ngưỡng tool calling và chính sách dữ liệu demo công khai. Với dữ liệu gồm vài hồ sơ giả, yêu cầu phân tách hồ sơ vẫn phải được test.
