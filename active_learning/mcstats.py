"""Statistics of a Metropolis chain (plan item: Monte Carlo sampling).

Successive samples of a Markov chain are correlated, so N samples are worth fewer than N independent ones.
``integrated_autocorr_time`` estimates how many steps it takes for the chain to forget its past (Sokal's automatic
windowing) and ``effective_samples`` turns that into the number of independent samples. Without this a validation set
taken from a chain would look larger and more independent than it is. Only numbers go in and out.
"""
from __future__ import annotations

import numpy as np

WINDOW_C = 5.0   # Sokal's window constant
MIN_TAUS = 50    # a series shorter than this many autocorrelation times underestimates its own tau


def integrated_autocorr_time(x, c: float = WINDOW_C) -> dict:
    """Integrated autocorrelation time of the series ``x`` in steps, plus whether the estimate can be trusted.

    ``tau`` is at least 1. ``reliable`` is False when the series is shorter than ``MIN_TAUS`` autocorrelation times (tau then
    comes out too small) or has no variation at all (then ``tau`` is the series length, the worst case)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 4 or not np.all(np.isfinite(x)):
        return {"tau": float(max(n, 1)), "reliable": False, "window": 0}
    x = x - x.mean()
    var = float(np.dot(x, x)) / n
    if var <= 1e-300:
        return {"tau": float(n), "reliable": False, "window": 0}
    f = np.fft.rfft(x, 2 * n)
    acov = np.fft.irfft(f * np.conjugate(f))[:n] / n
    rho = acov / acov[0]
    tau_m = 1.0 + 2.0 * np.cumsum(rho[1:])           # tau_m[k] = tau using lags 1..k+1
    tau_m = np.concatenate([[1.0], tau_m])           # window M=0 -> 1
    m = np.arange(n)
    ok = np.nonzero(m >= c * tau_m)[0]
    if len(ok):
        w = int(ok[0])
        return {"tau": float(max(tau_m[w], 1.0)), "reliable": bool(n >= MIN_TAUS * max(tau_m[w], 1.0)), "window": w}
    return {"tau": float(max(tau_m[-1], 1.0)), "reliable": False, "window": n - 1}


def effective_samples(n: int, tau: float) -> float:
    """Number of independent samples worth n correlated ones (never more than n, never less than 1)."""
    if n <= 0:
        return 0.0
    return float(min(n, max(1.0, n / max(tau, 1.0))))


def chain_summary(energies, thin: int) -> dict:
    """Energy series of the production phase (one value per step) -> mean, scatter, tau and effective sample counts.

    ``n_saved`` is how many snapshots thinning keeps; ``ess_saved`` how many of them are worth independent ones
    (``min(n_saved, n/tau)``): when it is clearly below ``n_saved`` the snapshots are still correlated, so thin more."""
    e = np.asarray(energies, dtype=float)
    n = len(e)
    ac = integrated_autocorr_time(e)
    n_saved = n // max(1, thin)
    ess_chain = effective_samples(n, ac["tau"])
    return {"n_steps": n, "mean_energy": float(e.mean()) if n else float("nan"), "std_energy": float(e.std()) if n else float("nan"),
            "tau": ac["tau"], "tau_reliable": ac["reliable"], "ess_chain": ess_chain,
            "n_saved": int(n_saved), "ess_saved": float(min(n_saved, ess_chain)),
            "thin_needed": int(np.ceil(ac["tau"]))}
