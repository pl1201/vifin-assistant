# So sánh ViFin với repo tham chiếu

Repo tham chiếu là [pl1201/card-fraud-platform tại commit 7d98a16](https://github.com/pl1201/card-fraud-platform/tree/7d98a161de54e34230b429293e6a4315e0c8ed3f). GitHub không ghi nhận license cho repo này, nên ViFin chỉ đọc để lấy ý tưởng và không chép code (CLAUDE.md, "Project invariants"). Đọc ngày 05/12/2026.

Trong repo tham chiếu, phần gần ViFin nhất là **Card Support Agents**: agent gọi công cụ để lấy dữ liệu thẻ, kết quả chấm rủi ro và chính sách. ViFin có hai nguồn nghiệp vụ tương ứng: sổ chi tiêu của hồ sơ đang đăng nhập, và kho quy định công khai có phiên bản.

![Ánh xạ ý tưởng](images/comparison.png)

## Năng lực theo từng khối

Trạng thái: ✅ chạy được và có bằng chứng trong repo · 🟡 có một phần · ⬜ chưa làm.

| Khối | Repo tham chiếu | ViFin sau mốc này | Trạng thái |
| --- | --- | --- | --- |
| Dữ liệu nghiệp vụ | Kho giao dịch thẻ, Delta Lake, dbt | Sổ chi tiêu PostgreSQL, SQL có tham số, cách ly theo hồ sơ, lưu lặp có khóa ([phase1.md](phase1.md)) | ✅ |
| Nguồn tri thức | 5 file markdown nội bộ, một phiên bản "mới nhất" | 4 văn bản Công báo có SHA-256 và mốc hiệu lực theo từng Điều; 57 bản ghi sửa đổi ([rag-releases.md](rag-releases.md)) | ✅ |
| Chunk có ID điều khoản | `card_terms#4.2` | `123/2020/NĐ-CP` + `D9.K2.a`, trích dẫn `[Điều 9, Khoản 2, 254/2026/NĐ-CP]` | ✅ |
| Công bố dữ liệu có kiểm | lakeFS Write-Audit-Publish cho export giao dịch | Write-Audit-Publish cho corpus trong PostgreSQL: staged → audit → con trỏ active, có sự kiện | ✅ |
| Kiểm sau khi nạp | `validate_rag`, 7 kiểm | 4 kiểm cấu trúc + 7 tình huống theo ngày; chặn publish khi trượt | ✅ |
| Truy hồi | Dense Qwen3-Embedding qua pgvector | BM25 âm tiết + cụm hai âm tiết, lọc hiệu lực trước khi xếp hạng | 🟡 chưa có dense, RRF, rerank |
| Theo thời gian hiệu lực | Không có; một phiên bản tài liệu | Chọn văn bản theo `as_of`; Điều bị thay toàn bộ hết áp dụng đúng ngày | ✅ |
| Cổng chất lượng khi phát hành | Eval gate Langfuse, rollback khi accuracy < 0,6 | Tình huống phát hành chặn corpus lỗi; rollback corpus có diễn tập | 🟡 chưa có eval agent và cổng cho app |
| Agent và công cụ | A2A, MCP, nhiều agent | F2 chạy bằng luật + SQL; chưa có LangGraph/MCP | ⬜ |
| Hóa đơn | (không có) | Mới có phép đo GPU ở Giai đoạn 0 | ⬜ |
| Quan sát | Prometheus, Grafana, tracing nhiều dịch vụ | Prometheus/Grafana cho API; bộ đếm tìm kiếm theo kết quả và số lần guard trích dẫn bật | 🟡 chưa có trace |
| Vận hành | K8s, Helm, Jenkins, Terraform | Docker Compose một máy, CI GitHub Actions, backup/restore có kiểm. Lab kind + Helm có rollback tự động, CronJob, NetworkPolicy ([ops-kubernetes.md](ops-kubernetes.md)) | ✅ theo quy mô pilot; 🟡 chưa có Terraform, chưa deploy từ CI |
| Chuỗi cung ứng image | cosign + Kyverno chỉ chạy image có chữ ký | Trivy chặn lỗ hổng có bản vá, SBOM CycloneDX, ký cosign trong CI | 🟡 chưa có Kyverno trên cluster |

## Điều ViFin học và điều ViFin làm khác

| Ý tưởng từ repo tham chiếu | Cách ViFin áp dụng | Vì sao khác |
| --- | --- | --- |
| Ghi lên nhánh, kiểm, rồi mới merge vào `main` | Ghi release `staged`, audit bằng chính đường đọc của API, rồi đổi `corpus_pointer` trong một transaction | Corpus nhỏ, một máy. PostgreSQL đã có sẵn nên không cần thêm lakeFS |
| Giữ bản chạy khi bản mới lỗi | Release lỗi để lại `audit_failed` và `publish_blocked`; con trỏ giữ nguyên | Bằng chứng lưu ở [results/phase2-corpus-drill](../results/phase2-corpus-drill/result.json) |
| Chunk theo điều khoản kèm ID | Parser ghi span cho Điều/Khoản/Điểm, bỏ qua số thứ tự trong phần trích dẫn của văn bản sửa đổi | Văn bản pháp luật Việt Nam được sửa đổi bằng cách trích lại nguyên Điều |
| Một phiên bản tài liệu | Mỗi Điều có `valid_from`/`valid_to`; chunk không trộn hiệu lực | Câu hỏi về hóa đơn phụ thuộc ngày: 123/2020 hết hiệu lực từ 01/07/2026 |
| Ngưỡng accuracy cố định | Tách kiểm tra bất biến (phải đúng 100%) khỏi phép đo chất lượng có sai số | SPEC §9: mọi con số chất lượng phải có khoảng tin cậy, đo trên bộ câu đã duyệt |

## Lộ trình còn lại

Bản đồ đầy đủ, vẽ cùng ngôn ngữ hình với sơ đồ của repo tham chiếu: [architecture-map.md](architecture-map.md).

![Lộ trình](images/roadmap.png)

1. **RAG đầy đủ.** Chủ repo viết `StructureChunker.split` và duyệt khoảng 150 câu hỏi. Sau đó thêm BGE-M3 với Qdrant, RRF và rerank, rồi xuất ablation có paired bootstrap.
2. **Hóa đơn → giao dịch.** Worker, bản nháp có revision, màn duyệt, xác nhận một lần.
3. **Trợ lý kết hợp.** LangGraph và MCP gọi `query_transactions` và `search_regulations`; thêm guard số liệu do chủ repo viết.
4. **Cổng phát hành cho app.** Ghim phiên bản app/model/prompt/corpus, chạy eval trước khi phát hành, diễn tập rollback app.
