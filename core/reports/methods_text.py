"""methods.txt for a finished Workbench job (plan stage 26).

From the job's results.json (with the worker's "provenance": package versions, model-weight files and their SHA-256)
and its settings, this writes a ready English methods paragraph with numbered references, then the details a reviewer
or a later reader needs: model, versions, weight file and hash, D3, device, precision, every step's settings and
the time it took. References come only from checked lists (active_learning.citations, active_learning.report and
the D3 papers below); nothing is written from memory. No GUI needed.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

# DFT-D3 papers as the Grimme group's DFT-D3 page asks them to be cited (checked on 20 December 2026 on that page,
# chemie.uni-bonn.de/grimme/de/software/dft-d3, and PubMed 20423165).
D3_REF = ("Grimme, S., Antony, J., Ehrlich, S. & Krieg, H. A consistent and accurate ab initio parametrization of density "
          "functional dispersion correction (DFT-D) for the 94 elements H-Pu. J. Chem. Phys. 132, 154104 (2010). "
          "doi:10.1063/1.3382344")
QHA_REF = ("Togo, A., Chaput, L., Tanaka, I. & Hug, G. First-principles phonon calculations of thermal expansion in Ti3SiC2, Ti3AlC2, and Ti3GeC2. "
           "Phys. Rev. B 81, 174301 (2010). https://doi.org/10.1103/PhysRevB.81.174301")
P3PY_REF = ("Togo, A., Chaput, L. & Tanaka, I. Distributions of phonon lifetimes in Brillouin zones. Phys. Rev. B 91, 094306 (2015). "
            "https://doi.org/10.1103/PhysRevB.91.094306")
LBTE_REF = ("Chaput, L. Direct solution to the linearized phonon Boltzmann equation. Phys. Rev. Lett. 110, 265506 (2013). "
            "https://doi.org/10.1103/PhysRevLett.110.265506")
D3_BJ_REF = ("Grimme, S., Ehrlich, S. & Goerigk, L. Effect of the damping function in dispersion corrected density "
             "functional theory. J. Comput. Chem. 32, 1456 (2011). doi:10.1002/jcc.21759")

DEBYE_REF = ("Anderson, O. L. A simplified method for calculating the Debye temperature from elastic constants. J. Phys. Chem. Solids 24, 909 (1963).")
CHEN_REF = ("Chen, X.-Q., Niu, H., Li, D. & Li, Y. Modeling hardness of polycrystalline materials and bulk metallic glasses. Intermetallics 19, 1275-1281 (2011).")
TIAN_REF = ("Tian, Y., Xu, B. & Zhao, Z. Microscopic theory of hardness and design of novel superhard crystals. Int. J. Refract. Met. Hard Mater. 33, 93 (2012).")

FAMILY_PACKAGE = {"MACE_MP": "mace-torch", "MACE_OFF23": "mace-torch", "MACE_POLAR": "mace-torch", "MACE_OMOL": "mace-torch",
                  "MACE_MDP": "mace-torch", "MACE_ANICC": "mace-torch", "SevenNet": "sevenn", "ORB": "orb-models",
                  "ORB_v2": "orb-models", "MatterSim": "mattersim", "CHGNet": "chgnet"}
CUSTOM_PACKAGE = {"mace": "mace-torch", "sevenn": "sevenn", "mattersim": "mattersim", "chgnet": "chgnet"}
OPT_NAMES = {"BFGS": "BFGS", "LBFGS": "L-BFGS", "FIRE": "FIRE", "MDMin": "MDMin", "ODE": "ODE"}
EOS_NAMES = {"birchmurnaghan": "third-order Birch-Murnaghan", "vinet": "Vinet", "murnaghan": "Murnaghan",
             "sj": "stabilized jellium"}
THERMOSTATS = {"langevin": "a Langevin thermostat (friction {friction} fs⁻¹)",
               "bussi": "the Bussi stochastic velocity-rescaling thermostat (τ = {tdamp_fs} fs)",
               "nose_hoover": "a Nosé-Hoover thermostat (τ = {tdamp_fs} fs)",
               "berendsen": "a Berendsen thermostat (τ = {tdamp_fs} fs)",
               "andersen": "an Andersen thermostat (collision probability {andersen_prob})"}
BAROSTATS = {"mtk_iso": "an isotropic Martyna-Tobias-Klein barostat", "mtk_aniso": "an anisotropic Martyna-Tobias-Klein barostat",
             "berendsen_iso": "an isotropic Berendsen barostat", "berendsen_aniso": "an anisotropic Berendsen barostat"}
NEB_METHODS = {"ci": "climbing-image nudged elastic band (CI-NEB)", "neb": "nudged elastic band (NEB)",
               "neb_then_ci": "nudged elastic band method, followed by a climbing-image refinement (CI-NEB)"}


class _Refs:
    def __init__(self) -> None:
        self.items: list[str] = []

    def cite(self, *refs: str) -> str:
        nums = []
        for r in refs:
            if not r:
                continue
            if r not in self.items:
                self.items.append(r)
            nums.append(self.items.index(r) + 1)
        return f" [{', '.join(str(n) for n in nums)}]" if nums else ""


def _num(v: Any) -> str:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    return f"{x:g}"


def _g(v: Any) -> str:
    """A number for a sentence: whole numbers in full (1500000, not 1.5e+06); a value the job did not record is named as such."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return "[not recorded]" if v in (None, "") else str(v)
    return str(int(x)) if x == int(x) and abs(x) < 1e15 else f"{x:g}"


