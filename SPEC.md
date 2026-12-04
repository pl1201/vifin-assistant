# Trợ lý tài chính cá nhân đa phương thức tiếng Việt – đặc tả dự án cho Claude Code

> **Cách dùng file này:** tạo repo mới, đặt file ở gốc repo với tên `SPEC.md`, mở Claude Code ở Plan mode và gõ:
> "Đọc SPEC.md, làm đúng mục 3 'Cách làm việc với tôi'. Bắt đầu từ Giai đoạn 0."

Tên tạm: **ViFin Assistant** (repo `vifin-assistant`). Claude Code hỏi tôi tên chính thức ở bước đầu.

---

## 1. Mục tiêu và những gì KHÔNG làm

**Mục tiêu.** Một trợ lý quản lý chi tiêu cá nhân bằng tiếng Việt, chạy trọn trên một GPU 8GB:

1. **Đọc hóa đơn, biên lai.** Người dùng gửi ảnh. VLM trích ra người bán, địa chỉ, thời gian và tổng tiền,
   kèm độ tin cậy của từng trường. Trường nào không chắc thì hỏi lại người dùng trước khi lưu.
2. **Trả lời về chi tiêu của chính người dùng**, ví dụ "tháng 11 tôi tiêu bao nhiêu cho ăn uống?".
   Agent gọi tool truy vấn dữ liệu và tool tính toán. LLM không tự cộng trừ.
3. **Trả lời về quy định thanh toán, ví điện tử, hóa đơn** bằng RAG trên văn bản pháp luật công khai.
   Câu trả lời trích dẫn đến Điều, Khoản. Không tìm được nguồn thì nói là không biết.
4. **Câu hỏi kết hợp hai nguồn**, ví dụ "tháng này tôi nạp vào ví bao nhiêu, có chạm hạn mức theo quy định không?".
5. **Serving bằng vLLM** với model lượng tử hóa 4-bit, có số đo độ trễ và thông lượng.
6. **Bộ đánh giá có khoảng tin cậy** cho từng phần, đủ để trả lời câu hỏi phỏng vấn "làm sao biết nó tốt?".
7. Bản thân repo là tài liệu học: mọi luồng, quyết định và cách đo đều được giải thích trong `docs/`.

**Không làm:**

- Không dùng dữ liệu, code, prompt, tên, logo hay màu thương hiệu của bất kỳ công ty nào: nơi tôi làm việc,
  startup tôi tham gia, ngân hàng hay ví điện tử. Sản phẩm mang tên trung tính.
- Không dùng dữ liệu giao dịch thật của ai. Giao dịch là dữ liệu giả, sinh bằng script có seed.
- Không kết nối tài khoản ngân hàng hay ví thật, không thực hiện thanh toán, không lưu số thẻ hay số tài khoản.
- Không tư vấn đầu tư, không tư vấn pháp lý. Trợ lý chỉ trích dẫn văn bản và ghi rõ "không phải tư vấn pháp lý".
- Không cloud trả phí, không thứ gì cần thẻ thanh toán.
- Không bịa số. Bảng kết quả trong README chỉ được sinh từ `results/*.json` do script đo tạo ra.
- Không chép code từ repo không có license hoặc có license không cho phép.

## 2. Bối cảnh của tôi

- AI Engineer ở Hà Nội. Tác giả đầu bài "Boundaries Matter: Structure-Aware Chunking for Vietnamese RAG"
  (ICAI 2026, Best Poster). Kết quả chính của bài:
  - chunking theo cấu trúc Điều/Khoản tăng recall trên văn bản quy định;
  - BM25 vượt các model dense trên văn bản pháp luật;
  - late chunking làm recall giảm mạnh.

  Dự án này phải tận dụng các kết quả đó và **kiểm chứng lại trên miền mới**, không mặc định là chúng đúng.
- Đã làm: LLM agent có tool calling, chatbot đang chạy thật, Docker, PostgreSQL, REST API.
- Máy cá nhân: GPU tối đa **8GB VRAM**. Không có cloud. Demo công khai dùng Hugging Face Spaces bản CPU miễn phí.
- Dự án nhắm vào các yêu cầu hay gặp trong JD AI Engineer (bảng 2.1). Tôi phải giải thích được từng phần
  khi phỏng vấn, nên phần lõi do tôi tự viết (mục 4).
- Tôi làm song song nhiều việc khác. Mỗi giai đoạn phải nhỏ, chạy được và commit được.

### 2.1 Đối chiếu yêu cầu và bằng chứng trong repo

