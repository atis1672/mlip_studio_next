"""Unit tests: model registry, capability rules, planner, preflight, step params, i18n."""
import os, sys, tempfile
from pathlib import Path
PROJ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJ))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
from ase.build import bulk, fcc111, molecule
from core.models import model_registry as mr
from core.workflow.capability import capability, OK, WARN, NO
from core.workflow.planner import build_plan
from core.workflow.preflight import run_preflight, StructureInfo, has_blockers, needs_confirmation, BLOCK, CONFIRM, INFO
from core.workflow.step_params import defaults_for, validate_params, parse_supercell, parse_hkl, PARAMS
from core.workflow.structure_kind import detect_structure_kind
from core.workflow.calc_catalog import CALCS
from services.i18n import i18n
from services.i18n.strings import STRINGS

results = []
def check(name, cond):
    results.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name)

# registry
check("55 models", len(mr.MODELS) == 55)
check("unique keys", len({m.key for m in mr.MODELS}) == len(mr.MODELS))
check("every group populated", all(mr.models_in_group(g) for g in mr.GROUPS))
check("legacy ORB_v2 lookup", mr.find_model("ORB_v2", "orb-v2").key == "ORB:orb-v2")
check("legacy SevenNet modal suffix lookup", mr.find_model("SevenNet", "7net-mf-ompa:omat24").key == "SevenNet:7net-mf-ompa")
from core.models.model_catalog import variant_license
check("ASL for OMAT via registry", variant_license("MACE_MP", "medium-omat-0").key == "ASL")
check("MIT for ANICC via registry", variant_license("MACE_ANICC", "default").key == "MIT")
check("Apache for orb-v3", variant_license("ORB", "orb-v3-conservative-inf-omat").key == "Apache-2.0")

# structure kind
check("bulk detected", detect_structure_kind(bulk("Cu", "fcc", a=3.6))[0] == "bulk")
slab = fcc111("Cu", (2, 2, 4), vacuum=8.0)
check("slab detected, vacuum axis z", detect_structure_kind(slab) == ("slab", 2))
m = molecule("H2O"); check("molecule (no pbc)", detect_structure_kind(m)[0] == "molecule")
m.center(vacuum=8); m.pbc = True; check("molecule in box", detect_structure_kind(m)[0] == "molecule")
s2 = slab.copy(); s2.pbc = [True, True, False]; check("pbc F along z -> slab", detect_structure_kind(s2) == ("slab", 2))

M = mr.get_model
mp, orb2, chg, off, polar, mdp, omni, omolorb = (M("MACE_MP:medium"), M("ORB:orb-v2"), M("CHGNet:0.3.0"), M("MACE_OFF23:small"),
    M("MACE_POLAR:polar-1-m"), M("MACE_MDP:default"), M("SevenNet:7net-omni"), M("ORB:orb-v3-conservative-omol"))
check("MACE-MP elastic ok", capability("elastic", mp, "bulk").status == OK)
check("orb-v2 elastic warn (direct)", capability("elastic", orb2, "bulk").status == WARN)
check("molecule blocks EOS", capability("eos", mp, "molecule").status == NO)
check("slab blocks EOS", capability("eos", mp, "slab").status == NO)
check("slab cell warn in-plane", capability("cell", mp, "slab").key == "cap_slab_cell_inplane")
check("slab elastic 2D warn", capability("elastic", mp, "slab").key == "cap_slab_elastic_2d")
check("bulk ads warn builds slab", capability("ads", mp, "bulk").key == "cap_bulk_builds_slab")
check("mag only CHGNet", capability("mag", chg).status == OK and capability("mag", mp).status == NO)
check("dip POLAR ok, fukui key", capability("dip", polar).key == "cap_dip_fukui_ok")
check("IR POLAR ok, MP no", capability("ir", polar, "molecule").status == OK and capability("ir", mp).status == NO)
check("MDP: sp ok, opt no", capability("sp", mdp).status == OK and capability("opt", mdp).status == NO)
check("OFF23 eos no (molecular)", capability("eos", off, "bulk").status == NO)
check("orb omol cell no (no stress)", capability("cell", omolorb, "molecule").status == NO)
check("BTE / ft not in version", capability("bte", mp).status == NO and capability("ft", mp).status == NO)
check("unc: MACE committee, orb-v3 conf, CHGNet no", capability("unc", mp).key == "cap_unc_committee" and capability("unc", M("ORB:orb-v3-direct-20-omat")).key == "cap_unc_orb" and capability("unc", chg).status == NO)

