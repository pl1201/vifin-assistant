"""Evaluation plumbing: metrics on hand-computed cases, question-set rules, and the held-out gate."""

import json
import math

import pytest

from vifin.eval import questions as qs
from vifin.eval import stats
from vifin.eval.metrics import hit_at, mrr_at, ndcg_at, recall_at
from vifin.eval.run import cited_gold


def test_metrics_on_a_hand_computed_ranking():
    gold = {"A", "B"}
    covered = [set(), {"A"}, {"A"}, {"B"}]
    assert recall_at(covered, gold, 2) == 0.5
    assert recall_at(covered, gold, 4) == 1.0
    assert hit_at(covered, 1) == 0.0 and hit_at(covered, 2) == 1.0
    assert mrr_at(covered, 10) == 0.5
    ideal = 1 + 1 / math.log2(3)
    assert ndcg_at(covered, gold, 10) == pytest.approx((1 / math.log2(3) + 1 / math.log2(5)) / ideal)
    assert mrr_at([set(), set()], 10) == 0.0


def test_cited_gold_accepts_the_provision_its_article_and_its_children():
    gold = ("254/2026/NĐ-CP:D9.K2",)
    assert cited_gold("Theo [Điều 9, Khoản 2, 254/2026/NĐ-CP].", gold)
    assert cited_gold("Theo [Điều 9, 254/2026/NĐ-CP].", gold)
    assert not cited_gold("Theo [Điều 9, Khoản 1, 254/2026/NĐ-CP].", gold)
    assert not cited_gold("Theo [Điều 9, Khoản 2, 123/2020/NĐ-CP].", gold)
    assert cited_gold("[Điều 1, Khoản 6, 70/2025/NĐ-CP]", ("70/2025/NĐ-CP:D1",))


def line(**overrides) -> str:
    row = {"id": "x-01", "split": "dev", "kind": "current", "as_of": "2026-08-01", "question": "Câu hỏi?",
           "answerable": True, "gold": ["254/2026/NĐ-CP:D9"], "provenance": "llm_draft", "status": "draft"}
    return json.dumps(row | overrides, ensure_ascii=False)


@pytest.mark.parametrize("overrides", [
    {"kind": "out_of_scope"},                       # unanswerable kind but answerable true
    {"gold": []},                                   # answerable without gold
    {"answerable": False, "kind": "out_of_scope"},  # unanswerable with gold
    {"split": "train"},
    {"status": "done"},
    {"provenance": "made_up"},
    {"gold": ["D9"]},
])
def test_schema_rejects_inconsistent_rows(overrides):
    with pytest.raises(qs.QuestionSetError):
        qs.parse(line(**overrides), 1)


def test_test_split_is_held_out_until_final_and_fully_approved():
    rows = [qs.parse(line(id="d", status="approved"), 1), qs.parse(line(id="t", split="test"), 2)]
    assert [q.id for q in qs.select(rows, "dev", include_drafts=False, final=False)] == ["d"]
    with pytest.raises(qs.QuestionSetError, match="held out"):
        qs.select(rows, "test", include_drafts=True, final=False)
    with pytest.raises(qs.QuestionSetError, match="not approved"):
        qs.select(rows, "test", include_drafts=True, final=True)


def test_shipped_question_set_follows_the_spec():
    questions = qs.load()
    summary = qs.summary(questions)
    assert summary["total"] >= 150
    assert summary["unanswerable_share"] >= 0.2
    assert summary["by_kind"]["amended"] > 0
    assert {q.split for q in questions} == {"dev", "test"}
    assert all(q.drafted_by for q in questions if q.provenance.startswith("llm_draft"))


def _implemented() -> bool:
    try:
        stats.bootstrap_ci([1.0, 0.0])
    except NotImplementedError:
        return False
    return True


owner = pytest.mark.skipif(not _implemented(), reason="vifin/eval/stats.py is owner-written and not implemented")


@owner
def test_bootstrap_ci_brackets_the_mean_and_is_seeded():
    values = [1.0] * 30 + [0.0] * 10
    mean, low, high = stats.bootstrap_ci(values, seed=1)
    assert mean == pytest.approx(0.75) and low < mean < high
    assert stats.bootstrap_ci(values, seed=1) == (mean, low, high)


@owner
def test_paired_bootstrap_sees_a_consistent_gain():
    a, b = [0.0] * 40, [1.0] * 30 + [0.0] * 10
    diff, low, high, p = stats.paired_bootstrap(a, b, seed=1)
    assert diff == pytest.approx(0.75) and 0 < low <= high and p < 0.05


@owner
def test_holm_matches_a_worked_example():
    assert stats.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


@owner
def test_cohen_kappa_matches_a_worked_example():
    a = ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
    b = ["y"] * 20 + ["y"] * 5 + ["n"] * 10 + ["n"] * 15
    assert stats.cohen_kappa(a, b) == pytest.approx(0.4)