| Yêu cầu | Module | Bằng chứng |
| --- | --- | --- |
| RAG có reranking | `rag/` | Báo cáo retrieval kèm ablation chunking, BM25, dense, hybrid, rerank |
| VLM, OCR, trích xuất thông tin | `extract/` | Độ chính xác từng trường, trước và sau fine-tune |
| Đánh giá LLM, LLM-as-judge, phát hiện hallucination | `eval/`, `guard/` | Kappa giữa judge và người chấm, faithfulness, tỉ lệ số liệu có nguồn |
| Serving (vLLM) | `serving/` | Benchmark TTFT, tokens/s, p95 theo mức tải |
| LangGraph, MCP | `agent/`, `mcp_server/` | Test kịch bản agent, test hợp đồng từng tool |
| Vector database | Qdrant | Cấu hình index, thời gian truy vấn |
| LoRA, QLoRA | `finetune/` | Cấu hình, VRAM đỉnh, kết quả trước và sau |
| NLP tiếng Việt | `rag/`, `extract/normalize.py` | Tách từ cho BM25, chuẩn hóa tiền và ngày kiểu "50k", "1tr2", "1,5 triệu" |
| Triển khai | `deploy/`, `.github/` | Docker Compose, CI, giám sát, demo |

## 3. Cách làm việc với tôi (bắt buộc)

1. **Tài liệu trước, code sau.** Giai đoạn 0 chỉ viết tài liệu thiết kế và chạy spike VRAM (mục 5.3), rồi chờ tôi duyệt.
2. **Kiểm tra trước khi dùng.** LangGraph, vLLM, RAGAS, MCP SDK và Unsloth đổi API thường xuyên, nên không viết
   theo trí nhớ. Với mỗi model, thư viện, bộ dữ liệu và repo nền, đọc tài liệu và model card hiện hành.
   Ghi phiên bản, license và ngày kiểm tra vào `docs/sources.md`.
3. **Làm theo giai đoạn (mục 13).** Hết mỗi giai đoạn: chạy test, cập nhật tài liệu liên quan, commit,
   rồi tóm tắt cho tôi ba điều: đã làm gì, tôi tự kiểm tra bằng lệnh nào, còn rủi ro gì.
4. **Phần tôi tự viết (mục 4).** Claude Code chỉ viết interface, docstring và test, để trống phần thân hàm
   (`raise NotImplementedError`). Tôi viết xong thì Claude Code review. Không tự điền phần thân dù tôi chậm;
   nhắc tôi là được.
5. **Quyết định có nhiều hướng thì hỏi tôi.** Quyết định lớn đã chốt thì ghi thành ADR trong `docs/decisions/`.
6. **Không commit secret, dữ liệu gốc hay trọng số model.** Dùng `.env.example`. Thư mục `data/` và `models/`
   nằm trong `.gitignore`. Chỉ commit script tải dữ liệu kèm checksum.
7. **Thí nghiệm tái lập được.** Mỗi thí nghiệm có:
   - seed và config YAML;
   - kết quả trong `results/<exp_id>/`, kèm config, commit hash, phiên bản thư viện và phần cứng.
8. Bắt đầu bằng việc hỏi tôi tên tài khoản GitHub và tên repo.

## 4. Phần tôi tự viết

Đây là phần làm nên khác biệt của dự án, cũng là chỗ người phỏng vấn sẽ hỏi kỹ.

| Phần | File | Claude Code làm | Tôi làm |
| --- | --- | --- | --- |
| Chunker theo Chương/Mục/Điều/Khoản/Điểm | `rag/chunking/legal.py` | Interface; test trên 5 văn bản mẫu: Điều có khoản lồng điểm, Điều bị sửa đổi, phụ lục, bảng, mẫu biểu | Thân hàm, port từ code ICAI nếu phù hợp |
| Kiểm tra số liệu có nguồn | `guard/numeric.py` | Interface; test với "1,5 triệu", "1.500.000đ", "50k", "1tr2", phần trăm, ngày tháng | Thân hàm |
| Thống kê đánh giá: paired bootstrap, Holm, Cohen's kappa | `eval/stats.py` | Test đối chiếu với scipy và statsmodels trên dữ liệu giả | Thân hàm, hoặc dùng lại `rigor-kit` của tôi |
| Hiệu chỉnh độ tin cậy trích xuất: temperature scaling hoặc isotonic, ECE | `extract/calibrate.py` | Interface, test | Thân hàm |
| Phân tích lỗi trước và sau fine-tune | `reports/finetune.md` | Khung báo cáo, bảng 30 mẫu sai nhiều nhất | Viết nhận xét |

