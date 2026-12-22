"""Tests for the D-optimal selection (plan item M4) in active_learning/selection.py. Invented data only."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import sys
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJ))
import numpy as np

from active_learning.selection import (CANDIDATE, FLAGGED, SELECTED, SelectionParams, d_optimal_order, select)
from active_learning.explain import explain

results = []
def check(name, cond, extra=""):
    results.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))

rng = np.random.default_rng(0)
centers = np.array([[0.0] * 6, [5.0] * 3 + [0.0] * 3, [0.0] * 3 + [5.0] * 3])
fps = np.vstack([c + 0.05 * rng.normal(size=(5, 6)) for c in centers])          # 3 tight clusters of 5
cand = list(range(len(fps)))
empty = np.zeros((0, 6))

pick = d_optimal_order(fps, empty, cand, 3)
groups = sorted(k // 5 for k, _ in pick)
check("three picks cover the three clusters", groups == [0, 1, 2], pick)
gains = [g for _, g in pick]
check("the gain never grows from pick to pick", all(a >= b - 1e-12 for a, b in zip(gains, gains[1:])), gains)
check("same input, same picks", [k for k, _ in d_optimal_order(fps, empty, cand, 3)] == [k for k, _ in pick])

lab = fps[:5]                                                                    # cluster 0 is already labelled
pick2 = d_optimal_order(fps, lab, cand[5:], 2)
check("a cluster that is already labelled is not picked first", all(k >= 5 for k, _ in pick2) and sorted(k // 5 for k, _ in pick2) == [1, 2], pick2)

check("asking for more than there is returns what there is", len(d_optimal_order(fps, empty, cand[:4], 10)) == 4)
check("nothing to pick from, or nothing to pick", d_optimal_order(fps, empty, [], 3) == [] and d_optimal_order(fps, empty, cand, 0) == [])
same = np.ones((6, 4))
pick3 = d_optimal_order(same, np.zeros((0, 4)), list(range(6)), 3)
check("identical structures do not crash and give no gain", [k for k, _ in pick3] == [0, 1, 2] and all(g == 0.0 for _, g in pick3), pick3)

# ---- inside select() ---------------------------------------------------------------------------
u = np.concatenate([np.full(5, 0.05), np.full(5, 0.5), np.full(5, 0.6)])        # cluster 0 is "well known" (below lo)
res = select(u, fps, empty, SelectionParams(n_select=3, lo=0.1, hi=1.0, method="d_optimal"))
sel = res.selected()
check("d_optimal selects exactly n_select", len(sel) == 3 and [r.rank for r in sel] == [1, 2, 3], res.counts())
check("every pick carries its gain", all(r.gain is not None and r.gain >= 0 for r in sel))
check("the committee thresholds do not rule: a well-known structure is picked when it adds coverage", sorted(r.index // 5 for r in sel) == [0, 1, 2] and any(u[r.index] < 0.1 for r in sel))
res_c = select(u, fps, empty, SelectionParams(n_select=3, lo=0.1, hi=1.0))
check("the default method is unchanged and carries no gain", all(r.gain is None for r in res_c.selected()) and SelectionParams().method == "committee")
check("the default method still skips the well-known cluster", all(u[r.index] >= 0.1 for r in res_c.selected()))
f3 = np.array([[0.0, 0.0], [3.0, 0.0], [0.0, 9.0]])
res_f = select(np.array([0.5, 0.5, 5.0]), f3, np.zeros((0, 2)), SelectionParams(n_select=3, lo=0.1, hi=1.0, method="d_optimal"))
check("a structure flagged as unphysical is never picked", res_f.records[2].status == FLAGGED and len(res_f.selected()) == 2, res_f.counts())
try:
    select(u[:3], fps[:3], empty, SelectionParams(method="nonsense")); check("an unknown method is refused", False)
except ValueError:
    check("an unknown method is refused", True)

# ---- the sentence ------------------------------------------------------------------------------
r0 = sel[0]
t = explain(r0, res, "tr", "Ti1", "s000001")
e = explain(r0, res, "en", None, "s000001")
check("the explanation names the method and the gain", "D-optimallik" in t and "bilgi kazancı" in t and "Ti1" in t and "D-optimality" in e and "information gain" in e, (t, e))
r_old = res_c.selected()[0]
check("the committee sentence is unchanged", "committee kuvvet farkı" in explain(r_old, res_c, "tr") and "D-optimallik" not in explain(r_old, res_c, "tr"))

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} passed")
if failed:
    print("FAILED:", failed)
    sys.exit(1)