def _params(step: dict) -> dict:
    """The step's settings with the program's defaults filled in (what the worker actually used)."""
    given = {k: v for k, v in (step.get("params") or {}).items() if not str(k).startswith("_")}
    try:
        from core.workflow.step_params import params_for
        defs = params_for(str(step.get("id")), tuple(step.get("analyses") or ()))
    except Exception:
        return given
    vals = {d.name: d.default for d in defs}
    vals.update(given)
    kind = str(step.get("kind") or "bulk")
    shown = {d.name for d in defs if d.visible(vals, kind)}       # settings hidden for this choice were not used
    return {k: v for k, v in vals.items() if k in shown or k not in {d.name for d in defs}}


def model_label(res: dict, spec: dict | None) -> str:
    prov = res.get("provenance") or {}
    for v in ((spec or {}).get("model_name"), prov.get("model_name")):
        if v:
            return str(v)
    fam, var = res.get("model_family") or prov.get("model_family") or "", res.get("model_variant") or prov.get("model_variant") or ""
    return f"{fam} {var}".strip() or "the selected model"


def model_package(res: dict) -> str | None:
    prov = res.get("provenance") or {}
    fam = str(res.get("model_family") or prov.get("model_family") or "")
    if fam == "Custom":
        return CUSTOM_PACKAGE.get(str((prov.get("model_options") or {}).get("custom_type", "mace")))
    return FAMILY_PACKAGE.get(fam)


def _model_refs(res: dict) -> list[str]:
    prov = res.get("provenance") or {}
    fam = str(res.get("model_family") or prov.get("model_family") or "")
    var = str(res.get("model_variant") or prov.get("model_variant") or "")
    if fam == "Custom":
        fam = {"mace": "MACE_MP", "sevenn": "SevenNet", "mattersim": "MatterSim", "chgnet": "CHGNet"}.get(
            str((prov.get("model_options") or {}).get("custom_type", "mace")), "")
    try:
        from active_learning.citations import refs_for_member
        return refs_for_member({"family": fam, "variant": var})
    except Exception:
        return []


def _ase_ref() -> str:
    try:
        from active_learning.report import REFS
        return next(r for r in REFS if "atomic simulation environment" in r.lower())
    except Exception:
        return ""


def _mc_sentence(r: dict, p: dict) -> str:
    """Monte Carlo from what the worker reports it did (a job from before stage 44 has no method: it was Metropolis)."""
    m = r.get("method") or "metropolis"
    n, k = r.get("n_chains") or 1, r.get("search_steps")
    fixed = f" with {r['n_fixed']} atoms kept fixed" if r.get("n_fixed") else ""
    if m == "anneal":
        return (f"Low-energy structures were searched by simulated annealing{fixed} from {_g(p.get('anneal_t_max_k'))} to {_g(r.get('temperature_k'))} K "
                f"({n} run(s) of {_g(k)} hybrid Monte Carlo steps), followed by relaxation.")
    if m == "basin":
        return f"Low-energy structures were searched by basin hopping{fixed} ({n} run(s) of {_g(k)} steps, {_g(r.get('temperature_k'))} K)."
    alg = "hybrid (Hamiltonian) Monte Carlo" if m == "hmc" else "Metropolis Monte Carlo" + (" with parallel tempering" if r.get("tempering") else "")
    vol = r.get("volume") or {}
    ens = f"isothermal-isobaric ensemble at {_g(vol.get('pressure_gpa'))} GPa and" if vol else "canonical ensemble at"
    out = (f"Configurations{fixed} were sampled in the {ens} {_g(r.get('temperature_k'))} K by {alg}: {n} chain(s) of {_g(r.get('n_equil'))} equilibration and "
           f"{_g(r.get('n_prod'))} production steps; errors are from block averages")
    return out + (f", and the split R-hat of the energy was {r['rhat']:.3f}." if r.get("rhat") is not None else ".")


