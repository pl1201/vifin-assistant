# Đề xuất sản phẩm và vận hành ViFin Assistant

ViFin giúp sinh viên theo dõi chi tiêu, kiểm tra hóa đơn và tra quy định thanh toán bằng tiếng Việt. Bản chạy đầy đủ phục vụ một nhóm nhỏ trên laptop RTX 5060. Bản giới thiệu công khai cho phép thử các tình huống mẫu ngay trong trình duyệt.

Đây là đề xuất để duyệt cùng [ADR-001](decisions/ADR-001-model-serving.md). Pilot dùng hồ sơ, giao dịch và hóa đơn tổng hợp theo [SPEC](../SPEC.md). Chuẩn phát hành gồm phân quyền, kiểm thử, giám sát, rollback và khôi phục dữ liệu. Công bố khung giờ mở pilot phù hợp với một máy chủ duy nhất.

## 1. Sản phẩm và giao diện

| Màn hình | Người dùng làm gì | Thiết kế cần có |
| --- | --- | --- |
| Tổng quan | Xem tổng chi theo kỳ và danh mục, mở danh sách giao dịch tương ứng. | Hiện kỳ, múi giờ và đơn vị VND. Biểu đồ có số liệu dạng bảng. Có trạng thái kỳ chưa có giao dịch. |
| Hóa đơn | Tải ảnh, xem trạng thái, đối chiếu ảnh với bốn trường, sửa và xác nhận. Có thể nhập tay. | Các trạng thái chờ, đang đọc, cần kiểm tra, đã lưu và lỗi có thể thử lại. Trường thiếu hoặc sai có hướng dẫn ngay cạnh trường. |
| Giao dịch | Lọc theo kỳ và danh mục, mở chi tiết giao dịch. | Phân trang phía máy chủ, giữ bộ lọc khi quay lại và thông báo khi kết quả rỗng. |
| Trợ lý | Hỏi chi tiêu, hỏi quy định hoặc hỏi kết hợp. Mở được nguồn làm căn cứ cho câu trả lời. | Số tiền có kỳ và danh mục đi kèm. Trích dẫn có số hiệu, Điều/Khoản, phiên bản và URL. Hỏi lại khi kỳ mơ hồ. Nêu rõ khi thiếu căn cứ cho phần quy định. |

Màn hình kiểm hóa đơn đặt ảnh và form cạnh nhau trên desktop. Trên điện thoại, ảnh xem trước nằm trên form và có thể mở lớn khi sửa từng trường. Dùng chữ có đủ dấu tiếng Việt, nền sáng, xanh lam đậm cho hành động chính và nhãn đi cùng màu cảnh báo. Kiểm giao diện ở 375 px, nhãn form, focus, điều hướng bằng bàn phím và trạng thái sau khi gửi.