# planner
p = build_plan(["phon", "eos", "elastic"], mp, "bulk")
check("crystal: cell auto-added first", p.step_ids == ["cell", "eos", "elastic", "phon"] and p.steps[0].auto)
check("chained input from step 1", p.steps[1].input_key == "out_cell" and p.steps[1].input_kw == {"n": 1})
p = build_plan(["rdf", "msd"], mp, "bulk")
check("MSD/RDF -> auto NVT with analyses", p.step_ids == ["nvt"] and p.steps[0].auto and p.steps[0].analyses == ["msd", "rdf"])
p = build_plan(["nvt", "npt", "msd"], mp, "bulk")
check("NPT before NVT, cell auto, msd on last MD", p.step_ids == ["cell", "npt", "nvt"] and p.steps[-1].analyses == ["msd"])
p = build_plan(["freq"], mp, "molecule")
check("freq on molecule -> auto opt", p.step_ids == ["opt", "freq"])
p = build_plan(["ads", "freq"], mp, "slab")
check("ads then freq, no auto opt", p.step_ids == ["ads", "freq"] and p.steps[1].input_key == "out_ads")
p = build_plan(["neb", "ts", "freq"], mp, "slab")
check("reaction: neb, ts from neb, freq on TS", p.step_ids == ["neb", "ts", "freq"] and p.steps[1].input_key == "input_ts_from_neb" and p.steps[2].input_key == "out_ts")
p = build_plan(["mag"], chg, "bulk")
check("extras only -> auto sp", p.step_ids == ["sp"] and p.extras == ["mag"])
p = build_plan(["eos", "elastic", "phon", "nvt"], off, "bulk")
check("model change drops impossible ones", [c for c, _ in p.dropped] == ["eos", "elastic", "phon"] and p.step_ids == ["cell", "nvt"] or p.step_ids == ["nvt"])
p = build_plan(["opt", "eos"], mp, "bulk", chain=False)
check("chain off -> loaded structure input", all(s.input_key == "input_loaded" for s in p.steps))
p = build_plan(["ads", "surf"], mp, "bulk")
check("bulk ads/surf input builds slab", all(s.input_key == "input_builds_slab" for s in p.steps if s.id in ("ads", "surf")))

# params
check("defaults for every step validate", all(not validate_params(c, {}, "bulk") or c in ("neb",) for c in PARAMS))
check("neb without final file blocks", ("final_file", "v_file_missing") in validate_params("neb", {}, "bulk"))
check("supercell parse", parse_supercell("2x2x1") == (2, 2, 1) and parse_supercell("auto") == "auto" and parse_supercell("3") == (3, 3, 3) and parse_supercell("0x1x1") is None)
check("hkl parse", parse_hkl("1,1,1") == (1, 1, 1) and parse_hkl("110") == (1, 1, 0) and parse_hkl("0,0,0") is None)
check("bulk-only ads params hidden for slab", not any(n == "hkl" for n, _ in validate_params("ads", {"hkl": "bad"}, "slab")))
check("bulk ads bad hkl caught", ("hkl", "v_hkl") in validate_params("ads", {"hkl": "bad"}, "bulk"))