def _gcmc_sentence(r: dict, p: dict) -> str:
    """GCMC isotherm from what the worker reports it did; the pair check of stage 51 when it was done."""
    pts = r.get("points") or []
    if not pts:
        return "Grand-canonical Monte Carlo sampling was performed for the guest molecules."
    kind = r.get("pressure_kind") or "ideal"
    what = "fugacities" if kind == "fugacity" else "pressures"
    host = "the host atoms were also allowed to move" if str(p.get("framework")) == "free" else "the host was kept rigid"
    if r.get("gases"):
        return _gcmc_mixture_sentence(r, pts, kind, what, host)
    out = (f"Adsorption of {r.get('molecule', 'the guest')} was sampled by grand-canonical Monte Carlo with rigid molecules at {_g(r.get('temperature_k'))} K and "
           f"{what} of {', '.join(_g(q.get('value_kpa')) for q in pts)} kPa ({_g(r.get('n_equil'))} equilibration and {_g(r.get('n_prod'))} production steps "
           f"per point); {host}")
    out += {"pr": ", and fugacities were obtained from the Peng-Robinson equation of state.",
            "fugacity": "."}.get(kind, ", and the gas was treated as ideal.")
    c = r.get("pair_check") or {}
    if c.get("reference_kj_mol") is not None:
        out += (f" The lowest interaction energy of two {r.get('molecule', 'guest')} molecules is {c['e_min_kj_mol']:.2f} kJ/mol with this model and "
                f"{c['reference_kj_mol']:.2f} kJ/mol from ab initio calculations ({c.get('reference')}).")
    return out


def _gcmc_mixture_sentence(r: dict, pts: list, kind: str, what: str, host: str) -> str:
    gases = r["gases"]
    names = " + ".join(g["label"] for g in gases)
    out = (f"Competitive adsorption of a gas mixture ({', '.join(str(g['label']) + ' ' + _g(100 * g['y']) + ' mol%' for g in gases)}) was sampled by grand-canonical Monte Carlo with "
           f"rigid molecules at {_g(r.get('temperature_k'))} K and total {what} of {', '.join(_g(q.get('value_kpa')) for q in pts)} kPa ({_g(r.get('n_equil'))} equilibration and "
           f"{_g(r.get('n_prod'))} production steps per point; insertions, deletions, rigid moves"
           + (" and identity changes" if (r.get("moves") or {}).get("identity") else "") + f"); {host}")
    if kind == "pr":
        k = [f"{x['pair']} {x['k']:g}" for x in r.get("pr_kij") or []]
        given = any(x["k"] for x in r.get("pr_kij") or [])
        out += (", and fugacities were obtained from the Peng-Robinson equation of state with van der Waals mixing rules "
                + (f"(binary interaction parameters: {', '.join(k)})." if given else "(all binary interaction parameters set to zero)."))
    else:
        out += "." if kind == "fugacity" else ", and the gas was treated as ideal."
    out += (" The selectivity is S = (x1/x2)/(y1/y2) with adsorbed (x) and gas-phase (y) mole fractions; isosteric heats of the components follow from the covariances of the "
            "interaction energy (the energies of the isolated molecules subtracted) and the molecule counts, "
            + ("with the residual enthalpy of the gas from the same equation of state." if kind == "pr" else "taking the gas phase as ideal."))
    refs = [c for c in r.get("pair_checks") or [] if c.get("reference_kj_mol") is not None]
    if refs:
        out += (f" Lowest pair energies of the guests ({names}) with this model and from ab initio calculations: "
                + "; ".join(f"{c.get('molecules')} {c['e_min_kj_mol']:.2f} and {c['reference_kj_mol']:.2f} kJ/mol ({c.get('reference')})" for c in refs) + ".")
    return out


def _held(p: dict, r: dict) -> str:
    """How many atoms were held fixed (from the result; older results: only that some were, when a rule was chosen)."""
    n = r.get("n_fixed")
    if n:
        return f", with {n} atoms held in place."
    if n is None and str(p.get("fix", "auto")) not in ("none", "auto"):
        return ", with the chosen atoms held in place."
    return "."


