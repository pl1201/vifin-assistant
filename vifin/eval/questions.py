"""The regulation question set (SPEC §7.4): loading, schema checks and the review gate.

Each line of `questions/hoa-don.jsonl` is one question:

    id            stable ID, never reused
    split         dev (may be inspected and used to choose settings) or test (held out; run once, at the end)
    kind          current | historical | amended | unchanged_in_amended_period
                  | before_coverage | out_of_scope | not_in_corpus
    as_of         the date the rule must apply on (YYYY-MM-DD)
    question      the user's wording
    answerable    false when the corpus holds no answer for that date
    gold          provisions that answer it, "<doc_key>:<provision_id>", e.g. "254/2026/NĐ-CP:D9.K2";
                  a chunk is relevant when it contains the provision or one of its children
    expect_refusal  optional refusal reason the system must give (no_coverage)
    provenance    llm_draft | llm_draft_human_edited | human_written
    drafted_by    the model that wrote the draft; it may not act as judge (SPEC §9)
    status        draft | approved; only the owner sets approved
"""

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

QUESTIONS = Path(__file__).with_name("questions") / "hoa-don.jsonl"
KINDS = {"current", "historical", "amended", "unchanged_in_amended_period",
         "before_coverage", "out_of_scope", "not_in_corpus"}
UNANSWERABLE = {"before_coverage", "out_of_scope", "not_in_corpus"}
PROVENANCE = {"llm_draft", "llm_draft_human_edited", "human_written"}


class QuestionSetError(ValueError):
    pass


@dataclass(frozen=True)
class Question:
    id: str
    split: str
    kind: str
    as_of: date
    question: str
    answerable: bool
    gold: tuple[str, ...]
    provenance: str
    status: str
    drafted_by: str | None = None
    expect_refusal: str | None = None
    note: str | None = field(default=None, compare=False)


def parse(line: str, number: int) -> Question:
    raw = json.loads(line)
    problems = []
    if raw.get("split") not in {"dev", "test"}:
        problems.append("split must be dev or test")
    if raw.get("kind") not in KINDS:
        problems.append(f"unknown kind {raw.get('kind')!r}")
    if raw.get("status") not in {"draft", "approved"}:
        problems.append("status must be draft or approved")
    if raw.get("provenance") not in PROVENANCE:
        problems.append(f"unknown provenance {raw.get('provenance')!r}")
    answerable = raw.get("answerable")
    gold = raw.get("gold", [])
    if answerable is not (raw.get("kind") not in UNANSWERABLE):
        problems.append("answerable must be false exactly for the unanswerable kinds")
    if answerable and not gold:
        problems.append("an answerable question needs gold provisions")
    if not answerable and gold:
        problems.append("an unanswerable question has no gold provisions")
    if any(":" not in g for g in gold):
        problems.append("gold entries look like '<doc_key>:<provision_id>'")
    if not 2 <= len(raw.get("question", "")) <= 300:
        problems.append("question must be 2-300 characters, like the API")
    if problems:
        raise QuestionSetError(f"line {number} ({raw.get('id')}): " + "; ".join(problems))
    return Question(
        raw["id"], raw["split"], raw["kind"], date.fromisoformat(raw["as_of"]), raw["question"], answerable,
        tuple(gold), raw["provenance"], raw["status"], raw.get("drafted_by"), raw.get("expect_refusal"),
        raw.get("note"),
    )


def load(path: Path = QUESTIONS) -> list[Question]:
    questions = [parse(line, n) for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
                 if line.strip()]
    duplicates = [i for i, c in Counter(q.id for q in questions).items() if c > 1]
    if duplicates:
        raise QuestionSetError(f"duplicate IDs: {duplicates}")
    return questions


def summary(questions: list[Question]) -> dict:
    return {
        "total": len(questions),
        "by_split": dict(Counter(q.split for q in questions)),
        "by_kind": dict(Counter(q.kind for q in questions)),
        "by_status": dict(Counter(q.status for q in questions)),
        "by_provenance": dict(Counter(q.provenance for q in questions)),
        "unanswerable_share": round(sum(not q.answerable for q in questions) / len(questions), 3)
        if questions else 0.0,
    }


def select(questions: list[Question], split: str, *, include_drafts: bool, final: bool) -> list[Question]:
    """Questions to score. The test split is held out: it runs only with `final`, only when fully approved."""
    chosen = [q for q in questions if q.split == split]
    if split == "test":
        if not final:
            raise QuestionSetError("the test split is held out; pass --final for the one reported run")
        if drafts := [q.id for q in chosen if q.status != "approved"]:
            raise QuestionSetError(f"{len(drafts)} test questions are not approved by the owner, e.g. {drafts[:3]}")
        return chosen
    return chosen if include_drafts else [q for q in chosen if q.status == "approved"]
