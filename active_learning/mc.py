"""Monte Carlo sampling of structures (plan item 2.2): Metropolis chains with a model make candidate structures.

The job of this module is to *generate candidates* for the pool; choosing which of them go to DFT is left to the selection
step (committee spread or D-optimality). First stage: moves are single-atom displacements and small all-atom shakes.
Swapping species, moving vacancies or dopants is not in yet.

Honest limits, written into every report:
* the chain trusts the model: where the model is wrong, the chain visits wrong regions;
* snapshots of one chain are correlated. The report gives the acceptance rate, the autocorrelation time and the number of
  effective (independent) snapshots; if that number is well below the number kept, thin more or run longer;
* the step width is tuned during the equilibration phase only and then frozen, so the production chain is a proper
  Markov chain; whether equilibration was long enough cannot be proven from the numbers, only hinted at.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

from services.i18n.decimals import shown

from .mcstats import chain_summary

ACC_LOW, ACC_HIGH = 0.10, 0.70       # acceptance outside this range: step too large / too small (default guesses)


@dataclass
class MCParams:
    temperature_k: float = 300.0
    n_equil: int = 500        # steps thrown away before sampling (the step width is tuned here)
    n_prod: int = 2000        # steps of the production chain
    thin: int = 20            # keep one snapshot every `thin` production steps
    step: float = 0.05        # starting width of a single-atom displacement, A
    p_all: float = 0.1        # probability that a step shakes all atoms (with a smaller width) instead of one atom
    adapt: bool = True
    seed: int = 0

    def validate(self) -> None:
        if not self.temperature_k > 0:
            raise ValueError("temperature must be positive")
        if self.n_equil < 0 or self.n_prod < 1 or self.thin < 1:
            raise ValueError("n_equil must be >= 0, n_prod and thin >= 1")
        if self.thin > self.n_prod:
            raise ValueError("thin cannot be larger than the number of production steps")
        if not self.step > 0:
            raise ValueError("step must be positive")
        if not 0.0 <= self.p_all <= 1.0:
            raise ValueError("p_all must be between 0 and 1")

    def to_dict(self) -> dict:
        return asdict(self)


def run_mc(backend, member: dict, frames: list, params: MCParams | None = None, log=None, cancel=None) -> dict:
    """Run one chain per start structure. Returns ``{"params", "member", "chains", "summary", "warnings", "samples"}``.

    ``warnings`` is a list of ``{"code", "chain"?, "value"?}``; the words are made by ``mc_lines``."""
    p = params or MCParams()
    p.validate()
    if not frames:
        raise ValueError("no start structures")
    raw, snaps = backend.monte_carlo(member, list(frames), temperature_k=p.temperature_k, n_equil=p.n_equil, n_prod=p.n_prod,
                                     thin=p.thin, step=p.step, p_all=p.p_all, adapt=p.adapt, seed=p.seed, log=log, cancel=cancel)
    chains, warnings = [], []
    good = set()
    for r in raw:
        k = r["index"]
        if r.get("error"):
            chains.append({"index": k, "error": r["error"]})
            warnings.append({"code": "error", "chain": k, "value": r["error"]})
            continue
        s = chain_summary(r["energies"], p.thin)
        row = {"index": k, "n_atoms": r["n_atoms"], "acceptance_equil": r["acceptance_equil"], "acceptance_prod": r["acceptance_prod"],
               "step_final": r["step_final"], **s}
        chains.append(row)
        good.add(k)
        if r["acceptance_prod"] < ACC_LOW:
            warnings.append({"code": "acc_low", "chain": k, "value": r["acceptance_prod"]})
        elif r["acceptance_prod"] > ACC_HIGH:
            warnings.append({"code": "acc_high", "chain": k, "value": r["acceptance_prod"]})
        if not s["tau_reliable"]:
            warnings.append({"code": "tau_unreliable", "chain": k, "value": s["tau"]})
        if s["n_saved"] and s["ess_saved"] < 0.5 * s["n_saved"]:
            warnings.append({"code": "ess_low", "chain": k, "value": s["ess_saved"]})
    samples = []
    for a in snaps:
        k = int(a.info.get("mc_chain", -1))
        if k not in good:
            continue
        base = frames[k].info.get("source", f"structure{k + 1}") if 0 <= k < len(frames) else "structure"
        a.info["source"] = f"{base}|MC{p.temperature_k:g}K#{int(a.info.get('mc_step', 0))}"
        samples.append(a)
    ok = [c for c in chains if "error" not in c]
    if not samples:
        warnings.append({"code": "no_samples"})
    summary = {"n_chains": len(chains), "n_ok": len(ok), "n_saved": len(samples),
               "ess_total": float(sum(c["ess_saved"] for c in ok)),
               "acceptance_mean": float(sum(c["acceptance_prod"] for c in ok) / len(ok)) if ok else float("nan")}
    return {"params": p.to_dict(), "member": member.get("label", "member"), "chains": chains, "summary": summary,
            "warnings": warnings, "samples": samples}


def mc_lines(res: dict | None, tr: bool) -> list:
    """Report lines for a Monte Carlo run (numbers copied from ``res``; nothing is interpreted beyond the stated limits)."""
    if not res:
        return []
    p, s = res["params"], res["summary"]
    out = [(f"Monte Carlo ({res['member']}, {p['temperature_k']:g} K): {s['n_ok']}/{s['n_chains']} zincir, {p['n_equil']} denge adımı atıldı, "
            f"{p['n_prod']} üretim adımı, her {p['thin']} adımda bir kare; {s['n_saved']} kare, etkin bağımsız örnek sayısı ≈ {s['ess_total']:.1f}; "
            f"ortalama kabul oranı {s['acceptance_mean']:.2f}" if tr else
            f"Monte Carlo ({res['member']}, {p['temperature_k']:g} K): {s['n_ok']}/{s['n_chains']} chains, {p['n_equil']} equilibration steps discarded, "
            f"{p['n_prod']} production steps, one snapshot every {p['thin']} steps; {s['n_saved']} snapshots, effective independent samples ≈ {s['ess_total']:.1f}; "
            f"mean acceptance {s['acceptance_mean']:.2f}")]
    for w in res["warnings"]:
        c, k, v = w["code"], w.get("chain", -1) + 1, w.get("value")
        if c == "error":
            out.append(f"MC zinciri {k} çalışmadı: {v}" if tr else f"MC chain {k} did not run: {v}")
        elif c == "acc_low":
            out.append(f"MC zinciri {k}: kabul oranı çok düşük ({v:.2f}); adım çok büyük, zincir takılıyor" if tr else
                       f"MC chain {k}: acceptance very low ({v:.2f}); step too large, the chain sticks")
        elif c == "acc_high":
            out.append(f"MC zinciri {k}: kabul oranı çok yüksek ({v:.2f}); adım çok küçük, yapı uzayı yavaş taranıyor" if tr else
                       f"MC chain {k}: acceptance very high ({v:.2f}); step too small, the space is explored slowly")
        elif c == "tau_unreliable":
            out.append(f"MC zinciri {k}: özilinti süresi güvenilir kestirilemedi (zincir çok kısa ya da enerji değişmiyor); örnek sayısı abartılı olabilir" if tr else
                       f"MC chain {k}: autocorrelation time could not be estimated reliably (chain too short or energy constant); the sample count may be overstated")
        elif c == "ess_low":
            out.append(f"MC zinciri {k}: kareler hâlâ ilişkili (etkin örnek {v:.1f}); daha seyrek kare alın ya da zinciri uzatın" if tr else
                       f"MC chain {k}: snapshots are still correlated (effective samples {v:.1f}); thin more or run longer")
        elif c == "no_samples":
            out.append("MC hiç kare üretmedi" if tr else "MC produced no snapshots")
    out.append("Not: zincir modele güvenir; model yanlışsa yanlış bölgeleri tarar. Denge süresinin yeterli olduğu sayılardan kanıtlanamaz." if tr else
               "Note: the chain trusts the model; where it is wrong the chain visits wrong regions. That equilibration was long enough cannot be proven from these numbers.")
    return [shown(x, "tr" if tr else "en") for x in out]