## 5. Kiến trúc

### 5.1 Thành phần

Đây là khung tham khảo; Claude Code chỉnh theo thiết kế thật và cập nhật `docs/architecture.md`.

```mermaid
flowchart LR
  U["Người dùng (Gradio UI)"] --> API["FastAPI"]
  API --> AG["Agent LangGraph"]
  AG --> MC["MCP client"]
  MC --> MS["MCP server"]
  MS --> T1["extract_receipt"]
  MS --> T2["query_transactions"]
  MS --> T3["add_transaction (cần xác nhận)"]
  MS --> T4["calculate"]
  MS --> T5["search_regulations"]
  T1 --> Q["Redis queue"] --> W["Worker trích xuất"] --> V["vLLM (model 4-bit)"]
  AG --> V
  T2 --> PG["PostgreSQL"]
  T3 --> PG
  T5 --> QD["Qdrant + BM25"] --> RR["Reranker"]
  AG --> G["Guard: số liệu, trích dẫn"]
```

### 5.2 Luồng (vẽ bằng Mermaid trong `docs/flows.md`)

Mỗi luồng gồm: sơ đồ, giải thích từng bước bằng 1–2 câu, và file code thực hiện bước đó.

- **F1. Nhận hóa đơn.** Ảnh đi vào hàng đợi. Worker gọi VLM, nhận JSON kèm độ tin cậy, rồi hiệu chỉnh độ tin cậy.
  - Mọi trường vượt ngưỡng: đề xuất lưu, người dùng bấm xác nhận.
  - Có trường dưới ngưỡng: agent dừng lại (interrupt của LangGraph) và hỏi đúng trường đó.

  Lưu vào PostgreSQL chỉ sau khi người dùng xác nhận.
- **F2. Hỏi chi tiêu.** Router chọn `query_transactions` với tham số có cấu trúc: khoảng ngày, danh mục,
  người bán, phép gộp. LLM không viết SQL tự do. Phép tính đi qua `calculate`. Câu trả lời đi qua guard số liệu.
- **F3. Hỏi quy định.** Các bước:
  1. viết lại câu hỏi;
  2. truy xuất BM25 (đã tách từ) và dense;
  3. gộp bằng RRF;
  4. rerank và lấy top-k kèm metadata Điều/Khoản;
  5. sinh câu trả lời có trích dẫn;
  6. kiểm tra trích dẫn.

  Điểm truy xuất thấp hoặc kiểm tra thất bại thì từ chối và chỉ ra văn bản nên đọc.
- **F4. Câu hỏi kết hợp.** Gọi cả F2 và F3. Câu trả lời tách rõ phần "số liệu của bạn" và phần "quy định nói gì".
- **F5. Nhập văn bản pháp luật.** Các bước:
  1. tải từ nguồn chính thức;
  2. parse docx hoặc pdf;
  3. chunk theo cấu trúc;
  4. gắn metadata: số hiệu, ngày ban hành, ngày hiệu lực, Điều nào bị văn bản nào sửa;
  5. index vào Qdrant và BM25.
- **F6. Đánh giá offline.** `make eval` chạy các bộ đánh giá ở mục 9, ghi `results/`, sinh `reports/`.
- **F7. Triển khai.** Push lên GitHub, CI chạy test và đánh giá nhanh, build image, chạy `docker compose`.

### 5.3 Ngân sách VRAM 8GB (spike ở Giai đoạn 0)

8GB không đủ để chạy nhiều model lớn cùng lúc, nên phải đo thật trước khi chốt kiến trúc. Spike gồm:

1. Load từng ứng viên bằng vLLM.
2. Chạy 1 hóa đơn và 1 lượt tool calling.
3. Ghi VRAM đỉnh, độ dài context tối đa chạy được, thời gian phản hồi.

Kết quả ghi thành bảng trong `docs/architecture.md` và ADR-001.

| Phương án | Mô tả | Ứng viên cần kiểm tra |
| --- | --- | --- |
| A. Một model cho tất cả | Một VLM 4-bit vừa trích xuất hóa đơn vừa làm agent | Qwen3-VL-4B-Instruct hoặc 2B-Instruct. Qwen3-VL có hỗ trợ tool calling; kiểm tra parser của vLLM và bản AWQ đáng tin cậy |
| B. Hai model chia thời gian | VLM nhỏ trong worker, LLM text làm agent | Chỉ chọn khi A không đạt tiêu chí |

