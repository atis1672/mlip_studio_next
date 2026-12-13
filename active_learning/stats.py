"""Small, assumption-light statistics for the validation step (plan items M1 and M2).

Everything here works on numbers only (no ML packages) so it can be tested with invented data.

* Units are *structures*, not atoms: the atoms of one structure are not independent, so the bootstrap
  resamples whole structures.
* With very few validation structures every interval is wide. The functions say so instead of hiding it.
"""
from __future__ import annotations

import math

import numpy as np

MIN_VALID_WARN = 10      # below this the intervals are very coarse
MIN_VALID_STRONG = 5     # below this a before/after claim should not be made


def _arr(x, name: str) -> np.ndarray:
    a = np.asarray(x, dtype=float).ravel()
    if a.size and not np.isfinite(a).all():
        raise ValueError(f"{name} contains non-finite values")
    return a


def rmse_from_parts(sumsq, counts) -> float:
    s, c = _arr(sumsq, "sumsq"), _arr(counts, "counts")
    if s.shape != c.shape:
        raise ValueError("sumsq and counts must have the same length")
    if c.sum() <= 0:
        raise ValueError("no values")
    return float(np.sqrt(s.sum() / c.sum()))


def bootstrap_rmse_ci(sumsq, counts, n_boot: int = 2000, alpha: float = 0.05, seed: int = 0) -> dict:
    """RMSE over all components with a percentile bootstrap interval, resampling structures.

    ``sumsq[i]`` is the sum of squared errors of structure i and ``counts[i]`` how many numbers went into it."""
    s, c = _arr(sumsq, "sumsq"), _arr(counts, "counts")
    n = len(s)
    if n < 2 or s.shape != c.shape:
        raise ValueError("need at least two structures with matching sumsq and counts")
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    tot_c = c[idx].sum(axis=1)
    boots = np.sqrt(s[idx].sum(axis=1) / np.where(tot_c > 0, tot_c, np.nan))
    lo, hi = np.nanpercentile(boots, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return {"rmse": rmse_from_parts(s, c), "lo": float(lo), "hi": float(hi), "n": n, "level": 1 - alpha}


def paired_rmse_change(sumsq_before, sumsq_after, counts, n_boot: int = 2000, alpha: float = 0.05, seed: int = 0) -> dict:
    """Same structures before and after: RMSE(before) - RMSE(after) with a bootstrap interval.

    Positive means the error went down. ``significant`` is True only if the whole interval is above zero
    (improvement) or below zero (worse)."""
    b, a, c = _arr(sumsq_before, "before"), _arr(sumsq_after, "after"), _arr(counts, "counts")
    n = len(c)
    if n < 2 or b.shape != c.shape or a.shape != c.shape:
        raise ValueError("need at least two structures; before, after and counts must match")
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    tot_c = c[idx].sum(axis=1)
    ok = tot_c > 0
    diff = np.sqrt(b[idx].sum(axis=1)[ok] / tot_c[ok]) - np.sqrt(a[idx].sum(axis=1)[ok] / tot_c[ok])
    lo, hi = np.percentile(diff, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    d = rmse_from_parts(b, c) - rmse_from_parts(a, c)
    return {"before": rmse_from_parts(b, c), "after": rmse_from_parts(a, c), "diff": float(d),
            "lo": float(lo), "hi": float(hi), "n": n, "n_better": int(np.sum(a < b)), "n_worse": int(np.sum(a > b)),
            "significant": bool(lo > 0 or hi < 0), "level": 1 - alpha}


def small_sample_warning(n: int) -> str | None:
    if n < MIN_VALID_STRONG:
        return (f"only {n} validation structures: the intervals are too coarse to support a before/after "
                f"claim (at least {MIN_VALID_STRONG} are needed, {MIN_VALID_WARN} or more are better)")
    if n < MIN_VALID_WARN:
        return f"only {n} validation structures: the intervals are wide; treat the result as indicative"
    return None


def _split_quantile(scores: np.ndarray, alpha: float) -> float:
    """Split-conformal quantile: the ceil((n+1)(1-alpha))-th smallest score (infinite if there are too few)."""
    n = len(scores)
    k = math.ceil((n + 1) * (1 - alpha))
    return math.inf if k > n else float(np.sort(scores)[k - 1])


def conformal_scale(uncertainty, error, alpha: float = 0.1, eps: float = 1e-9) -> dict:
    """Turn the committee deviation into an error bound: |error| <= q * uncertainty.

    ``q`` is the (1-alpha) split-conformal quantile of error/uncertainty on the validation structures. For a new
    structure drawn from the same distribution the bound holds with probability at least 1-alpha *on average
    over calibration sets* (exchangeability needed). ``loo_coverage`` is a leave-one-out check on the same data:
    it estimates how often the bound would have held, it is not a guarantee."""
    u, e = _arr(uncertainty, "uncertainty"), np.abs(_arr(error, "error"))
    n = len(u)
    if n != len(e) or n < 2:
        raise ValueError("need at least two structures with matching uncertainty and error")
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1")
    s = e / np.maximum(u, eps)
    q = _split_quantile(s, alpha)
    n_min = math.ceil(1 / alpha) - 1          # smallest n for which q is finite
    others = [_split_quantile(np.delete(s, i), alpha) for i in range(n)]
    loo = [bool(s[i] <= others[i]) for i in range(n)]
    n_inf = sum(math.isinf(x) for x in others)
    out = {"alpha": alpha, "n": n, "q": q, "finite": math.isfinite(q), "n_min": n_min,
           "loo_coverage": float(np.mean(loo)), "loo_infinite": int(n_inf), "note": None}
    if not math.isfinite(q):
        out["note"] = (f"{n} validation structures are too few for a bound at {100 * (1 - alpha):.0f} % "
                       f"(at least {n_min} are needed); no error bound is given")
    elif n_inf:
        out["note"] = "leave-one-out coverage counts some infinite bounds as covered; read it with care"
    return out
