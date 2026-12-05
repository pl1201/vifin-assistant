from datetime import date

import pytest
from pydantic import ValidationError

from vifin.periods import (
    Category,
    QuestionNeedsClarification,
    SpendingPeriod,
    TransactionDraft,
    label_period,
    parse_question,
)


@pytest.mark.parametrize(
    "question",
    [
        "Tháng 11 tôi tiêu bao nhiêu cho ăn uống?",
        "Tháng 11 năm 2026 tôi chi bao nhiêu cho ăn uống?",
        "thang 11/2026 toi chi bao nhieu cho an uong?",
    ],
)
def test_november_includes_last_day(question):
    period = parse_question(question, today=date(2026, 12, 4))
    assert period.start == date(2026, 11, 1)
    assert period.end == date(2026, 12, 1)
    assert period.category == Category.FOOD
    assert label_period(period).range_text == "01/11/2026 – 30/11/2026"


def test_previous_month_crosses_year():
    period = parse_question("Tháng trước tôi chi bao nhiêu cho học tập?", today=date(2027, 1, 4))
    assert (period.start, period.end, period.category) == (date(2026, 12, 1), date(2027, 1, 1), Category.STUDY)


@pytest.mark.parametrize(
    "question",
    [
        "Tôi đã chi bao nhiêu?",
        "Tháng 13 tôi chi bao nhiêu?",
        "Tháng 11 năm 20269 tôi chi bao nhiêu?",
        "Tháng 11/26 tôi chi bao nhiêu?",
        "Tháng 11 và tháng 12 tôi chi bao nhiêu?",
        "Tháng 11 tôi chi bao nhiêu cho ăn uống và đi lại?",
        "Tôi chi bao nhiêu tháng này không tính ăn uống?",
        "Tôi chi bao nhiêu cho quần áo tháng này?",
        "Chi tiêu tháng này có chạm hạn mức ví không?",
    ],
)
def test_clarification_does_not_change_the_question(question):
    with pytest.raises(QuestionNeedsClarification):
        parse_question(question, today=date(2026, 12, 4))


def test_invalid_period_and_noninteger_vnd_are_rejected():
    with pytest.raises(ValidationError):
        SpendingPeriod(start=date(2026, 12, 1), end=date(2026, 11, 30))
    with pytest.raises(ValidationError):
        TransactionDraft(spent_on=date(2026, 11, 30), category="food", merchant="Quán Mẫu", amount_vnd=1.5)
