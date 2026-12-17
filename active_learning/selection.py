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
    method: str = "committee"        # "committee" (default), "d_optimal" (experimental) or "random" (control arm for comparison studies)
    d_reg: float = 1e-2              # ridge of the D-optimal design, relative to the fingerprint size (default guess)
    seed: int = 0                    # only used by method "random" (same seed = same pick)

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
    gain: float | None = None           # D-optimal pick only: log-determinant gain when it was picked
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


METHODS = ("committee", "d_optimal", "random")


def d_optimal_order(fps, labeled, candidates, n_pick: int, reg: float = 1e-2) -> list:
    """Greedy D-optimal design on structure fingerprints (plan item M4).

    The known set (labelled structures, then every pick) defines M = reg*d*I + sum z z^T over standardised fingerprints z.
    The next pick is the candidate that raises log det M most, i.e. maximises z^T M^-1 z (gain = log(1 + z^T M^-1 z));
    M^-1 is updated after every pick (Sherman-Morrison). The result does not use the models at all, only what the
    structures look like. Not MaxVol proper, and not computed on a model's own features. Ties go to the lower index.
    Returns ``[(index, gain), ...]`` in pick order."""
    fps = np.asarray(fps, dtype=float)
    lab = np.asarray(labeled, dtype=float)
    cand = [int(k) for k in candidates]
    n_pick = min(int(n_pick), len(cand))
    if n_pick <= 0 or not len(cand):
        return []
    lab = lab.reshape(len(lab), -1) if len(lab) else np.zeros((0, fps.shape[1]))
    x_all = np.vstack([fps, lab]) if len(lab) else fps
    mu, sd = x_all.mean(axis=0), x_all.std(axis=0)
    keep = sd > 1e-12
    if not keep.any():                       # every structure looks the same: nothing to rank
        return [(k, 0.0) for k in cand[:n_pick]]
    z_all = (x_all[:, keep] - mu[keep]) / sd[keep]
    zc, zl = z_all[:len(fps)][cand], z_all[len(fps):]
    d = zc.shape[1]
    m = reg * d * np.eye(d) + zl.T @ zl
    minv = np.linalg.inv(m)
    left = list(range(len(cand)))
    out = []
    for _ in range(n_pick):
        s = np.einsum("ij,jk,ik->i", zc[left], minv, zc[left])
        j = int(np.argmax(s))              # argmax returns the first of equal values = the lower index
        row = left[j]
        out.append((cand[row], float(np.log1p(max(s[j], 0.0)))))
        v = minv @ zc[row]
        minv = minv - np.outer(v, v) / (1.0 + float(zc[row] @ v))
        left.pop(j)
    return out


def select(uncertainty, fingerprints, labeled_fingerprints, params: SelectionParams,
           excluded=None) -> SelectionResult:
    if params.method not in METHODS:
        raise ValueError(f"unknown selection method '{params.method}'")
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
    if params.method == "d_optimal":
        # the committee thresholds do not rule here, except that structures flagged as unphysical stay out
        for rank, (k, gain) in enumerate(d_optimal_order(fps, lab, [k for k in range(n) if status[k] in (CANDIDATE, WELL_KNOWN)],
                                                         params.n_select, params.d_reg), start=1):
            records[k].status, records[k].rank, records[k].gain = SELECTED, rank, gain
        cand = []
    if params.method == "random":
        # control arm: n structures drawn at random from everything that is not excluded or flagged unphysical;
        # the uncertainty plays no role, so the result shows what AL selection is compared against
        pick = [k for k in range(n) if status[k] in (CANDIDATE, WELL_KNOWN)]
        rng = np.random.default_rng(int(params.seed))
        chosen = rng.permutation(len(pick))[:min(int(params.n_select), len(pick))]
        for rank, j in enumerate(chosen, start=1):
            records[pick[int(j)]].status, records[pick[int(j)]].rank = SELECTED, rank
            records[pick[int(j)]].note = "random"
        cand = []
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
