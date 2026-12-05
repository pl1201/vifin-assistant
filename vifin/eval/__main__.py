"""Evaluation command line (method: docs/eval.md).

    python -m vifin.eval validate                          # schema + every gold provision exists and applies
    python -m vifin.eval retrieval --split dev             # approved dev questions; ablation over CONFIGS
    python -m vifin.eval retrieval --split dev --include-drafts --output results/eval-retrieval/dev-draft.json
    python -m vifin.eval generation --split dev --llm-url http://127.0.0.1:8001/v1 --include-drafts
    python -m vifin.eval retrieval --split test --final     # once, after every test question is approved

Builds releases in memory from data/raw/legal (python -m vifin.rag fetch); no database needed.
"""

import argparse
import json
import sys
from pathlib import Path

from vifin.eval import questions as qs
from vifin.eval.run import (
    CONFIGS,
    SERVED,
    Corpus,
    check_gold,
    generation,
    provenance,
    refusal,
    retrieval,
    write,
)
from vifin.rag.answer import GroundedAnswerer, OpenAICompatibleClient


def emit(payload) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


def headline(report: dict) -> dict:
    """The aggregate numbers without per-question rows, for the terminal."""
    if isinstance(report, dict):
        return {k: headline(v) for k, v in report.items() if k != "questions"}
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m vifin.eval")
    parser.add_argument("--questions", type=Path, default=qs.QUESTIONS)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate")
    for name in ("retrieval", "generation"):
        command = commands.add_parser(name)
        command.add_argument("--split", choices=["dev", "test"], default="dev")
        command.add_argument("--include-drafts", action="store_true",
                             help="Score unreviewed drafts too (dev only); the report is marked not a benchmark.")
        command.add_argument("--final", action="store_true", help="The single reported run on the test split.")
        command.add_argument("--output", type=Path)
        if name == "generation":
            command.add_argument("--llm-url", required=True)
            command.add_argument("--model", default="vifin-text")
            command.add_argument("--timeout", type=float, default=60.0)
    args = parser.parse_args(argv)

    try:
        all_questions = qs.load(args.questions)
        corpus = Corpus()
        served = corpus.index(SERVED["chunker"], SERVED["max_words"], SERVED["bigrams"])
        if args.command == "validate":
            problems = check_gold(served, all_questions)
            emit({"summary": qs.summary(all_questions), "problems": problems})
            return 1 if problems else 0
        selected = qs.select(all_questions, args.split, include_drafts=args.include_drafts, final=args.final)
    except qs.QuestionSetError as error:
        emit({"error": str(error)})
        return 2
    if not selected:
        emit({"error": f"no {args.split} questions selected; approve some, or pass --include-drafts on dev"})
        return 2
    if problems := check_gold(served, selected):
        emit({"error": "gold labels do not match the corpus", "problems": problems})
        return 1

    meta = provenance(corpus, args.questions, selected, all_questions, args.split, args.include_drafts, args.final)
    if args.command == "retrieval":
        payload = {"experiment": "eval-retrieval", **meta, "served_config": SERVED,
                   "retrieval": retrieval(corpus, selected, CONFIGS), "refusal": refusal(served, selected)}
    else:
        client = OpenAICompatibleClient(args.llm_url.rstrip("/"), args.model, args.timeout)
        payload = {"experiment": "eval-generation", **meta, "served_config": SERVED,
                   "model": {"url": args.llm_url, "name": args.model}, "prompt": "grounded-v1",
                   "generation": generation(served, selected, GroundedAnswerer(client))}
    write(args.output, payload)
    emit(headline(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