def _elastic_axes(r: dict, what: str = "They refer") -> str:
    """Along which axes the elastic constants (or another tensor) stand (nothing for a layer and for results without that information)."""
    if r.get("dimension") == "2D" or not r.get("c_axes"):
        return ""
    if r["c_axes"] != "crystal":
        return f" {what} to the Cartesian axes of the computed cell, not to those of a conventional cell."
    where = {"abc": "x ∥ a, y ∥ b, z ∥ c", "ac": "x ∥ a, z ∥ c, y normal to both", "bc": "y ∥ b, z ∥ c, x normal to both", "c": "z ∥ c, x in the a–c plane"}[r["c_axes_rule"]]
    a, b, c, al, be, ga = r["c_axes_cell"]
    ang = "".join(f", {n} = {x:.1f}°" for n, x in zip("αβγ", (al, be, ga)) if abs(x - 90) > 0.05)
    return f" {what} to the axes of the conventional cell ({r['c_axes_space_group'].split(' (')[0]}, a = {a:.3f} Å, b = {b:.3f} Å, c = {c:.3f} Å{ang}): {where}."


def _engineering(r: dict, refs: "_Refs | None") -> str:
    """The Debye temperature and the hardness of an elastic step; nothing for a layer, an unstable crystal and older results."""
    g = r.get("engineering")
    if not g:
        return ""
    cite = refs.cite if refs is not None else lambda *_r: ""
    chen = g.get("hardness_chen_gpa") is not None
    how = (f"the empirical models of Chen et al.{cite(CHEN_REF)} and Tian et al.{cite(TIAN_REF)}" if chen else f"the empirical model of Tian et al.{cite(TIAN_REF)}")
    return (f" The Debye temperature was estimated from the Voigt-Reuss-Hill moduli and the density through the mean sound velocity{cite(DEBYE_REF)}, "
            f"and the Vickers hardness from the moduli with {how}; the hardness is an estimate, not a measurement.")


