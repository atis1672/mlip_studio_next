"""The Workbench's own words follow the interface language (plan stage 38): job runner, job monitor counters (which
also count finished job folders of earlier sessions), Project Explorer branches and job labels, Properties status,
the Inspector for a job (its results, not a third copy of its settings), the status line and the 3D file window's
Save / Edit. The explorer is wider and lists only the branches that have something in them.
Needs a display (xvfb-run on Linux).
"""
import json, os, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    # a Windows console (cp1254) cannot show some marks in the check names (✓, ▣ …): print them as "?" instead of stopping
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


tmp = Path(tempfile.mkdtemp(prefix="texts38_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
os.environ["HOME"] = str(tmp / "home")

import tkinter as tk

try:
    root = tk.Tk()
except tk.TclError as exc:
    print("SKIP: no display", exc)
    print("\n0/0 passed")
    sys.exit(0)

from ase.build import bulk
from ase.io import write
from services.i18n import i18n
i18n.set_language("tr", persist=False)
from ui.workbench.workbench_window import MaterialsWorkbenchApp


def settle(ms=300):
    end = time.time() + ms / 1000
    while time.time() < end:
        root.update()
        time.sleep(0.02)


root.geometry("1440x900+0+0")
app = MaterialsWorkbenchApp(root)
app.lang_var.set("tr"); app._on_lang_change()
settle(800)

# a finished job folder from an earlier session
run = Path(app.project.project_dir) / "Runs" / "JOB_WF_007"
run.mkdir(parents=True, exist_ok=True)
(run / "results.json").write_text(json.dumps({
    "workflow": "test", "model_family": "EMT", "model_variant": "", "output_dir": str(run),
    "counts": {"ok": 2, "failed": 0, "skipped": 0},
    "structures": [{"name": "Cu", "formula": "Cu4", "natoms": 4, "steps": [
        {"id": "cell", "name": "Hücre + iyon gevşetme", "status": "ok", "headline": "E = -0.06197 eV, 2 adım",
         "results": {"final_energy_ev": -0.06197}},
        {"id": "eos", "name": "EOS", "status": "ok", "headline": "V0 = 50.986 Å³, B = 145.01 GPa", "results": {}}]}]}),
    encoding="utf-8")
cif = tmp / "Cu.cif"
write(cif, bulk("Cu", "fcc", a=3.6, cubic=True))
app.load_structure(str(cif))
app._refresh_explorer()
app._refresh_job_monitor()
settle(300)

check("the job runner says Hazır", app.run_status_var.get() == "Hazır", app.run_status_var.get())
check("status line after loading a structure is Turkish", app.status_var.get().startswith("Yapı yüklendi: Cu.cif"),
      app.status_var.get())
jm = {k: v.cget("text") for k, v in app._jm_texts.items()}
check("job monitor: title and counters in Turkish",
      jm["run"] == "Boşta" and jm["queued"] == "Kuyrukta: 0"
      and jm["failed"] == "Başarısız: 0", str(jm))
check("job monitor: a finished job folder of an earlier session counts as completed", jm["done"] == "Tamamlandı: 1", jm["done"])

tr = app.tree
proj = tr.get_children("")[0]
branches = [tr.item(c, "text") for c in tr.get_children(proj)]
check("explorer: Turkish branches, Structures and Jobs first", branches[:2] == ["Yapılar", "İşler"] and "Modeller" in branches
      and "Bilgi" in branches, str(branches))
check("explorer: empty Results and Reports branches are left out", "Sonuçlar" not in branches and "Raporlar" not in branches,
      str(branches))
models = next(c for c in tr.get_children(proj) if tr.item(c, "text") == "Modeller")
check("explorer: Models is folded", not tr.item(models, "open"))
check("explorer: the project node is Turkish", tr.item(proj, "text").startswith("Proje: "), tr.item(proj, "text"))
jobs = next(c for c in tr.get_children(proj) if tr.item(c, "text") == "İşler")
jlabels = [tr.item(c, "text") for c in tr.get_children(jobs)]
check("explorer: a job's label is short, with its status as a mark (no English [Completed])",
      jlabels and tr.item(tr.get_children(jobs)[0], "image") and "✓" not in jlabels[0] and "[" not in jlabels[0] and "Completed" not in jlabels[0]
      and "(+1)" in jlabels[0], str(jlabels))
import tkinter.font as tkfont
from tkinter import ttk as _ttk
_f = tkfont.Font(root=root, font=_ttk.Style(root).lookup("Treeview", "font") or "TkDefaultFont")
check("explorer: the column is wide enough for the longest label (scroll instead of cutting)",
      int(tr.column("#0", "width")) >= _f.measure(jlabels[0]) + 40, f"{tr.column('#0', 'width')} vs {_f.measure(jlabels[0])}")
check("explorer is wider (at least 280 px)", app.tree.winfo_width() >= 250 and app.main_paned.panes() and
      app.main_paned.sash_coord(0)[0] >= 280, str(app.main_paned.sash_coord(0)))

jnode = tr.get_children(jobs)[0]
tr.see(jnode); tr.selection_set(jnode); tr.focus(jnode)
settle(400)
props = dict(app.item_properties("Job", tr.item(jnode, "values")[1]))
status_key = next((k for k in props if k in ("Durum", "Status")), None)
check("properties of a job: its status in Turkish", status_key == "Durum" and props.get("Durum") == "Tamamlandı", str(props))
ins_title = str(app.right_panel.inspector_title_lbl.cget("text"))
ins_text = app.right_panel.inspector_text.get("1.0", "end")
check("Inspector for a job: its results (step headlines) first, then its settings and status",
      "B = 145.01 GPa" in ins_text and "E = -0.06197 eV" in ins_text and ins_text.index("B = 145.01") < ins_text.index("İş no") < ins_text.index("Tamamlandı"), ins_text[:300])
check("Inspector title in Turkish", ins_title.startswith("İşin sonuçları — JOB_WF_007"), ins_title)

fw = app.open_file_window(str(cif))
settle(800)
v = getattr(fw, "viewer", None)
if v is not None:
    check("3D file window: Save and Edit in Turkish", v._save_mb._icon[0] == "image" and v._edit_btn.cget("text").strip() == "Atom düzenle"
          and v._save_menu.entrycget(0, "label").startswith("PNG kaydet"), f"{v._save_mb.cget('text')} {v._edit_btn.cget('text')}")

from ui.workbench.job_files import status_text
check("status words: Completed (with failures) keeps its meaning", status_text("Completed (with failures)").startswith("Tamamlandı (")
      and status_text("Queued") == "Kuyrukta" and status_text("Whatever") == "Whatever")

# back to English
app.lang_var.set("en"); app._on_lang_change()
app._refresh_job_monitor()
settle(400)
proj = tr.get_children("")[0]
branches = [tr.item(c, "text") for c in tr.get_children(proj)]
check("English: branches follow the language", branches[:2] == ["Structures", "Jobs"], str(branches))
check("English: counters follow the language", app._jm_texts["done"].cget("text") == "Completed: 1" and
      app._jm_texts["run"].cget("text") == "Idle", app._jm_texts["done"].cget("text"))
if v is not None and v.winfo_exists():
    check("English: the 3D file window's Save and Edit follow the language",
          v._save_menu.entrycget(0, "label").startswith("Save PNG") and v._edit_btn.cget("text").strip() == "Edit Atoms")

root.destroy()
bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
