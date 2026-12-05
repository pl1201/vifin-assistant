# Thiết kế dữ liệu và cách khóa tập đánh giá

**Giai đoạn 1.** Seed PostgreSQL tạo hai hồ sơ giả An và Bình, với giao dịch từ tháng 7 đến tháng 12 năm 2026. Dữ liệu chi tiêu tháng 11 có giao dịch vào ngày 30/11 và 01/12 để kiểm ranh giới kỳ. Số tiền ăn uống trên fixture là 579.000 ₫ cho An và 360.000 ₫ cho Bình. Những giá trị này dùng làm kỳ vọng kiểm thử F2, không phải dữ liệu đánh giá model. [Runbook Giai đoạn 1](phase1.md)

Chưa nhập dữ liệu ở Giai đoạn 0. Dữ liệu thí nghiệm, ảnh, trọng số và tài liệu gốc đi vào vùng cục bộ được Git bỏ qua. Manifest, script tải được phép, revision, hash và nhãn do chủ repo duyệt là phần phục vụ tái lập. Demo công khai chỉ dùng ảnh và giao dịch tổng hợp.

## Hóa đơn tiếng Việt

| Thuộc tính | Thiết kế |
| --- | --- |
| Spike và demo | Tự tạo ảnh hóa đơn tiếng Việt với cửa hàng, địa chỉ, ngày và số tiền giả. Không thêm tài khoản, mã thẻ, số điện thoại hoặc mã giao dịch thật. Ghi seed, dữ liệu nguồn và cách render. |
| Đối chiếu nghiên cứu | [MC-OCR 2021](https://www.rivf2021-mc-ocr.vietnlp.com/dataset), bốn trường KIE gồm `SELLER`, `SELLER_ADDRESS`, `TIMESTAMP`, `TOTAL_COST`. Tài liệu challenge có thể dùng `ADDRESS`/`TIMESTAMPS` trong CSV mẫu; map theo `label_dict.json` của gói được cấp và lưu bản map. Một số ảnh thiếu hoặc có nhiều dòng cho một trường. |
| Điều kiện MC-OCR | Ban tổ chức cho mục đích nghiên cứu, yêu cầu ký và gửi thỏa thuận đăng ký **trước khi sử dụng bất kỳ dữ liệu nào**. Chỉ chủ repo có thể ký. Không tải qua mirror để bỏ qua điều kiện. Không công bố ảnh, raw OCR hoặc checkpoint học từ ảnh đã hạn chế quyền nếu chưa được bên cấp phép chấp thuận. |
| Chia tập | Giữ split chính thức nếu nhãn được phép sử dụng. Nếu test không có nhãn, chia tập có nhãn 70/15/15 với seed đề xuất 156, nhóm theo hóa đơn gốc/cụm trùng và template/người bán khi có thể. Biến thể mờ, xoay hoặc cắt của một ảnh đi cùng split. Lưu danh sách ID và hash. |
| Đánh giá | So exact match từng trường sau chuẩn hóa và CER cho tên/địa chỉ. Báo cáo riêng trường thiếu, field coverage và accuracy phần tự chấp nhận. Chọn ngưỡng và hiệu chỉnh trên validation rồi khóa trước khi chạy test. Không cho `null` trùng `null` che sai sót trên trường có gold. |

Con số 1.155 ảnh train xuất hiện trong tài liệu của một dự án sử dụng MC-OCR, chưa phải kết quả xác minh gói chính thức. Sau khi đăng ký thành công, đếm số ảnh và đối chiếu số nhãn bằng manifest. Ảnh tổng hợp có thể kiểm baseline và luồng UI nhưng điểm trên ảnh tổng hợp không đại diện cho hóa đơn thực tế.

## Văn bản quy định công khai

Chỉ lấy từ nguồn nhà nước. [Danh mục nguồn khởi đầu](sources.md#văn-bản-pháp-luật) là danh sách cần xác thực lại trước khi lập chỉ mục, chưa phải corpus đang phục vụ. Lưu bản gốc để đối chiếu và bản parse cho truy hồi. Cùng một Điều có lịch sử sửa đổi phải được liên kết giữa các revision thay vì chồng các bản trong index hiện hành.

Khi xây bộ câu hỏi RAG, tạo một cặp câu hỏi cùng nội dung với mốc 30/06/2026 và 01/07/2026 để kiểm tra lựa chọn giữa 123/2020 đã sửa đổi và 254/2026. Thêm một câu riêng về trường hợp chuyển tiếp có bằng chứng tại Điều 44 của 254/2026. Các câu và nhãn Điều/Khoản vẫn cần chủ repo duyệt. [254/2026/NĐ-CP, Điều 43–44](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/7/254-ndcp.signed.pdf#page=46)

| Trường | Mục đích |
| --- | --- |
| `document_number`, `revision_id`, `source_url`, `retrieved_at`, `sha256`, `parser_revision` | Xác minh từng nguồn và tái tạo lại corpus. |
| `issued_on`, `consolidated_on`, `effective_from`, `effective_to`, `effective_scope` | Phân biệt ngày ký, ngày hợp nhất và hiệu lực của từng quy định. Kiểm tra hiệu lực theo Điều, không suy ra từ ngày hợp nhất. |
| `amends`, `amended_by`, `superseded_by`, `verification_status` | Ghi lịch sử, trạng thái một phần và trường hợp chưa rõ. Bản chưa xác minh bị loại khỏi tập đang phục vụ. |
| `chapter`, `section`, `article`, `clause`, `point`, `span_start`, `span_end` | Gắn đoạn truy hồi về Điều/Khoản và đoạn ký tự trong đúng nguồn. |

Khi hai bản hợp nhất/điều khoản mâu thuẫn, giữ cả hai trong staging, xác minh phụ lục và văn bản sửa, rồi mới cho revision đã xác minh vào phạm vi truy vấn. Trích nguồn luôn có `as_of`; có thông tin hợp nhất thì hiển thị ngày hợp nhất. Dùng nguồn gốc đang có hiệu lực khi chưa có bản hợp nhất và đánh dấu rõ loại văn bản.

## Giao dịch và người dùng giả

- Dựng 3–5 hồ sơ giả, khoảng 6 tháng, seed và khoảng ngày nằm trong config. Sinh tiêu dùng hằng tuần/hằng tháng, cửa hàng giả, chi tiêu bằng số nguyên VND và vài tháng không phát sinh ở một danh mục.
- Bao phủ chi, thu, hoàn tiền và chuyển nội bộ. Thống nhất phân tích chi tiêu với convention dấu; việc nạp/rút ví chỉ là loại giao dịch giả và không phát sinh lệnh thanh toán. Nếu đồng tiền khác VND xuất hiện, không tự quy đổi.
- Dữ liệu thời gian dùng `Asia/Ho_Chi_Minh` cho kỳ báo cáo. Lưu thời điểm theo UTC cùng múi giờ gốc; kiểm ranh giới ngày/cuối tháng với khoảng `[start, end)`. Dùng SQL xác định gold độc lập với agent.
- Demo xuất từ hồ sơ tổng hợp và đọc các kết quả có sẵn. Không dùng tài khoản cá nhân của chủ repo hay đồng nghiệp.

## Khóa dữ liệu đánh giá

| Bộ | Cỡ mẫu mục tiêu | Ngăn rò rỉ và định nghĩa đầu ra |
| --- | --- | --- |
| RAG | ~150 câu, ≥30 câu không có đáp án trong kho | Chủ repo duyệt gold theo revision và Điều/Khoản; ghi span khi có thể. Tách các cách hỏi lại cùng một điều khoản, nhóm sự kiện sửa đổi và cùng câu gốc vào một split. Ghi `llm_draft_human_edited` hoặc `human_written`. |
| Chi tiêu | ~60 câu | SQL trên snapshot đã khóa; gold gồm người dùng, kỳ, loại tiền, số và đơn vị. Bao phủ giao giá trị ngày, thông tin mơ hồ và không có giao dịch. |
| Agent | 30–40 kịch bản nhiều lượt | Có ảnh mờ, trường thiếu, câu hỏi kết hợp, từ chối và nội dung ảnh chỉ là dữ liệu. Điểm chấm theo công cụ, tham số, xác nhận đúng và hoàn tất kịch bản. |
| Judge | 100 đáp án người dùng chấm và ≥50 mẫu trích dẫn chấm tay theo spec | Ghi riêng người chấm và model judge. Model sinh câu hỏi không làm judge. Judge khác họ model sinh đáp án. Nếu Cohen’s κ < 0,6, điểm người chấm là kết quả chính. |

Store tabular dữ liệu với `id`, phiên bản nguồn/model, loại nhãn và mức độ truy cập. Báo recall riêng trên câu có đáp án và đo từ chối trên cả hai nhóm. Với metric truy hồi cân theo ngân sách, dùng cùng tokenizer và quy tắc prefix trong các cấu hình. Lưu kết quả theo câu để paired bootstrap 10.000 lần, CI 95% và Holm cho từng họ so sánh định trước. Không chỉnh thời điểm tham chiếu, model, threshold hay prompt dựa trên test đã khóa.