def step_sentence(step: dict, res: dict | None = None, refs: "_Refs | None" = None) -> str:
    sid = str(step.get("id"))
    p = _params(step)
    r = (step.get("results") or {}) if isinstance(step, dict) else {}
    opt = OPT_NAMES.get(str(p.get("optimizer", "BFGS")), str(p.get("optimizer", "BFGS")))
    if sid == "sp":
        return "Single-point energies, forces and stresses were evaluated for the input structure."
    if sid == "opt":
        s = (f"Atomic positions were relaxed with the {opt} optimiser until the largest residual force was below "
             f"{_num(p.get('fmax'))} eV/Å (at most {_num(p.get('steps'))} steps)")
        return s + _held(p, r)
    if sid == "cell":
        press = float(p.get("pressure_gpa", 0.0) or 0.0)
        return (f"Atomic positions and lattice vectors were relaxed together with ASE's unit-cell filter "
                f"{'at zero external pressure' if press == 0 else f'at an external pressure of {_num(press)} GPa'}, "
                f"using the {opt} optimiser until the largest residual force was below {_num(p.get('fmax'))} eV/Å "
                f"(at most {_num(p.get('steps'))} steps).")
    if sid == "eos":
        ions = p.get("relax_ions") in (True, "True", "true", 1)
        if r.get("cell_shape") == "relaxed":
            relax = (f" (linear), with the cell shape{' and the atomic positions' if ions else ''} relaxed at each fixed volume to {_num(r.get('shape_fmax_ev_a', p.get('fmax')))} eV/Å"
                     f"{'' if ions else ' at constant fractional coordinates'}")
        else:
            relax = " isotropic strain" + (f", relaxing the atomic positions at each volume to {_num(p.get('fmax'))} eV/Å" if ions else "")
        return (f"The equation of state was obtained from {_num(p.get('points'))} energy-volume points within "
                f"±{_num(p.get('strain_pct'))} %{relax}, fitted with the "
                f"{EOS_NAMES.get(str(p.get('eos_type')), str(p.get('eos_type')))} equation of state.")
    if sid == "elastic":
        relax = (f", relaxing the atomic positions in each strained cell to {_num(p.get('fmax'))} eV/Å"
                 if p.get("relax_ions") in (True, "True", "true", 1) else "")
        return (f"Elastic constants were obtained from the stress-strain relation using finite strains of up to "
                f"±{_num(p.get('strain_pct'))} % ({_num(p.get('points'))} strains per component){relax}." + _elastic_axes(r) + _engineering(r, refs))
    if sid in ("nvt", "npt", "nve"):
        steps, dt = float(p.get("steps", 0) or 0), float(p.get("timestep_fs", 1.0) or 1.0)
        s = (f"Molecular dynamics was run in the {sid.upper()} ensemble"
             + ("" if sid == "nve" else f" at {_num(p.get('temperature_k'))} K")
             + f" for {_num(steps)} steps with a {_num(dt)} fs time step ({_num(round(steps * dt / 1000.0, 3))} ps)")
        if sid == "nvt":
            th = THERMOSTATS.get(str(p.get("thermostat", "langevin")))
            if th:
                s += ", using " + th.format(**{k: _num(v) for k, v in p.items()})
        if sid == "npt":
            bs = BAROSTATS.get(str(p.get("barostat", "mtk_iso")), str(p.get("barostat")))
            s += f", using {bs} at {_num(p.get('pressure_bar'))} bar"
        if str(p.get("supercell", "1x1x1")) not in ("1x1x1", "", "auto"):
            s += f" in a {p.get('supercell')} supercell"
        eq = float(p.get("equil_fraction", 0.5) or 0.0)
        s += f"; the first {_num(round(eq * 100))} % of the trajectory was discarded as equilibration" if eq > 0 else ""
        an = list(step.get("analyses") or ())
        if "msd" in an:
            s += (f"; the diffusion coefficient was obtained from a linear fit of the mean-square displacement between "
                  f"{_num(p.get('msd_fit_start_pct'))} % and {_num(p.get('msd_fit_end_pct'))} % of the lag time")
            msd = (r or {}).get("msd") or {}
            if msd.get("per_molecule"):
                s += f", using the centres of mass of the {', '.join(msd['per_molecule'])} molecules"
            s += {"framework": ", after removing the drift of the framework's centre of mass", "all": ", after removing the drift of the system's centre of mass"}.get(str(msd.get("reference")), "")
        if "rdf" in an:
            s += f"; radial distribution functions were averaged up to {_num(p.get('rdf_rmax'))} Å"
        return s + "."
    if sid == "phon":
        sc = r.get("supercell") or p.get("supercell", "auto")
        if isinstance(sc, (list, tuple)):
            sc = "x".join(str(int(x)) for x in sc[:3]) if all(isinstance(x, (int, float)) for x in sc[:3]) else str(sc)
        sc_txt = (f"a supercell at least {_num(p.get('min_length_a'))} Å long in each direction" if str(sc) == "auto"
                  else f"a {sc} supercell")
        return (f"Phonons were computed with the finite-displacement method (displacement {_num(p.get('delta'))} Å) in "
                f"{sc_txt}; the phonon density of states used a {_num(p.get('dos_mesh'))}³ q-point mesh and thermodynamic "
                f"functions were evaluated in the harmonic approximation up to {_num(p.get('t_max'))} K."
                + (f" The band path is that of the Brillouin zone of the computed cell ({r['band_lattice']}"
                   + (f", {r['cells_per_primitive']} primitive cells: the branches are folded" if (r.get("cells_per_primitive") or 1) > 1 else "") + ")." if r.get("band_lattice") else ""))
    if sid == "qha":
        sc = r.get("supercell") or p.get("supercell", "auto")
        sc = "x".join(str(int(x)) for x in sc) if isinstance(sc, (list, tuple)) else str(sc)
        press = float(p.get("pressure_gpa", 0.0) or 0.0)
        used = sum(bool(x) for x in r.get("used") or []) or p.get("points")
        shape = ("relaxing the cell shape and the atomic positions at constant volume" if r.get("cell_shape") == "relaxed" else "scaling the cell isotropically and relaxing the atomic positions")
        return (f"Thermal expansion was obtained in the quasi-harmonic approximation{refs.cite(QHA_REF) if refs else ''}: phonons were computed with the finite-displacement method "
                f"(displacement {_num(p.get('delta'))} Å, {'a supercell at least ' + _num(p.get('min_length_a')) + ' Å long in each direction' if sc == 'auto' else 'a ' + sc + ' supercell'}) at "
                f"{_num(used)} volumes between {_num(p.get('vol_min_pct'))} % and {_num(p.get('vol_max_pct'))} % of the relaxed volume, {shape} to {_num(p.get('fmax'))} eV/Å. At each temperature the "
                f"Helmholtz energy F(V, T) = E(V) + F_vib(V, T), with F_vib from a {_num(p.get('dos_mesh'))}³ q-point mesh, was fitted with the third-order Birch-Murnaghan equation of state"
                f"{'' if press == 0 else f' and F + pV was minimised at p = {_num(press)} GPa'}; the volume, the thermal expansion coefficient, the isothermal bulk modulus and "
                f"C_p = C_V + α²·B_T·V·T follow from the minimum. Electronic excitations and anharmonicity beyond the volume dependence of the phonons were not included; "
                f"no LO-TO splitting was applied (the potential gives no Born charges)."
                + ("" if r.get("cell_shape") != "relaxed" or not r.get("c_axes") else " The expansion along a, b and c is given for the "
                   + (f"conventional cell ({r['c_axes_space_group'].split(' (')[0]})." if r["c_axes"] == "crystal" else "edges of the computed cell.")))
    if sid == "bte":
        sc = "x".join(str(int(x)) for x in r["supercell"]) if r.get("supercell") else str(p.get("supercell", "auto"))
        sc2 = "x".join(str(int(x)) for x in r["fc2_supercell"]) if r.get("fc2_supercell") else sc
        cut = float(p.get("pair_cutoff_a", 0.0) or 0.0)
        grain = float(p.get("grain_um", 0.0) or 0.0)
        full = r.get("solution", p.get("bte_solution")) == "lbte"
        return (f"The lattice thermal conductivity was obtained from the linearised phonon Boltzmann equation with phono3py{refs.cite(P3PY_REF) if refs else ''}, "
                f"{'solved directly with the full collision matrix' + (refs.cite(LBTE_REF) if refs else '') if full else 'solved in the relaxation-time approximation'}. "
                f"Third-order force constants were computed by finite displacements of {_num(p.get('delta'))} Å in {_num(r.get('n_displaced', 0))} symmetry-inequivalent supercells ({sc}"
                f"{', atom pairs up to ' + _num(cut) + ' Å' if cut else ''}), second-order force constants in a {sc2} supercell. Three-phonon scattering "
                f"{'and scattering by the natural isotope distribution were' if r.get('isotopes', True) else 'was'} evaluated on a {r.get('mesh_final', '[not recorded]')} q-point mesh with the linear tetrahedron method"
                f"{f', with boundary scattering for a size of {_num(grain)} µm' if grain else ''}. "
                + ("The non-analytical term correction used Born charges and a dielectric constant from DFT. " if r.get("nac") else "No non-analytical term correction (LO-TO splitting) was applied. ")
                + "Four-phonon scattering, the temperature dependence of the force constants and the electronic contribution were not included."
                + _elastic_axes(r, "The components of the conductivity tensor refer"))
    if sid in ("freq", "ir"):
        s = (f"Vibrational frequencies were obtained from finite differences (displacement {_num(p.get('delta'))} Å"
             + (f", {p.get('nfree')}-point stencil" if sid == "freq" else "") + ") in the harmonic approximation")
        if sid == "freq":
            s += f"; zero-point energies and thermal corrections refer to {_num(p.get('temperature_k'))} K"
        return s + "."
    if sid == "neb":
        return (f"Minimum-energy paths were obtained with the {NEB_METHODS.get(str(p.get('method')), 'nudged elastic band method')} "
                f"using {_num(p.get('n_images'))} intermediate images ({p.get('interpolation', 'idpp')} interpolation, spring "
                f"constant {_num(p.get('k'))} eV/Å²) and the {OPT_NAMES.get(str(p.get('optimizer')), p.get('optimizer'))} "
                f"optimiser to a residual force below {_num(p.get('fmax'))} eV/Å" + _held(p, r))
    if sid == "ts":
        return "Transition states were refined with the dimer method."
    if sid == "mc":
        return _mc_sentence(step.get("results") or {}, p)
    if sid == "gcmc" and (step.get("results") or {}).get("mode") == "widom":
        return (f"Henry constants were computed by Widom test-particle insertion ({_g((step['results']).get('n_insertions'))} insertions, "
                f"rigid host and guest) at {_g(p.get('temperature_k'))} K.")
    if sid == "gcmc":
        return _gcmc_sentence(step.get("results") or {}, p)
    names = {"ads": "Adsorption energies were computed on the relaxed surface sites.",
             "surf": "Surface energies were computed from relaxed slabs and the bulk reference.",
             "vac": "Vacancy formation energies were computed in a supercell with relaxed atomic positions.",
             "defect": "Neutral point-defect formation energies were computed as E_f = E(defect) − E(host) − Σ n_i μ_i in "
                       "the same supercell, with μ_i ranging over the host's stability region (elemental and competing "
                       "phases relaxed with the same model); charged defects were not considered.",
             "hull": "Formation energies and energies above the convex hull were computed with every reference phase "
                     "relaxed with the same model; gas elements were referenced to half the energy of the isolated "
                     "molecule, and no empirical energy corrections were applied.",
             "ce": "A cluster expansion was fitted with icet and sampled with Monte Carlo."}
    return names.get(sid, f"A '{sid}' calculation was carried out.")


