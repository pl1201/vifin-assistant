# Bản đồ kiến trúc

[![Tổng quan kiến trúc ViFin](images/architecture-overview.png)](images/architecture-overview.svg)

Bản đồ vẽ toàn bộ ViFin trên một trang: phần đang chạy và phần còn trong kế hoạch, cùng một ngôn ngữ hình. Bố cục học từ sơ đồ tổng quan của [card-fraud-platform](https://github.com/pl1201/card-fraud-platform/tree/7d98a161de54e34230b429293e6a4315e0c8ed3f): chia lớp, hình dạng cho biết loại thành phần, màu mũi tên cho biết luồng, chữ trên mũi tên nói cái gì di chuyển. Repo đó không có license nên ViFin chỉ học cách trình bày; renderer và nội dung đều viết mới.

## Cách đọc

| Dấu hiệu | Nghĩa |
| --- | --- |
| Viền liền | Đang chạy trong repo. Dòng chữ xanh ở cuối ô là các file chứng minh |
| Viền đứt, nhãn `GĐ n` | Kế hoạch, theo giai đoạn trong SPEC §13. `ĐỀ XUẤT` là ý tưởng chưa có trong SPEC |
| Nhãn `MỘT PHẦN` | Có một phần, ví dụ service đã có trong Compose nhưng chưa có dữ liệu |
| Nhãn `Ý TƯỞNG MỚI` | Chỗ ViFin khác repo tham chiếu |
| Lục giác | Bước kiểm tra hoặc guard; trượt thì dừng |
| Màu mũi tên | F1 hóa đơn, F2 chi tiêu, F3 quy định, F4 agent, F5 nạp dữ liệu, F6 đánh giá, vận hành, điều khiển |
| Mũi tên chấm | Điều khiển: khởi động một pipeline, không có dữ liệu đi qua |

## Ba lớp

**Lớp 1 · Dữ liệu.** Hai kho trong cùng một PostgreSQL:
- Sổ chi tiêu, nạp từ hồ sơ tổng hợp.
- Kho quy định có phiên bản, nạp qua F5 theo Write-Audit-Publish ([rag-releases.md](rag-releases.md)).

Bên phải là phần cho luồng hóa đơn: hàng đợi, bản nháp và bộ ảnh tổng hợp.

**Lớp 2 · Ứng dụng và agent.**
- Mọi yêu cầu đi qua Nginx vào FastAPI. Hồ sơ lấy từ phiên ở server.
- F2 và F3 đang chạy không cần model: luật giải kỳ cùng SQL có tham số, và BM25 lọc theo ngày áp dụng cùng guard trích dẫn.
- Agent LangGraph và MCP server (Giai đoạn 4) sẽ gọi đúng hai dịch vụ này qua tool. Vì vậy phần nghiệp vụ đã kiểm không phải viết lại.

**Lớp 3 · Model và đánh giá.**
- Model server đã đo ở Giai đoạn 0 nhưng chưa nối vào app.
- F1 (trích hóa đơn) và F6 (đánh giá offline) là kế hoạch.
- F6 dùng paired bootstrap và bộ câu hỏi do chủ repo duyệt, và kiểm lại kết luận chunking của bài ICAI trên miền mới.

## Cập nhật bản đồ

1. Sửa [overview.toml](diagrams/architecture/overview.toml):
   - Thêm hoặc đổi `[[node]]`, `[[edge]]`.
   - Khi một phần chuyển sang chạy, đổi `status = "planned"` thành `"running"` và điền `code` bằng các đường dẫn chứng minh.
2. Render:

   ```powershell
   python docs/diagrams/architecture/render.py          # SVG, chỉ cần thư viện chuẩn
   python docs/diagrams/architecture/render.py --png    # thêm PNG, cần Playwright và Edge
   ```

3. Chạy `uv run --locked pytest tests/test_architecture_map.py`. Test chặn khi:
   - ô viền liền thiếu file chứng minh;
   - ô kế hoạch thiếu giai đoạn;
   - mũi tên nối vào ô không tồn tại;
   - mũi tên chạm ô kế hoạch mà lại vẽ nét liền;
   - SVG trong repo khác kết quả render từ dữ liệu.

Tọa độ tính bằng pixel. Chiều cao ô tự tính từ chữ. `via` liệt kê các góc của mũi tên. Giữa lớp 1 và lớp 2–3 có hai làn chạy dây: y = 948 cho ảnh hóa đơn và y = 972 cho prompt của agent. Làn dọc x = 1530 nằm giữa hai panel.