# preflight
d = tempfile.mkdtemp()
from ase.io import write
fs = slab.copy(); fs.positions[-1, 0] += 1.0; fsp = Path(d) / "fs.xyz"; write(fsp, fs)
info = StructureInfo("is.xyz", len(slab), "slab", 2, tuple(slab.get_chemical_symbols()))
p = build_plan(["neb"], mp, "slab")
iss = run_preflight(p, {"neb": {"final_file": str(fsp)}}, mp, {}, [info])
check("neb with good FS: no blockers", not has_blockers(iss))
bad = slab.copy()[:-1]; badp = Path(d) / "bad.xyz"; write(badp, bad)
iss = run_preflight(p, {"neb": {"final_file": str(badp)}}, mp, {}, [info])
check("neb atom count mismatch blocks", any(i.key == "pf_neb_natoms" for i in iss))
p = build_plan(["elastic"], orb2, "bulk")
iss = run_preflight(p, {}, orb2, {}, [StructureInfo("x", 4, "bulk")])
check("direct-force warning needs confirmation", needs_confirmation(iss) and not has_blockers(iss))
check("auto-added shown as info", any(i.level == INFO and i.key == "pf_auto" for i in iss))
iss = run_preflight(build_plan(["sp"], polar, "molecule"), {}, polar, {"charge": "0.5", "spin": "1"}, [StructureInfo("x", 3, "molecule")])
check("non-integer charge blocks", any(i.key == "pf_charge_spin" for i in iss))
iss = run_preflight(build_plan(["sp"], omni, "bulk"), {}, omni, {"modal": ""}, [StructureInfo("x", 3, "bulk")])
check("omni without modal blocks", any(i.key == "pf_modal" for i in iss))
iss = run_preflight(build_plan(["sp"], M("Custom:file"), "bulk"), {}, M("Custom:file"), {"custom_path": "/nope.model"}, [StructureInfo("x", 3, "bulk")])
check("missing custom file blocks", any(i.key == "pf_custom_file" for i in iss))
iss = run_preflight(build_plan(["sp"], mp, "bulk"), {}, mp, {}, [])
check("no structure blocks", any(i.key == "pf_no_structure" for i in iss))
iss = run_preflight(build_plan(["vac"], mp, "bulk"), {"vac": {"index": 9}}, mp, {}, [StructureInfo("x", 4, "bulk")])
check("vacancy index out of range blocks", any(i.key == "pf_vac_index" for i in iss))

# i18n
missing = [k for c in CALCS for k in (f"calc_{c.id}", f"cat_{c.category}") if k not in STRINGS]
check("every calc and category has a name", not missing)
import re
used = set()
for f in (PROJ / "core" / "workflow").glob("*.py"):
    used |= set(re.findall(r'"((?:cap|why|input|out|pf|v)_[a-z0-9_]+)"', f.read_text(encoding="utf-8")))
check("every message key used in core/workflow is translated", not (used - set(STRINGS)) or print(used - set(STRINGS)))
pk = {f"p_{p.name}" for ps in PARAMS.values() for p in ps} | {"p_msd_fit_start_pct", "p_msd_fit_end_pct", "p_rdf_rmax", "p_rdf_nbins", "p_rdf_pairs"}
check("every parameter has a label", not (pk - set(STRINGS)) or print(pk - set(STRINGS)))
check("tr/en both present", all("tr" in v and "en" in v for v in STRINGS.values()))
i18n.set_language("en"); a = i18n.t("calc_opt")
i18n.set_language("tr"); b = i18n.t("calc_opt")
check("t() switches language", a == "Geometry optimisation" and b == "Yapı optimizasyonu")
check("language persisted", '"tr"' in i18n.settings_path().read_text(encoding="utf-8"))
check("literal UI translation both ways", i18n.translate_text("File") == "Dosya" and i18n.translate_text("Dosya", "en") == "File")
check("format args", i18n.t("ui_start", n=3) == "İş akışını başlat (3 adım)")

