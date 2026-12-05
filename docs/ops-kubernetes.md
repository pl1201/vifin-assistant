# Ops lab: image có ký và ViFin trên Kubernetes

**Trạng thái:** Ops-1 và Ops-2 chạy được trên máy; số liệu bên dưới lấy từ lần chạy ghi trong [results/ops-k8s-drill/result.json](../results/ops-k8s-drill/result.json) và [results/ops-image/summary.json](../results/ops-image/summary.json).

Docker Compose vẫn là cách chạy chính của ViFin. Lab này chạy **cùng image** trên một cluster kind để học vận hành: chart Helm, probe, rolling update, rollback tự động, Job/CronJob, NetworkPolicy, quét lỗ hổng, SBOM và ký image. Mỗi công cụ gánh một việc thật của ViFin; Spark, Kafka, Kubeflow và Terraform chưa có ở đây (xem [comparison.md](comparison.md)).

![Deployment trên kind](images/ops-kubernetes.png)

## Ops-1 · Image: quét, SBOM, ký

| Bước | Công cụ | Ở đâu |
| --- | --- | --- |
| Build một lần, tag theo commit `sha-<commit>` | Docker | [.github/workflows/image.yml](../.github/workflows/image.yml) |
| Quét lỗ hổng; chặn khi còn HIGH/CRITICAL **đã có bản vá** | Trivy 0.77 | cùng workflow |
| SBOM CycloneDX | Trivy | artifact `image-reports` |
| Đẩy lên GHCR | `GITHUB_TOKEN`, quyền `packages: write` | `ghcr.io/pl1201/vifin-assistant` (private theo repo) |
| Ký image và gắn SBOM làm attestation | cosign 3.1.6, khóa trong secret `COSIGN_PRIVATE_KEY` | cùng workflow |
| Xác minh bằng khóa công khai trong repo | `cosign verify`, `cosign verify-attestation` | [deploy/cosign.pub](../deploy/cosign.pub) |

**Vì sao ký bằng khóa thay vì keyless.** Ký keyless của Sigstore ghi chứng chỉ (tên repo, workflow, commit) lên Rekor, một log công khai. Repo này private, nên ViFin ký bằng cặp khóa và dùng [signing config không có transparency log](../deploy/cosign-signing-config.json). Cái giá: không có bằng chứng thời điểm ký từ bên thứ ba, và người xác minh phải tin khóa công khai trong repo. Khi repo public, chuyển sang keyless là bỏ hai secret và đổi `--key` thành `--certificate-identity`.

**Trước và sau.** Base `python:3.12-slim` (Debian 13.8) mang theo các gói có lỗ hổng đã được Debian vá sau khi base image được build. Hai thay đổi trong [Dockerfile](../Dockerfile): `apt-get upgrade` để lấy các bản vá đó, rồi tách stage build để image chạy không còn công cụ build:

| Image | Tổng lỗ hổng | HIGH | HIGH có bản vá | Mọi mức có bản vá | Trong gói Python/uv | Kích thước | Cổng CI |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Một stage (commit `62df888`) | 247 | 54 | 7 | 54 | 12 | 158 MB | chặn |
| Một stage + `apt-get upgrade` | 205 | 47 | 0 | 12 | 12 | 163 MB | qua |
| Multi-stage: không uv, không pip, có `apt-get upgrade` | 193 | 47 | 0 | 0 | 0 | 142 MB | qua |

Trivy 0.77.0 quét cả ba image ngày 05/12/2026 trên cùng một cơ sở dữ liệu lỗ hổng ([summary.json](../results/ops-image/summary.json)). Không image nào có CRITICAL. Mười hai lỗ hổng gói Python đều nằm trong `pip` của base image và binary `uv` (kèm `rustls`) bị để lại trong image chạy; stage build tách riêng nên image cuối không còn cả hai, và nhỏ hơn 16 MB.

