"""Selection of the structures that go to DFT.

Rule (a proposal that is tuned in the first real tests):
* uncertainty below ``lo``  -> "well_known" (the committee agrees, nothing to learn);
* uncertainty above ``hi``  -> "flagged" (probably unphysical; the user decides);
* the rest are candidates. Candidates are picked one by one with a farthest-point rule:
  the score of a candidate mixes its distance to the closest already known structure
  (labelled or picked earlier in this round) and its uncertainty, so that near-identical
  hard structures are not picked together;
* with an empty labelled set the first pick is simply the most uncertain candidate.

Everything is deterministic: ties go to the lower index.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict

import numpy as np

from active_learning.fingerprint import pairwise_distances

WELL_KNOWN = "well_known"
FLAGGED = "flagged"
SELECTED = "selected"
CANDIDATE = "candidate"
EXCLUDED = "excluded"


@dataclass
class SelectionParams:
    n_select: int = 10
    lo: float | None = None          # eV/A; None -> suggested from the pool
    hi: float | None = None          # eV/A; None -> suggested from the pool
    uncertainty_weight: float = 0.25  # share of the uncertainty in the score (0..1)
    include_flagged: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def suggest_thresholds(u: np.ndarray) -> tuple[float, float]:
    """Starting values from the pool distribution: lower = median, upper = max(median + 8 robust sigma, 3 x lower).

    The robust spread (median absolute deviation) is used so that a few broken structures cannot push the upper
    threshold up and hide themselves; in a small pool a percentile would be dominated by exactly those structures."""
    u = np.asarray(u, dtype=float)
    u = u[np.isfinite(u)]
    if len(u) == 0:
        return 0.05, 0.5
    lo = float(np.median(u))
    sigma = 1.4826 * float(np.median(np.abs(u - lo)))
    hi = float(max(lo + 8.0 * sigma, 3.0 * lo))
    return lo, hi


@dataclass
class Record:
    index: int
    status: str
    uncertainty: float
    diversity: float | None = None      # distance to the closest known structure when it was picked (None: no reference)
    rank: int | None = None             # 1-based pick order
    reference: str | None = None        # "labeled" | "selected" | None
    note: str = ""


@dataclass
class SelectionResult:
    params: SelectionParams
    lo: float
    hi: float
    records: list = field(default_factory=list)
    median_reference_distance: float | None = None
    cold_start: bool = False

    def selected(self) -> list:
        return sorted([r for r in self.records if r.status == SELECTED], key=lambda r: r.rank or 0)

    def counts(self) -> dict:
        out: dict = {}
        for r in self.records:
            out[r.status] = out.get(r.status, 0) + 1
        return out


def select(uncertainty, fingerprints, labeled_fingerprints, params: SelectionParams,
           excluded=None) -> SelectionResult:
    u = np.asarray(uncertainty, dtype=float)
    n = len(u)
    fps = np.asarray(fingerprints, dtype=float).reshape(n, -1) if n else np.zeros((0, 0))
    lab = np.asarray(labeled_fingerprints, dtype=float) if labeled_fingerprints is not None else np.zeros((0, 0))
    lab = lab.reshape(len(lab), -1) if len(lab) else np.zeros((0, fps.shape[1] if n else 0))
    lo, hi = params.lo, params.hi
    s_lo, s_hi = suggest_thresholds(u)
    lo = s_lo if lo is None else float(lo)
    hi = s_hi if hi is None else float(hi)
    if hi < lo:
        raise ValueError("upper threshold must not be below the lower threshold")
    excluded = set(excluded or [])
    res = SelectionResult(params=params, lo=lo, hi=hi, cold_start=len(lab) == 0)

    status = []
    for k in range(n):
        if k in excluded:
            status.append(EXCLUDED)
        elif not np.isfinite(u[k]):
            status.append(EXCLUDED)
        elif u[k] < lo:
            status.append(WELL_KNOWN)
        elif u[k] > hi and not params.include_flagged:
            status.append(FLAGGED)
        else:
            status.append(CANDIDATE)
    records = [Record(index=k, status=status[k], uncertainty=float(u[k]) if np.isfinite(u[k]) else float("nan")) for k in range(n)]

    cand = [k for k in range(n) if status[k] == CANDIDATE]
    if len(lab):
        nn_lab = pairwise_distances(fps, lab).min(axis=1)
        res.median_reference_distance = float(np.median(nn_lab))
    else:
        nn_lab = np.full(n, np.inf)
    # distance to the closest known structure; updated after every pick
    nearest = nn_lab.copy()
    ref_kind = ["labeled" if np.isfinite(nn_lab[k]) else None for k in range(n)]
    w = float(min(1.0, max(0.0, params.uncertainty_weight)))
    umax = max((u[k] for k in cand), default=1.0) or 1.0

    picked = 0
    remaining = list(cand)
    while remaining and picked < params.n_select:
        if not np.isfinite(nearest[remaining]).any():
            # nothing known yet: the most uncertain candidate goes first
            best = max(remaining, key=lambda k: (u[k], -k))
        else:
            finite = nearest[remaining][np.isfinite(nearest[remaining])]
            dmax = float(finite.max()) or 1.0
            def score(k):
                d = nearest[k] if np.isfinite(nearest[k]) else dmax
                return ((1.0 - w) * d / dmax + w * u[k] / umax, -k)
            best = max(remaining, key=score)
        rec = records[best]
        picked += 1
        rec.status = SELECTED
        rec.rank = picked
        rec.diversity = float(nearest[best]) if np.isfinite(nearest[best]) else None
        rec.reference = ref_kind[best]
        remaining.remove(best)
        if remaining:
            d_new = pairwise_distances(fps[remaining], fps[best:best + 1])[:, 0]
            for idx, k in enumerate(remaining):
                if d_new[idx] < nearest[k]:
                    nearest[k] = d_new[idx]
                    ref_kind[k] = "selected"
    if res.median_reference_distance is None:
        # cold start: scale for the explanation = median nearest-neighbour distance inside the pool
        if n > 1:
            dd = pairwise_distances(fps, fps)
            np.fill_diagonal(dd, np.inf)
            res.median_reference_distance = float(np.median(dd.min(axis=1)))
    for r in records:
        if r.status == CANDIDATE:
            r.status = CANDIDATE
    res.records = records
    return res
