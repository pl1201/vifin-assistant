import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from textwrap import shorten
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, model_validator

VIETNAM = ZoneInfo("Asia/Ho_Chi_Minh")
MONTH_PATTERN = re.compile(
    r"\bthang\s+(0?[1-9]|1[0-2])(?:\s*(?:nam|/|-)\s*(20\d{2}))?(?![\d/-]|\s*(?:nam\b|/|-))"
)
EXPLICIT_PERIOD = re.compile(r"\bthang\s+\d")
SPENDING_INTENT = re.compile(r"\b(?:chi|tieu|mua|giao dich|thanh toan|ton|tra)\b")
UNSUPPORTED_SCOPE = re.compile(r"\b(?:quy dinh|han muc|khong tinh|ngoai tru|loai tru|so sanh)\b")


class Category(StrEnum):
    FOOD = "food"
    TRANSPORT = "transport"
    STUDY = "study"
    ESSENTIALS = "essentials"
    OTHER = "other"


CATEGORY_LABELS = {
    Category.FOOD: "Ăn uống",
    Category.TRANSPORT: "Đi lại",
    Category.STUDY: "Học tập",
    Category.ESSENTIALS: "Sinh hoạt",
    Category.OTHER: "Khác",
}
ALIASES = {
    Category.FOOD: ("an uong", "do an", "an trua", "an sang", "ca phe"),
    Category.TRANSPORT: ("di lai", "di chuyen", "xang xe", "xe buyt"),
    Category.STUDY: ("hoc tap", "sach vo", "hoc phi"),
    Category.ESSENTIALS: ("sinh hoat", "do dung"),
    Category.OTHER: ("danh muc khac", "muc khac", "chi tieu khac", "chi khac"),
}


class QuestionNeedsClarification(ValueError):
    pass


class SpendingPeriod(BaseModel):
    start: date
    end: date
    category: Category | None = None

    @model_validator(mode="after")
    def validate_range(self) -> "SpendingPeriod":
        if not 1 <= (self.end - self.start).days <= 366:
            raise ValueError("Khoảng ngày phải dài từ 1 đến 366 ngày.")
        return self


class TransactionDraft(BaseModel):
    spent_on: date
    category: Category
    merchant: str = Field(min_length=1, max_length=100)
    amount_vnd: int = Field(ge=1, le=1_000_000_000, strict=True)

    @model_validator(mode="after")
    def normalize_merchant(self) -> "TransactionDraft":
        self.merchant = " ".join(self.merchant.split())
        if not self.merchant:
            raise ValueError("Cần ghi tên nơi chi.")
        return self


class SpendingQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=240)


@dataclass(frozen=True)
class PeriodLabel:
    title: str
    range_text: str


def today_vietnam() -> date:
    return datetime.now(VIETNAM).date()


def month_period(year: int, month: int, category: Category | None = None) -> SpendingPeriod:
    start = date(year, month, 1)
    end = date(year + int(month == 12), month % 12 + 1, 1)
    return SpendingPeriod(start=start, end=end, category=category)


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower()).replace("đ", "d")
    folded = "".join(char for char in decomposed if unicodedata.category(char) != "Mn")
    return " ".join(folded.split())


def parse_question(question: str, *, today: date | None = None) -> SpendingPeriod:
    today = today or today_vietnam()
    text = normalize(question)
    if not SPENDING_INTENT.search(text) or UNSUPPORTED_SCOPE.search(text):
        raise QuestionNeedsClarification("Hãy hỏi về chi tiêu theo tháng, ví dụ “Tháng 11 tôi tiêu bao nhiêu?”")

    categories = [
        category
        for category, aliases in ALIASES.items()
        if any(re.search(r"\b" + re.escape(alias) + r"\b", text) for alias in aliases)
    ]
    if len(categories) > 1:
        raise QuestionNeedsClarification("Chọn một danh mục cho mỗi câu hỏi hoặc hỏi tổng mọi danh mục.")
    if not categories and re.search(r"\b(?:cho|danh muc)\s+\S+", text):
        raise QuestionNeedsClarification("Chọn danh mục Ăn uống, Đi lại, Học tập, Sinh hoạt hoặc Khác.")
    category = categories[0] if categories else None

    months = list(MONTH_PATTERN.finditer(text))
    explicit_count = len(EXPLICIT_PERIOD.findall(text))
    relatives = re.findall(r"\bthang (nay|truoc)\b", text)
    if len(months) + len(relatives) != 1 or len(months) != explicit_count:
        raise QuestionNeedsClarification("Hãy chọn một tháng, ví dụ “tháng 11/2026” hoặc “tháng này”.")
    if months:
        month, year = months[0].groups()
        return month_period(int(year) if year else today.year, int(month), category)
    if relatives[0] == "truoc":
        return month_period(today.year - int(today.month == 1), (today.month - 2) % 12 + 1, category)
    return month_period(today.year, today.month, category)


def label_period(period: SpendingPeriod) -> PeriodLabel:
    until = period.end - timedelta(days=1)
    label = (
        f"Tháng {period.start.month:02}/{period.start.year}"
        if period == month_period(period.start.year, period.start.month, period.category)
        else f"{period.start:%d/%m/%Y} – {until:%d/%m/%Y}"
    )
    return PeriodLabel(title=label, range_text=f"{period.start:%d/%m/%Y} – {until:%d/%m/%Y}")


def vnd(amount: int) -> str:
    return f"{amount:,}".replace(",", ".") + " ₫"


def short_merchant(merchant: str) -> str:
    return shorten(merchant, width=42, placeholder="…")
