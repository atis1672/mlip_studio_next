"""One command for your own computer: runs every test, the whole demo round (without and with a window) and looks at the model environments.

    python tests/local_check.py            (from the repository folder; use the same Python as for the program, e.g. the .buildenv one)

It is the part that the cloud cannot do: the real model environments (mace, sevenn, orb, mattersim, chgnet, icet) are too large for CI, so they are
only checked here. Environments that are not installed are reported, not treated as a failure.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")  # a summary line with a symbol the console cannot show must not stop the report
os.environ["PYTHONUNBUFFERED"] = "1"
IMPORTS = {"mace": "mace", "sevenn": "sevenn", "orb": "orb_models", "mattersim": "mattersim", "chgnet": "chgnet", "icet": "icet"}
rows, failed = [], False


def run(label, cmd, timeout=900):
    global failed
    print(f"... {label}", flush=True)
    try:
        # the tests print Turkish text and symbols (Δ, Å, ⟨N⟩); a Windows console code page (cp1254) cannot hold all of
        # them, so the child writes UTF-8, which is how its output is read here
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=env)
        ok = r.returncode == 0
        tail = (r.stdout.strip().splitlines() or r.stderr.strip().splitlines() or [""])[-1]
    except Exception as exc:
        ok, tail = False, str(exc)
    failed = failed or not ok
    rows.append((label, "OK" if ok else "FAILED", tail[:110]))
    return ok


for name in ("test_workflow.py", "test_release.py", "test_active_learning.py", "test_stats.py", "test_physics.py", "test_selection_dopt.py", "test_mc.py", "test_dft_runner.py", "test_comfort_pack.py", "test_geometry_compare.py", "test_worker_e2e.py",
             "test_dft_external.py", "test_dmol3.py", "test_sevenn_finetune.py", "test_qe.py", "test_gcmc.py", "test_update_report.py", "test_mc_extras.py", "test_kmc.py", "test_ce.py", "test_orb_compile.py", "test_d3_cutoff.py",
             "test_multi_model_queue.py", "test_queue_runner.py", "test_start_guide.py", "test_ui_redesign.py", "test_language_switch.py", "test_job_files.py", "test_watch_list.py", "test_resume.py", "test_methods_text.py", "test_d3_all_models.py", "test_reference_compare.py", "test_shortcuts_dnd.py", "test_weights.py", "test_errorbars.py", "test_xrd.py", "test_pores.py", "test_hull.py", "test_builders.py", "test_crystal.py", "test_molecule.py", "test_results_layout.py", "test_screening.py", "test_job_folder.py", "test_workspace_layout.py", "test_turkish_texts.py", "test_viewers.py", "test_voice.py", "test_help_manual.py", "test_claude_link.py", "test_result_types.py", "test_mc_methods.py", "test_physics_checks.py", "test_known_values.py", "test_accuracy_table.py", "test_crystal_axes.py", "test_engineering.py", "test_qha.py", "test_bte.py", "test_slab_stacking.py", "test_live_view.py", "test_analysis.py", "test_online.py", "test_clipboard.py", "test_timers.py", "test_diffusion.py", "test_fixed_atoms.py", "test_gcmc_mixture.py", "test_window_layout.py", "test_fill.py", "test_interface.py", "test_edit_actions.py", "test_basics.py", "test_menus.py", "test_palette.py", "test_every_widget.py", "test_every_result.py", "test_result_windows.py", "test_language.py", "test_decimals.py",
             "test_active_learning_gui.py", "test_english_texts.py", "test_plan_windows.py"):
    run(f"unit tests: {name}", [sys.executable, str(ROOT / "tests" / name)])
run("whole demo round without a window (--selftest)", [sys.executable, str(ROOT / "launch_active_learning.py"), "--selftest"])
run("whole demo round through the window (--guitest)", [sys.executable, str(ROOT / "launch_active_learning.py"), "--guitest"])

from core.env_registry import icet_python, resolve_env_python  # noqa: E402
for key, module in IMPORTS.items():
    try:
        py = icet_python() if key == "icet" else resolve_env_python(key)
    except Exception as exc:
        rows.append((f"environment {key}", "not installed", str(exc)[:110])); continue
    if not Path(py).exists():
        rows.append((f"environment {key}", "not installed", str(py))); continue
    run(f"environment {key}: import {module}", [str(py), "-c", f"import {module}, sys; print({module}.__name__, 'imports OK, Python', sys.version.split()[0])"], timeout=300)

print("\n" + "=" * 78)
for label, state, note in rows:
    print(f"{state:14} {label}" + (f"   [{note}]" if note else ""))
print("=" * 78)
print("SOMETHING FAILED" if failed else "ALL CHECKS PASSED")
sys.exit(1 if failed else 0)