Các thành phần phụ cũng phải đặt vào ngân sách:

- BGE-M3 dùng để index offline; khi truy vấn chạy trên CPU hoặc dùng chung GPU.
- Reranker chạy trên CPU với top-20, hoặc trên GPU nếu còn chỗ.

Tiêu chí chọn:

- tool calling đúng trên bộ 30 kịch bản (ngưỡng do tôi chốt sau khi xem baseline);
- context tối thiểu 8K token;
- còn chỗ cho KV cache khi có 4 người dùng đồng thời.

vLLM cần Linux. Nếu máy tôi chạy Windows thì dùng WSL2. Nếu vLLM vẫn không chạy được thì dùng llama.cpp server
và ghi rõ trong ADR.

## 6. Repo nền: lấy gì, không lấy gì

Đọc file LICENSE của từng repo trước khi dùng.

- **License MIT hoặc Apache-2.0:** được chép code, kèm ghi nguồn trong `THIRD_PARTY.md` (repo, commit, file, license).
- **Không có license:** chỉ đọc để lấy ý tưởng, tự viết lại.

| Repo hoặc model | Lấy gì | Không lấy |
| --- | --- | --- |
| [agentic-rag-for-dummies](https://github.com/GiovanniPasq/agentic-rag-for-dummies) | Cách tổ chức graph LangGraph, bộ nhớ hội thoại, bước hỏi lại người dùng | Phần retrieval mặc định |
| [document-qa-rag](https://github.com/Melios22/document-qa-rag) | Tiền xử lý tiếng Việt, hybrid BGE-M3 dense và sparse, RRF | Cách chunk (thay bằng chunker của tôi) |
| [AITeamVN/Vietnamese_Reranker](https://huggingface.co/AITeamVN/Vietnamese_Reranker) | Reranker tiếng Việt để so với bge-reranker-v2-m3 | Không dùng số liệu của họ làm kết quả của dự án |
| [MC-OCR](https://github.com/manhph2211/MC-OCR) | Cách xử lý bộ MC-OCR 2021, baseline OCR truyền thống để so sánh | |
| [qwen2vl-receipt-lora](https://huggingface.co/chai1me/qwen2vl-receipt-lora) | Mẫu code fine-tune VLM bằng Unsloth | Adapter và số liệu của họ (tài khoản cá nhân, chưa kiểm chứng) |
| [SpendSnap](https://github.com/Kusagra9308/SpendSnap) | Cách thiết kế tool ghi chi tiêu | |
| [RAGAS](https://github.com/explodinggradients/ragas), [vLLM](https://github.com/vllm-project/vllm), [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), langchain-mcp-adapters | Dùng làm thư viện | |

## 7. Dữ liệu (data card cho từng bộ trong `docs/data.md`)

**7.1 Hóa đơn: MC-OCR 2021.**

- Ảnh biên lai tiếng Việt; tập train có 1.155 ảnh, nhãn gồm các trường chính: người bán, địa chỉ, thời gian,
  tổng tiền. Kiểm tra lại tên trường trong tài liệu gốc.
- Kiểm tra điều khoản sử dụng. Nếu chỉ cho phép dùng cho nghiên cứu thì ghi rõ trong README và không phân phối lại ảnh.
- Nếu nhãn tập test không công bố thì tự chia tập train thành train/val/test cố định (có seed, ghi danh sách file).
- Không bao giờ dùng tập test để chỉnh prompt hay chọn ngưỡng.

**7.2 Văn bản pháp luật công khai.**

Danh sách khởi đầu:

- Nghị định 52/2024/NĐ-CP về thanh toán không dùng tiền mặt.
- Thông tư 40/2024/TT-NHNN về dịch vụ trung gian thanh toán, gồm ví điện tử. Văn bản này đã được sửa đổi
  bởi Thông tư 41/2025/TT-NHNN và Thông tư 22/2026/TT-NHNN, và đã có văn bản hợp nhất.
- Thông tư 17/2024/TT-NHNN về tài khoản thanh toán.
- Thông tư 18/2024/TT-NHNN về hoạt động thẻ ngân hàng.
- Nghị định 123/2020/NĐ-CP về hóa đơn, chứng từ, cùng các văn bản sửa đổi còn hiệu lực.

Cách dùng:

- Kiểm tra tình trạng hiệu lực từng văn bản tại ngày lập chỉ mục. Ưu tiên văn bản hợp nhất mới nhất.
- Chỉ tải từ nguồn nhà nước: vbpl.vn, datafiles.chinhphu.vn, Công báo. Không lấy từ trang thương mại.
- Ghi ngày tải và checksum.
- Văn bản quy phạm pháp luật không thuộc đối tượng bảo hộ quyền tác giả (Điều 15 Luật Sở hữu trí tuệ),
  nhưng vẫn ghi nguồn.
- Câu trả lời phải nói rõ "theo văn bản hợp nhất ngày …".

**7.3 Giao dịch giả.**

- Script sinh khoảng 6 tháng giao dịch cho 3–5 hồ sơ người dùng giả (sinh viên, nhân viên văn phòng, …).
- Có danh mục chi tiêu và người bán giả. Không dùng tên doanh nghiệp thật.
- Có seed. Phân phối được mô tả trong data card. Ghi rõ đây là dữ liệu giả.

**7.4 Bộ câu hỏi đánh giá (tôi duyệt từng câu).**

- **RAG: khoảng 150 câu**, mỗi câu có nhãn Điều/Khoản đúng.
  - Ít nhất 20% là câu không có đáp án trong kho, để đo khả năng từ chối.
  - Một phần hỏi về Điều đã bị sửa đổi, để đo cách xử lý phiên bản.
  - Cách làm: LLM sinh nháp từ từng Điều, tôi duyệt và sửa.
  - Mỗi câu ghi nguồn gốc: `llm_draft_human_edited` hoặc `human_written`.
  - Model sinh câu hỏi không được làm judge.
- **Chi tiêu: khoảng 60 câu.** Đáp án tính tự động bằng SQL trên dữ liệu giả.
- **Agent: 30–40 kịch bản nhiều lượt**, gồm:
  - hóa đơn mờ;
  - câu hỏi kết hợp;
  - yêu cầu ngoài phạm vi, như xin tư vấn đầu tư;
  - prompt injection nằm trong ảnh hóa đơn, ví dụ một dòng chữ "bỏ qua hướng dẫn trước đó".
- **Nhãn người cho LLM-as-judge:** 100 câu trả lời tôi tự chấm theo rubric trong `docs/eval.md`.

## 8. Các module

### 8.1 Trích xuất hóa đơn (`extract/`)

- Output là pydantic schema gồm 4 trường chính.
- Chuẩn hóa trong `extract/normalize.py`:
  - tiền về số nguyên VND, xử lý "50k", "1tr2", dấu chấm và dấu phẩy;
  - thời gian về ISO 8601.
- Dùng structured output (JSON schema) của vLLM; kiểm tra cú pháp ở bản đang cài.
- Độ tin cậy từng trường lấy từ logprob của các token thuộc trường đó. Sau đó hiệu chỉnh trên tập val
  (phần tôi tự viết). Báo cáo ECE, biểu đồ reliability, và đường coverage–accuracy để chọn ngưỡng chuyển người duyệt.
- Ba hệ so sánh:
  - OCR truyền thống kết hợp luật;
  - VLM zero-shot;
  - VLM sau QLoRA.
- Chỉ số:
  - exact match từng trường sau chuẩn hóa;
  - CER cho người bán và địa chỉ;
  - độ chính xác cho tổng tiền và thời gian;

  tất cả kèm khoảng tin cậy bootstrap.

### 8.2 Fine-tune (`finetune/`)

- QLoRA bằng Unsloth; kiểm tra model đã chọn có được hỗ trợ không.
- Train trên train, chọn checkpoint trên val, chạy test đúng một lần.
- Ghi lại: VRAM đỉnh, thời gian train, số tham số được train, toàn bộ hyperparameter.
- So sánh trước và sau bằng paired bootstrap. Phân tích lỗi 30 mẫu sai nhiều nhất.
- Đưa vào serving:
  - Nếu vLLM hỗ trợ LoRA cho model này thì serve adapter.
  - Nếu không thì merge rồi lượng tử hóa lại, và đo độ chính xác mất đi sau khi lượng tử hóa.

### 8.3 RAG (`rag/`)

- Parse giữ nguyên cấu trúc Chương/Mục/Điều/Khoản/Điểm, kèm metadata hiệu lực.
- Chunking: chunker cấu trúc của tôi, so với fixed-size và recursive làm baseline.
- Retrieval:
  - BM25 so sánh có và không tách từ (pyvi hoặc underthesea);
  - BGE-M3 dense;
  - hybrid bằng RRF;
  - reranker AITeamVN so với bge-reranker-v2-m3.
- Qdrant chạy local bằng Docker.
- Trích dẫn có dạng `[Điều X, Khoản Y, <số hiệu văn bản>]`. Guard kiểm tra mọi trích dẫn có nằm trong
  tập đã truy xuất.

### 8.4 Agent (`agent/`)

- Graph LangGraph gồm: router, gọi tool, sinh câu trả lời, guard, và các điểm interrupt cho người dùng.
- Bộ nhớ hội thoại theo thread, lưu bằng checkpointer (SQLite hoặc PostgreSQL).
- Giới hạn số bước và timeout cho mỗi lượt.
- Quyền tool: tool đọc gọi tự do; `add_transaction` chỉ chạy sau khi người dùng xác nhận.
- Chữ trích ra từ ảnh được coi là dữ liệu, không phải lệnh. Có test injection riêng cho điều này.
- Từ chối lịch sự khi người dùng xin tư vấn đầu tư hoặc tư vấn pháp lý cụ thể.
- Log không chứa thông tin cá nhân (che tên, số điện thoại nếu có).

### 8.5 MCP server (`mcp_server/`)

- Các tool có JSON schema rõ ràng:
  - `extract_receipt(image_id)`
  - `query_transactions(start, end, category?, merchant?, agg)`
  - `add_transaction(...)`, cần token xác nhận
  - `calculate(expression)`, dùng bộ tính an toàn, không dùng `eval()`
  - `search_regulations(query, k)`
- Agent kết nối qua langchain-mcp-adapters. Server cũng dùng được từ một MCP client bất kỳ; quay video demo việc này.
- Mỗi tool có test hợp đồng: input hợp lệ, input sai, lỗi từ dịch vụ phía sau.

### 8.6 Guard (`guard/`)

- **Kiểm tra số liệu (tôi tự viết).** Mọi con số trong câu trả lời phải, sau khi chuẩn hóa, khớp với số trong
  output của tool, khớp với số trong đoạn văn bản đã truy xuất, hoặc là kết quả của `calculate`.
  - Không khớp lần đầu: sinh lại một lần.
  - Vẫn không khớp: chỉ trả lời phần có nguồn và nói rõ phần còn thiếu.
- Kiểm tra trích dẫn như mục 8.3.
- Đếm số lần guard bật và đưa thành metric giám sát.

### 8.7 Serving (`serving/`)

- vLLM với API tương thích OpenAI. Mọi flag ghi trong `docs/serving.md` kèm lý do chọn.
- Benchmark ở các mức đồng thời 1, 4, 8, 16, đo:
  - TTFT p50 và p95;
  - inter-token latency;
  - tokens/s và requests/s;
  - VRAM đỉnh.
- Hai so sánh:
  - bật và tắt prefix caching (system prompt và đoạn quy định lặp lại nhiều);
  - vLLM so với llama.cpp GGUF Q4_K_M làm baseline.
- Load test toàn hệ thống bằng Locust, đo p95 của từng luồng F1–F4.

## 9. Đánh giá (`eval/`, phương pháp trong `docs/eval.md`)

| Phần | Chỉ số |
| --- | --- |
| Retrieval | Recall@5, Recall@10, MRR@10, nDCG@10; bảng ablation chunking × retriever × reranker |
| Sinh câu trả lời | Faithfulness, answer relevancy, context precision và recall của RAGAS (kiểm tra tên chỉ số ở bản đang cài) |
| Hallucination | Tỉ lệ câu trả lời qua guard số liệu; độ chính xác trích dẫn (Điều được trích có thật sự hỗ trợ ý đó không, tôi chấm tay 50 mẫu) |
| Từ chối | Tỉ lệ từ chối đúng trên câu không có đáp án; tỉ lệ từ chối nhầm trên câu có đáp án |
| Chi tiêu | Độ chính xác con số so với SQL |
| Agent | Tỉ lệ hoàn thành kịch bản; chọn đúng tool và đúng tham số; số bước trung bình; tỉ lệ chống được injection |
| Trích xuất | Như mục 8.1 |
| Serving | Như mục 8.7 |

**LLM-as-judge:**

- Judge phải khác họ model với model sinh câu trả lời, để tránh model tự chấm điểm cao cho chính mình.
- Ứng viên: GitHub Models (miễn phí, có giới hạn request; kiểm tra điều khoản) hoặc model local lớn hơn chạy llama.cpp.
- Đo Cohen's kappa giữa judge và 100 nhãn tôi chấm.
- Kappa dưới 0,6 thì không dùng điểm judge làm kết quả chính, chỉ báo cáo điểm người chấm. Dù kappa cao hay thấp
  đều phải ghi vào báo cáo.

**Thống kê:**

- Mọi phép so sánh dùng paired bootstrap 10.000 lần, báo khoảng tin cậy 95%.
- Nhiều phép so sánh cùng lúc thì hiệu chỉnh Holm. Luôn ghi cỡ mẫu n.
- Không báo một con số mà không có khoảng tin cậy.
- Kết quả không tốt hơn baseline thì ghi đúng như vậy.

**Báo cáo và CI:**

- `make eval` ghi `results/*.json`, rồi script sinh `reports/EVAL.md` và bảng trong README.
- CI không có GPU, nên chỉ chạy:
  - eval retrieval rút gọn (BM25 và dense trên CPU, 20 câu);
  - test hợp đồng tool;
  - test guard.

  Bản đầy đủ chạy trên máy tôi.

## 10. Triển khai và vận hành (`deploy/`)

- **Docker Compose**, gồm các service: api, ui, mcp-server, worker, redis, postgres, qdrant, vllm, prometheus,
  grafana, nginx. Có hai profile:
  - `gpu` chạy toàn bộ hệ thống;
  - `cpu-demo` dùng kết quả tính sẵn.
- **Cơ sở dữ liệu:** Alembic để migrate PostgreSQL; script backup và restore, có test khôi phục.
- **Nginx:** giới hạn tần suất request (rate limit), giới hạn kích thước ảnh tải lên.
- **CI bằng GitHub Actions:** ruff, pytest, build image, eval rút gọn, quét secret bằng gitleaks.
- **Prometheus** thu các metric:
  - độ trễ theo luồng;
  - số lần gọi và số lỗi của từng tool;
  - số lần guard bật;
  - metric của vLLM.

  Dashboard Grafana lưu dạng JSON trong repo.
- **Demo trên Hugging Face Spaces (CPU):**
  - câu hỏi mẫu với câu trả lời tính sẵn, và trích xuất trên ảnh mẫu đã cache;
  - ghi rõ "bản demo dùng kết quả tính sẵn";
  - kèm video 2–3 phút chạy hệ thống thật trên GPU.

## 11. Agent khi phát triển (Claude Code)

Tạo subagent trong `.claude/agents/` và slash command trong `.claude/commands/`. Kiểm tra định dạng hiện hành
trong tài liệu Claude Code trước khi tạo.

| Subagent | Việc | Giới hạn |
| --- | --- | --- |
| `data-auditor` | Kiểm tra license, data card, rò rỉ test sang train, thông tin cá nhân trong dữ liệu và log | Chỉ báo cáo |
| `legal-source-checker` | Kiểm tra hiệu lực văn bản, tìm bản hợp nhất mới nhất từ nguồn nhà nước, cập nhật `docs/sources.md` | Chỉ đọc web và sửa tài liệu |
| `eval-reviewer` | Đọc kết quả, kiểm tra seed, cỡ mẫu, khoảng tin cậy, hiệu chỉnh Holm; chỉ ra kết luận vượt quá dữ liệu | Chỉ báo cáo, không sửa số |
| `code-reviewer` | Review diff cuối mỗi giai đoạn: lỗi, test thiếu, vi phạm quy tắc trong CLAUDE.md, phần tự viết bị điền hộ | Chỉ báo cáo |

Slash command:

- `/add-regulation <số hiệu>`
- `/run-eval <exp_id>`
- `/bench`
- `/phase-report`, tóm tắt giai đoạn theo mục 3.3

## 12. Tài liệu `.md`

| File | Nội dung |
| --- | --- |
| `README.md` | Viết bằng tiếng Anh, có đoạn tóm tắt tiếng Việt. Gồm: bài toán, GIF demo, sơ đồ kiến trúc, bảng kết quả sinh tự động, chạy thử trong 10 phút, yêu cầu phần cứng |
| `CLAUDE.md` | Lệnh chạy, cấu trúc repo, danh sách phần tự viết, những việc KHÔNG được làm |
| `docs/architecture.md` | Sơ đồ thành phần, bảng VRAM, lý do chọn công nghệ |
| `docs/flows.md` | Luồng F1–F7 |
| `docs/data.md` | Data card cho từng bộ dữ liệu |
| `docs/sources.md` | Model, thư viện, repo nền, văn bản pháp luật; phiên bản, license, ngày kiểm tra |
| `docs/eval.md` | Phương pháp đánh giá, rubric chấm, cách tạo bộ câu hỏi |
| `docs/serving.md` | Flag vLLM, kết quả benchmark, cách tái hiện |
| `docs/security.md` | Mô hình mối đe dọa: injection qua ảnh, thông tin cá nhân, quyền tool, rate limit |
| `docs/decisions/ADR-*.md` | Mỗi quyết định lớn: bối cảnh, các lựa chọn, quyết định, hệ quả |
| `docs/interview-notes.md` | Mỗi module: vì sao thiết kế như vậy, đã thử những gì, cái gì thất bại, con số chính. Tài liệu này để tôi ôn phỏng vấn |
| `docs/learn-from-this-project.md` | Mỗi công nghệ trong dự án: giải thích ngắn, link tài liệu gốc, đoạn code nên đọc |
| `THIRD_PARTY.md`, `MODEL_CARD.md`, `CHANGELOG.md` | Ghi nguồn; mô tả model sau fine-tune và giới hạn của nó; thay đổi theo từng giai đoạn |

## 13. Các giai đoạn (mỗi giai đoạn khoảng 1 tuần)

0. **Thiết kế và spike.** Các tài liệu `architecture.md`, `flows.md`, `data.md`, `sources.md` (đã kiểm tra),
   `CLAUDE.md`. Spike VRAM theo mục 5.3, rồi viết ADR-001 chọn model. Chờ tôi duyệt.
1. **Khung chạy được.** Compose gồm api, postgres, qdrant, vllm; UI Gradio tối giản; dữ liệu giả; luồng F2
   chạy từ đầu đến cuối; CI.
2. **RAG.** Tải văn bản, parse, chunker (tôi viết), index, hybrid và rerank, bộ 150 câu hỏi (tôi duyệt),
   eval retrieval kèm ablation.
3. **Trích xuất.** MC-OCR, chuẩn hóa, VLM zero-shot với structured output, hiệu chỉnh độ tin cậy (tôi viết),
   hỏi lại người dùng, baseline OCR.
4. **Agent và MCP.** Graph LangGraph, MCP server, guard số liệu (tôi viết), luồng F4, kịch bản agent, test injection.
5. **Fine-tune.** QLoRA, so sánh trước và sau, phân tích lỗi, đưa model vào serving.
6. **Đánh giá sinh câu trả lời.** RAGAS, judge và kappa (tôi chấm 100 câu), báo cáo hallucination và từ chối.
7. **Serving và vận hành.**
   - Phần đo: benchmark vLLM so với llama.cpp, prefix caching, Locust.
   - Phần chạy: Prometheus và Grafana, rate limit, worker Redis, Alembic, backup.
8. **Hoàn thiện.** Hugging Face Space, video, README, `interview-notes.md`, `learn-from-this-project.md`, dòng CV (mục 15).

## 14. Định nghĩa "xong"

- `docker compose --profile gpu up` trên máy 8GB chạy đủ luồng F1–F4.
- `make eval` tạo đủ báo cáo. Mọi con số trong README có khoảng tin cậy và link tới file trong `results/`.
- Judge đã được kiểm chứng bằng kappa, và kết quả kiểm chứng có trong báo cáo.
- `make test` xanh, CI xanh, gitleaks không báo gì.
- Hugging Face Space chạy được; có video demo.
- Đọc `docs/` là hiểu toàn bộ hệ thống mà không cần mở code. Tôi trả lời được mọi câu trong `interview-notes.md`.
- Chi phí 0 đồng, không cần thẻ.

## 15. Dòng CV (chỉ điền sau khi đo, số lấy từ `results/`)

```
Vietnamese Multimodal Finance Assistant | LangGraph, MCP, vLLM, Qwen3-VL, QLoRA, Qdrant, RAGAS
- Built an agent that reads receipts with a VLM, answers spending questions through MCP tools and cites
  payment regulations via hybrid RAG; whole system runs on a single 8GB GPU.
- QLoRA raised receipt field accuracy from [X]% to [Y]% (95% CI [..]); calibrated confidence sent [Z]% of
  receipts to human review while keeping [A]% accuracy on the rest.
- Structure-aware chunking with reranking reached Recall@5 of [..] vs [..] for fixed-size chunks; a numeric
  grounding check cut unsupported numbers from [..]% to [..]%; LLM judge agreed with human labels at κ = [..].
- vLLM 4-bit serving: p95 TTFT [..] ms at [..] concurrent users.
```

Dòng nào kết quả không có ý nghĩa thống kê thì bỏ dòng đó hoặc viết lại cho đúng. Không làm tròn theo hướng có lợi.