Các HIGH còn lại chưa có bản vá từ Debian; cổng chỉ chặn loại có bản vá, vì loại chưa có bản vá thì đổi image cũng không sửa được. Danh sách đầy đủ nằm trong artifact `trivy.json` của mỗi lần chạy.

### Bật ký trên GitHub (chủ repo làm một lần)

Workflow vẫn build, quét và đẩy image khi chưa có khóa, nhưng ghi cảnh báo "pushed unsigned". Để bật ký, tạo khóa (hoặc dùng khóa đã tạo ở `%USERPROFILE%\.vifin\`) rồi đặt hai secret:

```powershell
cosign generate-key-pair                       # nếu chưa có; hỏi mật khẩu
gh secret set COSIGN_PRIVATE_KEY < cosign.key
gh secret set COSIGN_PASSWORD                   # nhập mật khẩu khi được hỏi
copy cosign.pub deploy\cosign.pub               # chỉ khi tạo khóa mới
```

Khóa riêng không bao giờ vào repo.

## Ops-2 · ViFin trên kind bằng Helm

| Thành phần | Kubernetes | Vì sao như vậy |
| --- | --- | --- |
| PostgreSQL | StatefulSet + PVC, **release Helm riêng** `postgres` | Mỗi lần deploy app không được đụng vào vòng đời database |
| Migration và seed | Job, Helm hook `pre-install,pre-upgrade` | Hook trượt thì release trượt và `--rollback-on-failure` rollback |
| API | Deployment 2 replica, `maxUnavailable: 0` | Pod mới phải Ready rồi pod cũ mới dừng |
| Probe | startup và liveness `/healthz`, readiness `/readyz` (đọc bảng `profiles`) | Pod không nói chuyện được với DB thì không nhận request |
| Edge | nginx-unprivileged, NodePort 30780 → `127.0.0.1:7870` | Dùng đúng [ops/nginx.conf](../ops/nginx.conf) của Compose qua `--set-file`; Service tên `api` để file không phải sửa |
| Kho quy định | **CronJob** 02:30 giờ Việt Nam: fetch → release → audit → publish | Chính là ô "Bộ lập lịch" trên bản đồ kiến trúc |
| Mạng | NetworkPolicy: chặn mọi ingress, chỉ mở edge ← mọi nơi, api ← edge, postgres ← pod có nhãn `vifin.dev/db-client` | Một pod lạ trong namespace không đọc được DB |
| Bảo mật pod | non-root, `readOnlyRootFilesystem`, bỏ mọi capability, seccomp `RuntimeDefault`, không mount token ServiceAccount | Mặc định an toàn |
| Secret | Tạo từ `.env` qua stdin bởi [ops/k8s.py](../ops/k8s.py); API chỉ nhận mật khẩu `vifin_app` | Chart không chứa bí mật |

### Diễn tập ngày 05/12/2026

`python ops/k8s.py drill` trên commit `73459db` (đuôi `-dirty` vì lúc chạy `pyproject.toml` và `uv.lock` có thay đổi chưa commit của lab khác), kind v0.33.0, Kubernetes v1.37.0, Helm v4.3.2. Kết quả: [result.json](../results/ops-k8s-drill/result.json).

**1. Release lỗi.** Upgrade đặt `VIFIN_DATABASE_URL` với mật khẩu sai, như một lần đổi cấu hình hỏng. Pod mới khởi động, qua liveness, nhưng `/readyz` trượt nên không bao giờ Ready:

| Bước | Kết quả |
| --- | --- |
| `helm upgrade --rollback-on-failure --timeout 90s` | thoát mã 1: `context deadline exceeded` |
| Revision lỗi | 7, `failed`: Deployment `api` "Updated: 1/2" |
| Helm tự rollback | revision 8, `Rollback to 6`, sau 96,8 s |
| Giá trị đang chạy sau rollback | trùng giá trị trước release lỗi |
| `/readyz` qua edge, mỗi 250 ms trong lúc release | 381 đạt, 1 trượt |

Pod cũ vẫn phục vụ suốt thời gian release vì `maxUnavailable: 0`: Kubernetes chỉ dừng pod cũ khi pod mới Ready, mà pod mới không bao giờ Ready. Lần chạy trước đó (cùng chart, commit `62df888`) đo 376 đạt, 0 trượt. Lần này có 1 trượt trên 382; bộ đo dùng timeout 2 giây trên một máy đang chạy cả Compose, kind và Trivy, và nguyên nhân chưa được xác định riêng.

**2. NetworkPolicy.** Mỗi dòng là một pod tạm, chạy từ image app, thử mở một kết nối TCP:

| Từ | Tới | Mong đợi | Thực tế |
| --- | --- | --- | --- |
| pod có nhãn `vifin.dev/db-client` | `postgres:5432` | mở | mở |
| pod không nhãn | `postgres:5432` | chặn | chặn |
| pod không nhãn | `api:8000` | chặn | chặn |
| pod không nhãn | `edge:8080` | mở | mở |

Nhãn là thứ được tin: pod nào gắn `vifin.dev/db-client=true` cũng vào được DB. Chặn chuyện đó cần RBAC trên quyền tạo pod, hoặc policy theo ServiceAccount (Kyverno, Ops-3).

**3. Sau diễn tập**, `ops/smoke.py --target k8s --regulations` đạt:
- tổng chi tiêu tháng 11 khớp SQL: 579.000 và 360.000 ₫;
- hai hồ sơ cách ly;
- ba ngày áp dụng trả đúng ba căn cứ, và ngày trước 01/07/2022 bị từ chối.

## Chạy

```powershell
winget install Kubernetes.kind Helm.Helm Sigstore.Cosign AquaSecurity.Trivy
python ops/manage.py init          # .env dùng chung với Compose
python ops/k8s.py up               # cluster, image, secrets, postgres, app, release kho đầu tiên
python ops/k8s.py smoke            # ops/smoke.py qua http://127.0.0.1:7870
python ops/k8s.py drill            # release lỗi bị rollback, kiểm NetworkPolicy, ghi results/
python ops/k8s.py status
python ops/k8s.py down             # xóa cluster
```

## Gotchas

- **Service tên `postgres` đè biến môi trường.** Kubelet tiêm `POSTGRES_PORT=tcp://10.96.x.x:5432` cho mọi pod cùng namespace, và app đọc `POSTGRES_PORT` làm cổng, nên migrate chết với `invalid literal for int()`. Chart đặt `enableServiceLinks: false` cho mọi pod chạy app. Lần dựng đầu trượt đúng ở đây; `--rollback-on-failure` gỡ release sạch sẽ.
- Helm 4 đổi `--atomic` thành `--rollback-on-failure` (cờ cũ vẫn chạy nhưng báo deprecated).
- `winget` chỉ thêm PATH cho shell mới. `ops/k8s.py` tự tìm `kind.exe`, `helm.exe` trong thư mục package của WinGet.
- Pod API khởi động mà DB sai mật khẩu vẫn qua liveness (`/healthz` không chạm DB); chỉ readiness trượt. Đó là chủ ý: Kubernetes không restart vòng lặp, chỉ không đưa traffic vào.
- cosign 3 bỏ `--tlog-upload=false` khi có signing config; cần file signing config không có Rekor.

## Giới hạn

- Một node kind trên một máy: không có HA, PVC dùng local-path; mất cluster là mất dữ liệu trong cluster (Compose có backup/restore-check, cluster chưa có).
- Egress chưa bị giới hạn: CronJob cần tải Công báo, các pod khác cũng ra được Internet.
- Cluster chạy image nạp bằng `kind load`, chưa kéo từ GHCR, nên chưa có bước "chỉ chạy image có chữ ký" (Kyverno). Đó là Ops-3.
- CronJob tạo một release mới mỗi đêm kể cả khi văn bản không đổi.
