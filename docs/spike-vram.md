# Spike VRAM trên RTX 5060 Laptop

Mục tiêu là xác minh một VLM có thể phục vụ cả ảnh hóa đơn lẫn tool calling trên GPU Windows 8 GB. Fixture là ảnh hóa đơn tổng hợp do harness tạo và một câu hỏi bằng tiếng Việt về khoản chi giả. Spike đo HTTP tới vLLM trên localhost.

## Điều kiện đo

- Windows, Docker Desktop Linux Engine 29.7.2 qua WSL2. Driver host NVIDIA 610.88, 8.151 MiB VRAM báo bởi `nvidia-smi`.
- Dùng image vLLM official và lưu digest. Lượt đầu dùng `vllm/vllm-openai:v0.33.0` có sẵn để đo trong khi bản 0.34.0 đang tải. Ghim checkpoint 2B và 4B theo [sổ nguồn](sources.md), lưu SHA-256 của trọng số cho từng lượt.
- Context 8.192 token, tối đa 4 sequence, eager, tắt prefix caching, tối đa một ảnh, parser `hermes`, seed 156. Chạy từng engine một.
- Ghi baseline ngay trước khi mở container và lấy mẫu VRAM toàn GPU khoảng 0,4 giây một lần khi lệnh trả về nhanh. VRAM đỉnh lấy từ mẫu đã thu. Mẫu gồm cả ứng dụng khác trên GPU và có thể bỏ qua đỉnh ngắn giữa hai mẫu.
- Độ trễ là thời gian HTTP từ máy host sau khi engine sẵn sàng. Mỗi tác vụ smoke có một lượt đo, trừ bốn yêu cầu gửi đồng thời. Các số này chưa đủ để tính p95 hoặc xếp hạng ổn định giữa hai model.

## Bốn phép kiểm

| Phép kiểm | Điều kiện đạt |
| --- | --- |
| Hóa đơn 600 × 400 px | Trả đúng JSON schema và khớp đủ người bán, địa chỉ, thời điểm ISO 8601, tổng tiền VND nguyên |
| Tool calling | Parser trả đúng một `query_transactions` với phạm vi tháng yêu cầu và danh mục `food`. Chỉ kiểm tra tên tool và tham số, chưa gọi MCP hoặc truy vấn DB. |
| Context gần 8K | Một yêu cầu text có ít nhất 8.000 prompt token theo `usage`, chừa đủ chỗ sinh 16 token với trần 8.192 |
| Đồng thời | Bốn HTTP request text ngắn khởi chạy bằng barrier, cả bốn trả kết quả. Ghi dung lượng KV cache nếu engine báo. |

Để xác nhận mức tải cao hơn, cần chạy bốn yêu cầu gần 8K đồng thời và hỗn hợp có ảnh. Để chọn model theo chất lượng agent, dùng bộ 30 kịch bản và ngưỡng chủ repo duyệt. Một hóa đơn và một tool call chỉ đủ kiểm tra tích hợp.

## Tái lập

Chạy trong PowerShell từ root repo với Docker Linux Engine đang hoạt động, NVIDIA GPU đã được Docker nhận, Python có Pillow và `huggingface_hub`. Checkpoint dùng revision và chỉ tải weight safetensors cùng file JSON, template và danh sách token.

```powershell
docker pull vllm/vllm-openai:v0.33.0
docker run --rm --gpus all --entrypoint nvidia-smi vllm/vllm-openai:v0.33.0
$env:HF_HOME = Join-Path (Get-Location) '.spike/hf'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
@'
import sys
sys.path.insert(0, "spike")
from huggingface_hub import snapshot_download
from measure import MODELS

for name, (repository, revision) in MODELS.items():
    snapshot_download(repository, revision=revision, local_dir=f"models/{name}",
                      token=False, allow_patterns=["*.safetensors", "*.json", "*.jinja", "*.txt"])
'@ | python -
python spike/measure.py qwen3-vl-2b-awq verify-2b --image vllm/vllm-openai:v0.33.0 --profile-image-max-edge 640
python spike/measure.py qwen3-vl-4b-awq verify-4b --image vllm/vllm-openai:v0.33.0 --profile-image-max-edge 640
```

Dùng ID mới mỗi lần. `--memory-utilization` mặc định là `0.58`. Để lặp lại một lượt, dùng tỷ lệ, kiểu KV và profile test tương ứng trong `config.yaml`, rồi đối chiếu VRAM trống với baseline trong kết quả. `--concurrency-at-8k` bổ sung bốn lượt text 8K ở cùng thời điểm khởi chạy. Mỗi lần chạy lưu `config.yaml` (cú pháp JSON thuộc YAML 1.2), `result.json` và log cục bộ. Script trả mã 1 khi một phép kiểm thất bại. Log thô, cache và model nằm ngoài Git. Tất cả yêu cầu gửi đến `127.0.0.1` và container đọc checkpoint từ đĩa.

