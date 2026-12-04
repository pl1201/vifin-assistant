# Spike VRAM trên RTX 5060 Laptop

Mục tiêu là xác minh một VLM có thể phục vụ cả ảnh hóa đơn lẫn tool calling trên GPU Windows 8 GB. Fixture là ảnh hóa đơn tổng hợp do harness tạo và một câu hỏi bằng tiếng Việt về khoản chi giả. Spike đo HTTP tới vLLM trên localhost.

## Điều kiện đo

- Windows, Docker Desktop Linux Engine 29.7.2 qua WSL2. Driver host NVIDIA 610.88, 8.151 MiB VRAM báo bởi `nvidia-smi`.
- Image official `vllm/vllm-openai:v0.34.0`, lưu digest của image thực tế. Ghim checkpoint 2B và 4B theo [sổ nguồn](sources.md).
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
docker pull vllm/vllm-openai:v0.34.0
docker run --rm --gpus all --entrypoint nvidia-smi vllm/vllm-openai:v0.34.0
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
python spike/measure.py qwen3-vl-2b-awq verify-2b
python spike/measure.py qwen3-vl-4b-awq verify-4b
```

Dùng ID mới mỗi lần. `--memory-utilization` mặc định là `0.58`. Đo và ghi lại cấu hình nếu thay đổi tỷ lệ dựa trên VRAM trống ngoài model. Mỗi lần chạy lưu `config.yaml` (cú pháp JSON thuộc YAML 1.2), `result.json` và log cục bộ. Chỉ giữ kết quả đã kiểm tra trong Git. Log thô, cache và model nằm ngoài Git. Tất cả yêu cầu gửi đến `127.0.0.1` và container đọc checkpoint từ đĩa.

## Kết quả

Xem [ADR-001](decisions/ADR-001-model-serving.md) để theo dõi kết quả và trạng thái quyết định.
