from datetime import date
from html import escape
from uuid import UUID, uuid4

import gradio as gr
from fastapi import FastAPI, Request
from pydantic import ValidationError

from vifin.periods import (
    CATEGORY_LABELS,
    Category,
    QuestionNeedsClarification,
    SpendingPeriod,
    TransactionDraft,
    label_period,
    month_period,
    parse_question,
    today_vietnam,
    vnd,
)
from vifin.rag.answer import GroundedAnswerer, OpenAICompatibleClient
from vifin.rag.search import CorpusUnavailable, RegulationService
from vifin.store import Profile, Store

DEFAULT_MONTH = "2026-11"
EXAMPLE_QUESTION = "Tháng 11/2026 tôi tiêu bao nhiêu cho ăn uống?"
CATEGORY_CHOICES = [(name, category.value) for category, name in CATEGORY_LABELS.items()]
FILTER_CHOICES = [("Tất cả danh mục", "all"), *CATEGORY_CHOICES]
HEADERS = ["Ngày", "Nơi chi", "Danh mục", "Số tiền"]
PAGE = 10
REGULATION_QUESTION = "Thời điểm lập hóa đơn đối với cung cấp dịch vụ"
REGULATION_DATES = (("01/03/2024", "2024-03-01"), ("01/09/2025", "2025-09-01"), ("01/08/2026", "2026-08-01"))
REASONS = {
    "no_coverage": "Kho chưa có văn bản có hiệu lực ở ngày này.",
    "low_support": "Không có đoạn văn bản đủ khớp với câu hỏi.",
}

