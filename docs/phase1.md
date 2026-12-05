# Giai đoạn 1 Vận hành luồng chi tiêu

Bản pilot cục bộ gồm đăng nhập hai hồ sơ tổng hợp, tổng quan theo tháng, lịch sử phân trang, nhập tay và hỏi chi tiêu bằng tiếng Việt. Gradio và API dùng chung bộ tính kỳ và lớp truy vấn. API tự lấy chủ sở hữu từ session. Mỗi kỳ dùng điều kiện ngày bắt đầu bao gồm và ngày kết thúc loại trừ theo lịch Việt Nam.

## Chạy và kiểm tra

```powershell
python ops/manage.py init
docker compose --profile ops up -d --build --wait
python ops/manage.py credentials
python ops/smoke.py
python ops/manage.py restore-check
```

Mở [ViFin](http://127.0.0.1:7860), dùng tài khoản An hoặc Bình và hỏi “Tháng 11/2026 tôi tiêu bao nhiêu cho ăn uống?”. Dữ liệu seed có giao dịch của An vào 30/11 và 01/12. Chỉ giao dịch tháng 11 được dùng cho câu hỏi tháng 11. Ảnh thử nghiệm hóa đơn, RAG quy định và MCP thuộc các giai đoạn sau.

- Profile mặc định chạy PostgreSQL, migration, API và Nginx. Alembic và seed chạy một lần trước khi API nhận lưu lượng.
- Profile ops thêm Prometheus và [Grafana](http://127.0.0.1:3008), với nguồn dữ liệu và dashboard tự provision. Dùng tài khoản admin và mật khẩu Grafana do lệnh init sinh trong .env. Log Docker xoay vòng, API ghi request ID, route, mã HTTP và độ trễ. Metrics nằm trong mạng Compose.
- Profile retrieval thêm Qdrant. Profile gpu thêm Qdrant và vLLM 0.33.0 với 2B AWQ đã tải ở [Giai đoạn 0](spike-vram.md). Dùng lệnh bên dưới để thử stack GPU. API chi tiêu tiếp tục dùng SQL khi các dịch vụ tùy chọn dừng.

```powershell
docker compose --profile ops --profile gpu up -d --build --wait
docker compose logs --tail 30 vllm
```

GPU khởi động có thể chậm hơn readiness của API. Qdrant hiện là dịch vụ sẵn sàng cho giai đoạn RAG. vLLM của profile này chạy chế độ text, cùng checkpoint và mức VRAM cấu hình được qua .env.

## Restore và rollback

Lệnh backup tạo archive PostgreSQL trong backups. Lệnh restore-check tạo DB tạm với tên riêng, khôi phục vào đó, đối chiếu số hồ sơ và số giao dịch, rồi chạy lại logic F2 và so với truy vấn SQL trên DB khôi phục. Khi kiểm xong, script dọn DB tạm. Để kiểm một archive đã có, truyền đường dẫn archive cho restore-check. Giá trị được so với DB pilot hiện tại, vì vậy hãy chọn archive cùng trạng thái khi diễn tập. Bản archive local có hash mật khẩu demo và dữ liệu tổng hợp, giữ trong thư mục bị Git bỏ qua.

Với một bản phát hành tương thích schema, dừng API và đổi về image đã kiểm trước đó rồi chạy smoke. Với migration phá tương thích, ưu tiên phục hồi vào DB riêng và chạy kiểm tra trước khi quyết định trỏ lại ứng dụng. Lịch backup, bản sao ngoài máy, mã hóa archive và diễn tập rollback đầy đủ thuộc kế hoạch pilot mở rộng. Việc truy cập bản này giới hạn ở máy local.

## Bằng chứng kiểm tra trên máy phát triển

- Chrome desktop và điện thoại 390 px đã đăng nhập được hai hồ sơ, hỏi chi tiêu, phân trang, nhập tay và đăng xuất. Kiểm API độc lập đối chiếu với SQL cho 579.000 ₫ ở An và 360.000 ₫ ở Bình. Hồ sơ Bình nhận 404 khi truy vấn giao dịch của An.
- Cùng khóa yêu cầu lưu gửi hai lần trả về cùng ID giao dịch. Gửi dữ liệu khác với khóa đã dùng nhận 409.
- Restore vào DB tạm đã chạy lại F2 và trả đúng 579.000 ₫. Phép thử diễn ra trên dữ liệu tổng hợp nhỏ và không đo thời gian phục hồi toàn bộ hệ thống.
- Qdrant trả readiness 200. vLLM phục vụ model text theo cấu hình Compose. Sau khi tắt vLLM, trình duyệt và smoke F2 vẫn chạy.
- Grafana đã provision dashboard ba panel và truy vấn Prometheus trả về trạng thái API đang được thu thập.