def _fmt_time(sec: Any) -> str:
    try:
        s = int(round(float(sec)))
    except (TypeError, ValueError):
        return "–"
    return f"{s // 3600:d} h {(s % 3600) // 60:02d} min {s % 60:02d} s" if s >= 3600 else f"{s // 60:d} min {s % 60:02d} s"


def build(res: dict, spec: dict | None = None, job_id: str = "") -> str:
    """The text of methods.txt."""
    prov = res.get("provenance") or {}
    pk = prov.get("packages") or {}
    refs = _Refs()
    model = model_label(res, spec)
    pkg = model_package(res)
    pkg_txt = f"{pkg} {pk[pkg]}" if pkg and pk.get(pkg) else (pkg or "")
    ase_v = pk.get("ase", "")
    para = [f"All calculations used the {model} machine-learning interatomic potential{refs.cite(*_model_refs(res))}"
            + (f" ({pkg_txt})" if pkg_txt else "")
            + f", driven through the Atomic Simulation Environment{(' (ASE ' + ase_v + ')') if ase_v else ' (ASE)'}{refs.cite(_ase_ref())}."]
    weights = prov.get("weights") or []
    if weights:
        w = weights[0]
        para.append(f"The model parameters were read from the file {w.get('name')} (SHA-256 {str(w.get('sha256', ''))[:16]}…; "
                    f"the full hash is given below).")
    d3 = str(prov.get("d3_dispersion") or ("none" if prov else (spec or {}).get("d3_dispersion")) or "none")
    d3_asked = str(prov.get("d3_requested") or (spec or {}).get("d3_dispersion") or "none")
    if d3 in ("bj", "zero"):
        para.append("Dispersion interactions were added with Grimme's DFT-D3 correction with "
                    + ("Becke-Johnson damping" if d3 == "bj" else "zero damping")
                    + refs.cite(D3_REF, D3_BJ_REF if d3 == "bj" else "")
                    + " (PBE parameters, torch-dftd" + (f" {pk['torch-dftd']}" if pk.get("torch-dftd") else "") + ").")
    seen = []
    for s in (res.get("structures") or [{}])[0].get("steps") or []:
        if s.get("status") == "skipped":
            continue
        sent = step_sentence(s, res, refs)
        if sent not in seen:
            seen.append(sent)
    para.extend(seen)
    ebs = [(s.get("results") or {}).get("errorbars") for s in (res.get("structures") or [{}])[0].get("steps") or []]
    ebs = [e for e in ebs if e and e.get("members")]
    if ebs:
        others = [m.split("/", 1)[-1] for m in ebs[0]["members"][1:]]
        para.append("Error bars are the sample standard deviation of the property over a committee of the main model and "
                    f"{len(others)} other model{'s' if len(others) != 1 else ''} of the same family ({', '.join(others)}), "
                    "evaluated at the geometries obtained with the main model (without D3); the geometries were not "
                    "relaxed again with each model, so they are a lower bound of the model error.")
        if any(e.get("out_of_distribution") for e in ebs):
            para.append("For at least one structure the committee members disagreed beyond 0.15 eV/Å in force or "
                        "25 meV/atom in energy, which suggests a configuration outside the training data.")
    dev = str(prov.get("device") or res.get("device") or "cpu")
    prec = str(prov.get("precision") or (spec or {}).get("precision") or "")
    prec_txt = {"float64": "double (float64)", "float32": "single (float32)"}.get(prec, prec)
    para.append(f"The calculations ran on {'a GPU' if dev.startswith('cuda') else 'the CPU'}"
                + (f" in {prec_txt} precision" if prec_txt else "") + f" and took {_fmt_time(res.get('time_s'))} of wall time.")
    try:
        from core.version import APP_NAME, __version__, CITATION_TEXT
        para.append(f"The workflow was set up and run with {APP_NAME} {__version__}{refs.cite(CITATION_TEXT)}.")
    except Exception:
        pass

    lines = ["METHODS (ready to paste; check the wording against your own study)", "=" * 66, ""]
    lines += _wrap(" ".join(para))
    lines += ["", "References", "-" * 10]
    lines += [f"[{i}] {r}" for i, r in enumerate(refs.items, 1)]
    lines += ["", "", "DETAILS", "=" * 66]
    det = [("Job", job_id or Path(str(res.get("output_dir", ""))).name),
           ("Written", time.strftime("%Y-%m-%d %H:%M")),
           ("Model", model),
           ("Model family / variant", f"{res.get('model_family') or prov.get('model_family') or ''} / "
                                      f"{res.get('model_variant') or prov.get('model_variant') or ''}"),
           ("Device / precision", f"{dev} / {prec or '–'}"),
           ("D3 dispersion", d3 if d3 == d3_asked or d3_asked == "none" else
            f"{d3} (asked for: {d3_asked}; not added: {_english(prov, prov.get('d3_note')) or 'not supported by this model'})"),
           ("Wall time", _fmt_time(res.get("time_s"))),
           ("Platform", prov.get("platform", "–"))]
    opts = {k: v for k, v in (prov.get("model_options") or {}).items() if v not in ("", None)}
    if opts:
        det.append(("Model options", ", ".join(f"{k}={v}" for k, v in opts.items())))
    lines += [f"{k:<24}{v}" for k, v in det]
    lines += ["", "Software versions (model environment)"]
    lines += [f"  {k:<22}{v}" for k, v in pk.items()] or ["  (not recorded: job run by an older version)"]
    lines += ["", "Model weight files"]
    if weights:
        for w in weights:
            lines += [f"  {w.get('name')}  ({_size(w.get('size_bytes'))})", f"    path    {w.get('path')}",
                      f"    SHA-256 {w.get('sha256') or '(file too large to hash)'}"]
    else:
        lines += ["  (none recorded: the model ships its weights inside its package, or the job ran with an older version)"]
    from services.calculators.mlip_worker import STEP_NAMES, headline_in, said_in      # the job may have run in Turkish; this text is English
    for s_i, st in enumerate(res.get("structures") or []):
        lines += ["", f"Structure {s_i + 1}: {st.get('name')} ({st.get('formula')}, {st.get('natoms')} atoms, {st.get('kind')})"]
        for k, step in enumerate(st.get("steps") or [], 1):
            p = _params(step)
            lines.append(f"  {k}. {STEP_NAMES.get(step.get('id'), ('', step.get('name') or step.get('id')))[1]}  [{step.get('status')}]"
                         + (f"  {float(step.get('time_s') or 0):.1f} s" if step.get("time_s") else ""))
            if p:
                lines.append("     " + ", ".join(f"{a}={_num(b) if isinstance(b, (int, float)) and not isinstance(b, bool) else b}"
                                                for a, b in p.items()))
            if step.get("analyses"):
                lines.append("     analyses: " + ", ".join(step["analyses"]))
            rr = step.get("results") or {}
            if rr.get("resumed_from_step"):
                lines.append(f"     resumed from optimiser step {rr['resumed_from_step']} after an interruption")
            if step.get("headline"):
                lines.append(f"     result: {headline_in('en', step)}")
            if step.get("error"):
                lines.append(f"     note: {said_in('en', step, step['error'])}")
    return "\n".join(lines) + "\n"


def _english(saved: dict, text: Any) -> str:
    from services.calculators.mlip_worker import said_in
    return said_in("en", saved, str(text or ""))


def _size(n: Any) -> str:
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "?"
    return f"{n / 1024 ** 2:.1f} MB" if n >= 1024 ** 2 else f"{n / 1024:.1f} kB"


def _wrap(text: str, width: int = 100) -> list[str]:
    import textwrap
    return textwrap.wrap(text, width=width, break_on_hyphens=False, break_long_words=False) or [""]


def write(run_dir: str | Path, spec: dict | None = None, job_id: str = "") -> Path | None:
    """Write <run_dir>/methods.txt from <run_dir>/results.json. Returns the path, or None without results."""
    run_dir = Path(run_dir)
    try:
        res = json.loads((run_dir / "results.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    out = run_dir / "methods.txt"
    out.write_text(build(res, spec, job_id or run_dir.name), encoding="utf-8")
    return out
