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
from vifin.store import Profile, Store

DEFAULT_MONTH = "2026-11"
EXAMPLE_QUESTION = "Tháng 11/2026 tôi tiêu bao nhiêu cho ăn uống?"
CATEGORY_CHOICES = [(name, category.value) for category, name in CATEGORY_LABELS.items()]
FILTER_CHOICES = [("Tất cả danh mục", "all"), *CATEGORY_CHOICES]
HEADERS = ["Ngày", "Nơi chi", "Danh mục", "Số tiền"]
PAGE = 10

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


def mount(app: FastAPI, store: Store, cookie: str) -> FastAPI:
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
