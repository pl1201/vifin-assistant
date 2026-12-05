"""Ranking metrics for provision-labelled questions.

A question has a set of gold provisions. Each retrieved chunk covers zero or more of them. Relevance is
judged per gold provision, not per chunk, because one provision can span chunks and one chunk can hold
several provisions:

- Recall@k: share of gold provisions covered by the top k chunks.
- Hit@k: 1 if any gold provision is covered in the top k.
- MRR@k: 1 / rank of the first chunk that covers a gold provision, else 0.
- nDCG@k: gain 1 at a rank when that chunk covers a gold provision not covered higher up; the ideal ranking
  covers one new provision per rank, so IDCG uses min(|gold|, k) gains.
"""

import math


def first_hit_rank(covered: list[set[str]], k: int) -> int | None:
    return next((rank for rank, hit in enumerate(covered[:k], 1) if hit), None)


def recall_at(covered: list[set[str]], gold: set[str], k: int) -> float:
    return len(set().union(*covered[:k]) & gold) / len(gold)


def hit_at(covered: list[set[str]], k: int) -> float:
    return float(first_hit_rank(covered, k) is not None)


def mrr_at(covered: list[set[str]], k: int) -> float:
    rank = first_hit_rank(covered, k)
    return 1.0 / rank if rank else 0.0


def ndcg_at(covered: list[set[str]], gold: set[str], k: int) -> float:
    seen: set[str] = set()
    dcg = 0.0
    for rank, hit in enumerate(covered[:k], 1):
        new = (hit & gold) - seen
        if new:
            dcg += 1.0 / math.log2(rank + 1)
            seen |= new
    ideal = sum(1.0 / math.log2(rank + 1) for rank in range(1, min(len(gold), k) + 1))
    return dcg / ideal


def mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None
