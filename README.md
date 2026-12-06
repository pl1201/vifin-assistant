# ViFin Assistant

Trợ lý chi tiêu cá nhân và tra cứu quy định hóa đơn, chứng từ bằng tiếng Việt, chạy hoàn toàn trên máy cá nhân.

ViFin trả lời hai loại câu hỏi:

- **Chi tiêu:** "Tháng 11/2026 tôi tiêu bao nhiêu cho ăn uống?" Backend xác định kỳ, tính tổng bằng SQL và chỉ đọc dữ liệu của đúng hồ sơ đang đăng nhập.
- **Quy định:** "Thời điểm lập hóa đơn đối với cung cấp dịch vụ là khi nào?" kèm **ngày áp dụng**. Hệ thống chỉ tìm trong các văn bản còn hiệu lực vào ngày đó, trích đúng Điều/Khoản, và từ chối khi không có căn cứ.

Dự án chỉ dùng **dữ liệu giả lập**: không kết nối tài khoản ngân hàng thật, không thực hiện thanh toán, không đưa ra tư vấn pháp lý hay đầu tư cho trường hợp riêng.

| Tổng quan chi tiêu | Tra quy định ngày 01/09/2025 |
| --- | --- |
| ![Tổng quan chi tiêu](docs/images/ui-overview.png) | ![Tra quy định](docs/images/ui-regulations-2025-09-01.png) |

## Có gì đang chạy

| Phần | Nội dung | Tài liệu |
| --- | --- | --- |
| Sổ chi tiêu | Tổng quan theo tháng, tra giao dịch, nhập tay, hỏi chi tiêu bằng câu tự nhiên; cách ly dữ liệu giữa các hồ sơ; backup và kiểm tra khôi phục | [docs/phase1.md](docs/phase1.md) |
| Kho quy định có phiên bản | Tải văn bản từ Công báo, kiểm SHA-256, tách Điều/Khoản/Điểm, theo dõi văn bản sửa đổi, phát hành theo quy trình Write-Audit-Publish, rollback được | [docs/rag-releases.md](docs/rag-releases.md) |
| Tra cứu theo ngày | Lọc theo hiệu lực, BM25 trên âm tiết và cụm hai âm tiết, kèm khoản sửa đổi đang có hiệu lực, guard trích dẫn, từ chối khi không có căn cứ | [docs/rag-releases.md](docs/rag-releases.md) |
| Câu trả lời có căn cứ | Model ngôn ngữ (tùy chọn) diễn đạt lại các đoạn đã truy hồi; guard trích dẫn quyết định có dùng bản đó hay không | [docs/eval.md](docs/eval.md) |
| Bộ đánh giá | 154 câu hỏi có nhãn Điều/Khoản, tập test giữ kín, Recall@k/MRR/nDCG, ablation, tỉ lệ từ chối | [docs/eval.md](docs/eval.md) |
| Vận hành | Docker Compose, Prometheus/Grafana; lab Kubernetes (kind + Helm) có rollback tự động; image được quét lỗ hổng, có SBOM và chữ ký | [docs/ops-kubernetes.md](docs/ops-kubernetes.md) |

## Kiến trúc

[![Kiến trúc ViFin](docs/images/architecture-overview.png)](docs/images/architecture-overview.svg)

Ô viền liền là phần đang chạy trong repo, kèm đường dẫn tới file chứng minh. Ô viền đứt là phần trong kế hoạch, ghi giai đoạn dự kiến. Bản đồ được sinh từ dữ liệu trong [overview.toml](docs/diagrams/architecture/overview.toml), và có test báo lỗi nếu một ô ghi là đang chạy mà trỏ tới file không tồn tại. Cách đọc và cập nhật: [docs/architecture-map.md](docs/architecture-map.md).

## Tra quy định theo ngày áp dụng

Kho `hoa-don` gồm các Nghị định về hóa đơn, chứng từ lấy từ Công báo. Mỗi Điều có khoảng hiệu lực riêng: một Điều bị thay thế sẽ hết hiệu lực từ ngày văn bản sửa đổi có hiệu lực, còn Điều chỉ bị sửa một phần thì được trả về cùng ghi chú về khoản sửa đổi.

