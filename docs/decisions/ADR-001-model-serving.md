# ADR-001. Chọn model và runtime phục vụ

**Trạng thái** — 2B AWQ được dùng làm baseline text trong profile GPU Giai đoạn 1. Chất lượng đọc hóa đơn và tải hỗn hợp vẫn cần đánh giá trước khi chọn model phục vụ các luồng tiếp theo.

Một GPU RTX 5060 Laptop báo 8.151 MiB VRAM, dùng chung với Windows và Docker Desktop. ViFin cần đọc hóa đơn và chọn tool bằng tiếng Việt, phục vụ context 8.192 token và bốn người dùng. BGE-M3 dùng cho index offline và truy vấn CPU trước. Reranker top-20 cũng chạy CPU trong thiết kế đầu.

| Lựa chọn | Đánh đổi |
| --- | --- |
| Một Qwen3-VL-2B hoặc 4B lượng tử hóa chạy vLLM | Một engine dùng chung KV cache, không đổi model giữa các tác vụ. Dung lượng 2B thấp hơn; cần đo và đối chiếu chất lượng theo workload. |
| Hai model chia thời gian | VLM nhỏ cho ảnh và LLM text cho agent. Cần cơ chế lập lịch, đo thời gian chuyển model và hàng đợi trước khi chọn. |
| llama.cpp server với GGUF và projector | Engine dự phòng khi vLLM không chạy phù hợp trên Windows qua WSL2. Phải đo lại ảnh, tool và context, vì template và quantization thay đổi. |

## Kết quả trên máy đích

| Cấu hình | VRAM nền → đỉnh | Context và đồng thời | Hóa đơn và tool |
| --- | --- | --- | --- |
| [2B, ảnh giới hạn, KV mặc định](../../results/phase0-2b-a3/result.json) | 344 → 6.457 MiB | 8.075 token đầu vào. Bốn lượt ngắn hoàn tất. KV cache 20.768 token. | 1/4 trường trong 71,51 s. Đúng tên tool, sai ngày kết thúc, 4,53 s. |
| [2B, ảnh giới hạn, KV FP8, GPU 0,72](../../results/phase0-2b-a4/result.json) | 1.447 → 7.860 MiB | Bốn lượt gần 8K hoàn tất trong 7,41–7,90 s mỗi lượt. KV cache 62.416 token. | 1/4 trường trong 3,23 s. Đúng tên tool, sai ngày kết thúc, 4,27 s. |
| [4B, ảnh giới hạn, KV mặc định, GPU 0,74](../../results/phase0-4b-a1/result.json) | 968 → 7.727 MiB | 8.075 token đầu vào. Bốn lượt ngắn hoàn tất. KV cache 10.000 token. | 3/4 trường trong 59,56 s, thiếu giờ. Đúng tên tool, sai ngày kết thúc, 2,48 s. |

Giao thức, các lần không khởi động và độ trễ đầy đủ nằm trong [spike VRAM](../spike-vram.md). Điểm vận hành đạt khi runtime trả kết quả với độ dài và tải đã đo. Điểm chất lượng đạt khi fixture hóa đơn khớp bốn trường, tool call khớp tên và tham số, rồi bộ 30 kịch bản đạt ngưỡng chủ repo phê duyệt. Bốn lượt text gần 8K kiểm tra khả năng phục vụ context, còn tình huống sử dụng ảnh đồng thời cần một profile riêng.

## Quyết định đề xuất

Dùng vLLM 0.33.0 và Qwen3-VL-2B AWQ làm baseline phục vụ text trong Giai đoạn 1. KV FP8 là cấu hình đã xác minh để thử bốn lượt text gần 8K khi VRAM nền đủ thấp. Mức 0,72 dùng trong spike để kiểm chứng tải. Cấu hình mặc định của ứng dụng cần một phép đo với VRAM nền điển hình.

Luồng hỏi chi tiêu Giai đoạn 1 dùng backend để tính khoảng ngày chuẩn từ kỳ được xác định rồi kiểm tra phạm vi người dùng trước khi gọi truy vấn. Cả hai model đã lặp lại cùng lỗi ngày kết thúc, dù tên tool và danh mục đúng. Giao diện có thể bắt đầu từ câu hỏi với kỳ được hỗ trợ rõ ràng và yêu cầu làm rõ khi câu hỏi thiếu kỳ. Tổng tiền trong demo được tính bằng SQL trên giao dịch tổng hợp.

Giữ 4B làm ứng viên trích xuất để đánh giá thêm bằng nhiều hóa đơn có dấu, có giờ và có bố cục khác nhau. Fixture đầu cho 4B đúng ba trường và 2B đúng một trường. Hai ứng viên đều chưa đạt điều kiện dùng chung cho mọi tác vụ. Phương án chia thời gian cần đo thời gian chuyển model, tải có ảnh và tỉ lệ hoàn thành các kịch bản trước khi chọn. Chỉ nâng trạng thái ADR sau khi chủ repo duyệt phạm vi Giai đoạn 1 và ngưỡng chất lượng.
