# Đánh giá tra quy định: bộ câu hỏi, retrieval và câu trả lời có căn cứ

**Trạng thái (05/12/2026):** pipeline đánh giá chạy được; bộ 154 câu hỏi là **bản nháp chưa duyệt**; khoảng tin cậy chờ `vifin/eval/stats.py` (chủ repo viết); phần sinh câu trả lời đã nối vào app nhưng **chưa đo trên GPU**. Chưa có con số nào trong file này được phép trích làm kết quả.

## Câu trả lời có căn cứ

```
câu hỏi + ngày ──► search: lọc hiệu lực, BM25, luật từ chối ──► từ chối? ──► trả từ chối (không gọi model)
                                                           └─► có căn cứ ──► model viết nháp từ các đoạn
                                                                            ──► guard trích dẫn
                                                                                 ├─ đạt: trả bản model + nguyên văn
                                                                                 └─ trượt: trả trích nguyên văn
```

| Quyết định | Ở đâu | Vì sao |
| --- | --- | --- |
| Model chỉ diễn đạt; truy hồi quyết định được trích gì, `search` quyết định có trả lời hay không | [vifin/rag/answer.py](../vifin/rag/answer.py) | Phase 0 cho thấy cả 2B và 4B chọn đúng tool nhưng tính sai ngày ([ADR-001](decisions/ADR-001-model-serving.md)); model không được quyết định phạm vi |
| Đoạn văn bản nằm trong `<passages>` và được gọi là dữ liệu | prompt `grounded-v1` | Văn bản truy hồi là dữ liệu, không phải lệnh (CLAUDE.md) |
| Mỗi đoạn kèm danh sách nhãn được phép; model phải chép nguyên nhãn | `passage_labels` | Guard so khớp chuỗi; nhãn tự chế sẽ trượt |
| Nháp không có trích dẫn, trích ngoài tập truy hồi, model từ chối, hoặc model lỗi/hết giờ → trả trích nguyên văn | `GroundedAnswerer` | Model hỏng không làm câu trả lời tệ hơn đường trích nguyên văn |
| Guard siết lại: trích **Khoản** thì đúng Khoản đó phải được truy hồi | [vifin/guard/citations.py](../vifin/guard/citations.py) | Trước đây chỉ cần một phần Điều được truy hồi là mọi Khoản của Điều đó đều qua |
| Giải mã tham lam (`temperature 0`, `seed 0`) | `OpenAICompatibleClient` | Lặp lại được khi đánh giá |

Bật bằng `VIFIN_LLM_URL=http://vllm:8000/v1` trong `.env` rồi `docker compose --profile gpu up -d`. Để trống thì app chỉ trích nguyên văn như trước. Mỗi lần sinh được đếm trong metric `vifin_regulation_generations{mode,reason}`. Bản nháp bị loại không bao giờ gửi tới người dùng.

**Guard không chứng minh** đoạn được trích thật sự ủng hộ câu đó; việc này cần mẫu chấm tay và judge ở Giai đoạn 6 (SPEC §9). Con số trong câu trả lời chưa được kiểm; `guard/numeric.py` do chủ repo viết.

## Bộ câu hỏi

[vifin/eval/questions/hoa-don.jsonl](../vifin/eval/questions/hoa-don.jsonl), một câu một dòng; schema trong [vifin/eval/questions.py](../vifin/eval/questions.py).

| Loại | Số câu | Ngày hỏi | Gold |
| --- | ---: | --- | --- |
| `current` | 54 | từ 01/07/2026 | Điều/Khoản của 254/2026 |
| `historical` | 38 | 01/07/2022 – 31/05/2025 | Điều/Khoản của 123/2020, kể cả các Điều sau này bị thay hoặc bãi bỏ |
| `amended` | 24 | 01/06/2025 – 30/06/2026 | khoản sửa đổi của 70/2025, kèm Điều gốc khi chỉ sửa một phần |
| `unchanged_in_amended_period` | 6 | 01/06/2025 – 30/06/2026 | Điều 123/2020 không bị sửa |
| `before_coverage` | 6 | trước 01/07/2022 | phải từ chối `no_coverage` |
| `out_of_scope` | 10 | | lãi suất, bảo hiểm, phạt giao thông, xin lời khuyên đầu tư |
| `not_in_corpus` | 16 | | đúng chủ đề nhưng nằm ở văn bản khác: mức phạt, thuế suất, hoàn thuế |

32/154 câu (20,8%) không có đáp án, đạt mức tối thiểu 20% của SPEC §7.4. Một số câu được hỏi lặp lại ở nhiều ngày, ví dụ thời điểm lập chứng từ khấu trừ thuế (`his-19`, `amd-04`, `cur-33`), để đo việc chọn đúng phiên bản.

**Chia tập.** Trong mỗi loại, 40% câu có hash ID nhỏ nhất vào `dev`, còn lại vào `test`: 61 dev, 93 test. Dev được xem và dùng để chọn cấu hình. Test bị khóa: lệnh chỉ chạy với `--final`, và chỉ khi mọi câu test đã `approved`.

**Nguồn gốc.** Toàn bộ là `llm_draft`, do `claude-opus-5-5` soạn từ nội dung từng Điều. Model này không được làm judge. `python -m vifin.eval validate` xác nhận mọi nhãn gold tồn tại, có hiệu lực vào ngày hỏi và nằm trong ít nhất một chunk. Lệnh này không xác nhận nhãn **đúng nghĩa**; đó là việc của người duyệt.