# project folders: New / Open project in the Workbench
import time as _t
from core.project.project_model import Project, current_user_name, list_projects, load_project, safe_folder_name
_loc = Path(tempfile.mkdtemp())
_a = Project(name="Anatas: deneme", location=_loc); _a.initialize(); _t.sleep(0.05)
_b = Project(name="Perovskit", location=_loc); _b.initialize()
check("project: folder name is safe", safe_folder_name("Anatas: deneme") == "Anatas_ deneme" and _a.project_dir == _loc / "Anatas_ deneme")
check("project: the owner is the operating-system user, not a fixed name", _a.owner == current_user_name() and _a.owner != "")
_l = list_projects(_loc)
check("project: list shows both, newest first", [d["name"] for d in _l] == ["Perovskit", "Anatas: deneme"])
_o = load_project(_loc / "Anatas_ deneme")
check("project: opening keeps the name and the real folder", _o is not None and _o.name == "Anatas: deneme" and _o.project_dir == _loc / "Anatas_ deneme")
check("project: a folder without a project is not opened", load_project(_loc / "yok") is None and list_projects(_loc / "yok") == [])
(_loc / "damaged").mkdir(); (_loc / "damaged" / "project.json").write_text("{oops", encoding="utf-8")
check("project: a damaged project.json is skipped", len(list_projects(_loc)) == 2)
_keys = ("ui_np_name", "ui_np_where", "ui_np_change", "ui_np_create", "ui_np_cancel", "ui_np_empty", "ui_np_exists", "ui_op_title", "ui_op_where",
         "ui_op_hint", "ui_op_open", "ui_op_other", "ui_op_none", "ui_op_notproj", "ui_switch_busy", "ui_switch_confirm", "ui_err_title", "ui_err_body")
check("project windows: every text exists in Turkish and English", all(k in STRINGS and STRINGS[k].get("tr") and STRINGS[k].get("en") for k in _keys))
check("project windows: placeholders match in both languages", all(("{p}" in STRINGS[k]["tr"]) == ("{p}" in STRINGS[k]["en"]) and ("{n}" in STRINGS[k]["tr"]) == ("{n}" in STRINGS[k]["en"]) and ("{msg}" in STRINGS[k]["tr"]) == ("{msg}" in STRINGS[k]["en"]) for k in _keys))

# ---- stage 14: text files are read and written as UTF-8 (Windows cp1254 without PYTHONUTF8=1) -------------------
import ast as _ast


def _needs_encoding(call):
    if any(k.arg == "encoding" for k in call.keywords):
        return False
    f = call.func
    name = f.attr if isinstance(f, _ast.Attribute) else (f.id if isinstance(f, _ast.Name) else "")
    if name in ("read_text", "write_text"):
        return True
    if name == "open" and isinstance(f, _ast.Name):
        mode = call.args[1] if len(call.args) > 1 else next((k.value for k in call.keywords if k.arg == "mode"), None)
        m = mode.value if isinstance(mode, _ast.Constant) else "r"
        return isinstance(m, str) and "b" not in m
    return name in ("run", "check_output", "Popen") and any(
        k.arg in ("text", "universal_newlines") and isinstance(k.value, _ast.Constant) and k.value.value for k in call.keywords)


_bad = []
for _f in sorted((PROJ / "tests").glob("*.py")) + [PROJ / "ui" / "theme.py", PROJ / "ui" / "start_window.py"]:
    for _n in _ast.walk(_ast.parse(_f.read_text(encoding="utf-8"))):
        if isinstance(_n, _ast.Call) and _needs_encoding(_n):
            _bad.append(f"{_f.name}:{_n.lineno}")
check("encoding: every text read/write and text subprocess in the tests names encoding=utf-8" + (f" {_bad[:5]}" if _bad else ""), not _bad)

# ---- stage 14: shared theme (start screen, Workbench, Active Learning) --------------------------------------------
from ui import theme as _theme
check("theme: light by default", _theme.get_mode() == "light" and _theme.effective() == "light")
check("theme: light and dark palettes have the same keys", set(_theme.LIGHT) == set(_theme.DARK))
_theme.set_mode("dark")
check("theme: the choice is stored next to the language", _theme.get_mode() == "dark" and '"theme": "dark"' in i18n.settings_path().read_text(encoding="utf-8")
      and _theme.palette()["bg"] == _theme.DARK["bg"])