CSS = """
body, .gradio-container { background: #f1f6f4 !important; }
.gradio-container {
  max-width: 1200px !important; margin: auto !important; padding: 18px 24px 38px !important;
  color: #19352f !important; font-family: system-ui, sans-serif !important;
}
footer { display: none !important; }
.vifin-nav { align-items: center !important; padding: 0 0 8px; }
.vifin-logo { font-size: 20px; font-weight: 800; letter-spacing: -.045em; color: #153e39; }
.vifin-identity { text-align: right; font-size: 13px; color: #475f59; }
.vifin-hero {
  background: linear-gradient(115deg,#173d37,#21604f); padding: 28px 32px; color: #fff;
  border-radius: 21px; box-shadow: 0 10px 25px #163b3417;
}
.vifin-hero h1 { font-size: clamp(26px,4vw,42px); letter-spacing: -.052em; margin: 0 0 4px;
  color: #fff; line-height: 1.1; font-weight: 770; }
.vifin-hero p { margin:0; color:#d3ebe1; font-size:14px; }
.vifin-panel {
  border: 1px solid #dce7e2 !important; background: #fff !important; border-radius: 16px !important;
  padding: 16px !important; box-shadow: 0 2px 3px #14352c06;
}
.vifin-panel h2 { margin:0; letter-spacing:-.035em; color:#173b32; font-size:19px; }
.summary-cards { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:10px; }
.summary-card { border-radius:12px; background:#f2f8f5; padding:14px 12px; color:#174737; }
.summary-card span { display:block; color:#3d6057; font-size:12px; margin-bottom:4px; }
.summary-card strong { display:block; font-size:clamp(17px,2vw,23px); letter-spacing:-.045em; }
.summary-card small { display:block; font-size:11px; color:#42655a; margin-top:4px; }
.category-row { margin: 11px 0; }
.category-row div { display:flex; justify-content:space-between; gap:10px; font-size:13px; margin-bottom:5px; }
.bar { height:5px; background:#e5efea; border-radius:4px; overflow:hidden; }
.bar i { display:block; background:#438873; height:100%; }
.answer { min-height:125px; background:#eff7f3; border-radius:12px; padding:15px;}
.answer strong { display:block; font-size:24px; letter-spacing:-.04em; color:#174737; margin:3px 0; }
.answer p { margin:0; font-size:13px; color:#416259; }
.muted { color:#4e6860; font-size:13px; margin:0; }
.vifin-status { color:#205e4c; font-weight:650; }
button.primary { background:#17634f !important; color:white !important; }
.vifin-ledger { border:0 !important; border-collapse:collapse; width:100%; table-layout:fixed; font-size:13px; }
.vifin-ledger td, .vifin-ledger th { padding:8px 4px; border:0 !important;
  border-bottom:1px solid #e4ede9 !important;
  overflow-wrap:anywhere; text-align:left; }
.vifin-ledger th { color:#48655d; font-size:11px; }
.vifin-ledger th:first-child { width:24%; }
.vifin-ledger th:nth-child(3) { width:20%; }
.vifin-ledger th:last-child { width:24%; }
.vifin-ledger td:last-child, .vifin-ledger th:last-child { text-align:right; }
.vifin-ledger td:last-child { font-variant-numeric:tabular-nums; font-weight:650; color:#214c3f; }

.reg-release { font-size:12px; color:#3d6057; background:#f2f8f5; border-radius:10px; padding:10px 12px; }
.reg-release b { color:#173b32; }
.reg-docs { display:flex; flex-wrap:wrap; gap:6px; margin:8px 0 0; }
.reg-doc { font-size:12px; border:1px solid #cfe1d9; border-radius:999px; padding:3px 10px; background:#fff; }
.reg-doc.off { color:#7a8f89; border-style:dashed; }
.reg-answer { background:#eff7f3; border-radius:12px; padding:14px 16px; margin:10px 0; font-size:14px;
  line-height:1.55; color:#173b32; }
.reg-answer.refused { background:#fff6e8; color:#6b4a12; }
.reg-badge { display:inline-block; font-size:11px; font-weight:700; border-radius:6px; padding:2px 7px;
  margin-right:6px; background:#17634f; color:#fff; }
.reg-badge.warn { background:#b7791f; }
.reg-badge.model { background:#35577d; }
.reg-quote { margin-top:8px; font-size:13px; color:#416259; }
.reg-hit { border:1px solid #dce7e2; border-radius:12px; padding:12px 14px; margin:8px 0; background:#fff; }
.reg-hit header { display:flex; justify-content:space-between; gap:8px; font-size:13px; }
.reg-hit header b { color:#173b32; }
.reg-hit header span { color:#5b7069; font-size:12px; white-space:nowrap; }
.reg-hit blockquote { margin:8px 0 4px; padding:2px 0 2px 10px; border-left:3px solid #438873;
  color:#2c4a42; font-size:13px; }
.reg-note { font-size:12px; color:#7a4e0e; background:#fff6e8; border-radius:8px; padding:6px 9px; margin-top:6px; }
.reg-meta { font-size:11px; color:#5b7069; margin-top:4px; }
.reg-meta a { color:#17634f; }
.reg-disclaimer { font-size:11px; color:#5b7069; margin-top:8px; }
@media(max-width:640px) {
  .gradio-container { padding:8px !important; }
  .vifin-nav > *, .vifin-panel { min-width:0 !important; }
  .vifin-nav { flex-wrap:nowrap !important; }
  .vifin-identity { font-size:11px; }
  .vifin-overview-grid { flex-direction:column !important; }
  .vifin-overview-grid > * { width:100% !important; flex-basis:auto !important; }
  .vifin-ask-panel { order:-1; }
  .vifin-overview-header { flex-direction:column !important; }
  .vifin-overview-header > * { width:100% !important; flex-basis:auto !important; }
  .vifin-hero { padding:20px; }
  .summary-cards { gap:7px; grid-template-columns:repeat(2,minmax(0,1fr)); }
  .summary-card:first-child { grid-column:1/-1; }
  .summary-card { padding:10px 6px; }
  .vifin-ledger, .vifin-ledger tbody { display:block; font-size:12px; }
  .vifin-ledger thead { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); }
  .vifin-ledger tr { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:2px 8px;
    padding:8px 0; border-bottom:1px solid #dce7e2; }
  .vifin-ledger td { border:0 !important; padding:0 !important; }
  .vifin-ledger td:nth-child(2) { grid-row:1; grid-column:1; font-weight:650; }
  .vifin-ledger td:nth-child(4) { grid-row:1; grid-column:2; white-space:nowrap; }
  .vifin-ledger td:nth-child(1) { grid-row:2; grid-column:1; color:#48655d; }
  .vifin-ledger td:nth-child(3) { grid-row:2; grid-column:2; text-align:right; color:#48655d; }
}
"""


def month_choices() -> list[tuple[str, str]]:
    current = today_vietnam()
    months = {(2026, month) for month in range(7, 13)} | {(current.year, current.month)}
    return [(f"Tháng {month:02}/{year}", f"{year}-{month:02}") for year, month in sorted(months)]


def parse_month(value: str, category: str = "all") -> SpendingPeriod:
    year, month = map(int, value.split("-"))
    return month_period(year, month, Category(category) if category != "all" else None)


