"""A whole demo round without a window: pool, committee, selection, DFT inputs, (simulated) CASTEP import, fine-tune, close round, report.

It uses the same engine calls as the buttons of the window. ``launch_active_learning.py --selftest`` runs it inside the
packaged Windows program, the unit tests run it from source, so a step that works from source but breaks in the package
(a missing module, a worker that cannot start) is caught before a release. It imports no tkinter.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from active_learning import demo
from active_learning.backends import ModelBackend
from active_learning.engine import ALSession
from active_learning.finetune import DemoFineTuner, FineTuneConfig
from active_learning.profile import DFTProfile
from active_learning.project import ALProject
from active_learning.selection import SelectionParams, suggest_thresholds


class SelfCheckError(RuntimeError):
    pass


def _need(cond, message):
    if not cond:
        raise SelfCheckError(message)


def _expect(session, key, after):
    got = session.next_action()["key"]
    # after fine-tuning the target may already be reached ("done"); the round can be closed in both cases
    ok = got == key or (key == "finish_round" and got == "done")
    _need(ok, f"after '{after}' the program should ask for '{key}', but it asks for '{got}'")


def run_demo_round(root=None, log=print, n_pool: int = 24, n_select: int = 5, n_valid: int = 3) -> dict:
    """Run one full demo round and return what it produced. Raises SelfCheckError (or the original error) when a step fails."""
    root = Path(root) if root else Path(tempfile.mkdtemp(prefix="mlip_al_selfcheck_")) / "p"
    project = ALProject.create(root, "selfcheck")
    project.data["demo"] = True
    project.save()
    session = ALSession(project, ModelBackend(python_override=sys.executable), DemoFineTuner(), lang="en")

    added = session.add_structures(demo.make_pool(n_pool))["added"]
    _need(len(added) == n_pool, f"expected {n_pool} structures in the pool, got {len(added)}")
    again = ALSession(ALProject.open(root), ModelBackend(python_override=sys.executable), DemoFineTuner(), lang="en")
    _need(len(again.pool()) == n_pool, "the saved pool could not be read back")
    session = again
    log(f"pool: {n_pool} structures saved and read back")

    session.set_committee(demo.members_for_round(1))
    _expect(session, "run_committee", "set committee")
    found = session.run_committee(log=log)       # starts the model worker; in the packaged program it must not open a second window
    _need(len(found["ids"]) == n_pool, f"the committee scored {len(found['ids'])} of {n_pool} structures")
    _expect(session, "select", "run committee")
    log("committee done")

    rec = session.project.current()
    com = json.loads((session.project.round_dir(rec["n"]) / "committee.json").read_text(encoding="utf-8"))
    lo, hi = suggest_thresholds(com["uncertainty"])
    chosen = session.select(SelectionParams(n_select=n_select, lo=lo, hi=hi))
    _need(chosen, "the selection returned nothing")
    _expect(session, "prepare", "select")
    log("selection done")

    prep = session.prepare_castep(DFTProfile(), n_valid=n_valid)
    _need(Path(prep["folder"]).exists(), "the CASTEP folder was not created")
    _expect(session, "run_castep", "prepare CASTEP inputs")
    log("CASTEP inputs written")

    rec = session.project.current()
    castep_root = session.project.round_dir(rec["n"]) / "castep"
    by_id = session.pool_by_id()
    ids = rec.get("castep_ids", [])
    _need(ids, "no structures were prepared for CASTEP")
    for al_id in ids:
        demo.write_fake_castep(by_id[al_id], castep_root / al_id, al_id)
    imported = session.import_castep(None)
    bad = [r for r in imported if not r.ok]
    _need(len(imported) == len(ids) and not bad, "import rejected: " + "; ".join(f"{r.seed}: {'; '.join(r.reasons)}" for r in bad))
    _expect(session, "finetune", "import CASTEP outputs")
    log(f"{len(imported)} CASTEP outputs imported")

    tuned = session.fine_tune(FineTuneConfig(method="naive", max_epochs=5), log=log)
    _need(tuned.get("metrics"), "fine-tuning produced no metrics")
    _expect(session, "finish_round", "fine-tune")
    log("fine-tune done")

    session.finish_round()
    files = session.write_report()
    _need(files and all(Path(f).exists() for f in files), "the report files were not written")
    log("round closed, report written")
    return {"root": str(root), "pool": n_pool, "selected": len(chosen) if hasattr(chosen, "__len__") else 0,
            "imported": len(imported), "report": [str(f) for f in files], "metrics": tuned["metrics"]}