_theme.set_mode("nonsense")
check("theme: an unknown choice is ignored", _theme.get_mode() == "dark")
_theme.set_mode("system")
check("theme: system follows Windows, light elsewhere", _theme.effective() in ("light", "dark") and (sys.platform.startswith("win") or _theme.effective() == "light"))
check("theme: window labels map to modes (both languages, old labels)",
      [_theme.mode_from_label(x) for x in ("Koyu", "Dark Mode", "Açık", "Light Mode", "Sistem", "System")] == ["dark", "dark", "light", "light", "system", "system"])
_theme.set_mode("light")
_bgm, _fgm = _theme._swap_maps(_theme.LIGHT, _theme.DARK)
check("theme: dark swap keeps white button text (only background whites change)", "#ffffff" in _bgm and "#ffffff" not in _fgm)
check("theme: every new interface text exists in Turkish and English",
      all(STRINGS[k].get("tr") and STRINGS[k].get("en") for k in ("start_settings", "start_theme", "start_settings_note", "theme_light", "theme_dark", "theme_system", "start_cont_tip")))

# ---- stage 16: child window layout and the Active Learning views ------------------------------------------------
from ui import window_layout as _wl
_area = (100, 50, 1200, 800)
_cas = _wl.cascade(12, _area, size=(560, 380))
check("windows: a long cascade never leaves the area (it starts again at the top)",
      len(_cas) == 12 and all(_area[0] <= x and x + w <= _area[0] + _area[2] and _area[1] <= y and y + h <= _area[1] + _area[3] for x, y, w, h in _cas)
      and _cas[1][0] - _cas[0][0] == 28 and len({(x, y) for x, y, _w, _h in _cas}) == 12)
check("windows: a window larger than the area is shrunk to it", _wl.cascade(1, (0, 0, 300, 200), size=(800, 600)) == [(0, 0, 300, 200)])
_th, _tv = _wl.tile(3, _area, "horizontal"), _wl.tile(3, _area, "vertical")
check("windows: tile horizontally = rows over the full width, the area exactly filled",
      all(w == 1200 for _x, _y, w, _h in _th) and sum(h for *_r, h in _th) == 800 and _th[1][1] == _th[0][1] + _th[0][3])
check("windows: tile vertically = columns over the full height", all(h == 800 for *_r, h in _tv) and sum(r[2] for r in _tv) == 1200)
check("windows: the visible part of a window that sticks out of the screen", _wl.visible_area((-100, -20, 1000, 700), (1920, 1080)) == (0, 0, 900, 680)
      and _wl.visible_area((5000, 5000, 800, 600), (1920, 1080)) == (0, 0, 1920, 1080))
from active_learning import views as _views
check("AL views: every view has a name in both languages", all(_views.title(k, "tr") and _views.title(k, "en") for k in _views.VIEWS)
      and _views.title("pool", "tr") == "Havuz")
check("AL views: without a project each view says to open one", all(_views.view_lines(None, k, "en") == ["Open an Active Learning project first."] for k in _views.VIEWS))
from active_learning.selfcheck import run_demo_round as _demo_round
from active_learning.project import ALProject as _ALP
from active_learning.engine import ALSession as _ALS
_dr = _demo_round(log=lambda *a: None)
_vs = _ALS(_ALP.open(_dr["root"]), None, None)
_vl = {k: "\n".join(_views.view_lines(_vs, k, "en")) for k in _views.VIEWS}
check("AL views: pool, models and uncertainty read the project", "Pool: 24" in _vl["pool"] and "s000001" in _vl["pool"]
      and "Committee members (3)" in _vl["models"] and "24 structures" in _vl["uncertainty"])
check("AL views: selection, DFT, fine-tune and report read the project", "5 selected structures" in _vl["selection"]
      and "DFT code: castep" in _vl["dft"] and "Labelled structures: 8" in _vl["dft"] and "Force RMSE" in _vl["finetune"]
      and "5 epochs" in _vl["finetune"] and "Rounds: 1" in _vl["report"])
check("AL views: Turkish texts", "Havuz: 24" in "\n".join(_views.view_lines(_vs, "pool", "tr")))

print(f"\n{sum(ok for _, ok in results)}/{len(results)} passed")
sys.exit(0 if all(ok for _, ok in results) else 1)
