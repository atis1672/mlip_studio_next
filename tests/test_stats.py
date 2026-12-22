"""Tests for active_learning/stats.py (bootstrap intervals, paired change, conformal scale). Invented data only."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import math, sys
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJ))
import numpy as np

from active_learning.stats import (bootstrap_rmse_ci, conformal_scale, paired_rmse_change, rmse_from_parts,
                                   small_sample_warning)

results = []
def check(name, cond, extra=""):
    results.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))

# ---- RMSE and bootstrap -----------------------------------------------------------------------
check("rmse from parts", abs(rmse_from_parts([4.0, 12.0], [2, 6]) - 1.4142135623730951) < 1e-12)
rng = np.random.default_rng(1)
counts = np.full(40, 30.0)
sumsq = rng.chisquare(30, size=40) * 0.04                  # true per-component variance 0.04 -> RMSE 0.2
ci = bootstrap_rmse_ci(sumsq, counts, seed=3)
check("bootstrap interval contains the estimate", ci["lo"] <= ci["rmse"] <= ci["hi"], str(ci))
check("bootstrap interval is close to 0.2", ci["lo"] < 0.2 < ci["hi"] and ci["hi"] - ci["lo"] < 0.05, str(ci))
check("bootstrap is reproducible with a seed", bootstrap_rmse_ci(sumsq, counts, seed=3) == ci)
ci5 = bootstrap_rmse_ci(sumsq[:5], counts[:5], seed=3)
check("fewer structures give a wider interval", (ci5["hi"] - ci5["lo"]) > (ci["hi"] - ci["lo"]))
for bad in (lambda: bootstrap_rmse_ci([1.0], [3]), lambda: bootstrap_rmse_ci([1.0, 2.0], [3]),
            lambda: bootstrap_rmse_ci([1.0, float("nan")], [3, 3])):
    try:
        bad(); check("bad input rejected", False)
    except ValueError:
        check("bad input rejected", True)

# ---- coverage of the bootstrap interval over many invented data sets ---------------------------
hit, trials = 0, 200
for t in range(trials):
    r = np.random.default_rng(100 + t)
    s = r.chisquare(30, size=25) * 0.04
    c25 = bootstrap_rmse_ci(s, np.full(25, 30.0), n_boot=400, seed=t)
    hit += c25["lo"] <= 0.2 <= c25["hi"]
check("95 % bootstrap interval covers the true RMSE most of the time", hit / trials > 0.88, f"{hit / trials:.2f}")

# ---- paired before / after ---------------------------------------------------------------------
before = rng.chisquare(30, size=30) * 0.09
after = rng.chisquare(30, size=30) * 0.01
pc = paired_rmse_change(before, after, np.full(30, 30.0), seed=2)
check("clear improvement is significant", pc["significant"] and pc["lo"] > 0 and pc["diff"] > 0, str(pc))
check("improved structures are counted", pc["n_better"] >= 27 and pc["n_worse"] <= 3, str(pc))
same = paired_rmse_change(before, before, np.full(30, 30.0), seed=2)
check("no change is not significant", (not same["significant"]) and same["diff"] == 0.0 and same["n_better"] == 0)
worse = paired_rmse_change(after, before, np.full(30, 30.0), seed=2)
check("clear worsening is significant with a negative difference", worse["significant"] and worse["hi"] < 0)
noisy_a = rng.chisquare(30, size=6) * 0.04
noisy_b = noisy_a * rng.uniform(0.8, 1.25, size=6)
check("a few structures with a small change are not called significant",
      not paired_rmse_change(noisy_a, noisy_b, np.full(6, 30.0), seed=2)["significant"])

# ---- small-sample warning ------------------------------------------------------------------------
check("warning below 5", "too coarse" in (small_sample_warning(3) or ""))
check("weaker warning from 5 to 9", "wide" in (small_sample_warning(7) or "") and "too coarse" not in small_sample_warning(7))
check("no warning from 10", small_sample_warning(10) is None and small_sample_warning(50) is None)

# ---- conformal scale -------------------------------------------------------------------------------
def world(n, seed):
    r = np.random.default_rng(seed)
    u = r.uniform(0.02, 0.4, size=n)
    err = np.abs(r.normal(0.0, 1.0, size=n)) * u * 2.0         # error proportional to the uncertainty
    return u, err

u_cal, e_cal = world(2000, 7)
cs = conformal_scale(u_cal, e_cal, alpha=0.1)
u_new, e_new = world(40000, 8)
cover = float(np.mean(e_new <= cs["q"] * u_new))
check("conformal bound covers about 90 % of new structures", 0.88 <= cover <= 0.92, f"{cover:.3f}")
check("leave-one-out coverage is close to 90 %", 0.87 <= cs["loo_coverage"] <= 0.93, f"{cs['loo_coverage']:.3f}")
cs_small = conformal_scale(u_cal[:5], e_cal[:5], alpha=0.1)
check("5 structures: no finite bound at 90 %", (not cs_small["finite"]) and math.isinf(cs_small["q"]) and cs_small["note"])
check("n_min for 90 % is 9", cs_small["n_min"] == 9)
cs9 = conformal_scale(u_cal[:9], e_cal[:9], alpha=0.1)
check("9 structures: the bound exists", cs9["finite"] and math.isfinite(cs9["q"]))
check("zero uncertainty does not divide by zero", conformal_scale([0.0] * 12, [0.1] * 12)["n"] == 12)
check("larger alpha gives a smaller factor", conformal_scale(u_cal, e_cal, alpha=0.3)["q"] < cs["q"])
for bad in (lambda: conformal_scale([1.0], [1.0]), lambda: conformal_scale([1.0, 2.0], [1.0]),
            lambda: conformal_scale([1.0, 2.0], [1.0, 2.0], alpha=1.5)):
    try:
        bad(); check("bad conformal input rejected", False)
    except ValueError:
        check("bad conformal input rejected", True)

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} passed")
if failed:
    print("FAILED:", failed)
    sys.exit(1)
