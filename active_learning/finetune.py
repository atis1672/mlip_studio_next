"""MACE fine-tuning and the demo stand-in.

MACE's own documentation calls fine-tuning experimental, so the command line is built
against the installed ``mace_run_train --help``: optional flags the installed version does
not list are left out and reported. Several seeds are trained on the same labelled data to
form the next committee.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path

from active_learning import demo
from active_learning.backends import run_process, Cancelled, utf8_env, no_window  # noqa: F401
from active_learning.constants import KEY_ENERGY, KEY_FORCES, KEY_STRESS

METHODS = ("naive", "replay", "lora")


@dataclass
class FineTuneConfig:
    method: str = "naive"               # naive | replay | lora
    foundation: str = "medium"          # MACE alias (small/medium/large/...) or path to a .model file
    seeds: tuple = (1, 2, 3)
    max_epochs: int = 40
    lr: float = 0.01
    batch_size: int = 2
    device: str = "cpu"
    dtype: str = "float64"
    e0s: str = "average"                # E0 source; "average" = estimated from the training data
    lora_rank: int = 4
    use_stress: bool = True
    stress_weight: float = 30.0         # weight of the stress term in the universal loss (MACE default 1, which let the stress error triple; 30 halved it in the anatase trial)
    replay_dataset: str = "mp"          # only for method == "replay"
    replay_samples: int = 300           # replay: number of foundation-data structures MACE mixes in (its default 10000 is far too slow on CPU)
    extra_args: list = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["seeds"] = list(self.seeds)
        return d


def parse_help_flags(help_text: str) -> set[str]:
    return set(re.findall(r"--[A-Za-z0-9_]+", help_text))


def get_help_text(python: str, timeout: int = 120) -> str:
    r = subprocess.run([python, "-m", "mace.cli.run_train", "--help"], capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace", env=utf8_env(), **no_window())
    return (r.stdout or "") + (r.stderr or "")


def build_command(cfg: FineTuneConfig, python: str, name: str, train_file, valid_file, seed: int,
                  atomic_numbers=None, flags: set[str] | None = None, has_stress: bool = False):
    """Return (command list, notes). ``flags`` = supported option names; None = trust all."""
    notes: list[str] = []
    cmd = [python, "-m", "mace.cli.run_train", f"--name={name}", f"--foundation_model={cfg.foundation}",
           f"--train_file={train_file}", f"--energy_key={KEY_ENERGY}", f"--forces_key={KEY_FORCES}",
           f"--seed={seed}"]
    optional = [
        ("--valid_file", str(valid_file) if valid_file else None),
        ("--stress_key", KEY_STRESS if (cfg.use_stress and has_stress) else None),
        ("--E0s", cfg.e0s),
        ("--max_num_epochs", str(cfg.max_epochs)),
        ("--lr", str(cfg.lr)),
        ("--batch_size", str(cfg.batch_size)),
        ("--valid_batch_size", str(cfg.batch_size)),
        ("--device", cfg.device),
        ("--default_dtype", cfg.dtype),
        ("--ema", None), ("--ema_decay", "0.99"), ("--amsgrad", None),
        ("--scaling", "rms_forces_scaling"),
    ]
    if cfg.use_stress and has_stress:
        optional.append(("--loss", "universal"))
        if float(cfg.stress_weight) != 1.0:
            optional.append(("--stress_weight", f"{float(cfg.stress_weight):g}"))
    if cfg.method in ("naive", "lora"):
        # MACE >= 0.3.14 defaults to multihead fine-tuning, which refuses --E0s=average; naive/LoRA must switch it off
        optional.append(("--multiheads_finetuning", "False"))
    if cfg.method == "replay":
        if cfg.e0s == "average":
            # multihead fine-tuning cannot use average E0s; let MACE estimate them against the foundation model
            optional = [(k, "estimated" if k == "--E0s" else v) for k, v in optional]
            notes.append("replay: --E0s=average is not allowed with multihead fine-tuning; --E0s=estimated was used")
        optional += [("--multiheads_finetuning", "True"), ("--pt_train_file", cfg.replay_dataset),
                     ("--num_samples_pt", str(int(cfg.replay_samples)))]
        if atomic_numbers:
            optional.append(("--atomic_numbers", "[" + ", ".join(str(int(z)) for z in sorted(atomic_numbers)) + "]"))
    if cfg.method == "lora":
        optional += [("--lora", "True"), ("--lora_rank", str(cfg.lora_rank))]
    for flag, value in optional:
        if flags is not None and flag not in flags:
            notes.append(f"{flag} is not offered by this MACE version and was left out")
            continue
        cmd.append(flag if value is None else f"{flag}={value}")
    cmd += list(cfg.extra_args)
    return cmd, notes


ARCHIVE_DIR = "_old"


def archive_stale_outputs(workdir, name: str) -> list:
    """Move files left by an earlier run with the same name out of the way (nothing is deleted).

    MACE loads the checkpoint with the highest epoch number that matches the run name, so a stale
    checkpoint from an earlier method (for example a naive run) can win over the new run's own
    best checkpoint and silently replace its model. Returns the moved files, relative to ``workdir``.
    """
    w = Path(workdir)
    pat = re.compile("^" + re.escape(name) + r"[._].*$")
    moved, dest = [], None
    for sub in ("", "checkpoints", "logs", "results"):
        d = w / sub if sub else w
        if not d.is_dir():
            continue
        for f in sorted(d.iterdir()):
            if f.is_file() and pat.match(f.name):
                if dest is None:
                    dest = w / ARCHIVE_DIR / time.strftime("%Y%m%d_%H%M%S")
                    n = 1
                    while dest.exists():
                        n += 1
                        dest = w / ARCHIVE_DIR / f"{time.strftime('%Y%m%d_%H%M%S')}_{n}"
                target = dest / sub / f.name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(f), str(target))
                moved.append(str(Path(sub) / f.name) if sub else f.name)
    return moved


def find_model_file(workdir, name: str) -> Path | None:
    w = Path(workdir)
    for cand in (w / f"{name}.model", w / "checkpoints" / f"{name}.model"):
        if cand.exists():
            return cand
    found = sorted((p for p in w.glob(f"**/{name}*.model") if ARCHIVE_DIR not in p.relative_to(w).parts and re.match("^" + re.escape(name) + "[._]", p.name)), key=lambda p: p.stat().st_mtime, reverse=True)
    found = [p for p in found if "compiled" not in p.name and "stagetwo" not in p.name] or found
    return found[0] if found else None


def estimate_minutes(n_train: int, n_atoms_mean: float, cfg: FineTuneConfig) -> float:
    """Very rough wall-clock guess, only to warn about CPU runs (assumption: ~0.5 s per structure-epoch on CPU, 0.05 s on GPU)."""
    per = 0.05 if cfg.device.startswith("cuda") else 0.5
    return len(cfg.seeds) * cfg.max_epochs * max(1, n_train) * per * max(1.0, n_atoms_mean / 12.0) / 60.0


@dataclass
class FineTuneOutcome:
    members: list
    models: list
    notes: list = field(default_factory=list)
    config: dict = field(default_factory=dict)


class MaceFineTuner:
    """Runs mace_run_train once per seed inside the MACE environment."""

    def __init__(self, python: str | None = None):
        self.python = python

    def _python(self) -> str:
        if self.python:
            return self.python
        from core.env_registry import resolve_env_python
        exe = resolve_env_python("mace")
        if not Path(exe).exists():
            raise FileNotFoundError(f"The MACE environment is not installed (expected {exe}).")
        return str(exe)

    def preflight(self) -> dict:
        """Check that fine-tuning is possible in the installed MACE; returns {"ok", "problems", "flags"}."""
        problems = []
        try:
            py = self._python()
            text = get_help_text(py)
        except Exception as exc:
            return {"ok": False, "problems": [f"mace_run_train could not be started: {exc}"], "flags": set()}
        flags = parse_help_flags(text)
        for req in ("--foundation_model", "--train_file", "--name"):
            if req not in flags:
                problems.append(f"this MACE version has no {req}; update mace-torch in the MACE environment")
        return {"ok": not problems, "problems": problems, "flags": flags}

    def run(self, cfg: FineTuneConfig, train_file, valid_file, workdir, round_no: int, atomic_numbers=None,
            has_stress=False, log=None, cancel=None) -> FineTuneOutcome:
        pre = self.preflight()
        if not pre["ok"]:
            raise RuntimeError("; ".join(pre["problems"]))
        py = self._python()
        workdir = Path(workdir)
        workdir.mkdir(parents=True, exist_ok=True)
        members, models, notes = [], [], []
        for seed in cfg.seeds:
            name = f"r{round_no:03d}_s{seed}"
            cmd, n = build_command(cfg, py, name, train_file, valid_file, seed, atomic_numbers, pre["flags"], has_stress)
            notes += n
            moved = archive_stale_outputs(workdir, name)
            if moved:
                notes.append(f"{len(moved)} file(s) from an earlier run of {name} were moved to {ARCHIVE_DIR}/ so MACE cannot pick up a stale checkpoint")
                if log:
                    log(f"[INFO] {len(moved)} old file(s) of {name} moved to {ARCHIVE_DIR}/")
            if log:
                log(f"[INFO] fine-tuning seed {seed}")
            rc = run_process(cmd, log=log, cancel=cancel, cwd=str(workdir))
            model = find_model_file(workdir, name)
            if rc != 0 or model is None:
                raise RuntimeError(f"fine-tuning failed for seed {seed} (exit code {rc}); see the log")
            models.append(str(model))
            members.append({"label": name, "family": "MACE_MP", "model_path": str(model), "variant": name})
        return FineTuneOutcome(members=members, models=models, notes=sorted(set(notes)), config=cfg.to_dict())


class DemoFineTuner:
    """Stand-in for the demo: the committee models move toward the 'truth' with every round."""

    def preflight(self) -> dict:
        return {"ok": True, "problems": [], "flags": set()}

    def run(self, cfg, train_file, valid_file, workdir, round_no, atomic_numbers=None, has_stress=False, log=None, cancel=None):
        if log:
            log("[INFO] demo fine-tuning (simulated)")
        members = demo.members_for_round(round_no + 1)
        return FineTuneOutcome(members=members, models=[m["label"] for m in members], notes=["demo: simulated fine-tuning"], config=cfg.to_dict())