## Các lần thử ban đầu

| Lần thử | Baseline → đỉnh toàn GPU | Bằng chứng |
| --- | --- | --- |
| [2B A1](../results/phase0-2b-a1/result.json) | 2.823 → 2.848 MiB | Harness dừng khi HTTP đóng kết nối trong lúc máy chủ khởi động. Lần này không có kết quả inference. JSON chưa ghi được commit do Git báo quyền sở hữu khi chạy từ tiến trình có quyền Docker. SHA-256 của harness khớp nội dung tại commit `0226203`. |
| [2B A2](../results/phase0-2b-a2/result.json) | 2.867 → 7.711 MiB | Engine nạp trọng số trong khoảng 39 giây, dùng 2,18 GiB cho model. Sau profiling ảnh mặc định, vLLM còn 0,61 GiB KV cache, cần 0,88 GiB cho một context 8.192 token. Engine ước lượng tối đa 5.664 token và dừng. |

Cấu hình tiếp theo giới hạn ảnh profiling ở 640 × 640 và xử lý ảnh tối đa 409.600 pixel, giữ cửa sổ 8.192 token. Giới hạn này lấy theo kích thước fixture và cần đánh giá lại trên hóa đơn dài hoặc chữ nhỏ. Các lần dùng FP8 KV cache cần được đọc như một cấu hình riêng.

| Lần thử | Baseline → đỉnh toàn GPU | Context và KV cache | Hóa đơn | Tool |
| --- | --- | --- | --- | --- |
| [2B A3, ảnh giới hạn, KV mặc định](../results/phase0-2b-a3/result.json) | 344 → 6.457 MiB | 8.075 token đầu vào. KV cache 20.768 token, 2,54 yêu cầu nếu mỗi yêu cầu dùng đủ 8.192 token. Bốn lượt text ngắn đều hoàn tất. | 1/4 trường, đúng tổng tiền. 71,51 s cho lượt gọi đầu. | Chọn đúng tool và danh mục. Sai ngày kết thúc theo quy ước loại trừ. 4,53 s. |
| [2B A4, ảnh giới hạn, KV FP8, GPU 0,72](../results/phase0-2b-a4/result.json) | 1.447 → 7.860 MiB | 8.075 token cho lượt đơn. KV cache 62.416 token. Bốn lượt gần 8K hoàn tất trong 7,41–7,90 s mỗi lượt. | 1/4 trường, đúng tổng tiền. 3,23 s. | Chọn đúng tool và danh mục. Lặp lại lỗi ngày kết thúc. 4,27 s. |
| [4B A1, ảnh giới hạn, KV mặc định, GPU 0,74](../results/phase0-4b-a1/result.json) | 968 → 7.727 MiB | 8.075 token đầu vào. KV cache 10.000 token, 1,22 yêu cầu nếu mỗi yêu cầu dùng đủ 8.192 token. Bốn lượt text ngắn đều hoàn tất. | 3/4 trường. Thiếu 07:30:00 trong ngày giờ. 59,56 s cho lượt gọi đầu. | Chọn đúng tool và danh mục. Sai ngày kết thúc, 2,48 s. |

VRAM nền thay đổi giữa các lượt. Đỉnh toàn GPU gồm desktop, driver và tiến trình khác. Trong cùng A3, vLLM báo 2,27 GiB cho weights và bộ nhớ ngoài Torch, 0,13 GiB đỉnh activation và 2,22 GiB KV cache. Các số của engine và của GPU toàn hệ thống đo phạm vi khác nhau.

A3 và A4 thay đổi tỷ lệ bộ nhớ GPU và kiểu KV cache. Lượt A3 cũng chạy trước A4, nên độ trễ chênh lệch có thể gồm chi phí khởi tạo kernel. Lượt A4 xác minh bốn yêu cầu text gần 8K theo profile đã ghi, dùng gần hết VRAM có thể cấp phát ở đỉnh. Tải hỗn hợp ảnh và text, độ trễ ổn định và cấu hình KV ít VRAM hơn cần đo riêng.

Cả hai model truyền `end=2026-11-30` cho câu hỏi chi tiêu tháng 11, trong khi tool yêu cầu mốc loại trừ `2026-12-01`. Sai lệch có thể bỏ khỏi truy vấn mọi giao dịch ngày 30/11. Hai model đều trả ngày hóa đơn thiếu phần giờ. Baseline này có một ảnh và một kịch bản tool, đủ để ghi lại các lỗi cụ thể trong fixture.

Xem [ADR-001](decisions/ADR-001-model-serving.md) để theo dõi quyết định.
