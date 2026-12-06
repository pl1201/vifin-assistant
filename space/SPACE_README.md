---
title: ViFin – tra quy định hóa đơn theo ngày
emoji: 🧾
colorFrom: green
colorTo: gray
sdk: static
app_file: index.html
pinned: false
short_description: Tra quy định hóa đơn Việt Nam theo ngày áp dụng, có trích dẫn
---

# ViFin · bản demo trên trình duyệt

Trang tĩnh chạy chính code Python của [ViFin](https://github.com/pl1201/vifin-assistant) trong trình duyệt bằng Pyodide:
tra quy định hóa đơn, chứng từ theo ngày áp dụng (lọc hiệu lực, BM25, guard trích dẫn, từ chối khi không có căn cứ) và
hỏi chi tiêu trên dữ liệu giả lập.

Khác bản đầy đủ: kho văn bản dựng sẵn và nạp từ JSON thay vì PostgreSQL; tổng chi tiêu cộng bằng Python thay vì SQL;
không có model ngôn ngữ. File được sinh bởi `space/build.py` trong repo; `manifest.json` ghi commit, phiên bản kho và kết quả audit.

Văn bản pháp luật lấy từ Công báo (congbao.chinhphu.vn). Trích dẫn để tham khảo, không phải tư vấn pháp lý.
