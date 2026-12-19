"""The active-learning session: one object that drives a project through its rounds.

Stages of a round:  new -> committee -> selected -> inputs -> labeled -> finetuned -> closed
No GUI code lives here, so everything is testable without a display.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import numpy as np
from ase import Atoms

from active_learning import castep_io, explain as explain_mod, manifest as manifest_mod, report as report_mod
from active_learning.constants import (ROLE_TRAIN, ROLE_VALID, ST_LABELED, ST_POOL, ST_REJECTED, ST_SELECTED)
from active_learning.fingerprint import fingerprints, species_universe
from active_learning.labeled import export_for_training, load_labeled, make_labeled, save_labeled, split_roles
from active_learning.pool import drop_duplicates, load_pool, problem_text, save_pool, structure_problems
from active_learning.profile import DFTProfile
from active_learning.selection import SelectionParams, select as run_selection
from active_learning.uncertainty import energy_spread_per_atom, structure_uncertainty

STAGES = ["new", "committee", "selected", "inputs", "labeled", "finetuned", "closed"]


class SessionError(Exception):
    pass


def _json_default(o):
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(type(o))


def _dump(path: Path, data) -> None:
    from active_learning.project import _atomic_write
    _atomic_write(path, json.dumps(data, indent=1, ensure_ascii=False, default=_json_default))


def _voigt(stress) -> np.ndarray:
    """3x3 stress -> Voigt order xx, yy, zz, yz, xz, xy (the order ASE uses)."""
    m = np.asarray(stress, dtype=float).reshape(3, 3)
    return np.array([m[0, 0], m[1, 1], m[2, 2], m[1, 2], m[0, 2], m[0, 1]])


def foundation_member(foundation, family: str = "MACE") -> dict:
    """Committee-style member dict for the foundation model being fine-tuned: a MACE alias (small/medium/...) or path to a
    .model file, or for SevenNet an alias such as "7net-0"."""
    if family == "SevenNet":
        from active_learning.finetune import sevenn_foundation, FineTuneConfig
        f = sevenn_foundation(FineTuneConfig(foundation=str(foundation or "")))
        return {"label": f"SevenNet-{f}", "family": "SevenNet", "variant": f}
    f = str(foundation or "medium")
    if Path(f).suffix == ".model" or Path(f).exists():
        return {"label": f"foundation-{Path(f).stem}", "family": "MACE_MP", "model_path": f, "variant": Path(f).stem}
    return {"label": f"MACE-MP-{f}", "family": "MACE_MP", "variant": f}


def base_member_index(members, foundation, family: str = "MACE") -> int | None:
    """Index of the committee member that is the foundation model being fine-tuned (e.g. MACE-MP "medium"), else None."""
    if family == "SevenNet":
        f = foundation_member(foundation, "SevenNet")["variant"].lower()
        for i, m in enumerate(members):
            if not m.get("model_path") and m.get("family") == "SevenNet" and str(m.get("variant", "") or "7net-0").lower() in (f, "default"):
                return i
        return None
    f = str(foundation or "").lower()
    if not f:
        return None
    for i, m in enumerate(members):
        if not m.get("model_path") and str(m.get("family", "")).upper().startswith("MACE") and str(m.get("variant", "")).lower() == f:
            return i
    return None


class ALSession:
    def __init__(self, project, backend, tuner, lang: str = "tr"):
        self.project, self.backend, self.tuner, self.lang = project, backend, tuner, lang
        self._pool: list[Atoms] | None = None

    # ---------------------------------------------------------------- pool
    def pool(self) -> list[Atoms]:
        if self._pool is None:
            self._pool = load_pool(self.project.pool_file)
        return self._pool

    def pool_by_id(self) -> dict:
        return {a.info["al_id"]: a for a in self.pool()}

    def _species(self, extra=()) -> list[str]:
        return species_universe(list(self.pool()) + list(load_labeled(self.project.labeled_file)) + list(extra))

    # ---------------------------------------------------------------- limits (plan items 7, 7b)
    DEFAULT_LIMITS = {"local_dft_max_atoms": 300,   # above this a structure never goes to the local ("Do it") DFT
                      "external_max_atoms": 0,      # 0 = larger structures are refused; N = accepted up to N atoms as "external only"
                      "mc_start_max_atoms": 2000}   # largest start structure for Monte Carlo

    def limits(self) -> dict:
        out = dict(self.DEFAULT_LIMITS)
        out.update({k: int(v) for k, v in (self.project.data.get("limits") or {}).items() if k in out})
        return out

    def set_limits(self, **kw) -> dict:
        cur = self.limits()
        for k, v in kw.items():
            if k not in cur:
                raise SessionError(f"unknown limit {k}")
            if int(v) < 0:
                raise SessionError(f"{k} must not be negative")
            cur[k] = int(v)
        self.project.data["limits"] = cur
        self.project.save()
        return cur

    @staticmethod
    def is_external_only(a) -> bool:
        return bool(a.info.get("al_external_only"))

    def add_structures(self, frames, max_atoms: int | None = None) -> dict:
        """Add structures to the pool. ``max_atoms`` (default: the project's local DFT limit, 300) refuses larger structures,
        unless the project accepts them for external (HPC) DFT: then they are added up to ``external_max_atoms`` and marked
        "external only" (the local "Do it" skips them; the HPC package takes them)."""
        lim = self.limits()
        local = int(max_atoms) if max_atoms is not None else lim["local_dft_max_atoms"]
        ext = lim["external_max_atoms"] if lim["external_max_atoms"] > local else 0
        added, rejected, details, dups = [], [], [], 0
        external = []
        existing = self.pool()
        sp = self._species(frames)
        ex_fp = fingerprints(existing, sp) if existing else np.zeros((0, 0))
        seen = [f for f in ex_fp]
        for a in frames:
            src = a.info.get("source", "?")
            codes = structure_problems(a, max_atoms=ext or local)
            if codes:
                rejected.append((src, [problem_text(c, "en") for c in codes]))
                details.append((src, codes))
                continue
            f = fingerprints([a], sp)[0]
            if any(len(f) == len(g) and np.linalg.norm(f - g) <= 1e-6 for g in seen):
                dups += 1
                continue
            seen.append(f)
            b = a.copy()
            b.calc = None
            if ext and len(b) > local:
                b.info["al_external_only"] = True
                external.append((src, len(b)))
            else:
                b.info.pop("al_external_only", None)
            b.info["al_id"] = self.project.new_id()
            existing.append(b)
            self.project.set_status(b.info["al_id"], ST_POOL)
            added.append(b.info["al_id"])
        save_pool(existing, self.project.pool_file)
        self.project.save()
        # "rejected": English sentences (unchanged); "rejected_details": the same reasons as codes and numbers, for the
        # bilingual "why was this not added" box (pool.rejection_lines)
        return {"added": added, "rejected": rejected, "rejected_details": details, "duplicates": dups, "external_only": external}

    def counts(self) -> dict:
        c = {ST_POOL: 0, ST_SELECTED: 0, ST_LABELED: 0, ST_REJECTED: 0}
        for a in self.pool():
            c[self.project.status_of(a.info["al_id"])] = c.get(self.project.status_of(a.info["al_id"]), 0) + 1
        return c

    # ---------------------------------------------------------------- rounds
    def _round(self, create: bool = True) -> dict:
        rec = self.project.current()
        if rec is None or rec["stage"] == "closed":
            if not create:
                raise SessionError("no open round")
            rec = self.project.start_round()
        return rec

    def reopen_last_round(self) -> bool:
        """After "close round" the labelled data is still there; allow fine-tuning again (e.g. with other settings) by reopening the last round."""
        rounds = self.project.data["rounds"]
        if not rounds or rounds[-1]["stage"] != "closed":
            return False
        rounds[-1]["stage"] = "labeled"
        self.project.data["current_round"] = len(rounds)
        self.project.save()
        return True

    def reconcile(self) -> list[str]:
        """Repair a project that was closed in the middle of a step; called when a project is opened.

        Returns short messages (English) for what was repaired; an empty list means nothing was needed.
        """
        msgs = []
        for f in sorted(self.project.root.rglob("*.tmp")):
            if f.is_file():
                try:
                    f.unlink()
                    msgs.append(f"removed leftover temporary file {f.name}")
                except OSError:
                    pass
        try:
            labeled = load_labeled(self.project.labeled_file)
        except Exception as exc:
            return msgs + [f"the labelled data file could not be read: {exc}"]
        have = [a.info.get("al_id") for a in labeled if a.info.get("al_id")]
        known = {a.info["al_id"] for a in self.pool()}
        fixed = [i for i in have if i in known and self.project.status_of(i) != ST_LABELED]
        for i in fixed:
            self.project.set_status(i, ST_LABELED)
        rec = self.project.current()
        if rec is not None and rec["stage"] == "inputs" and rec.get("castep_ids") and any(i in have for i in rec["castep_ids"]):
            rec["stage"] = "labeled"
            msgs.append("the round was moved to the 'labelled' step: labelled structures were found")
        if fixed:
            msgs.append(f"{len(fixed)} structure(s) were marked as labelled again (the last import was interrupted)")
        if fixed or any("moved" in m for m in msgs):
            self.project.save()
        return msgs

    # ---------------------------------------------------------------- manifest
    def write_manifest(self, n: int | None = None) -> Path | None:
        """(Re)write rounds/round_NNN/manifest.json from the round as it stands (see manifest.py). It never blocks a step:
        when something goes wrong the step carries on and None is returned."""
        try:
            n = n or int(self.project.data["current_round"])
            if n < 1 or n > len(self.project.data["rounds"]):
                return None
            rec = self.project.data["rounds"][n - 1]
            data = manifest_mod.build(self.project, n, env_versions=rec.get("env_versions"), warnings=rec.get("warnings"))
            path = self.project.round_dir(n) / "manifest.json"
            _dump(path, data)
            return path
        except Exception:
            return None

    def read_manifest(self, n: int | None = None) -> dict | None:
        n = n or int(self.project.data["current_round"])
        try:
            return json.loads((self.project.round_dir(n) / "manifest.json").read_text(encoding="utf-8"))
        except Exception:
            return None

    def verify_manifest(self, n: int | None = None) -> list[str]:
        """Files of a round that changed or disappeared since its manifest was written (empty = all match)."""
        m = self.read_manifest(n)
        if m is None:
            return ["no manifest for this round"]
        return manifest_mod.verify(self.project, m)

    def _note_env_versions(self, rec: dict, members: list) -> None:
        try:
            ask = getattr(self.backend, "package_versions", None)
            if ask and members:
                rec.setdefault("env_versions", {}).update(ask(members))
        except Exception:
            pass

    @staticmethod
    def _member_spec(m: dict) -> dict:
        spec = {k: v for k, v in m.items() if k in ("label", "family", "variant", "options", "model_path")}
        if spec.get("model_path"):
            digest = manifest_mod.sha256_file(spec["model_path"])
            if digest:
                spec["model_sha256"] = digest
        return spec

    def committee_members(self) -> list:
        return (self.project.data.get("committee") or {}).get("members", [])

    def set_committee(self, members: list, origin: str = "foundation") -> None:
        self.project.data["committee"] = {"members": members, "origin": origin, "round": int(self.project.data["current_round"])}
        self.project.save()

    def run_committee(self, members=None, log=None, cancel=None) -> dict:
        members = members or self.committee_members()
        if len(members) < 2:
            raise SessionError("a committee needs at least two models")
        rec = self._round()
        frames = [a for a in self.pool() if self.project.status_of(a.info["al_id"]) == ST_POOL]
        if not frames:
            raise SessionError("the pool has no unlabelled structures left")
        pred = self.backend.predict(members, frames, log=log, cancel=cancel)
        ok = pred.valid_members()
        if len(ok) < 2:
            raise SessionError("fewer than two models produced predictions: " + "; ".join(f"{k}: {v}" for k, v in list(pred.errors.items())[:3]))
        dropped = [pred.labels[m] for m in range(len(members)) if m not in ok]
        ids, u, worst, worst_label, espread = [], [], [], [], []
        for s, a in enumerate(frames):
            f = np.stack([pred.forces[m][s] for m in ok])
            e = pred.energies[ok, s]
            if not np.isfinite(f).all():
                un = {"max": float("nan"), "atom": 0}
            else:
                un = structure_uncertainty(f)
            ids.append(a.info["al_id"])
            u.append(un["max"])
            worst.append(int(un["atom"]))
            worst_label.append(f"{a[int(un['atom'])].symbol}{int(un['atom']) + 1}")
            espread.append(energy_spread_per_atom(e, len(a)) if np.isfinite(e).all() else float("nan"))
        data = {"members": [pred.labels[m] for m in ok], "dropped_members": dropped, "ids": ids, "uncertainty": u,
                "worst_atom": worst, "worst_label": worst_label, "energy_spread_per_atom": espread, "errors": pred.errors}
        _dump(self.project.round_dir(rec["n"]) / "committee.json", data)
        rec["stage"] = "committee"
        rec["members"] = data["members"]
        rec["committee_spec"] = [self._member_spec(m) for m in members]
        self._note_env_versions(rec, members)
        self.project.save()
        self.write_manifest()
        return data

    def select(self, params: SelectionParams) -> dict:
        rec = self._round(create=False)
        cf = self.project.round_dir(rec["n"]) / "committee.json"
        if not cf.exists():
            raise SessionError("run the committee first")
        com = json.loads(cf.read_text(encoding="utf-8"))
        by_id = self.pool_by_id()
        # forget an earlier selection of this round (parameters may have changed)
        for al_id in rec.get("selected_ids", []):
            if self.project.status_of(al_id) == ST_SELECTED:
                self.project.set_status(al_id, ST_POOL)
        frames = [by_id[i] for i in com["ids"]]
        labeled = load_labeled(self.project.labeled_file)
        sp = self._species(frames)
        fps = fingerprints(frames, sp)
        lab_fps = fingerprints(labeled, sp) if labeled else np.zeros((0, fps.shape[1]))
        res = run_selection(com["uncertainty"], fps, lab_fps, params)
        rows = []
        for r in res.records:
            al_id = com["ids"][r.index]
            row = {"id": al_id, "status": r.status, "uncertainty": r.uncertainty, "diversity": r.diversity, "rank": r.rank, "gain": r.gain,
                   "reference": r.reference, "worst_atom": com["worst_label"][r.index],
                   "explain_tr": explain_mod.explain(r, res, "tr", com["worst_label"][r.index], al_id),
                   "explain_en": explain_mod.explain(r, res, "en", com["worst_label"][r.index], al_id),
                   "source": frames[r.index].info.get("source", "")}
            rows.append(row)
        sel_ids = [rows[r.index]["id"] for r in res.selected()]
        for al_id in sel_ids:
            self.project.set_status(al_id, ST_SELECTED, rec["n"])
        out = {"params": params.to_dict(), "lo": res.lo, "hi": res.hi, "cold_start": res.cold_start,
               "median_reference_distance": res.median_reference_distance, "counts": res.counts(), "rows": rows, "selected_ids": sel_ids}
        _dump(self.project.round_dir(rec["n"]) / "selection.json", out)
        for lang in ("tr", "en"):
            lines = [r[f"explain_{lang}"] for r in sorted([r for r in rows if r["status"] == "selected"], key=lambda r: r["rank"])]
            (self.project.round_dir(rec["n"]) / f"explanations_{lang}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        rec.update({"stage": "selected", "selected_ids": sel_ids, "lo": res.lo, "hi": res.hi, "n_select": params.n_select})
        self.project.save()
        self.write_manifest()
        return out

    # ---------------------------------------------------------------- CASTEP
    @staticmethod
    def structure_group(a) -> str:
        """Structures that came from the same file or the same trajectory (``md.xyz#17``, ``md.xyz|rattle0.05#3``) share a group.
        Neighbouring frames of one trajectory are almost copies of each other, so they must not end up on both sides of the
        training / validation split."""
        src = str(a.info.get("source", "")) or a.info.get("al_id", "")
        return re.sub(r"\s*#\d+$", "", src.split("|")[0]).strip()

    def pick_validation(self, n: int, seed: int = 0) -> list[str]:
        """Choose ``n`` validation structures at random (fixed ``seed``), whole groups at a time and only from groups that have
        no structure selected for training or already used for training. When that leaves too few, the rest is filled up from
        the remaining pool and a warning is kept in ``rec["warnings"]``. Validation ids are stored and never re-drawn."""
        rec = self._round(create=False)
        pool_atoms = [a for a in self.pool() if self.project.status_of(a.info["al_id"]) == ST_POOL]
        pool = [a.info["al_id"] for a in pool_atoms]
        n = min(n, len(pool))
        rng = np.random.default_rng(seed)
        grp = {a.info["al_id"]: self.structure_group(a) for a in self.pool()}
        train_groups = {grp[i] for i in rec.get("selected_ids", []) if i in grp}
        try:
            train_groups |= {self.structure_group(a) for a in load_labeled(self.project.labeled_file) if a.info.get("al_role") != ROLE_VALID}
        except Exception:
            pass
        free = [i for i in pool if grp[i] not in train_groups]
        ids: list[str] = []
        if n:
            groups: dict = {}
            for i in free:
                groups.setdefault(grp[i], []).append(i)
            order = list(groups)
            rng.shuffle(order)
            for g in order:
                members = sorted(groups[g])
                if len(ids) + len(members) <= n:
                    ids += members
                elif not ids:
                    ids += sorted(rng.choice(members, size=n, replace=False).tolist())
                if len(ids) >= n:
                    break
            if len(ids) < n:
                rest = [i for i in pool if i not in ids]
                ids += rng.choice(rest, size=min(n - len(ids), len(rest)), replace=False).tolist() if rest else []
                if len(ids) and any(grp[i] in train_groups for i in ids):
                    rec.setdefault("warnings", []).append(
                        "Some validation structures come from the same file or trajectory as training structures, so the validation "
                        "error may look better than it is. Add structures from other sources to the pool for a stricter check.")
            ids = sorted(ids)
        for i in ids:
            self.project.set_status(i, ST_SELECTED, rec["n"], reason="validation")
        rec["valid_ids"] = sorted(set(rec.get("valid_ids", [])) | set(ids))
        rec["valid_seed"] = int(seed)
        self.project.save()
        return ids

    def prepare_castep(self, profile: DFTProfile, n_valid: int = 0, seed: int = 0) -> dict:
        if getattr(profile, "code", "castep") == "vasp":
            return self.prepare_vasp(profile, n_valid, seed)
        if getattr(profile, "code", "castep") == "dmol3":
            return self.prepare_dmol3(profile, n_valid, seed)
        if getattr(profile, "code", "castep") == "qe":
            return self.prepare_qe(profile, n_valid, seed)
        problems = profile.validate()
        if not problems:
            self._require_code("castep")
        if problems:
            raise SessionError("DFT profile: " + "; ".join(problems))
        rec = self._round(create=False)
        if not rec.get("selected_ids") and not n_valid:
            raise SessionError("nothing is selected yet")
        if n_valid and not rec.get("valid_ids"):
            self.pick_validation(n_valid, seed)
        by_id = self.pool_by_id()
        ids = list(rec.get("selected_ids", [])) + [i for i in rec.get("valid_ids", []) if i not in rec.get("selected_ids", [])]
        root = self.project.round_dir(rec["n"]) / "castep"
        for al_id in ids:
            castep_io.write_job(by_id[al_id], root / al_id, al_id, profile)
        castep_io.write_batch_files(root, ids, profile)
        profile.save(self.project.profile_file)
        rec["stage"] = "inputs"
        rec["castep_ids"] = ids
        rec["dft_code"] = "castep"
        rec["profile"] = profile.to_dict()
        self._fix_code("castep")
        conflicts = self.profile_conflicts(rec["profile"], upto=rec["n"])
        if conflicts:
            rec.setdefault("warnings", []).extend(w for w in conflicts if w not in rec.get("warnings", []))
        self.project.save()
        self.write_manifest()
        return {"folder": str(root), "ids": ids, "warnings": conflicts}

    def import_castep(self, paths=None, energy_kind: str = "free_energy") -> list:
        self._require_code("castep")
        rec = self._round(create=False)
        root = self.project.round_dir(rec["n"]) / "castep"
        files = [Path(p) for p in paths] if paths else sorted(root.glob("**/*.castep"))
        by_id = self.pool_by_id()
        labeled = load_labeled(self.project.labeled_file)
        have = {a.info.get("al_id") for a in labeled}
        results, log = [], []
        for f in files:
            al_id = f.stem
            if al_id not in by_id:
                r = castep_io.ParseResult(ok=False, seed=al_id, reasons=[f"'{al_id}' is not a structure of this pool"])
            elif al_id in have:
                r = castep_io.ParseResult(ok=False, seed=al_id, reasons=["already imported"])
            else:
                r = castep_io.parse_castep(f, by_id[al_id], energy_kind)
                if r.ok:
                    r.warnings += self._profile_mismatch(r.castep_info, rec.get("profile"), r.atoms)
                if r.ok:
                    role = ROLE_VALID if al_id in rec.get("valid_ids", []) else ROLE_TRAIN
                    labeled.append(make_labeled(r.atoms, r.energy, r.forces, r.stress, al_id, role, rec["n"], energy_kind))
                    rec.setdefault("castep_files", {})[al_id] = {"path": str(f), "sha256": manifest_mod.sha256_file(f)}
                    have.add(al_id)
                    self.project.set_status(al_id, ST_LABELED, rec["n"])
                    self._fix_code("castep")
            results.append(r)
            log.append({"id": al_id, "ok": r.ok, "reasons": r.reasons, "warnings": r.warnings})
        save_labeled(labeled, self.project.labeled_file) if labeled else None
        rec["import_log"] = log
        rec["energy_kind"] = energy_kind
        if rec.get("castep_ids") and all(i in have for i in rec["castep_ids"]):
            rec["stage"] = "labeled"
        elif any(r.ok for r in results) and not (rec.get("external") and not rec["external"].get("stopped") and rec["stage"] == "inputs"):
            # a round sent out as an HPC package waits until every job is back (plan item 7); otherwise partial labels are usable
            rec["stage"] = "labeled" if rec["stage"] in ("inputs", "labeled") else rec["stage"]
        self.project.save()
        self.write_manifest()
        return results

    PROFILE_KEYS = ("code", "xc_functional", "cut_off_energy_ev", "kpoints_mp_spacing", "spin_polarised", "species_pot", "elec_energy_tol_ev")
    QE_PROFILE_KEYS = ("qe_ecutwfc_ry", "qe_ecutrho_ry", "qe_smearing", "qe_degauss_ry", "qe_pseudos")   # compared only between QE rounds

    # ---------------------------------------------------------------- one DFT source per project (plan item 5)
    def dft_code(self) -> str | None:
        """The DFT program whose labels this project holds ("castep" or "vasp"), or None before the first label / inputs.
        Projects from before this rule are CASTEP projects."""
        code = self.project.data.get("dft_code")
        if code:
            return code
        if any(r.get("profile") for r in self.project.data.get("rounds", [])) or load_labeled(self.project.labeled_file):
            return next((r["profile"].get("code", "castep") for r in self.project.data["rounds"] if r.get("profile")), "castep")
        return None

    def _require_code(self, code: str) -> None:
        have = self.dft_code()
        if have and have != code:
            T = (lambda tr, en: tr if self.lang == "tr" else en)
            raise SessionError(T(f"Bu projenin etiketleri {have.upper()} ile; {code.upper()} sonucu alınmaz. Farklı DFT kodlarının enerjileri "
                                 f"aynı sıfır noktasında değildir ve tek eğitim kümesinde karıştırılamaz. {code.upper()} için yeni bir proje açın.",
                                 f"This project's labels come from {have.upper()}; {code.upper()} results are not accepted. Energies of different "
                                 f"DFT codes do not share a zero point and cannot be mixed in one training set. Open a new project for {code.upper()}."))

    def _fix_code(self, code: str) -> None:
        if not self.project.data.get("dft_code"):
            self.project.data["dft_code"] = code

    def prepare_dft(self, profile: DFTProfile, n_valid: int = 0, seed: int = 0) -> dict:
        """Write the DFT inputs of the round for the profile's code (CASTEP, VASP, DMol3 or Quantum ESPRESSO)."""
        code = getattr(profile, "code", "castep") or "castep"
        if code == "dmol3":
            return self.prepare_dmol3(profile, n_valid, seed)
        if code == "qe":
            return self.prepare_qe(profile, n_valid, seed)
        return self.prepare_vasp(profile, n_valid, seed) if code == "vasp" else self.prepare_castep(profile, n_valid, seed)

    def dft_folder(self, n: int | None = None) -> Path:
        rec = self.project.current() if n is None else self.project.data["rounds"][n - 1]
        code = (rec or {}).get("dft_code") or ((rec or {}).get("profile") or {}).get("code") or "castep"
        return self.project.round_dir(rec["n"]) / (code if code in ("vasp", "dmol3", "qe") else "castep")

    def prepare_vasp(self, profile: DFTProfile, n_valid: int = 0, seed: int = 0) -> dict:
        from active_learning import vasp_io
        profile.code = "vasp"
        problems = profile.validate()
        if problems:
            raise SessionError("DFT profile: " + "; ".join(problems))
        self._require_code("vasp")
        rec = self._round(create=False)
        if not rec.get("selected_ids") and not n_valid:
            raise SessionError("nothing is selected yet")
        if n_valid and not rec.get("valid_ids"):
            self.pick_validation(n_valid, seed)
        by_id = self.pool_by_id()
        ids = list(rec.get("selected_ids", [])) + [i for i in rec.get("valid_ids", []) if i not in rec.get("selected_ids", [])]
        root = self.project.round_dir(rec["n"]) / "vasp"
        for al_id in ids:
            vasp_io.write_job(by_id[al_id], root / al_id, al_id, profile)
        vasp_io.write_batch_files(root, ids, profile)
        profile.save(self.project.profile_file)
        rec["stage"] = "inputs"
        rec["castep_ids"] = ids          # the list of DFT jobs of the round (the key keeps its old name for old projects)
        rec["dft_code"] = "vasp"
        rec["profile"] = profile.to_dict()
        self._fix_code("vasp")
        conflicts = self.profile_conflicts(rec["profile"], upto=rec["n"])
        if conflicts:
            rec.setdefault("warnings", []).extend(w for w in conflicts if w not in rec.get("warnings", []))
        self.project.save()
        self.write_manifest()
        return {"folder": str(root), "ids": ids, "warnings": conflicts}

    @staticmethod
    def _id_of_vasp_file(f: Path, known) -> str:
        """vasprun.xml / OUTCAR live in the structure's folder (s000001/vasprun.xml); a renamed copy may carry the id
        in its name (s000001_vasprun.xml, s000001.OUTCAR)."""
        m = re.match(r"(s\d{6})", f.name)
        if m and m.group(1) in known:
            return m.group(1)
        return f.parent.name

    def import_vasp(self, paths=None, energy_kind: str = "free_energy") -> list:
        from active_learning import vasp_io
        self._require_code("vasp")
        rec = self._round(create=False)
        root = self.project.round_dir(rec["n"]) / "vasp"
        if paths:
            files = [Path(p) for p in paths]
        else:   # one result per folder: vasprun.xml preferred, else OUTCAR
            files = []
            for d in sorted(x for x in root.glob("*") if x.is_dir()):
                f = d / "vasprun.xml" if (d / "vasprun.xml").exists() else d / "OUTCAR"
                if f.exists():
                    files.append(f)
        by_id = self.pool_by_id()
        labeled = load_labeled(self.project.labeled_file)
        have = {a.info.get("al_id") for a in labeled}
        results, log = [], []
        for f in files:
            al_id = self._id_of_vasp_file(f, by_id)
            if al_id not in by_id:
                r = castep_io.ParseResult(ok=False, seed=al_id, reasons=[f"'{al_id}' is not a structure of this pool"])
            elif al_id in have:
                r = castep_io.ParseResult(ok=False, seed=al_id, reasons=["already imported"])
            else:
                r = vasp_io.parse_vasp(f, by_id[al_id], energy_kind, seed=al_id)
                if r.ok:
                    r.warnings += vasp_io.profile_mismatch(r.castep_info, rec.get("profile"), r.atoms)
                    role = ROLE_VALID if al_id in rec.get("valid_ids", []) else ROLE_TRAIN
                    labeled.append(make_labeled(r.atoms, r.energy, r.forces, r.stress, al_id, role, rec["n"], energy_kind))
                    rec.setdefault("castep_files", {})[al_id] = {"path": str(f), "sha256": manifest_mod.sha256_file(f), "code": "vasp",
                                                                 "potcar_titles": r.castep_info.get("potcar_titles", [])}
                    have.add(al_id)
                    self.project.set_status(al_id, ST_LABELED, rec["n"])
                    self._fix_code("vasp")
            results.append(r)
            log.append({"id": al_id, "ok": r.ok, "reasons": r.reasons, "warnings": r.warnings})
        save_labeled(labeled, self.project.labeled_file) if labeled else None
        rec["import_log"] = log
        rec["energy_kind"] = energy_kind
        if rec.get("castep_ids") and all(i in have for i in rec["castep_ids"]):
            rec["stage"] = "labeled"
        elif any(r.ok for r in results) and not (rec.get("external") and not rec["external"].get("stopped") and rec["stage"] == "inputs"):
            # a round sent out as an HPC package waits until every job is back (plan item 7); otherwise partial labels are usable
            rec["stage"] = "labeled" if rec["stage"] in ("inputs", "labeled") else rec["stage"]
        self.project.save()
        self.write_manifest()
        return results

    # ---------------------------------------------------------------- DMol3 (plan item 10; experimental, see dmol_io)
    def prepare_dmol3(self, profile: DFTProfile, n_valid: int = 0, seed: int = 0) -> dict:
        from active_learning import dmol_io
        profile.code = "dmol3"
        problems = profile.validate()
        if problems:
            raise SessionError("DFT profile: " + "; ".join(problems))
        self._require_code("dmol3")
        rec = self._round(create=False)
        if not rec.get("selected_ids") and not n_valid:
            raise SessionError("nothing is selected yet")
        if n_valid and not rec.get("valid_ids"):
            self.pick_validation(n_valid, seed)
        by_id = self.pool_by_id()
        ids = list(rec.get("selected_ids", [])) + [i for i in rec.get("valid_ids", []) if i not in rec.get("selected_ids", [])]
        root = self.project.round_dir(rec["n"]) / "dmol3"
        for al_id in ids:
            dmol_io.write_job(by_id[al_id], root / al_id, al_id, profile)
        dmol_io.write_batch_files(root, ids, profile)
        profile.save(self.project.profile_file)
        rec["stage"] = "inputs"
        rec["castep_ids"] = ids
        rec["dft_code"] = "dmol3"
        rec["profile"] = profile.to_dict()
        self._fix_code("dmol3")
        conflicts = self.profile_conflicts(rec["profile"], upto=rec["n"])
        if conflicts:
            rec.setdefault("warnings", []).extend(w for w in conflicts if w not in rec.get("warnings", []))
        self.project.save()
        self.write_manifest()
        return {"folder": str(root), "ids": ids, "warnings": conflicts}

    def import_dmol3(self, paths=None) -> list:
        from active_learning import dmol_io
        self._require_code("dmol3")
        rec = self._round(create=False)
        root = self.project.round_dir(rec["n"]) / "dmol3"
        if paths:
            files = [Path(p).with_suffix(".outmol") if Path(p).suffix.lower() == ".grad" else Path(p) for p in paths]
        else:
            files = sorted(root.glob("*/*.outmol"))
        by_id = self.pool_by_id()
        labeled = load_labeled(self.project.labeled_file)
        have = {a.info.get("al_id") for a in labeled}
        results, log = [], []
        for f in dict.fromkeys(files):
            m = re.match(r"(s\d{6})", f.name)
            al_id = m.group(1) if m and m.group(1) in by_id else f.parent.name
            if al_id not in by_id:
                r = castep_io.ParseResult(ok=False, seed=al_id, reasons=[f"'{al_id}' is not a structure of this pool"])
            elif al_id in have:
                r = castep_io.ParseResult(ok=False, seed=al_id, reasons=["already imported"])
            else:
                r = dmol_io.parse_dmol(f, by_id[al_id], seed=al_id)
                if r.ok:
                    r.warnings += dmol_io.profile_mismatch(r.castep_info, rec.get("profile"))
                    role = ROLE_VALID if al_id in rec.get("valid_ids", []) else ROLE_TRAIN
                    labeled.append(make_labeled(r.atoms, r.energy, r.forces, None, al_id, role, rec["n"], "energy"))
                    rec.setdefault("castep_files", {})[al_id] = {"path": str(f), "sha256": manifest_mod.sha256_file(f), "code": "dmol3",
                                                                 "settings": r.castep_info.get("settings", {})}
                    have.add(al_id)
                    self.project.set_status(al_id, ST_LABELED, rec["n"])
                    self._fix_code("dmol3")
            results.append(r)
            log.append({"id": al_id, "ok": r.ok, "reasons": r.reasons, "warnings": r.warnings})
        save_labeled(labeled, self.project.labeled_file) if labeled else None
        rec["import_log"] = log
        rec["energy_kind"] = "energy"
        if rec.get("castep_ids") and all(i in have for i in rec["castep_ids"]):
            rec["stage"] = "labeled"
        elif any(r.ok for r in results) and not (rec.get("external") and not rec["external"].get("stopped") and rec["stage"] == "inputs"):
            rec["stage"] = "labeled" if rec["stage"] in ("inputs", "labeled") else rec["stage"]
        self.project.save()
        self.write_manifest()
        return results

    # ---------------------------------------------------------------- Quantum ESPRESSO (plan stage 7; see qe_io)
    def prepare_qe(self, profile: DFTProfile, n_valid: int = 0, seed: int = 0) -> dict:
        from active_learning import qe_io
        profile.code = "qe"
        problems = profile.validate()
        if problems:
            raise SessionError("DFT profile: " + "; ".join(problems))
        self._require_code("qe")
        rec = self._round(create=False)
        if not rec.get("selected_ids") and not n_valid:
            raise SessionError("nothing is selected yet")
        by_id = self.pool_by_id()
        ids = list(rec.get("selected_ids", [])) + [i for i in rec.get("valid_ids", []) if i not in rec.get("selected_ids", [])]
        symbols = [s for i in ids for s in by_id[i].get_chemical_symbols()]
        if n_valid and not rec.get("valid_ids"):
            symbols += [s for a in self.pool() for s in a.get_chemical_symbols()]   # validation picks come from the pool
        pseudos, problems = qe_io.find_pseudos(sorted(set(symbols)), profile.qe_pseudo_dir, profile.qe_pseudos)
        if problems:
            T = (lambda tr, en: tr if self.lang == "tr" else en)
            raise SessionError(T("Psödopotansiyel seçilemedi: ", "Pseudopotentials could not be chosen: ") + "; ".join(problems))
        if n_valid and not rec.get("valid_ids"):
            self.pick_validation(n_valid, seed)
        ids = list(rec.get("selected_ids", [])) + [i for i in rec.get("valid_ids", []) if i not in rec.get("selected_ids", [])]
        pseudo_set = qe_io.pseudo_record(pseudos, profile.qe_pseudo_dir, profile.qe_pseudo_set)
        root = self.project.round_dir(rec["n"]) / "qe"
        for al_id in ids:
            qe_io.write_job(by_id[al_id], root / al_id, al_id, profile, pseudos, pseudo_set)
        qe_io.write_batch_files(root, ids, profile, pseudo_set)
        profile.qe_pseudos = dict(pseudos)
        profile.save(self.project.profile_file)
        rec["stage"] = "inputs"
        rec["castep_ids"] = ids
        rec["dft_code"] = "qe"
        rec["profile"] = profile.to_dict()
        rec["profile"]["qe_pseudo_record"] = pseudo_set
        rec["pseudopotentials"] = pseudo_set
        self._fix_code("qe")
        conflicts = self.profile_conflicts(rec["profile"], upto=rec["n"])
        if conflicts:
            rec.setdefault("warnings", []).extend(w for w in conflicts if w not in rec.get("warnings", []))
        self.project.save()
        self.write_manifest()
        return {"folder": str(root), "ids": ids, "warnings": conflicts, "pseudopotentials": pseudo_set}

    def import_qe(self, paths=None) -> list:
        from active_learning import qe_io
        self._require_code("qe")
        rec = self._round(create=False)
        root = self.project.round_dir(rec["n"]) / "qe"
        files = [Path(p) for p in paths] if paths else sorted(root.glob("*/*.pwo"))
        by_id = self.pool_by_id()
        labeled = load_labeled(self.project.labeled_file)
        have = {a.info.get("al_id") for a in labeled}
        results, log = [], []
        for f in dict.fromkeys(files):
            m = re.match(r"(s\d{6})", f.name)
            al_id = m.group(1) if m and m.group(1) in by_id else f.parent.name
            if al_id not in by_id:
                r = castep_io.ParseResult(ok=False, seed=al_id, reasons=[f"'{al_id}' is not a structure of this pool"])
            elif al_id in have:
                r = castep_io.ParseResult(ok=False, seed=al_id, reasons=["already imported"])
            else:
                r = qe_io.parse_qe(f, by_id[al_id], seed=al_id)
                if r.ok:
                    r.warnings += qe_io.profile_mismatch(r.castep_info, rec.get("profile"))
                    role = ROLE_VALID if al_id in rec.get("valid_ids", []) else ROLE_TRAIN
                    labeled.append(make_labeled(r.atoms, r.energy, r.forces, r.stress, al_id, role, rec["n"], "free_energy"))
                    rec.setdefault("castep_files", {})[al_id] = {"path": str(f), "sha256": manifest_mod.sha256_file(f), "code": "qe",
                                                                 "settings": r.castep_info.get("settings", {}),
                                                                 "version": r.castep_info.get("version", "")}
                    have.add(al_id)
                    self.project.set_status(al_id, ST_LABELED, rec["n"])
                    self._fix_code("qe")
            results.append(r)
            log.append({"id": al_id, "ok": r.ok, "reasons": r.reasons, "warnings": r.warnings})
        save_labeled(labeled, self.project.labeled_file) if labeled else None
        rec["import_log"] = log
        rec["energy_kind"] = "free_energy"
        if rec.get("castep_ids") and all(i in have for i in rec["castep_ids"]):
            rec["stage"] = "labeled"
        elif any(r.ok for r in results) and not (rec.get("external") and not rec["external"].get("stopped") and rec["stage"] == "inputs"):
            rec["stage"] = "labeled" if rec["stage"] in ("inputs", "labeled") else rec["stage"]
        self.project.save()
        self.write_manifest()
        return results

    def import_dft(self, paths=None, energy_kind: str = "free_energy") -> list:
        """Import DFT results of either code. Every file must come from the project's code; a mixed choice is refused whole."""
        from active_learning import vasp_io
        from active_learning import dmol_io
        from active_learning import qe_io
        files = [Path(p) for p in paths] if paths else None
        if files:
            codes = {"vasp" if vasp_io.is_vasp_output(f) else "dmol3" if dmol_io.is_dmol_output(f) else "qe" if qe_io.is_qe_output(f)
                     else "castep" for f in files}
            if len(codes) > 1:
                raise SessionError("Farklı DFT kodlarının dosyaları birlikte seçildi; bir projede tek DFT kodu olur." if self.lang == "tr" else
                                   "Files of different DFT codes were chosen together; a project uses one DFT code.")
            code = codes.pop()
        else:
            rec = self.project.current() or {}
            code = rec.get("dft_code") or self.dft_code() or "castep"
        if code == "dmol3":
            return self.import_dmol3(files)
        if code == "qe":
            return self.import_qe(files)
        return self.import_vasp(files, energy_kind) if code == "vasp" else self.import_castep(files, energy_kind)

    def profile_conflicts(self, profile: dict | None = None, upto: int | None = None) -> list[str]:
        """Labels from different rounds must come from one DFT setup, otherwise energies and forces are mixed. Compares the
        given profile (default: the current round's) with that of every earlier round and describes each difference."""
        rounds = self.project.data["rounds"]
        upto = upto or len(rounds)
        profile = profile or (rounds[upto - 1].get("profile") if upto <= len(rounds) else None)
        out = []
        if not profile:
            return out
        for r in rounds[:upto - 1]:
            old = r.get("profile")
            if not old:
                continue
            def val(d, k):
                return d.get(k, "castep") if k == "code" else d.get(k)
            keys = self.PROFILE_KEYS + (self.QE_PROFILE_KEYS if old.get("code") == "qe" and profile.get("code") == "qe" else ())
            diffs = [f"{k}: round {r['n']} {val(old, k)!r} -> now {val(profile, k)!r}" for k in keys if val(old, k) != val(profile, k)]
            if diffs:
                out.append(f"DFT settings differ from round {r['n']} ({'; '.join(diffs)}). Labels computed with different settings must "
                           "not be mixed in one training set: use the same profile for the whole project or restart the labels.")
        return out

    @staticmethod
    def _profile_mismatch(info: dict, profile: dict | None, atoms=None) -> list:
        """Warn when the .castep file was run with other settings than the DFT profile (labels would be mixed)."""
        out = []
        if not profile:
            return out
        cut = info.get("cut_off_ev")
        if cut is not None and abs(cut - float(profile.get("cut_off_energy_ev", cut))) > 1.0:
            out.append(f"cut-off in the file is {cut:g} eV, the profile says {profile['cut_off_energy_ev']:g} eV")
        grid = info.get("mp_grid")
        if grid and atoms is not None and profile.get("kpoints_mp_spacing"):
            recip = np.linalg.inv(np.asarray(atoms.cell.array)).T      # without 2*pi, as CASTEP's spacing is defined
            want_grid = [int(np.ceil(np.linalg.norm(b) / float(profile["kpoints_mp_spacing"]) - 1e-9)) for b in recip]
            if want_grid != list(grid):
                out.append(f"k-point grid in the file is {grid[0]}x{grid[1]}x{grid[2]}, the profile spacing "
                           f"{profile['kpoints_mp_spacing']:g} 1/A would give {want_grid[0]}x{want_grid[1]}x{want_grid[2]}")
        ftxt = info.get("functional_text")
        want = str(profile.get("xc_functional", "")).upper()
        names = {"PBE": "PERDEW BURKE ERNZERHOF", "PBESOL": "PBESOL", "PW91": "PERDEW WANG", "LDA": "LOCAL DENSITY", "RPBE": "RPBE"}
        if ftxt and want and want not in ftxt.upper() and names.get(want, want) not in ftxt.upper():
            out.append(f"functional in the file ('{ftxt}') does not look like the profile's {want}")
        return out

    # ---------------------------------------------------------------- fine-tune
    def _metrics(self, members, frames) -> dict:
        """Errors against the DFT labels. Returns the ensemble mean ("force_rmse" ...) and, in "members",
        the same numbers for every model on its own, so a model can be compared with its own fine-tuned version."""
        pred = self.backend.predict(members, frames)
        ok = pred.valid_members()
        if not ok:
            why = "; ".join(f"{k}: {v}" for k, v in list(getattr(pred, "errors", {}).items())[:3])
            raise SessionError("no model produced predictions on the validation set" + (f" ({why})" if why else ""))
        F_ref = [np.asarray(a.arrays["REF_forces"]) for a in frames]
        E_ref = np.array([a.info["REF_energy"] for a in frames])
        n = np.array([len(a) for a in frames])
        S_ref = np.array([_voigt(a.info["REF_stress"]) for a in frames]) if all("REF_stress" in a.info for a in frames) else None
        stress = getattr(pred, "stress", None)

        def summarize(idx):
            mean_f = [np.mean([pred.forces[m][s] for m in idx], axis=0) for s in range(len(frames))]
            mean_e = np.mean(pred.energies[idx], axis=0)
            err = np.concatenate([(mf - fr).ravel() for mf, fr in zip(mean_f, F_ref)])
            de = (mean_e - E_ref) / n
            out = {"force_rmse": float(np.sqrt(np.mean(err ** 2))),
                   "energy_rmse_per_atom_raw": float(np.sqrt(np.mean(de ** 2))),
                   "energy_rmse_per_atom_centered": float(np.sqrt(np.mean((de - de.mean()) ** 2))),
                   "stress_rmse": None}
            if stress is not None and S_ref is not None:
                ms = np.mean(stress[idx], axis=0)
                if np.isfinite(ms).all():
                    out["stress_rmse"] = float(np.sqrt(np.mean((ms - S_ref) ** 2)))
            return out, mean_f

        core, mean_f = summarize(ok)
        mean_e_all = np.mean(pred.energies[ok], axis=0)
        res = {"n": len(frames), **core,
               # ensemble-mean predictions, kept only for the parity data of the paper figures (never stored in project.json)
               "_pred": {"energy": [float(x) for x in mean_e_all], "forces": [np.asarray(f).tolist() for f in mean_f]},
               "per_structure": {"sumsq": [float(np.sum((mean_f[s] - F_ref[s]) ** 2)) for s in range(len(frames))],
                                 "count": [int(F_ref[s].size) for s in range(len(frames))]},
               "members": [{"index": int(m), "label": pred.labels[m], **summarize([m])[0]} for m in ok]}
        if len(ok) >= 2 and len(frames) >= 5:
            from scipy.stats import spearmanr
            u = [structure_uncertainty(np.stack([pred.forces[m][s] for m in ok]))["max"] for s in range(len(frames))]
            e = [float(np.sqrt(np.mean((mean_f[s] - F_ref[s]) ** 2))) for s in range(len(frames))]
            rho = spearmanr(u, e).correlation
            res["calibration_rho"] = None if rho is None or not np.isfinite(rho) else float(rho)
            res["per_structure"]["uncertainty"] = [float(x) for x in u]
            res["per_structure"]["rmse"] = [float(x) for x in e]
        return res

    def symmetry_check(self, members, frames, n: int = 3, seed: int = 0, log=None, cancel=None) -> dict:
        """Translation, rotation and permutation checks (plan item M3) on the first ``n`` structures, for every model."""
        from .physics import build_frames, evaluate
        use = list(frames[:n])
        if not use:
            return {"n_structures": 0, "seed": seed, "members": []}
        all_frames, layout = build_frames(use, seed=seed)
        pred = self.backend.predict(members, all_frames, log=log, cancel=cancel)
        out = []
        for m in pred.valid_members():
            try:
                out.append({"label": pred.labels[m], "rows": evaluate(pred.energies[m], pred.forces[m], layout)})
            except ValueError as exc:
                out.append({"label": pred.labels[m], "rows": [], "error": str(exc)})
        return {"n_structures": len(use), "seed": seed, "members": out}

    def energy_conservation(self, member: dict, frames, n: int = 3, steps: int = 200, dt_fs: float = 0.5,
                            temperature_k: float = 300.0, log=None, cancel=None) -> dict:
        """Drift of the total energy in a short NVE run (plan item M3), with one model on the first ``n`` structures."""
        from .physics import TOL_DRIFT, judge_conservation
        use = list(frames[:n])
        label = member.get("label", "member")
        if not use:
            return {"n_structures": 0, "label": label, "rows": []}
        res = self.backend.conservation(member, use, steps=steps, dt_fs=dt_fs, temperature_k=temperature_k, log=log, cancel=cancel)
        return {"n_structures": len(use), "label": label, "steps": steps, "dt_fs": dt_fs, "temperature_k": temperature_k,
                "limit_ev_atom_ps": TOL_DRIFT, "rows": judge_conservation(res)}

    def monte_carlo(self, member: dict, ids=None, params=None, log=None, cancel=None, max_atoms: int | None = None) -> dict:
        """Metropolis chains from the chosen pool structures (default: all of them); the snapshots join the pool as new candidates.
        Returns the result of ``mc.run_mc`` plus ``added``, ``rejected`` and ``duplicates`` from adding them to the pool.
        The run is also recorded in ``project.json`` under ``mc_runs`` (settings and summary, no snapshots)."""
        from .mc import run_mc
        rec = self.project.current()
        if rec is not None and rec["stage"] not in ("new", "closed"):
            raise SessionError("Monte Carlo can only add candidates before a round starts (the committee has not run yet)"
                               if self.lang != "tr" else "Monte Carlo yalnızca bir tur başlamadan önce (committee çalışmadan) aday ekleyebilir")
        pool = self.pool()
        use = [a for a in pool if ids is None or a.info["al_id"] in set(ids)]
        if not use:
            raise SessionError("no start structures: the pool is empty or the chosen ids are not in it")
        start_max = self.limits()["mc_start_max_atoms"]       # plan item 7b: the start limit is separate from the DFT limit
        too_big = [a for a in use if start_max and len(a) > start_max]
        use = [a for a in use if not (start_max and len(a) > start_max)]
        if not use:
            raise SessionError((f"başlangıç yapıları Monte Carlo sınırından ({start_max} atom) büyük" if self.lang == "tr" else
                                f"the start structures are larger than the Monte Carlo start limit ({start_max} atoms)"))
        if too_big and log:
            log(f"[MC] {len(too_big)} start structure(s) above {start_max} atoms skipped")
        res = run_mc(self.backend, member, use, params, log=log, cancel=cancel)
        add = self.add_structures(res["samples"], max_atoms=max_atoms) if res["samples"] else {"added": [], "rejected": [], "rejected_details": [], "duplicates": 0}
        res.update(add)
        self.project.data.setdefault("mc_runs", []).append({"params": res["params"], "member": res["member"], "starts": [a.info["al_id"] for a in use],
                                                            "summary": res["summary"], "warnings": res["warnings"], "added": len(add["added"])})
        self.project.save()
        return res

    @staticmethod
    def _validation_statistics(before: dict, after: dict) -> dict:
        """Bootstrap intervals, the paired before/after change and the conformal factor (plan items M1 and M2).
        Anything that cannot be computed is left out and the reason goes to ``stats_warnings``."""
        from .stats import bootstrap_rmse_ci, conformal_scale, paired_rmse_change, small_sample_warning
        out: dict = {"stats_warnings": [], "small_sample_warning": None}
        pb, pa = (before or {}).get("per_structure"), (after or {}).get("per_structure")
        n = (after or {}).get("n", 0)
        warn = small_sample_warning(n)
        out["small_sample_warning"] = warn
        try:
            if pa and len(pa["sumsq"]) >= 2:
                out["force_after_ci"] = bootstrap_rmse_ci(pa["sumsq"], pa["count"])
            if pb and len(pb["sumsq"]) >= 2:
                out["force_before_ci"] = bootstrap_rmse_ci(pb["sumsq"], pb["count"])
            if pb and pa and len(pb["sumsq"]) == len(pa["sumsq"]) >= 2:
                out["paired"] = paired_rmse_change(pb["sumsq"], pa["sumsq"], pa["count"])
            if pb and "uncertainty" in pb and len(pb["uncertainty"]) >= 2:
                out["conformal"] = conformal_scale(pb["uncertainty"], pb["rmse"])
        except ValueError as exc:
            out["stats_warnings"].append(f"statistics could not be computed: {exc}")
        return out

    def fine_tune(self, cfg, log=None, cancel=None, run_stability: bool = True, target_force_rmse: float = 0.05) -> dict:
        if self.project.current() is None or self.project.current()["stage"] == "closed":
            self.reopen_last_round()
        rec = self._round(create=False)
        labeled = load_labeled(self.project.labeled_file)
        train, valid = split_roles(labeled)
        if not train:
            raise SessionError("no labelled training structures yet")
        before = self._metrics(self.committee_members(), valid) if valid and self.committee_members() else None
        family = getattr(cfg, "model_family", "MACE") or "MACE"
        if family == "SevenNet":                           # record the model that is really fine-tuned (a MACE alias means SevenNet-0)
            from active_learning.finetune import sevenn_foundation
            cfg.foundation = sevenn_foundation(cfg)
        base_idx = base_member_index(self.committee_members(), getattr(cfg, "foundation", ""), family)
        base_alone = None
        demo_only = bool(self.committee_members()) and all(m.get("family") == "Demo" for m in self.committee_members())
        if valid and base_idx is None and not demo_only:      # the Demo model has no foundation model to evaluate
            # after an earlier fine-tune the committee no longer holds the foundation model: evaluate it on its own
            try:
                base_alone = self._metrics([foundation_member(getattr(cfg, "foundation", ""), family)], valid)["members"][0]
            except Exception as exc:
                if log:
                    log(f"[WARN] the foundation model could not be evaluated alone: {exc}")
        folder = self.project.round_dir(rec["n"])
        files = export_for_training(labeled, folder / "training")
        has_stress = all("REF_stress" in a.info for a in train)
        z = sorted({int(z) for a in labeled for z in a.numbers})
        out = self._tuner_for(cfg).run(cfg, files["train"], files["valid"], folder / "models", rec["n"], atomic_numbers=z,
                                       has_stress=has_stress, log=log, cancel=cancel)
        try:
            after = self._metrics(out.members, valid) if valid else None
        except Exception as exc:  # the trained models must not be lost because the evaluation failed
            after = None
            out.notes = list(out.notes) + [f"the models were saved, but the validation could not be evaluated: {exc}"]
            if log:
                log(f"[WARN] validation failed after fine-tuning: {exc}")
        stability = None
        if run_stability and valid:
            try:
                stability = self.backend.stability(out.members[0], valid[:3], log=log, cancel=cancel)
            except Exception as exc:  # the test must never block the round
                stability = [{"index": -1, "ok": False, "reason": f"stability test could not run: {exc}"}]
        symmetry = None
        if run_stability and valid:
            try:
                symmetry = self.symmetry_check(out.members, valid, log=log, cancel=cancel)
            except Exception as exc:  # the check must never block the round
                symmetry = {"n_structures": 0, "members": [], "error": f"symmetry check could not run: {exc}"}
        conservation = None
        if run_stability and valid:
            try:
                conservation = self.energy_conservation(out.members[0], valid, log=log, cancel=cancel)
            except Exception as exc:  # the check must never block the round
                conservation = {"n_structures": 0, "rows": [], "error": f"energy conservation check could not run: {exc}"}
        self.set_committee(out.members, origin="finetuned")
        metrics = None
        if after and (before or base_alone):
            before = before or {}
            metrics = {"force_rmse_before": before.get("force_rmse"), "force_rmse_after": after["force_rmse"],
                       "energy_centered_before": before.get("energy_rmse_per_atom_centered"), "energy_centered_after": after["energy_rmse_per_atom_centered"],
                       "calibration_rho": before.get("calibration_rho"), "n_valid": after["n"]}
            metrics.update(self._validation_statistics(before, after))
            # like-for-like: the foundation model alone before, each fine-tuned model on its own after
            base = next((x for x in before["members"] if x["index"] == base_idx), None) if base_idx is not None else base_alone
            tuned = after["members"]

            def _vals(key):
                return [t[key] for t in tuned if t.get(key) is not None]
            fr, sr, er = _vals("force_rmse"), _vals("stress_rmse"), _vals("energy_rmse_per_atom_centered")
            metrics.update({
                "stress_before": before.get("stress_rmse"), "stress_after": after.get("stress_rmse"),
                "n_tuned": len(tuned),
                "tuned_force_mean": float(np.mean(fr)) if fr else None,
                "tuned_force_min": float(min(fr)) if fr else None, "tuned_force_max": float(max(fr)) if fr else None,
                "tuned_stress_mean": float(np.mean(sr)) if sr else None,
                "tuned_energy_centered_mean": float(np.mean(er)) if er else None,
                "base_label": base["label"] if base else None,
                "base_force_before": base["force_rmse"] if base else None,
                "base_stress_before": base["stress_rmse"] if base else None,
                "base_energy_centered_before": base["energy_rmse_per_atom_centered"] if base else None,
            })
        try:  # data of the parity figures (paper package); a failure here must never cost the trained models
            self._write_parity(folder, valid, before, after)
        except Exception as exc:
            if log:
                log(f"[WARN] parity data could not be written: {exc}")
        self._note_env_versions(rec, out.members)
        rec["finetune"] = {"config": out.config, "notes": out.notes, "models": out.models, "metrics": metrics, "stability": stability, "symmetry": symmetry,
                           "conservation": conservation, "n_train": files["n_train"], "n_valid": files["n_valid"]}
        rec["stage"] = "finetuned"
        rec["done"] = bool(after and after["force_rmse"] <= target_force_rmse)
        self.project.save()
        self.write_manifest()
        return rec["finetune"]

    def _tuner_for(self, cfg):
        """The project's fine-tuner, or the SevenNet one when the configuration asks for SevenNet (plan item 9). The demo
        tuner stays the demo tuner whatever is asked."""
        from active_learning.finetune import MaceFineTuner, SevennetFineTuner
        if (getattr(cfg, "model_family", "MACE") or "MACE") == "SevenNet" and isinstance(self.tuner, MaceFineTuner):
            return SevennetFineTuner(backend=self.backend)
        return self.tuner

    @staticmethod
    def _write_parity(folder, valid, before, after) -> Path | None:
        """``parity.json`` in the round folder: DFT labels and the committee-mean predictions before and after the
        fine-tune on the validation structures (energies in eV, forces in eV/A). The paper figures are drawn from it."""
        if not valid or not after or "_pred" not in after:
            return None
        rows = []
        pb = (before or {}).get("_pred")
        for k, a in enumerate(valid):
            rows.append({"id": a.info.get("al_id"), "n_atoms": len(a), "e_dft": float(a.info["REF_energy"]),
                         "e_before": pb["energy"][k] if pb else None, "e_after": after["_pred"]["energy"][k],
                         "f_dft": np.asarray(a.arrays["REF_forces"]).tolist(),
                         "f_before": pb["forces"][k] if pb else None, "f_after": after["_pred"]["forces"][k]})
        path = Path(folder) / "parity.json"
        from active_learning.project import _atomic_write
        _atomic_write(path, json.dumps({"units": {"energy": "eV", "forces": "eV/A"}, "prediction": "committee mean",
                                         "structures": rows}, ensure_ascii=False))
        return path

    def stop_waiting(self) -> dict:
        """Go on with the labels that came back (the rest of the external run is given up for this round)."""
        rec = self._round(create=False)
        if rec.get("external") and rec["stage"] == "inputs":
            have = {a.info.get("al_id") for a in load_labeled(self.project.labeled_file)}
            if not any(i in have for i in rec.get("castep_ids", [])):
                raise SessionError(("Henüz hiç sonuç gelmedi; devam etmek için en az bir etiket gerekir." if self.lang == "tr" else
                                    "No results have come back yet; at least one label is needed to go on."))
            rec["external"]["stopped"] = datetime.now().isoformat(timespec="seconds")
            rec["stage"] = "labeled"
            self.project.save()
            self.write_manifest()
        return self.external_status()

    def external_status(self) -> dict:
        """How far the external (HPC) run of the current round is: jobs sent, labels in, which are missing."""
        rec = self.project.current() or {}
        ids = list(rec.get("castep_ids", []))
        have = {a.info.get("al_id") for a in load_labeled(self.project.labeled_file)}
        done = [i for i in ids if i in have]
        ext = rec.get("external") or {}
        return {"waiting": bool(ext) and rec.get("stage") == "inputs" and not ext.get("stopped"), "sent": ext.get("sent"), "package": ext.get("zip"),
                "n_total": len(ids), "n_done": len(done), "missing": [i for i in ids if i not in have], "code": rec.get("dft_code", "castep")}

    def finish_round(self) -> None:
        rec = self._round(create=False)
        for al_id in rec.get("selected_ids", []) + rec.get("valid_ids", []):
            if self.project.status_of(al_id) == ST_SELECTED:
                self.project.set_status(al_id, ST_POOL)
        rec["stage"] = "closed"
        rec["closed"] = datetime.now().isoformat(timespec="seconds")
        self.project.save()
        self.write_manifest()

    # ---------------------------------------------------------------- guidance and report
    def next_action(self) -> dict:
        lang = self.lang
        T = (lambda tr, en: tr if lang == "tr" else en)
        c = self.counts()
        rec = self.project.current()
        if not self.pool():
            return {"key": "add_pool", "text": T("Havuza yapı ekleyin (CIF, xyz veya MD kareleri).", "Add structures to the pool (CIF, xyz or MD frames).")}
        if not self.committee_members():
            return {"key": "set_committee", "text": T("Komite için en az iki model seçin.", "Choose at least two models for the committee.")}
        stage = "new" if rec is None or rec["stage"] == "closed" else rec["stage"]
        if stage == "new":
            if c.get(ST_POOL, 0) == 0:   # every structure is labelled or rejected: a new round has no candidates yet
                return {"key": "add_pool", "text": T("Havuzda aday yapı kalmadı. Yeni yapı ekleyin (CIF, xyz, MD kareleri) veya Monte Carlo sekmesinden üretin.",
                                                       "No candidate structures are left in the pool. Add new structures (CIF, xyz, MD frames) or generate them in the Monte Carlo tab.")}
            return {"key": "run_committee", "text": T("Komiteyi havuz üzerinde çalıştırın.", "Run the committee on the pool.")}
        if stage == "committee":
            return {"key": "select", "text": T("Seçimi yapın: eşikleri ve yapı sayısını onaylayın.", "Make the selection: confirm thresholds and number of structures.")}
        if stage == "selected":
            return {"key": "prepare", "text": T("DFT profilinizi girin ve CASTEP girdilerini hazırlayın.", "Enter your DFT profile and prepare the CASTEP inputs.")}
        if stage == "inputs":
            ext = rec.get("external")
            if ext and not ext.get("stopped"):
                st = self.external_status()
                return {"key": "external_wait", "text": T(f"Dış hesap bekleniyor ({ext.get('sent', '')[:10]} gönderildi): {st['n_done']}/{st['n_total']} sonuç geldi. "
                                                          "Gelen sonuçları \"Dış sonuçları içe al\" ile yükleyin (zip ya da klasör, kısmi olabilir).",
                                                          f"Waiting for the external run (sent {ext.get('sent', '')[:10]}): {st['n_done']}/{st['n_total']} results in. "
                                                          "Load what came back with \"Import external results\" (zip or folder, partial is fine).")}
            if rec.get("dft_code") == "qe":
                return {"key": "run_castep", "text": T("pw.x'i çalıştırın (ADIMLAR.txt; Windows'ta HPC paketiyle Linux makinede ya da kümede), sonra .pwo dosyalarını yükleyin.",
                                                       "Run pw.x (see STEPS.txt; on Windows use the HPC package on a Linux machine or cluster), then load the .pwo files.")}
            if rec.get("dft_code") == "dmol3":
                return {"key": "run_castep", "text": T("DMol3'ü Materials Studio'da çalıştırın (DMOL3_AYARLAR.txt), sonra .outmol dosyalarını yükleyin. DMol3 okuma deneyseldir.",
                                                       "Run DMol3 in Materials Studio (see DMOL3_SETTINGS.txt), then load the .outmol files. DMol3 reading is experimental.")}
            if rec.get("dft_code") == "vasp":
                return {"key": "run_castep", "text": T("VASP'ı çalıştırın (ADIMLAR.txt; POTCAR'ı siz ekleyin), sonra vasprun.xml / OUTCAR dosyalarını yükleyin.",
                                                       "Run VASP (see STEPS.txt; add POTCAR yourself), then load the vasprun.xml / OUTCAR files.")}
            return {"key": "run_castep", "text": T("CASTEP'i çalıştırın (ADIMLAR.txt), sonra .castep dosyalarını yükleyin.", "Run CASTEP (see STEPS.txt), then load the .castep files.")}
        if stage == "labeled":
            return {"key": "finetune", "text": T("İnce ayarı çalıştırın.", "Run the fine-tuning.")}
        if stage == "finetuned":
            if rec.get("done"):
                return {"key": "done", "text": T("Doğrulama hatası hedefe ulaştı: Bitti. Raporu hazırlayabilirsiniz.", "Validation error reached the target: done. You can write the report.")}
            return {"key": "finish_round", "text": T("Turu bitirin ve yeni tura geçin.", "Close the round and start the next one.")}
        return {"key": "unknown", "text": ""}

    def report_facts(self) -> dict:
        d = self.project.data
        rounds = d["rounds"]
        labeled = load_labeled(self.project.labeled_file)
        train, valid = split_roles(labeled)
        last_ft = next((r["finetune"] for r in reversed(rounds) if r.get("finetune")), None)
        metrics = next((r["finetune"]["metrics"] for r in reversed(rounds) if r.get("finetune") and r["finetune"].get("metrics")), None)
        lo = next((r["lo"] for r in reversed(rounds) if "lo" in r), 0.0)
        hi = next((r["hi"] for r in reversed(rounds) if "hi" in r), 0.0)
        software = None
        for r in reversed(rounds):
            m = self.read_manifest(r["n"])
            if m:
                software = {"program": m.get("program"), "model_environments": m.get("model_environments") or {}, "rounds_with_manifest": 0}
                break
        if software:
            software["rounds_with_manifest"] = sum(1 for r in rounds if (self.project.round_dir(r["n"]) / "manifest.json").exists())
        from .citations import model_references
        all_specs = [s for r in rounds for s in (r.get("committee_spec") or [])]
        specs = [s for s in all_specs if not s.get("model_path")]
        demo_only = bool(all_specs) and all(s.get("family") == "Demo" for s in all_specs)   # the Demo model has no foundation model
        found = bool(last_ft and last_ft["config"].get("foundation") and not demo_only
                     and not str(last_ft["config"].get("foundation")).lower().endswith((".model", ".pt", ".pth")))
        ft_family = (last_ft or {}).get("config", {}).get("model_family", "MACE") if last_ft else "MACE"
        if found and ft_family == "SevenNet":
            specs = specs + [{"family": "SevenNet"}]
        return {"model_refs": model_references(specs, foundation_used=found and ft_family != "SevenNet"), "software": software, "members": next((r.get("members") for r in reversed(rounds) if r.get("members")), []), "rounds": len(rounds),
                "selected_total": sum(len(r.get("selected_ids", [])) for r in rounds), "labeled_total": len(labeled), "valid_total": len(valid),
                "lo": lo, "hi": hi, "n_select": next((r.get("n_select") for r in reversed(rounds) if r.get("n_select")), None),
                "profile": next((r["profile"] for r in reversed(rounds) if r.get("profile")), None),
                "finetune": last_ft["config"] if last_ft else None, "metrics": metrics}

    def write_report(self) -> list:
        facts = self.report_facts()
        tr, en = report_mod.methods_text(facts, "tr"), report_mod.methods_text(facts, "en")
        files = report_mod.write_report(self.project.root / "report", tr, en)
        allm = [m for m in (self.read_manifest(r["n"]) for r in self.project.data["rounds"]) if m]
        if allm:               # all round manifests in one file next to the method text (handy for an archive or a submission)
            target = self.project.root / "report" / "manifest_rounds.json"
            _dump(target, {"project": self.project.data.get("name"), "rounds": allm})
            files.append(target)
        return files