Giai đoạn 1 giữ Gradio theo spec để kiểm luồng từ trình duyệt đến PostgreSQL. Đề xuất React + TypeScript + Vite cho giao diện sản phẩm khi hợp đồng API đã ổn định. Nginx phục vụ bản build tĩnh và chuyển API về FastAPI cùng origin. Cùng thiết kế có thể dùng dữ liệu đóng gói trong bản giới thiệu. [Triển khai web tĩnh với Vite](https://vite.dev/guide/static-deploy.html)

## 2. Kiến trúc trên laptop

```mermaid
flowchart LR
    E["Trình duyệt pilot"] --> N["Nginx và web"]
    N --> A["FastAPI"]
    A --> P[("PostgreSQL")]
    A --> L["LangGraph và MCP"]
    L --> P
    L --> R["BM25 và Qdrant"]
    A --> Q["Hàng đợi Redis"]
    Q --> W["Worker hóa đơn"]
    W --> P
    W --> V["vLLM trên RTX 5060"]
    L --> V
    A --> M["Prometheus"]
    W --> M
    V --> M
    M --> G["Grafana nội bộ"]
```

- **Dữ liệu.** PostgreSQL giữ tài khoản, giao dịch, bản nháp và trạng thái job. API lấy chủ sở hữu từ session và giới hạn mọi truy vấn theo hồ sơ. Backend suy ra khoảng ngày nửa mở từ kỳ được xác định, dùng múi giờ Asia/Ho_Chi_Minh và tính tổng VND bằng SQL.
- **Xử lý ảnh.** API kiểm định dạng tệp, kích thước và số pixel giải mã, rồi cấp mã ảnh và bản nháp. Worker đọc job qua Redis, ghi trạng thái và kết quả về PostgreSQL. Job tồn tại bền trong DB để phát lại khi Redis khởi động lại. Retry có giới hạn và khóa theo ID job. Khi xác nhận, DB kiểm revision và dùng ràng buộc duy nhất để mỗi bản nháp tạo đúng một giao dịch, kể cả khi người dùng gửi lại.
- **GPU.** Dùng một engine tại một thời điểm. 2B là baseline cho text, 4B là ứng viên đánh giá tiếp cho ảnh. Chặn hàng đợi phình to và ưu tiên câu hỏi text ngắn. Xây chỉ mục ngoài giờ pilot, chạy embedding truy vấn và thử rerank trên CPU trước. Chọn mức song song sau khi đo tải trộn ảnh và text. [Kết quả spike](spike-vram.md)
- **Quy định.** Chọn phiên bản văn bản theo ngày được hỏi trước khi truy hồi. Tạo index mới ở staging, kiểm trích dẫn theo Điều/Khoản trước khi chuyển phiên bản. Ghi corpus manifest, checksum và phiên bản parser/model để dựng lại.
- **Khi phụ thuộc gián đoạn.** Nếu vLLM dừng, dashboard, ghi tay và hỏi chi tiêu theo kỳ đã hỗ trợ vẫn chạy bằng SQL. OCR báo tạm gián đoạn và giữ các nháp đã lưu. Hàng đợi đầy thì trả trạng thái thử lại. Nếu PostgreSQL mất kết nối, API ngừng các thao tác cần lưu và báo trạng thái cụ thể.

Spike 2B FP8 đã hoàn tất bốn lượt text gần 8K nhưng đỉnh là 7.860 MiB trên thiết bị 8.151 MiB. Hóa đơn mẫu của 4B vẫn thiếu giờ và cả hai model chọn sai mốc kết thúc tháng. Khi lập ngân sách pilot, dùng số đo theo tải hỗn hợp và giải quyết hai lỗi này ngay trong luồng xác nhận hóa đơn và truy vấn SQL. [Kết quả model](decisions/ADR-001-model-serving.md)

## 3. Phương án miễn phí

Điều kiện dịch vụ kiểm tra ngày 04/12/2026.

| Môi trường | Cách chạy | Điều kiện |
| --- | --- | --- |
| Pilot chạy thật | Docker Compose profile GPU trên Windows và WSL2. Nginx là điểm vào, DB, Redis, Qdrant, vLLM và Grafana ở mạng riêng. | Bắt đầu localhost. Khi cần mời người thử từ xa, dùng Tailscale Serve theo điều kiện Personal phi thương mại, tối đa sáu người trong tailnet. Pilot phục vụ khi laptop mở, và ứng dụng vẫn xác thực từng hồ sơ. [Tailscale Personal](https://tailscale.com/docs/account/manage-plans/free-plans-discounts) · [Tailscale Serve](https://tailscale.com/docs/reference/tailscale-cli/serve) |
| Portfolio công khai | Hugging Face Static Space, cho thử các kịch bản tính sẵn và xem video khoảng 2–3 phút ghi hệ thống thật. | Gắn nhãn “Kết quả tính sẵn” và đóng gói dữ liệu tổng hợp. Static Spaces miễn phí. Tạo Gradio hoặc Docker Space chạy compute thường cần gói trả phí theo điều kiện hiện hành. [Hugging Face Spaces](https://huggingface.co/docs/hub/spaces-overview) · [Static HTML Spaces](https://huggingface.co/docs/hub/spaces-sdks-static) |

Chi phí dịch vụ mục tiêu là 0 đồng khi tận dụng laptop, Docker Desktop theo điều kiện sử dụng cá nhân hoặc giáo dục, mã nguồn mở và bản giới thiệu tĩnh. Điện và thiết bị lưu bản sao phụ thuộc vào đồ sẵn có. GitHub Actions dùng runner chuẩn miễn phí với repo công khai. Repo riêng theo hạn mức tài khoản, nên đặt timeout và giữ artifact trong thời gian cần thiết. [Điều kiện Docker Desktop](https://docs.docker.com/subscription-billing/desktop-license/) · [GitHub Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage)

## 4. CI, phát hành và khôi phục

| Việc | Cách làm | Bằng chứng |
| --- | --- | --- |
| Kiểm PR | Ruff, pytest, kiểm kiểu và build frontend khi có, quét secret, test cô lập hồ sơ và eval nhanh. Thêm E2E trình duyệt cho từng luồng khi tích hợp. | CI có log từ fixture tổng hợp. Benchmark GPU chạy trên máy local và lưu revision, SHA, cấu hình và kết quả. |
| Đóng gói | Ghim image/dependency. Ghi commit, image digest, phiên bản schema, corpus và model trong manifest. Tách env và dữ liệu pilot khỏi test, demo và diễn tập. | Manifest phát hành và smoke trên môi trường sạch. [Docker Compose trong production](https://docs.docker.com/compose/how-tos/production/) |
| Deploy | Kiểm dung lượng và backup gần nhất. Chạy Alembic một lần ở bước triển khai. Ưu tiên migration tương thích ngược. Nâng API/web/worker rồi chạy readiness và smoke bằng hồ sơ giả. | Phiên bản trước/sau, thời điểm và trạng thái smoke. Có lịch diễn tập staging trên cùng máy, tách giờ nếu cần GPU. |
| Rollback | Đổi về image digest trước nếu smoke lỗi và schema còn tương thích. Diễn tập khôi phục trên DB cô lập trước khi thực hiện với thay đổi dữ liệu cần phục hồi pilot. | Đổi về bản trước và truy vấn lại được giao dịch đã lưu. |
| Backup | Lên lịch dump PostgreSQL hằng ngày khi máy chạy và kiểm backup quá hạn. Giữ bản sao mã hóa ngoài volume ứng dụng, ưu tiên ổ thứ hai nếu có. Lưu manifest và cách dựng lại index. | Restore vào DB mới, kiểm số lượng, quyền truy cập và tổng một kỳ. Redis có thể dựng lại từ trạng thái job bền. [PostgreSQL pg_dump](https://www.postgresql.org/docs/current/app-pgdump.html) |

Mục tiêu diễn tập ban đầu là mất tối đa 24 giờ dữ liệu và khôi phục luồng chi tiêu trong 60 phút. Đo thực tế trước khi công bố. Ghi riêng thời gian khôi phục truy hồi nếu phải dựng lại index. Runbook lưu cách mở lại máy, nạp model và quay về bản phát hành trước trên Windows và Docker.

## 5. Quan sát và ứng phó sự cố

| Tín hiệu | Theo dõi | Xử lý |
| --- | --- | --- |
| Web và API | Tần suất, tỉ lệ 5xx và p95 theo route. Liveness kiểm tiến trình. Readiness kiểm API và phụ thuộc cốt lõi. OCR, truy hồi và model có trạng thái riêng. | Kiểm phiên bản mới, DB và worker. Smoke lỗi sau deploy thì dùng runbook rollback. |
| OCR và vLLM | Số job đang chờ, tuổi job lâu nhất, retry, timeout, OOM, KV cache, thời gian tới token đầu tiên và thời gian phản hồi hoàn chỉnh. | Khi quá tải, hạ mức song song hoặc tạm dừng nhận ảnh tự động, giữ lối nhập tay. Mở lại sau smoke bằng ảnh mẫu. [Metrics của vLLM 0.33.0](https://docs.vllm.ai/en/v0.33.0/usage/metrics/) |
| Chất lượng | Tỉ lệ trường phải sửa, lỗi tool schema, guard bật và câu hỏi thiếu nguồn theo nhóm. | Tái hiện bằng fixture tổng hợp. Chạy eval trước khi đổi model, prompt hoặc index. |
| Máy và dữ liệu | Đĩa, tuổi backup, trạng thái lần restore gần nhất và số lần container khởi động lại. | Cảnh báo backup quá 24 giờ trong lịch pilot và đĩa gần đầy. Phân biệt dọn cache/log với bảo toàn backup và bằng chứng lỗi. |

Prometheus và Grafana cùng máy phục vụ chẩn đoán trong giờ pilot. Lưu dashboard trong repo và có cảnh báo trong phiên vận hành. Log JSON có request ID để nối API, worker và model. Giới hạn thời gian giữ log và số nhãn metric. Chỉ số p95 dưới 2 giây cho luồng chi tiêu SQL là mục tiêu kiểm ban đầu, đo trên tải đã ghi. Thời gian đọc ảnh và trả lời của model đo theo profile riêng. Khi laptop tắt, bộ giám sát cùng máy cũng dừng.

## 6. Quyền và vòng đời dữ liệu

- Pilot dùng tài khoản được mời. Dùng thư viện session và băm mật khẩu chuẩn, cookie an toàn trên HTTPS, chống CSRF cho thao tác ghi và kiểm quyền tại API, tool và truy vấn DB. Bảng ops giới hạn cho quản trị viên pilot.
- Nginx giới hạn tần suất request và kích thước upload. Backend xác minh ảnh và quyền sở hữu. Ảnh tạm nằm ngoài thư mục web và có thời hạn xóa. Log giữ metadata vận hành, tránh raw OCR, ảnh, cookie và nội dung prompt.
- Model tạo đề xuất. Backend giữ quyền cho tool và kiểm xác nhận bản nháp mới nhất trước khi ghi. Dữ liệu trích từ ảnh và tài liệu đi vào tham số có schema, còn quyền thực thi do máy chủ quyết định.
- Các test bắt buộc trước khi mở pilot gồm đọc nhầm hồ sơ, gửi xác nhận hai lần, đổi bản nháp giữa lúc xác nhận, job bị ngắt và ảnh vượt giới hạn. Chunker, guard số liệu, thống kê và hiệu chỉnh do chủ repo viết theo spec.

## 7. Lộ trình và buổi demo

1. **Giai đoạn 1.** Chạy F2 theo spec với Compose và Gradio. Một câu hỏi đi từ trình duyệt đến API rồi SQL trên hồ sơ giả. Kiểm kỳ, phân quyền hai hồ sơ, smoke CI, healthcheck, log và một lần backup/restore thử.
2. **Giai đoạn 2–4.** Bổ sung quy định, đọc ảnh, xác nhận lưu và MCP theo thứ tự spec. Làm web React/Vite khi hợp đồng API đã rõ. Mỗi luồng có trạng thái lỗi, kiểm E2E và tiêu chí chất lượng.
3. **Giai đoạn 5–7.** Đo chất lượng model và benchmark tải hỗn hợp. Điều chỉnh hàng đợi theo VRAM, đo thời gian phục hồi, diễn tập rollback và hoàn tất dashboard, cảnh báo và runbook.
4. **Giai đoạn 8.** Phát hành bản giới thiệu tĩnh, video chạy GPU, manifest và bảng kết quả liên kết về phép đo.

Trong buổi demo, hỏi chi tiêu rồi đối chiếu SQL. Sửa một hóa đơn và gửi xác nhận hai lần để chứng minh chỉ có một giao dịch. Tắt engine AI và kiểm việc xem, ghi tay vẫn chạy. Khôi phục backup vào DB mới rồi chạy lại câu hỏi ban đầu. Dùng kết quả eval và benchmark để chứng minh chất lượng bên cạnh các diễn tập vận hành.

Điều kiện chất lượng bám các bộ đánh giá của spec. So câu trả lời chi tiêu với SQL, tách điểm trích xuất theo từng trường, đánh giá tên và tham số của tool. Với RAG, đo R@B2048 trên tập đã khóa, kiểm phần trích dẫn thực sự hỗ trợ câu trả lời và ghi riêng trường hợp thiếu nguồn hoặc sai phiên bản. Mỗi phát hành model hoặc corpus ghi rõ cấu hình được đo và các chỉ số đã thay đổi.