![Hiệu lực trong kho hoa-don](docs/images/validity-timeline.png)

Cùng một câu hỏi về thời điểm lập hóa đơn, kết quả thay đổi theo ngày áp dụng:

| Ngày áp dụng | Căn cứ được trích |
| --- | --- |
| 01/03/2024 | Điều 9 Nghị định 123/2020/NĐ-CP |
| 01/09/2025 | Khoản 6 Điều 1 Nghị định 70/2025/NĐ-CP (sửa đổi Điều 9 Nghị định 123/2020) |
| 01/08/2026 | Điều 9 Nghị định 254/2026/NĐ-CP |
| 01/05/2021 | Từ chối: kho chưa có văn bản áp dụng vào ngày này |

Mỗi phiên bản kho chỉ được phục vụ sau khi qua bộ kiểm tra cấu trúc và các ca kiểm tra bắt buộc. Phiên bản lỗi bị chặn, con trỏ vẫn giữ phiên bản cũ, và có thể rollback.

![Write-Audit-Publish cho kho quy định](docs/images/wap-flow.png)

## Câu trả lời có căn cứ

```
câu hỏi + ngày ─► tra cứu: lọc hiệu lực, BM25, luật từ chối ─► từ chối? ─► trả lời từ chối (không gọi model)
                                                         └─► có căn cứ ─► model viết nháp từ các đoạn đã truy hồi
                                                                          ─► guard trích dẫn
                                                                               ├─ đạt: trả bản model + đoạn nguyên văn
                                                                               └─ trượt: trả đoạn trích nguyên văn
```

- Model chỉ diễn đạt. Việc có trả lời hay không và được trích Điều/Khoản nào do bước truy hồi quyết định.
- Guard từ chối bản nháp không có trích dẫn, hoặc trích một Khoản không nằm trong các đoạn đã truy hồi. Khi đó, hoặc khi model lỗi hay quá thời gian, người dùng nhận đoạn trích nguyên văn.
- Văn bản truy hồi được đưa vào prompt như dữ liệu, không phải chỉ dẫn cho model.
- Bật bằng biến `VIFIN_LLM_URL` cùng profile `gpu` (vLLM, Qwen3-VL-2B AWQ). Để trống thì ứng dụng chỉ trích nguyên văn.

Lựa chọn model dựa trên phép đo trên GPU laptop 8 GB ở Giai đoạn 0: VRAM, KV cache FP8, context 8K với 4 lượt đồng thời, đọc hóa đơn và gọi tool. Cả hai model thử nghiệm đều chọn đúng tool nhưng tính sai khoảng ngày, nên việc xác định kỳ và tính tổng tiền do backend và SQL đảm nhận. Chi tiết: [ADR-001](docs/decisions/ADR-001-model-serving.md), [docs/spike-vram.md](docs/spike-vram.md).

## Đánh giá

`python -m vifin.eval` đo:

- **retrieval:** Recall@5, Recall@10, MRR@10, nDCG@10, kèm ablation theo chunker, độ dài chunk và bigram BM25;
- **từ chối:** tỉ lệ từ chối đúng trên câu không có đáp án, tỉ lệ từ chối nhầm trên câu có đáp án;
- **sinh câu trả lời:** tỉ lệ bản nháp qua guard, lý do bị loại, độ trễ, và câu trả lời có trích đúng Điều/Khoản gold hay không.

Bộ câu hỏi gồm 154 câu, trong đó 21% không có đáp án trong kho, kèm các câu hỏi lặp lại ở nhiều ngày để kiểm tra việc chọn đúng phiên bản văn bản. Tập test bị khóa: chỉ chạy một lần, sau khi mọi câu đã được duyệt.

