# ADR-001. Chọn model và runtime phục vụ

**Trạng thái** — Đang đo. Chủ repo duyệt sau khi có kết quả.

Một GPU RTX 5060 Laptop báo 8.151 MiB VRAM, dùng chung với Windows và Docker Desktop. ViFin cần đọc hóa đơn và chọn tool bằng tiếng Việt, phục vụ context 8.192 token và bốn người dùng. BGE-M3 dùng cho index offline và truy vấn CPU trước. Reranker top-20 cũng chạy CPU trong thiết kế đầu.

| Lựa chọn | Đánh đổi |
| --- | --- |
| Một Qwen3-VL-2B hoặc 4B lượng tử hóa chạy vLLM | Một engine dùng chung KV cache, không đổi model giữa các tác vụ. Dung lượng 2B thấp hơn; cần đo và đối chiếu chất lượng theo workload. |
| Hai model chia thời gian | VLM nhỏ cho ảnh và LLM text cho agent. Cần cơ chế lập lịch, đo thời gian chuyển model và hàng đợi trước khi chọn. |
| llama.cpp server với GGUF và projector | Engine dự phòng khi vLLM không chạy phù hợp trên Windows qua WSL2. Phải đo lại ảnh, tool và context, vì template và quantization thay đổi. |

Chọn một ứng viên nếu hoàn thành smoke theo [giao thức đo](../spike-vram.md), đủ KV cache cho profile tải mong muốn và đạt ngưỡng bộ tool calling 30 kịch bản mà chủ repo phê duyệt. Bảng kết quả cần có VRAM baseline/đỉnh, dữ liệu context, độ trễ ảnh và tool, thông tin 4 lượt đồng thời. Khác biệt về một lần đo chưa đủ để kết luận về chất lượng hoặc độ trễ sản xuất.