### Chủ repo duyệt

Với mỗi câu: đọc câu hỏi, mở Điều/Khoản gold trên Công báo, rồi

1. sửa câu hỏi cho giống cách người dùng thật hỏi; câu do LLM soạn sau khi đọc văn bản thường lặp lại từ ngữ của văn bản, làm BM25 dễ hơn thực tế;
2. sửa `gold` nếu thiếu hoặc sai Khoản;
3. đặt `provenance` thành `llm_draft_human_edited`, `status` thành `approved`; câu tự viết thêm dùng `human_written`;
4. chạy `python -m vifin.eval validate`.

Không xem kết quả của câu test trước khi duyệt xong.

## Chạy

```powershell
python -m vifin.rag fetch                                  # bốn file Công báo, kiểm SHA-256
uv run --locked python -m vifin.eval validate
uv run --locked python -m vifin.eval retrieval --split dev --output results/eval-retrieval/dev.json
# phần sinh: cần GPU, bật vLLM trước (cổng 127.0.0.1:8001)
docker compose --profile gpu up -d vllm
uv run --locked python -m vifin.eval generation --split dev --llm-url http://127.0.0.1:8001/v1 --output results/eval-generation/dev.json
# một lần duy nhất, sau khi duyệt hết và chốt cấu hình trên dev
uv run --locked python -m vifin.eval retrieval --split test --final --output results/eval-retrieval/test.json
```

Lệnh dựng release trong bộ nhớ từ `data/raw/legal`; không cần PostgreSQL. Mỗi file kết quả ghi commit, SHA-256 của catalogue, file PDF và file câu hỏi, cỡ mẫu, cờ `reviewed` và `benchmark`.

## Chỉ số

| Phần | Chỉ số | Cách tính |
| --- | --- | --- |
| Retrieval | Recall@5, Recall@10, Hit@5, MRR@10, nDCG@10 | Theo từng provision gold; chunk có provision đó hoặc một provision con thì phủ nó. Xếp hạng bỏ qua luật từ chối để đo riêng bộ xếp hạng ([metrics.py](../vifin/eval/metrics.py)) |
| Ablation | các chỉ số trên cho chunker × độ dài × bigram | `recursive-300-bigrams` (đang phục vụ), `recursive-300-unigrams`, `fixed-300-bigrams`, `recursive-150-bigrams`, `legal-300-bigrams` (bỏ qua tới khi chủ repo viết chunker) |
| Từ chối | từ chối nhầm trên câu có đáp án; từ chối đúng trên câu không đáp án, theo loại | đường phục vụ `search(k=5)` |
| Sinh | tỉ lệ bản nháp qua guard; lý do rơi về nguyên văn; p50/p95 độ trễ; câu trả lời có trích Điều/Khoản gold không, đặt cạnh cùng chỉ số của câu trích nguyên văn | đường phục vụ + `GroundedAnswerer` |

Mọi chỉ số đi kèm `n`. Khoảng tin cậy 95% bootstrap và so sánh cặp lấy từ [vifin/eval/stats.py](../vifin/eval/stats.py); khi file này còn `NotImplementedError`, báo cáo ghi `"ci95": null` cùng lý do, không tự sinh khoảng.

## Lần chạy kiểm tra pipeline (câu nháp, không phải kết quả)

[results/eval-retrieval/dev-draft.json](../results/eval-retrieval/dev-draft.json): 61 câu dev nháp, `reviewed: false`, `benchmark: false`. File giữ để thấy pipeline chạy hết và để so sau khi duyệt; **không trích số liệu trong đó**. Những gì lần chạy này cho biết về hệ thống, không phụ thuộc vào con số chính xác:

- **Tìm ra một lỗi trên đường phục vụ.** Một chunk mang theo dòng tiêu đề "Chương IV …" nằm giữa hai Điều. Khi dòng đó khớp câu hỏi nhất, `search` ném `ValueError` vì không Điều/Khoản nào chứa nó, tức API trả 500. Đã sửa: đoạn trích chỉ được chọn trong phần văn bản thuộc một Điều/Khoản, kèm test hồi quy `test_chapter_heading_between_articles_is_never_quoted`.
- **Ngưỡng `MIN_SUPPORT = 0.5` từ chối nhầm nhiều câu có đáp án** khi câu hỏi diễn đạt khác văn bản. Ngưỡng sẽ được chọn lại trên dev **sau khi** bộ câu hỏi được duyệt, không chọn trên test.
- Recall rất cao trên câu nháp nhiều khả năng do câu hỏi lặp từ ngữ của văn bản (xem bước 1 phần duyệt), chưa phải bằng chứng retrieval tốt.

## Còn thiếu

- Chủ repo duyệt 154 câu; viết `stats.py` và `StructureChunker.split`.
- Chạy phần sinh trên GPU (vLLM, Qwen3-VL-2B AWQ) và ghi `results/eval-generation/dev.json`.
- Dense (BGE-M3), hybrid RRF, reranker; judge khác họ model và kappa với 100 nhãn tay (Giai đoạn 6).
- `guard/numeric.py` cho con số trong câu trả lời.