def ledger_html(items: list[dict]) -> str:
    if not items:
        return '<p class="muted">Chưa có giao dịch khớp.</p>'
    columns = "".join(f'<th scope="col">{heading}</th>' for heading in HEADERS)
    rows = "".join(
        f'<tr><td>{item["spent_on"]:%d/%m/%Y}</td><td>{escape(item["merchant"])}</td>'
        f'<td>{CATEGORY_LABELS[Category(item["category"])]}</td><td>{vnd(item["amount_vnd"])}</td></tr>'
        for item in items
    )
    return f'<table class="vifin-ledger"><thead><tr>{columns}</tr></thead><tbody>{rows}</tbody></table>'


def dashboard_html(data: dict, period: SpendingPeriod) -> tuple[str, str]:
    breakdown = data["breakdown"]
    label = label_period(period)
    top = vnd(breakdown[0]["amount_vnd"]) if breakdown else "0 ₫"
    top_name = CATEGORY_LABELS[Category(breakdown[0]["category"])] if breakdown else "Chưa có giao dịch"
    cards = (
        '<div class="summary-cards">'
        f'<div class="summary-card"><span>Tổng chi</span><strong>{vnd(data["amount_vnd"])}</strong>'
        f'<small>{label.title}</small></div>'
        f'<div class="summary-card"><span>Giao dịch</span><strong>{data["count"]}</strong>'
        f'<small>{len(breakdown)} danh mục</small></div>'
        f'<div class="summary-card"><span>Chi nhiều nhất</span><strong>{top}</strong>'
        f'<small>{top_name}</small></div></div>'
    )
    bars = []
    for item in breakdown:
        share = 100 * item["amount_vnd"] / data["amount_vnd"]
        name = CATEGORY_LABELS[Category(item["category"])]
        bars.append(
            f'<div class="category-row"><div><span>{name}</span>'
            f'<strong>{vnd(item["amount_vnd"])}</strong></div>'
            f'<div class="bar" aria-hidden="true"><i style="width:{share:.1f}%"></i></div></div>'
        )
    return cards, "".join(bars) or '<p class="muted">Chưa có giao dịch trong kỳ này.</p>'


def release_html(info: dict | None, error: str | None = None) -> str:
    if info is None:
        return f'<div class="reg-release">{escape(error or "Kho quy định chưa sẵn sàng.")}</div>'
    docs = "".join(
        f'<span class="reg-doc">{escape(d["key"])} · {d["valid_from"]} → {d["valid_to"] or "nay"}</span>'
        for d in info["documents"]
    )
    return (
        f'<div class="reg-release">Phiên bản kho <b>{escape(info["release_id"])}</b> · đã kiểm tra · '
        f'{info["counts"]["chunks"]} đoạn, chunker {escape(info["chunker"]["name"])}'
        f'<div class="reg-docs">{docs}</div></div>'
    )


def regulation_html(result: dict) -> str:
    in_force = {d["key"] for d in result["in_force"]}
    status = (
        '<span class="reg-badge">Có căn cứ</span>' if result["status"] == "answered"
        else '<span class="reg-badge warn">Từ chối</span>'
    )
    reason = REASONS.get(result["reason"], "")
    generation = result.get("generation") or {}
    if generation.get("mode") == "generated":
        status += '<span class="reg-badge model">Model diễn đạt · trích dẫn đã kiểm</span>'
    elif generation.get("mode") == "fallback":
        status += '<span class="reg-badge warn">Trích nguyên văn: bản model chưa qua kiểm tra</span>'
    suggestions = ""
    if result.get("suggestions"):
        suggestions = " Văn bản nên đọc: " + ", ".join(escape(s) for s in result["suggestions"]) + "."
    answer_class = "reg-answer" if result["status"] == "answered" else "reg-answer refused"
    parts = [
        f'<div class="{answer_class}" role="status">{status}<b>Ngày áp dụng {result["as_of_label"]}</b> · '
        f'văn bản có hiệu lực: {escape(", ".join(sorted(in_force)) or "không có")}<br>'
        f'{escape(result["answer"])} {escape(reason)}{suggestions}'
        + (f'<div class="reg-quote">Nguyên văn: {escape(result["extractive_answer"])}</div>'
           if result.get("extractive_answer") else "")
        + '</div>'
    ]
    for hit in result["hits"]:
        labels = " ".join(escape(c["label"]) for c in hit["citations"])
        notes = "".join(f'<div class="reg-note">{escape(n["text"])}</div>' for n in hit["notes"])
        amends = "".join(f'<div class="reg-note">{escape(a)}</div>' for a in hit["amends"])
        kind = "Kèm sửa đổi" if hit["companion"] else f'Điểm {hit["score"]:.1f} · khớp {hit["support"]:.0%}'
        parts.append(
            f'<article class="reg-hit"><header><b>{labels}</b><span>{kind}</span></header>'
            f'<blockquote>{escape(hit["quote"])}</blockquote>{amends}{notes}'
            f'<div class="reg-meta">{escape(hit["doc_title"])} · hiệu lực {hit["valid_from"]} → '
            f'{hit["valid_to"] or "nay"} · <a href="{escape(hit["page_url"])}" target="_blank" '
            f'rel="noopener">Công báo</a></div></article>'
        )
    check = result.get("citation_check")
    if check:
        verdict = "mọi trích dẫn nằm trong tập đã truy xuất" if check["ok"] else "có trích dẫn ngoài tập truy xuất"
        parts.append(f'<p class="reg-disclaimer">Kiểm tra trích dẫn: {verdict}.</p>')
    parts.append(f'<p class="reg-disclaimer">{escape(result["disclaimer"])} Phiên bản kho '
                 f'{escape(result["release_id"])}.</p>')
    return "".join(parts)