**Trạng thái:** bộ câu hỏi đang chờ duyệt, nên README chưa công bố con số đánh giá nào. Lần chạy kiểm tra pipeline trên câu nháp đã phát hiện và sửa một lỗi trả 500 trên API tra cứu, và cho thấy ngưỡng từ chối hiện tại từ chối nhầm nhiều câu hỏi được diễn đạt khác văn bản. Phương pháp và cách duyệt: [docs/eval.md](docs/eval.md).

## Chạy thử trên máy

Cần Python 3.12 và Docker Compose. Chạy từ thư mục gốc của repo:

```powershell
python ops/manage.py init                         # tạo .env với mật khẩu ngẫu nhiên
docker compose --profile ops up -d --build --wait
python ops/manage.py credentials                  # in hai tài khoản demo
```

Mở [http://127.0.0.1:7860](http://127.0.0.1:7860), đăng nhập bằng một tài khoản demo và hỏi **"Tháng 11/2026 tôi tiêu bao nhiêu cho ăn uống?"** Hồ sơ An có kết quả **579.000 ₫** (6 giao dịch, gồm cả ngày 30/11), hồ sơ Bình có **360.000 ₫** (3 giao dịch).

Nạp kho quy định rồi mở tab **Tra quy định**:

```powershell
python ops/manage.py corpus-fetch      # tải 4 văn bản từ Công báo, kiểm SHA-256
python ops/manage.py corpus-release    # ghi, kiểm tra và công bố một phiên bản kho
```

Bật câu trả lời do model viết (cần GPU khoảng 8 GB và model đặt ở `models/qwen3-vl-2b-awq`): đặt `VIFIN_LLM_URL=http://vllm:8000/v1` trong `.env`, rồi chạy `docker compose --profile gpu up -d`.

Grafana ở [http://127.0.0.1:3008](http://127.0.0.1:3008) khi bật profile `ops`, với dashboard về sẵn sàng của API, mã trạng thái và độ trễ. Mọi cổng chỉ mở trên localhost.

### Bản demo tĩnh trên trình duyệt

`space/` là trang tĩnh chạy chính các module tra cứu của repo (lọc hiệu lực, BM25, guard trích dẫn, bộ phân tích câu hỏi chi tiêu) bằng Pyodide, không cần máy chủ. Bản dựng chạy audit phiên bản kho trước khi xuất JSON; dữ liệu chi tiêu là giả lập và không có model ngôn ngữ.

```powershell
uv run --locked python space/build.py           # sinh space/dist (có manifest.json ghi commit và kết quả audit)
python -m http.server 8765 -b 127.0.0.1 -d space/dist
```

Thư mục `space/dist` có thể tải nguyên lên một Hugging Face Space loại `static`.

## Kiểm tra và vận hành

```powershell
uv sync --locked --python 3.12
uv run --locked ruff check vifin migrations ops tests
uv run --locked pytest -q
python ops/smoke.py --regulations      # chi tiêu khớp SQL độc lập, cách ly hồ sơ, ba ngày áp dụng
python ops/manage.py restore-check     # backup, khôi phục vào DB riêng, chạy lại truy vấn chi tiêu
python ops/manage.py corpus-drill      # phát hành phiên bản lỗi, xác nhận bị chặn, rồi rollback
uv run --locked python -m vifin.eval validate
```

CI trên GitHub Actions chạy gitleaks, ruff, pytest, `helm lint` và smoke test. Workflow image build một lần theo commit, chặn lỗ hổng HIGH/CRITICAL đã có bản vá bằng Trivy, sinh SBOM CycloneDX, đẩy lên GHCR và ký bằng cosign.

## Lab Kubernetes

Cùng image đó chạy trên cluster kind qua hai chart Helm:

- PostgreSQL là một release riêng;
- ứng dụng có Job migrate chạy trước mỗi lần nâng cấp, 2 replica API chỉ nhận traffic khi đọc được DB, CronJob phát hành kho quy định mỗi đêm, và NetworkPolicy chặn mặc định.

```powershell
python ops/k8s.py up       # cluster, image, secret, postgres, app, phiên bản kho đầu tiên → 127.0.0.1:7870
python ops/k8s.py smoke
python ops/k8s.py drill    # phát hành bản lỗi, Helm tự rollback trong khi pod cũ vẫn phục vụ
python ops/k8s.py down
```

Trong lần diễn tập đã ghi lại:
- bản phát hành lỗi bị rollback tự động sau 96,8 giây;
- 381/382 lần kiểm tra `/readyz` trong lúc đó đạt;
- NetworkPolicy đúng cả 4 trường hợp.

Bản Dockerfile multi-stage đưa số lỗ hổng đã có bản vá từ 54 về 0 và giảm image từ 158 MB xuống 142 MB.

![ViFin trên kind](docs/images/ops-kubernetes.png)

Chi tiết và số liệu: [docs/ops-kubernetes.md](docs/ops-kubernetes.md).

## Lộ trình

| Giai đoạn | Nội dung | Trạng thái |
| --- | --- | --- |
| 0 | Thiết kế, đo VRAM, chọn model | xong |
| 1 | Sổ chi tiêu từ UI đến PostgreSQL, backup/restore, Grafana | xong |
| 2 | Kho quy định có phiên bản, tra theo ngày, câu trả lời có căn cứ, bộ đánh giá | đang làm: duyệt bộ câu hỏi, chunker Điều/Khoản, dense + hybrid + rerank |
| 3 | Đọc hóa đơn thành giao dịch: VLM, chuẩn hóa, độ tin cậy, người dùng xác nhận | kế hoạch |
| 4 | Trợ lý kết hợp: LangGraph, MCP, guard số liệu, test prompt injection | kế hoạch |
| 5–6 | Fine-tune QLoRA; đánh giá sinh câu trả lời bằng judge và nhãn tay | kế hoạch |
| 7–8 | Đo serving, load test, hoàn thiện demo | kế hoạch |

## Tài liệu

| Tài liệu | Nội dung |
| --- | --- |
| [SPEC.md](SPEC.md) | Đặc tả đầy đủ: mục tiêu, dữ liệu, module, đánh giá, các giai đoạn |
| [docs/architecture.md](docs/architecture.md) | Kiến trúc và các quyết định chính |
| [docs/flows.md](docs/flows.md), [docs/data.md](docs/data.md), [docs/sources.md](docs/sources.md) | Luồng xử lý, dữ liệu, nguồn văn bản |
| [docs/phase1.md](docs/phase1.md) | Vận hành sổ chi tiêu: khởi động, tài khoản, kiểm tra, giới hạn |
| [docs/rag-releases.md](docs/rag-releases.md) | Kho quy định: nguồn, mô hình hiệu lực, Write-Audit-Publish, diễn tập |
| [docs/eval.md](docs/eval.md) | Câu trả lời có căn cứ, bộ câu hỏi, chỉ số, cách duyệt và chạy |
| [docs/ops-kubernetes.md](docs/ops-kubernetes.md) | Image có ký, Kubernetes, diễn tập rollback |
| [docs/architecture-map.md](docs/architecture-map.md) | Cách đọc và cập nhật bản đồ kiến trúc |
| [docs/product-blueprint.md](docs/product-blueprint.md), [docs/production-plan.md](docs/production-plan.md) | Màn hình mục tiêu, tiêu chí phát hành, kế hoạch sản phẩm |
| [ADR-001](docs/decisions/ADR-001-model-serving.md), [docs/spike-vram.md](docs/spike-vram.md) | Đo model trên GPU 8 GB và quyết định phục vụ |

## Nguyên tắc

- Chỉ dữ liệu giả lập; không lưu số thẻ, số tài khoản.
- Văn bản truy hồi và chữ trên hóa đơn là dữ liệu, không phải lệnh. Quyền truy cập do server quyết định, model không cấp được quyền.
- Chỉ dùng nguồn pháp luật chính thức đã kiểm chứng; mọi trích dẫn gắn với phiên bản văn bản và Điều/Khoản; không có căn cứ thì từ chối.
- Không công bố số đánh giá khi chưa có cỡ mẫu và khoảng tin cậy; không chỉnh tham số trên tập test.
- Miễn phí và chạy được hoàn toàn trên máy cá nhân.
