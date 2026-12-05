"""Run the regulation evaluation against releases built in memory from the verified gazette files.

Three measurements, each on one split of the question set:

- retrieval: Recall@5/@10, Hit@5, MRR@10, nDCG@10 for answerable questions, per configuration
  (chunker × max_words × BM25 bigrams). Ranking ignores the refusal rule so it measures the ranker alone.
- refusal: the served path (`search`, k=5). Correct refusals on unanswerable questions, false refusals on
  answerable ones, and the expected reason where the question names one.
- generation: the served path plus `GroundedAnswerer`. Share of drafts that pass the citation guard,
  fallback reasons, latency, and whether the served answer cites a gold provision, next to the same number
  for the extractive answer on the same questions.

Confidence intervals come from `vifin.eval.stats` (owner-written). While it raises NotImplementedError the
report carries `"ci": null` and `"ci_status": "pending"`; no interval is invented.
"""

import copy
import hashlib
import json
import platform
import statistics
from collections import defaultdict
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine

from vifin.eval import stats
from vifin.eval.metrics import hit_at, mean, mrr_at, ndcg_at, recall_at
from vifin.eval.questions import QUESTIONS, Question, summary
from vifin.guard.citations import extract_citations
from vifin.rag import release as releases
from vifin.rag.bm25 import BM25
from vifin.rag.build import build_release, git_commit, parse_source
from vifin.rag.chunking import get_chunker
from vifin.rag.search import RegulationIndex, in_force
from vifin.rag.sources import RAW_DIR, load_catalogue
from vifin.schema import metadata

SERVED = {"chunker": "recursive", "max_words": 300, "bigrams": True}
CONFIGS = [
    SERVED,
    {"chunker": "recursive", "max_words": 300, "bigrams": False},
    {"chunker": "fixed", "max_words": 300, "bigrams": True},
    {"chunker": "recursive", "max_words": 150, "bigrams": True},
    {"chunker": "legal", "max_words": 300, "bigrams": True},
]


def config_name(config: dict) -> str:
    return f"{config['chunker']}-{config['max_words']}-{'bigrams' if config['bigrams'] else 'unigrams'}"


class Corpus:
    """Parses the gazette files once and builds one in-memory release per chunker setting."""

    def __init__(self, raw_dir: Path = RAW_DIR):
        self.catalogue = load_catalogue()
        self.raw_dir = raw_dir
        self.parsed = {doc.key: parse_source(doc, raw_dir) for doc in self.catalogue.indexed()}
        self._indexes: dict[tuple, RegulationIndex] = {}

    def index(self, chunker: str, max_words: int, bigrams: bool = True) -> RegulationIndex:
        key = (chunker, max_words)
        if key not in self._indexes:
            built = build_release(self.catalogue, self.raw_dir, get_chunker(chunker, max_words), parsed=self.parsed)
            engine = create_engine("sqlite://")
            metadata.create_all(engine)
            releases.stage(engine, built)
            self._indexes[key] = RegulationIndex.load(engine, built.id)
            engine.dispose()
        index = self._indexes[key]
        if index.bm25.use_bigrams != bigrams:
            index = copy.copy(index)
            index.bm25 = BM25([c["text"] for c in index.chunks], use_bigrams=bigrams)
        return index


# ----- gold labels ---------------------------------------------------------------------------------------


def covers(index: RegulationIndex, position: int, gold: tuple[str, ...]) -> set[str]:
    chunk = index.chunks[position]
    found = set()
    for target in gold:
        doc_key, pid = target.split(":", 1)
        if chunk["doc_key"] == doc_key and any(p == pid or p.startswith(pid + ".") for p in chunk["provision_ids"]):
            found.add(target)
    return found


def check_gold(index: RegulationIndex, questions: list[Question]) -> list[str]:
    """Every gold provision must exist in the corpus and be in force on the question's date."""
    problems = []
    for q in questions:
        for target in q.gold:
            doc_key, pid = target.split(":", 1)
            provision = index.provisions.get((doc_key, pid))
            if provision is None:
                problems.append(f"{q.id}: {target} does not exist")
            elif not in_force(provision["valid_from"], provision["valid_to"], q.as_of):
                problems.append(f"{q.id}: {target} is not in force on {q.as_of}")
            elif not index.by_provision.get((doc_key, pid)):
                problems.append(f"{q.id}: {target} is in no chunk")
    return problems


def cited_gold(answer: str, gold: tuple[str, ...]) -> bool:
    """True when a citation names a gold provision, its parent article, or one of its children."""
    for c in extract_citations(answer):
        cited = f"{c.doc_key}:D{c.article}" + (f".K{c.clause}" if c.clause else "")
        for target in gold:
            if cited == target or cited.startswith(target + ".") or target.startswith(cited + "."):
                return True
    return False


# ----- intervals -----------------------------------------------------------------------------------------


def interval(values: list[float]) -> dict:
    point = mean(values)
    try:
        _, low, high = stats.bootstrap_ci(values)
        return {"mean": point, "ci95": [round(low, 4), round(high, 4)], "n": len(values)}
    except NotImplementedError:
        return {"mean": point, "ci95": None, "ci_status": "pending: vifin/eval/stats.py is owner-written",
                "n": len(values)}


def aggregate(rows: list[dict], metrics: list[str], group: str = "kind") -> dict:
    result = {"all": {m: interval([r[m] for r in rows]) for m in metrics}}
    groups = defaultdict(list)
    for r in rows:
        groups[r[group]].append(r)
    result["by_" + group] = {
        name: {m: interval([r[m] for r in items]) for m in metrics} for name, items in sorted(groups.items())
    }
    return result


