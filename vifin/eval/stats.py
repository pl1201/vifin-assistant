"""Evaluation statistics (SPEC §9 "Thống kê"). OWNER-WRITTEN.

The repository owner writes the bodies (CLAUDE.md, "Owner-written work"; SPEC §4 lists `eval/stats.py`).
Agents may change signatures, docstrings and tests, not the implementation. Until then the evaluation
reports point estimates with `"ci": null` and says the intervals are pending; it never invents them.

Contract checked by `tests/test_eval_stats.py` (skipped while these raise NotImplementedError):

- `bootstrap_ci(values, n_resamples=10_000, confidence=0.95, seed=0)` -> (mean, low, high):
  percentile bootstrap of the mean of per-question scores.
- `paired_bootstrap(a, b, n_resamples=10_000, confidence=0.95, seed=0)` -> (mean_diff, low, high, p_value):
  resample question indices jointly for systems A and B; mean_diff is mean(b - a); p_value is two-sided.
- `holm(p_values)` -> adjusted p-values in the input order (Holm-Bonferroni, monotone, capped at 1).
- `cohen_kappa(a, b)` -> kappa between two raters over the same items.

Results are reproducible from `seed`. Sample size n is reported next to every interval by the caller.
"""

from collections.abc import Sequence


def bootstrap_ci(values: Sequence[float], n_resamples: int = 10_000, confidence: float = 0.95,
                 seed: int = 0) -> tuple[float, float, float]:
    raise NotImplementedError("Owner-written: implement bootstrap_ci (SPEC §9).")


def paired_bootstrap(a: Sequence[float], b: Sequence[float], n_resamples: int = 10_000, confidence: float = 0.95,
                     seed: int = 0) -> tuple[float, float, float, float]:
    raise NotImplementedError("Owner-written: implement paired_bootstrap (SPEC §9).")


def holm(p_values: Sequence[float]) -> list[float]:
    raise NotImplementedError("Owner-written: implement holm (SPEC §9).")


def cohen_kappa(a: Sequence[object], b: Sequence[object]) -> float:
    raise NotImplementedError("Owner-written: implement cohen_kappa (SPEC §9).")
