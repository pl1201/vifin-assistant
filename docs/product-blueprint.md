# Thiết kế ViFin Assistant và tiêu chí phát hành

ViFin là trợ lý chi tiêu cá nhân tiếng Việt. Một phiên sử dụng hoàn chỉnh đi từ ảnh hóa đơn đến giao dịch đã xác nhận, rồi từ câu hỏi đến số liệu hoặc Điều/Khoản có thể kiểm tra. Trợ lý hiểu ý định và điều phối. Backend nắm quyền truy cập, tính tiền và ghi dữ liệu. Pilot dùng hồ sơ, giao dịch và ảnh tổng hợp theo [SPEC](../SPEC.md).

## 1. Vai trò hiện tại

Trong [Card Fraud Platform](https://github.com/pl1201/card-fraud-platform/blob/7d98a161de54e34230b429293e6a4315e0c8ed3f/README.md), phần tương ứng gần nhất là nhóm Card Support Agents. Nhóm này đọc dữ liệu và kết quả từ các dịch vụ phía dưới thông qua MCP rồi trả lời cho người dùng. Với ViFin, nguồn nghiệp vụ là sổ chi tiêu của chính hồ sơ đang đăng nhập và kho quy định thanh toán có phiên bản.

Bản cục bộ Giai đoạn 1 ở commit 7857698 đã có dashboard, danh sách giao dịch, nhập tay, hai hồ sơ mẫu và câu hỏi chi tiêu. Ví dụ “Tháng 11/2026 tôi tiêu bao nhiêu cho ăn uống?” đi qua mã xác định kỳ và danh mục rồi PostgreSQL. Hồ sơ An nhận 579.000 ₫ qua sáu giao dịch, gồm ngày 30/11. Hồ sơ Bình nhận 360.000 ₫. Phép thử API đối chiếu độc lập với SQL và kiểm quyền đọc giữa hai hồ sơ. [Bằng chứng Giai đoạn 1](phase1.md)

| Năng lực | Bản đã chạy | Đích phát hành |
| --- | --- | --- |
| Sổ chi tiêu | Xác thực, tổng hợp SQL, lọc và nhập tay. Kiểm lưu lặp theo khóa yêu cầu. | Truy ngược từ số tổng đến giao dịch, hiển thị nguồn nhập tay hoặc hóa đơn và lịch sử xác nhận. |
| Hóa đơn | Benchmark một ảnh tổng hợp trên GPU. Model 4B đúng ba trường và thiếu giờ. | Nhận ảnh, hàng đợi có trạng thái, chuẩn hóa và đánh dấu trường cần sửa, người dùng xác nhận rồi mới ghi. |
| Quy định | Kho hóa đơn, chứng từ có phiên bản: 123/2020, 70/2025, 254/2026 từ Công báo, tra theo ngày áp dụng, trích dẫn Điều/Khoản, Write-Audit-Publish có diễn tập chặn và rollback ([rag-releases.md](rag-releases.md)). Chưa có dense, rerank và bộ câu đã duyệt. | Corpus có phiên bản, lọc theo hiệu lực và dẫn chứng Điều/Khoản; bộ test có câu lịch sử và câu thiếu nguồn. |
| Trợ lý | Câu hỏi chi tiêu đi theo luật nghiệp vụ và SQL. | Thêm tra quy định và câu hỏi kết hợp, điều phối LangGraph/MCP có hợp đồng quyền. |
| Vận hành | Compose, healthcheck, Grafana cho API, bài thử backup/restore, workflow CI và phép đo GPU cục bộ. | Kiểm trước phát hành, báo cáo chất lượng theo phiên bản, benchmark tải trộn và diễn tập rollback có kết quả lưu lại. |

## 2. Chiều sâu cần học từ repo tham chiếu

| Mẫu đã có trong Card Fraud Platform | Cách áp dụng cho ViFin |
| --- | --- |
| Pipeline công bố dữ liệu khi kiểm tra đạt, có lần chặn export lỗi và giữ phiên bản đang chạy. [Write-Audit-Publish](https://github.com/pl1201/card-fraud-platform/blob/7d98a161de54e34230b429293e6a4315e0c8ed3f/docs/data-platform/novel_lakefs_wap.md) | Tạo corpus và index ở staging. Gắn checksum, metadata hiệu lực, parser và dấu vết đến Điều/Khoản. Chỉ đổi phiên bản truy hồi sau khi kiểm nguồn, chỉ mục và câu hỏi mẫu đạt. |
| Pipeline deploy chạy smoke, gate đánh giá prompt và rollback khi chỉ số thấp. Tài liệu lưu cả lần pass và fail. [Eval gate](https://github.com/pl1201/card-fraud-platform/blob/7d98a161de54e34230b429293e6a4315e0c8ed3f/docs/llm-platform/novel_eval_gate.md) · [CI/CD](https://github.com/pl1201/card-fraud-platform/blob/7d98a161de54e34230b429293e6a4315e0c8ed3f/docs/operations/cicd.md) | Ghim phiên bản app, schema, model, prompt, corpus và bộ test. Chặn các lỗi bất biến, đối chiếu chất lượng với baseline đã duyệt, thử bản phát hành trên máy đích. Lưu một lần chặn corpus lỗi và một lần rollback app có smoke sau khôi phục. |
| Bộ test nêu dữ liệu, ranh giới, mutation và tải. Observability gồm metric, log và trace qua nhiều dịch vụ. [Testing](https://github.com/pl1201/card-fraud-platform/blob/7d98a161de54e34230b429293e6a4315e0c8ed3f/docs/operations/testing.md) · [Observability](https://github.com/pl1201/card-fraud-platform/blob/7d98a161de54e34230b429293e6a4315e0c8ed3f/docs/operations/observability.md) | Test ngày cuối tháng, quyền theo hồ sơ, lưu lặp, hóa đơn mờ và điều khoản thay thế. Đo tải theo từng luồng. Theo dấu request qua API, job OCR, retrieval và tool call bằng ID, phiên bản, thời gian và mã kết quả. |

Các ngưỡng từ bài toán fraud và bộ đánh giá agent của repo tham chiếu có ý nghĩa trong phạm vi thí nghiệm của họ. Với ViFin, đặt ngưỡng từ baseline trên dữ liệu ViFin, giữ bài kiểm tra bất biến riêng với các phép đo chất lượng có sai số. Quy mô pilot phù hợp với PostgreSQL, Qdrant, worker và Docker Compose trên một máy.

## 3. Trải nghiệm sản phẩm

| Màn hình | Bố cục và thao tác chính |
| --- | --- |
| **Tổng quan** | Bộ chọn tháng, tổng chi, danh mục và giao dịch gần đây. Bấm một danh mục để mở danh sách đã lọc. Hiện nguồn SQL và kỳ tính tiền trong chi tiết của số tổng. |
| **Hóa đơn** | Danh sách ảnh theo trạng thái chờ, đang xử lý, cần kiểm tra hoặc đã lưu. Màn duyệt chia ảnh và form trên desktop; trên di động ảnh nằm trên form. Người dùng sửa bốn trường, xác nhận và mở ngay giao dịch vừa tạo. |
| **Giao dịch** | Lọc theo tháng, danh mục và loại giao dịch. Một giao dịch cho biết nguồn nhập tay hoặc hóa đơn. Phân biệt khoản chi và khoản chuyển/nạp ví để tránh tính hai lần cùng một dòng tiền. |
| **Trợ lý** | Hộp hỏi chung với ba thao tác gợi ý “Hỏi chi tiêu”, “Tra quy định” và “Đối chiếu”. Câu trả lời mở được danh sách giao dịch làm căn cứ và Điều/Khoản áp dụng. Khi kỳ hoặc phạm vi chưa rõ, hiển thị câu hỏi làm rõ và cho tiếp tục cùng phiên. |
| **Vận hành nội bộ** | Grafana và trang hoặc báo cáo phát hành cho người quản trị. Xem phiên bản đang chạy, tình trạng model, tuổi job, lỗi tool, nguồn corpus, lần backup và kết quả kiểm thử gần nhất. |

Luồng trình diễn chính gồm upload hóa đơn tổng hợp, sửa giờ còn thiếu, xác nhận, rồi hỏi tổng chi và mở giao dịch vừa tạo. Tiếp theo hỏi một quy định theo hai ngày ở hai phía mốc hiệu lực. Với câu hỏi kết hợp, hiển thị số liệu của người dùng cùng điều kiện áp dụng được trích từ nguồn. Chỉ đối chiếu khi hai bên có cùng loại giao dịch, kỳ và đơn vị. Khi căn cứ thiếu thì vẫn có thể trả phần số liệu đã xác minh. [Nguồn và mốc hiệu lực](sources.md#văn-bản-pháp-luật)

## 4. Luồng dữ liệu và trợ lý

```mermaid
flowchart LR
    Web["ViFin web"] --> API["FastAPI và session"]
    API --> Ledger[("PostgreSQL")]
    API --> Job["Job OCR có trạng thái"]
    Job --> Worker["Worker đọc ảnh"]
    Worker --> V["vLLM một engine"]
    Worker --> Draft["Bản nháp cần xác nhận"]
    Draft --> API
    API --> Graph["LangGraph"]
    Graph --> Tools["MCP tools có schema"]
    Tools --> Ledger
    Tools --> RAG["BM25 và Qdrant theo phiên bản"]
    Official["Nguồn nhà nước"] --> Stage["Corpus staging"]
    Stage --> Gate["Kiểm metadata và eval"]
    Gate --> RAG
```

**Dữ liệu giao dịch.** PostgreSQL giữ phiên đăng nhập, giao dịch, job và draft. Worker có retry giới hạn và định danh công việc để phục hồi khi trùng tín hiệu hoặc container khởi động lại. Xác nhận dựa vào phiên bản draft, mã yêu cầu và chủ sở hữu. Người dùng có thể xem lý do một trường cần sửa. Lưu bản đã xác nhận và metadata cần thiết, áp dụng thời hạn cho ảnh tạm.

**Dữ liệu quy định.** Mỗi corpus release có manifest gồm URL gốc, checksum, thời điểm tải, parser, mã Điều/Khoản, khoảng trích dẫn và hiệu lực. Dựng Qdrant collection và BM25 index riêng cho từng phiên bản. Sau khi cả hai sẵn sàng và eval đạt, cập nhật một con trỏ phiên bản active trong PostgreSQL. Mỗi yêu cầu đọc con trỏ một lần và dùng cùng phiên bản cho cả hai nhánh truy hồi, kể cả lúc có publish song song. Phiên bản trước phục vụ rollback.

**Model và công cụ.** Duy trì xử lý SQL của F2. LangGraph định tuyến theo loại câu hỏi, hỏi lại khi thiếu dữ kiện và gọi MCP trong quyền đã cấp. Model có thể đề xuất danh mục hoặc giải thích bằng chứng; phép tính tiền, kỳ truy vấn, chọn bản theo ngày và phân quyền đi qua backend. Tool ghi cần xác nhận. Profile GPU giữ một engine tại một thời điểm, đo OCR cùng tải text trước khi chọn cấu hình cho pilot. [ADR model](decisions/ADR-001-model-serving.md)

## 5. Kiểm tra để được phát hành

| Nhóm | Bằng chứng cần công bố trong repo |
| --- | --- |
| Giao dịch và quyền | Bộ câu hỏi so với SQL, gồm ranh giới ngày và truy cập chéo hồ sơ. Bài thử gửi xác nhận lặp, đổi draft trước xác nhận và kiểm luôn phiên bản đã lưu. |
| OCR | Điểm từng trường, tỷ lệ cần hỏi lại, tỷ lệ sai khi tự chấp nhận và ví dụ lỗi. So baseline OCR với VLM và so trước/sau fine-tune trên split khóa. |
| Retrieval | Khoảng 150 câu theo spec, có câu thiếu nguồn và câu về bản sửa đổi. So fixed-size, recursive và chia theo cấu trúc ở cùng ngân sách token; đo R@5 và R@B2048. Ablation BM25, dense, hybrid và rerank. |
| Trả lời và agent | Bộ 30–40 kịch bản, kiểm đúng tên và tham số tool, số có nguồn, trích dẫn thực sự hỗ trợ trả lời và từ chối phù hợp. Dùng chấm người làm chuẩn kiểm judge theo spec. |
| Hiệu năng và sự cố | Lưu cấu hình và số đo p50/p95, profile đồng thời, VRAM, timeout, lỗi và tuổi job. Diễn tập engine dừng, publish corpus không đạt, rollback release và restore DB rồi chạy lại câu hỏi đã biết. |

CI chạy bài nhỏ nhanh trên CPU. Trên máy đích, benchmark thêm ảnh và text, lưu theo commit và manifest. Chặn release khi bài kiểm tra quyền, tính nhất quán dữ liệu hoặc mốc hiệu lực thất bại. Các ngưỡng OCR, RAG, agent và độ trễ được khóa sau khi có baseline. Báo cáo luôn tách kết quả kiểm thử khỏi mục tiêu dự kiến.

## 6. Trình tự thực hiện

1. **RAG có phiên bản.** Dựng pipeline staging và corpus manifest trước. Chủ repo viết chunker Điều/Khoản, duyệt các câu và nhãn. Xuất một báo cáo ablation liên kết lại cấu hình và dữ liệu.
2. **Hóa đơn tới giao dịch.** Nối worker, draft, màn duyệt và xác nhận. Đo riêng lỗi theo trường. Phần hiệu chỉnh độ tin cậy do chủ repo viết.
3. **Trợ lý kết hợp.** Đưa các hàm đọc vào MCP, dùng LangGraph cho câu hỏi kết hợp và hỏi lại. Gắn guard số liệu của chủ repo. Hoàn thiện React/Vite dùng API đã ổn định.
4. **Kiểm thử release và tải.** Hoàn thành bộ thống kê, model/prompt/corpus manifest, biểu đồ và diễn tập lỗi. Các phép thống kê và phân tích lỗi fine-tune theo phần chủ repo thực hiện trong spec.
5. **Bản giới thiệu.** Chạy pilot thật bằng Compose trên RTX 5060. Dùng Hugging Face Static Space cho tình huống tổng hợp tính sẵn, video ngắn và liên kết kết quả. README cần dẫn tới lệnh chạy, sơ đồ, benchmark, runbook và bằng chứng lần rollback.

Mốc corpus nhỏ có cặp văn bản trước/sau thay thế và bài thử truy đúng theo ngày đã xong ngày 05/12/2026 ([rag-releases.md](rag-releases.md), [so sánh với repo tham chiếu](comparison.md)). Mốc kế tiếp là chunker Điều/Khoản của chủ repo cùng bộ câu đã duyệt, rồi đến luồng hóa đơn và trợ lý kết hợp.