# ----- measurements --------------------------------------------------------------------------------------

RANKING = ["recall@5", "recall@10", "hit@5", "mrr@10", "ndcg@10"]


def retrieval(corpus: Corpus, questions: list[Question], configs: list[dict]) -> dict:
    answerable = [q for q in questions if q.answerable]
    report = {}
    for config in configs:
        try:
            index = corpus.index(config["chunker"], config["max_words"], config["bigrams"])
        except NotImplementedError as error:
            report[config_name(config)] = {"config": config, "skipped": str(error)}
            continue
        rows = []
        for q in answerable:
            ranked = index.rank(q.question, q.as_of, 10)
            covered = [covers(index, position, q.gold) for _, position in ranked]
            gold = set(q.gold)
            rows.append({
                "id": q.id, "kind": q.kind,
                "recall@5": recall_at(covered, gold, 5), "recall@10": recall_at(covered, gold, 10),
                "hit@5": hit_at(covered, 5), "mrr@10": mrr_at(covered, 10), "ndcg@10": ndcg_at(covered, gold, 10),
                "top": [index.chunks[p]["doc_key"] + "#" + str(index.chunks[p]["chunk_no"]) for _, p in ranked[:5]],
            })
        report[config_name(config)] = {
            "config": config, "chunks": len(index.chunks), **aggregate(rows, RANKING), "questions": rows,
        }
    return report


def refusal(index: RegulationIndex, questions: list[Question]) -> dict:
    rows = []
    for q in questions:
        outcome = index.search(q.question, q.as_of, k=5)
        refused = outcome["status"] == "refused"
        row = {"id": q.id, "kind": q.kind, "answerable": q.answerable, "refused": refused,
               "reason": outcome["reason"], "top_support": outcome.get("top_support")}
        if q.answerable:
            row["false_refusal"] = float(refused)
        else:
            row["correct_refusal"] = float(refused)
            if q.expect_refusal:
                row["reason_matches"] = float(outcome["reason"] == q.expect_refusal)
        rows.append(row)
    answerable = [r for r in rows if r["answerable"]]
    unanswerable = [r for r in rows if not r["answerable"]]
    return {
        "false_refusal_on_answerable": interval([r["false_refusal"] for r in answerable]),
        "correct_refusal_on_unanswerable": interval([r["correct_refusal"] for r in unanswerable]),
        "correct_refusal_by_kind": {
            kind: interval([r["correct_refusal"] for r in unanswerable if r["kind"] == kind])
            for kind in sorted({r["kind"] for r in unanswerable})
        },
        "questions": rows,
    }


def generation(index: RegulationIndex, questions: list[Question], answerer) -> dict:
    rows = []
    for q in questions:
        result = answerer(index.search(q.question, q.as_of, k=5), index)
        record = result["generation"]
        row = {"id": q.id, "kind": q.kind, "answerable": q.answerable, "status": result["status"],
               "mode": record["mode"], "reason": record.get("reason"), "latency_ms": record.get("latency_ms"),
               "draft": record.get("draft"), "citation_check": record.get("citation_check"),
               "answer": result["answer"]}
        if q.answerable and result["status"] == "answered":
            extractive = result.get("extractive_answer", result["answer"])
            row["served_cites_gold"] = float(cited_gold(result["answer"], q.gold))
            row["extractive_cites_gold"] = float(cited_gold(extractive, q.gold))
        rows.append(row)
    called = [r for r in rows if r["mode"] in {"generated", "fallback"}]
    latencies = sorted(r["latency_ms"] for r in called if r["latency_ms"] is not None)
    reasons = defaultdict(int)
    for r in called:
        reasons[r["reason"] or "generated"] += 1
    scored = [r for r in rows if "served_cites_gold" in r]
    return {
        "model_calls": len(called),
        "guard_pass_rate": interval([float(r["mode"] == "generated") for r in called]),
        "outcomes": dict(reasons),
        "latency_ms": {"p50": statistics.median(latencies) if latencies else None,
                       "p95": latencies[max(0, round(0.95 * len(latencies)) - 1)] if latencies else None,
                       "n": len(latencies)},
        "served_cites_gold": interval([r["served_cites_gold"] for r in scored]),
        "extractive_cites_gold": interval([r["extractive_cites_gold"] for r in scored]),
        "questions": rows,
    }


# ----- provenance ----------------------------------------------------------------------------------------


def provenance(corpus: Corpus, questions_path: Path, selected: list[Question], all_questions: list[Question],
               split: str, include_drafts: bool, final: bool) -> dict:
    reviewed = all(q.status == "approved" for q in selected)
    return {
        "recorded_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "python": platform.python_version(),
        "catalogue_sha256": corpus.catalogue.sha256(),
        "documents": {doc.key: doc.sha256 for doc in corpus.catalogue.indexed()},
        "questions_file": {"path": questions_path.as_posix(),
                           "sha256": hashlib.sha256(questions_path.read_bytes()).hexdigest()},
        "question_set": summary(all_questions),
        "split": split, "n": len(selected), "include_drafts": include_drafts, "final": final,
        "reviewed": reviewed,
        "benchmark": reviewed and (split == "dev" or final),
        "caveat": None if reviewed else (
            "Questions are unreviewed LLM drafts (SPEC §7.4 requires owner review). These numbers check the "
            "pipeline; they are not results and must not be quoted."),
    }


def write(path: Path | None, payload: dict) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n"
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def as_dict(q: Question) -> dict:
    return asdict(q) | {"as_of": q.as_of.isoformat()}


__all__ = ["CONFIGS", "Corpus", "QUESTIONS", "SERVED", "check_gold", "generation", "provenance", "refusal",
           "retrieval", "write"]
