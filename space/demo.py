"""Glue for the static demo. Runs inside Pyodide in the visitor's browser.

It imports the repository's own modules unchanged: `vifin.rag.search` (date filter, BM25, refusals, citation
guard), `vifin.guard.citations` and `vifin.periods` (the spending question parser). Only the storage differs:
the regulation index comes from `corpus.json` instead of PostgreSQL, and spending totals are summed in Python
over the same synthetic rows instead of SQL. `tests/test_space_demo.py` checks that an index loaded from the
exported JSON returns exactly what the database-loaded index returns.
"""

import json
from datetime import date

from vifin.periods import (
    CATEGORY_LABELS,
    Category,
    QuestionNeedsClarification,
    label_period,
    parse_question,
    today_vietnam,
)
from vifin.rag.search import RegulationIndex

DATE_KEYS = {"valid_from", "valid_to", "effective_from"}
_state: dict = {}


def _dates(row: dict) -> dict:
    return {k: date.fromisoformat(v) if k in DATE_KEYS and v else v for k, v in row.items()}


def index_from(data: dict) -> RegulationIndex:
    """Rebuild the in-memory index that `RegulationIndex.load` would build from the database."""
    return RegulationIndex(
        data["release"],
        {d["doc_key"]: _dates(d) for d in data["documents"]},
        {(p["doc_key"], p["provision_id"]): _dates(p) for p in data["provisions"]},
        [_dates(a) for a in data["amendments"]],
        [_dates(c) for c in data["chunks"]],
    )


def init(corpus_path: str = "corpus.json", transactions_path: str = "transactions.json") -> str:
    with open(corpus_path, encoding="utf-8") as file:
        _state["index"] = index_from(json.load(file))
    with open(transactions_path, encoding="utf-8") as file:
        _state["transactions"] = json.load(file)
    index = _state["index"]
    return json.dumps({"release_id": index.release["id"], "chunks": len(index.chunks),
                       "documents": index.in_force_documents(today_vietnam())}, ensure_ascii=False)


def search_json(query: str, as_of: str) -> str:
    query = query.strip()
    if not 2 <= len(query) <= 300:
        return json.dumps({"error": "Nhập câu hỏi dài từ 2 đến 300 ký tự."}, ensure_ascii=False)
    try:
        on = date.fromisoformat(as_of) if as_of else today_vietnam()
    except ValueError:
        return json.dumps({"error": "Ngày áp dụng cần có dạng YYYY-MM-DD."}, ensure_ascii=False)
    result = _state["index"].search(query, on, k=5)
    for hit in result["hits"]:
        hit.pop("text", None)
    return json.dumps(result, ensure_ascii=False, default=str)


def spending_json(profile: str, question: str) -> str:
    """Same parser and half-open period as the app; the sum runs over the exported synthetic rows."""
    try:
        if not question or len(question) > 240:
            raise QuestionNeedsClarification("Nhập câu hỏi chi tiêu dài tối đa 240 ký tự.")
        period = parse_question(question)
    except QuestionNeedsClarification as error:
        return json.dumps({"error": str(error)}, ensure_ascii=False)
    rows = [
        r for r in _state["transactions"]
        if r["profile"] == profile and period.start <= date.fromisoformat(r["spent_on"]) < period.end
        and (period.category is None or r["category"] == period.category.value)
    ]
    rows.sort(key=lambda r: (r["spent_on"], r["merchant"]), reverse=True)
    label = label_period(period)
    return json.dumps({
        "title": label.title, "range": label.range_text,
        "category": CATEGORY_LABELS[period.category] if period.category else "Mọi danh mục",
        "total_vnd": sum(r["amount_vnd"] for r in rows), "count": len(rows),
        "rows": [r | {"category_label": CATEGORY_LABELS[Category(r["category"])]} for r in rows],
    }, ensure_ascii=False)