def mount(app: FastAPI, store: Store, cookie: str) -> FastAPI:
    regulations = RegulationService(store.engine)
    client = OpenAICompatibleClient.from_env()
    answerer = GroundedAnswerer(client) if client else None

    def identify(request: Request) -> str | None:
        profile = store.session_profile(request.cookies.get(cookie))
        return profile.username if profile else None

    def ui_profile(request: gr.Request) -> Profile:
        profile = store.session_profile(request.request.cookies.get(cookie)) if request.request else None
        if profile is None or request.username != profile.username:
            raise gr.Error("Phiên đăng nhập đã hết hạn. Mở lại trang đăng nhập.")
        return profile

    def overview(month: str, request: gr.Request):
        profile = ui_profile(request)
        try:
            period = parse_month(month)
        except (TypeError, ValueError) as error:
            raise gr.Error("Chọn tháng hoặc nhập theo dạng YYYY-MM.") from error
        data = store.spending(profile.id, period)
        cards, bars = dashboard_html(data, period)
        identity = f'<p class="vifin-identity">Hồ sơ của <strong>{escape(profile.display_name)}</strong></p>'
        return identity, cards, bars, ledger_html(data["recent"][:5])

    def ask(question: str, request: gr.Request):
        profile = ui_profile(request)
        try:
            if not question or len(question) > 240:
                raise QuestionNeedsClarification("Nhập câu hỏi chi tiêu dài tối đa 240 ký tự.")
            period = parse_question(question)
        except QuestionNeedsClarification as error:
            return f'<div class="answer" role="status"><p>{escape(str(error))}</p></div>', ""
        data = store.spending(profile.id, period)
        name = CATEGORY_LABELS[period.category] if period.category else "Mọi danh mục"
        label = label_period(period)
        result = (
            f'<div class="answer" role="status"><p>{name} · {label.title}</p>'
            f'<strong>{vnd(data["amount_vnd"])}</strong>'
            f'<p>{data["count"]} giao dịch · {label.range_text}</p></div>'
        )
        return result, ledger_html(data["recent"])

    def release_info(request: gr.Request):
        ui_profile(request)
        try:
            return release_html(regulations.describe())
        except CorpusUnavailable as error:
            return release_html(None, str(error))

    def search_regulations(query: str, as_of: str, request: gr.Request):
        ui_profile(request)
        try:
            if not query or not 2 <= len(query.strip()) <= 300:
                raise ValueError("Nhập câu hỏi dài từ 2 đến 300 ký tự.")
            on = date.fromisoformat(as_of.strip()) if as_of and as_of.strip() else today_vietnam()
        except ValueError as error:
            message = str(error) if str(error).startswith("Nhập") else "Ngày áp dụng cần có dạng YYYY-MM-DD."
            return f'<div class="reg-answer refused" role="status">{escape(message)}</div>'
        try:
            return regulation_html(regulations.answer(query.strip(), on, answerer=answerer))
        except CorpusUnavailable as error:
            return f'<div class="reg-answer refused" role="status">{escape(str(error))}</div>'

    def transaction_page(month: str, category: str, page: int, direction: int, request: gr.Request):
        profile = ui_profile(request)
        try:
            period = parse_month(month, category)
        except (TypeError, ValueError) as error:
            raise gr.Error("Chọn tháng hoặc nhập theo dạng YYYY-MM.") from error
        page = max(0, min(200, int(page) + int(direction)))
        result = store.list_transactions(profile.id, period, page * PAGE, PAGE)
        pages = f"Trang {page + 1}" if result["items"] else "Chưa có giao dịch trong kỳ"
        return (
            ledger_html(result["items"]), page, pages,
            gr.update(interactive=page > 0), gr.update(interactive=result["has_more"] and page < 200),
        )

    def save(spent_on: str, category: str, merchant: str, amount: str, request_id: str, request: gr.Request):
        profile = ui_profile(request)
        try:
            if not amount or not amount.strip().isascii() or not amount.strip().isdecimal():
                raise ValueError("Số tiền cần là số nguyên VND, ví dụ 85000.")
            draft = TransactionDraft(
                spent_on=date.fromisoformat(spent_on), category=category,
                merchant=merchant, amount_vnd=int(amount.strip()),
            )
            row, fresh = store.add_transaction(profile.id, UUID(request_id), draft)
        except ValidationError as error:
            raise gr.Error("Kiểm tra ngày, danh mục, nơi chi và số tiền từ 1 đến 1.000.000.000 VND.") from error
        except (TypeError, ValueError) as error:
            raise gr.Error(str(error) if str(error).startswith(("Số tiền", "Lượt lưu"))
                           else "Ngày phải có dạng YYYY-MM-DD.") from error
        msg = "Đã lưu" if fresh else "Giao dịch đã được lưu trước đó"
        return f'<p class="vifin-status" role="status">{msg} · {vnd(row["amount_vnd"])}</p>', str(uuid4()), "", ""

    with gr.Blocks(title="ViFin Assistant", analytics_enabled=False) as demo:
        with gr.Row(elem_classes="vifin-nav"):
            gr.HTML('<div class="vifin-logo">ViFin Assistant</div>', scale=3)
            identity = gr.HTML(scale=2)
            sign_out = gr.Button("Đăng xuất", size="sm", scale=0)
        gr.HTML(
            '<header class="vifin-hero"><h1>Chi tiêu cá nhân</h1>'
            '<p>Theo dõi chi tiêu và tra giao dịch bằng dữ liệu tổng hợp.</p></header>'
        )
        with gr.Tabs():
            with gr.Tab("Tổng quan"):
                with gr.Row(elem_classes="vifin-overview-grid"):
                    with gr.Column(scale=7, min_width=310, elem_classes="vifin-panel"):
                        with gr.Row(elem_classes="vifin-overview-header"):
                            gr.HTML("<h2>Tổng quan theo tháng</h2>", scale=2)
                            overview_month = gr.Dropdown(
                                month_choices(), value=DEFAULT_MONTH, label="Kỳ tổng quan",
                                allow_custom_value=True, scale=1, min_width=150,
                            )
                        cards = gr.HTML()
                        gr.HTML("<h2>Chi theo danh mục</h2>")
                        bars = gr.HTML()
                        gr.HTML("<h2>Giao dịch gần đây</h2>")
                        recent = gr.HTML()
                    with gr.Column(scale=4, min_width=290, elem_classes=["vifin-panel", "vifin-ask-panel"]):
                        gr.HTML("<h2>Hỏi chi tiêu</h2>")
                        question = gr.Textbox(
                            label="Câu hỏi", value=EXAMPLE_QUESTION, lines=2, elem_id="spending-question"
                        )
                        send = gr.Button("Xem kết quả", variant="primary", elem_id="ask-spending")
                        answer = gr.HTML(
                            '<div class="answer"><p>Kết quả sẽ hiện số tiền, kỳ và giao dịch khớp câu hỏi.</p></div>',
                            elem_id="spending-answer",
                        )
                        answer_rows = gr.HTML()
            with gr.Tab("Giao dịch"):
                with gr.Column(elem_classes="vifin-panel"):
                    with gr.Row():
                        tx_month = gr.Dropdown(
                            month_choices(), value=DEFAULT_MONTH, label="Tháng giao dịch", allow_custom_value=True
                        )
                        tx_category = gr.Dropdown(FILTER_CHOICES, value="all", label="Danh mục lọc")
                        search = gr.Button("Lọc giao dịch", variant="primary")
                    ledger = gr.HTML()
                    page_state = gr.State(0)
                    with gr.Row():
                        previous = gr.Button("Trang trước", interactive=False)
                        page_text = gr.Markdown()
                        next_page = gr.Button("Trang sau", interactive=False)
            with gr.Tab("Tra quy định"):
                with gr.Column(elem_classes="vifin-panel"):
                    gr.HTML("<h2>Tra quy định hóa đơn, chứng từ theo ngày áp dụng</h2>")
                    release_box = gr.HTML(elem_id="regulation-release")
                    with gr.Row():
                        reg_query = gr.Textbox(
                            label="Câu hỏi", value=REGULATION_QUESTION, lines=2, scale=3, elem_id="regulation-query"
                        )
                        reg_date = gr.Textbox(
                            label="Ngày áp dụng", value="2026-08-01", placeholder="YYYY-MM-DD", scale=1,
                            elem_id="regulation-date",
                        )
                    with gr.Row():
                        reg_send = gr.Button("Tra cứu", variant="primary", elem_id="regulation-search")
                        date_buttons = [gr.Button(f"Ngày {label}", size="sm") for label, _ in REGULATION_DATES]
                    reg_result = gr.HTML(
                        '<div class="reg-answer">Chọn ngày áp dụng để xem văn bản nào còn hiệu lực. '
                        'Kết quả dẫn đến Điều, Khoản và phiên bản kho.</div>',
                        elem_id="regulation-result",
                    )
            with gr.Tab("Nhập tay"):
                with gr.Column(elem_classes="vifin-panel"):
                    gr.HTML("<h2>Thêm giao dịch mẫu</h2>")
                    with gr.Row():
                        spent_on = gr.Textbox(label="Ngày chi", value=str(today_vietnam()), placeholder="YYYY-MM-DD")
                        category = gr.Dropdown(CATEGORY_CHOICES, label="Danh mục", value=Category.FOOD.value)
                    with gr.Row():
                        merchant = gr.Textbox(label="Nơi chi", placeholder="Tên cửa hàng giả lập")
                        amount = gr.Textbox(label="Số tiền (VND)", placeholder="85000")
                    request_id = gr.State(lambda: str(uuid4()))
                    commit = gr.Button("Xác nhận lưu", variant="primary")
                    saved = gr.HTML()

        overview_outputs = [identity, cards, bars, recent]
        page_outputs = [ledger, page_state, page_text, previous, next_page]
        zero = gr.State(0)
        minus = gr.State(-1)
        plus = gr.State(1)
        demo.load(overview, overview_month, overview_outputs, queue=False, api_visibility="private")
        overview_month.change(overview, overview_month, overview_outputs, queue=False, api_visibility="private")
        gr.on([send.click, question.submit], ask, question, [answer, answer_rows], queue=False,
              api_visibility="private")
        gr.on(
            [demo.load, search.click, tx_month.change, tx_category.change],
            transaction_page, [tx_month, tx_category, zero, zero], page_outputs, queue=False,
            api_visibility="private",
        )
        previous.click(transaction_page, [tx_month, tx_category, page_state, minus], page_outputs,
                       queue=False, api_visibility="private")
        next_page.click(transaction_page, [tx_month, tx_category, page_state, plus], page_outputs,
                        queue=False, api_visibility="private")
        saved_event = commit.click(
            save, [spent_on, category, merchant, amount, request_id], [saved, request_id, merchant, amount],
            queue=False, api_visibility="private",
        )
        saved_event.success(overview, overview_month, overview_outputs, queue=False, api_visibility="private")
        saved_event.success(transaction_page, [tx_month, tx_category, zero, zero], page_outputs,
                            queue=False, api_visibility="private")
        demo.load(release_info, None, release_box, queue=False, api_visibility="private")
        gr.on([reg_send.click, reg_query.submit], search_regulations, [reg_query, reg_date], reg_result,
              queue=False, api_visibility="private")
        for button, (_, value) in zip(date_buttons, REGULATION_DATES):
            button.click(lambda v=value: v, None, reg_date, queue=False, api_visibility="private").then(
                search_regulations, [reg_query, reg_date], reg_result, queue=False, api_visibility="private"
            )
        sign_out.click(
            js="async () => { const r = await fetch('/auth/logout',{method:'POST'});"
               " if (r.ok) window.location.assign('/'); }",
            api_visibility="private",
        )

    return gr.mount_gradio_app(
        app, demo, path="/app", auth_dependency=identify, css=CSS, footer_links=[], run_history=False,
        theme=gr.themes.Soft(primary_hue="emerald", neutral_hue="slate", font=["system-ui", "sans-serif"]),
        enable_monitoring=False, ssr_mode=False, show_error=False,
        head='<meta name="color-scheme" content="light">',
    )
