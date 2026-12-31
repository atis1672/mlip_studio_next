"""Unit tests: model registry, capability rules, planner, preflight, step params, i18n."""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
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
check("BTE offered (stage 69), ft not in this program", capability("bte", mp).status == OK and capability("ft", mp).status == NO)
check("unc: MACE committee, orb-v3 conf, CHGNet spread of its own models (stage 30), CHGNet r2scan no",
      capability("unc", mp).key == "cap_unc_committee" and capability("unc", M("ORB:orb-v3-direct-20-omat")).key == "cap_unc_orb"
      and capability("unc", chg).key == "cap_unc_spread" and capability("unc", M("CHGNet:r2scan")).status == NO)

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
for _o in ("horizontal", "vertical"):                                  # stage 79: windows have a smallest size; too narrow rows or columns overlapped
    for _n in range(1, 13):
        _r = _wl.tile(_n, (300, 70, 1140, 700), _o, (328, 230))
        check(f"tile {_o}, {_n} windows with a smallest size: all shown, none over another, the area filled",
              len(_r) == _n and sum(w * h for _x, _y, w, h in _r) == 1140 * 700
              and not any(a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3] for i, a in enumerate(_r) for b in _r[:i])
              and (_n > 9 or min(w for _x, _y, w, h in _r) >= 328 and min(h for _x, _y, w, h in _r) >= 230))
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

# ---- stage 18: AI assistant (off by default, confirm before send, key kept local) and offline Interpret Result ----
import io as _io, json as _json, urllib.error as _ue
from services.ai import assistant as _ai, interpret as _ip
check("AI: off by default; with it off nothing can be built or sent", _ai.load_settings()["provider"] == "off"
      and _ai.ready(_ai.load_settings()) == (False, "ai_off"))
_raised = False
try:
    _ai.build_request(_ai.load_settings(), "hello")
except _ai.AIError:
    _raised = True
check("AI: build_request refuses while the provider is off", _raised)
_KEY = "sk-ant-api03-TESTKEY1234567890"
_s = _ai.save_settings({"provider": "claude", "claude_key": _KEY, "claude_model": "claude-sonnet-5-5"})
_sf = _ai.settings_file()
check("AI: settings stored in the user's settings folder, next to the language", _sf.parent == i18n.settings_path().parent
      and _json.loads(_sf.read_text(encoding="utf-8"))["provider"] == "claude")
check("AI: the settings file is readable only by the user (where the system allows it)",
      sys.platform.startswith("win") or (_sf.stat().st_mode & 0o077) == 0)
_ai.save_settings({"provider": "bogus"})
check("AI: an unknown provider falls back to off", _ai.load_settings()["provider"] == "off")
_s = _ai.save_settings({"provider": "claude"})
_req = _ai.build_request(_s, "Is B0 = 180 GPa plausible?", "Project at C:\\Users\\Serdar\\Desktop\\TiO2\\run1.cif", [("user", "hi"), ("assistant", "hello")])
check("AI Claude: Messages API, version header, the user's key, the chosen model",
      _req["url"] == "https://api.anthropic.com/v1/messages" and _req["headers"]["anthropic-version"] == "2023-06-01"
      and _req["headers"]["x-api-key"] == _KEY and _req["payload"]["model"] == "claude-sonnet-5-5"
      and [m["role"] for m in _req["payload"]["messages"]] == ["user", "assistant", "user"])
check("AI Claude: server-side fallbacks on for models that take them, not for others",
      _req["payload"].get("fallbacks") == "default" and _req["headers"].get("anthropic-beta") == _ai.CLAUDE_FALLBACK_BETA
      and "fallbacks" not in _ai.build_request(dict(_s, claude_model="claude-haiku-5-5"), "x")["payload"])
check("AI: local folders are shortened before anything leaves", "<local>/run1.cif" in _req["payload"]["system"]
      and "Serdar" not in _req["payload"]["system"])
_pv = _ai.preview_text(_req)
check("AI preview: shows address, headers and the exact body, with the key masked",
      _pv.startswith("POST https://api.anthropic.com/v1/messages") and _KEY not in _pv and "x-api-key: ***" in _pv
      and _json.dumps(_req["payload"], indent=2, ensure_ascii=False) in _pv)


class _Resp:
    def __init__(self, obj):
        self._b = _json.dumps(obj).encode("utf-8")

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


_calls = []


def _fake(answer):
    def op(r, timeout=None):
        _calls.append((r.full_url, dict(r.header_items()), _json.loads(r.data.decode("utf-8"))))
        a = answer(len(_calls)) if callable(answer) else answer
        if isinstance(a, Exception):
            raise a
        return _Resp(a)
    return op


_txt = _ai.send(_req, _fake({"content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": "Plausible."}], "stop_reason": "end_turn"}))
check("AI send (network replaced): posts exactly the previewed body and returns only the text blocks",
      _txt == "Plausible." and _calls[-1][2] == _req["payload"] and _calls[-1][0] == _req["url"])
check("AI send: a declined request is reported, not shown as an empty answer",
      "declined" in _ai.send(_req, _fake({"content": [], "stop_reason": "refusal", "stop_details": {"category": "cyber"}})))
_n0 = len(_calls)
_r400 = lambda n: (_ue.HTTPError(_req["url"], 400, "bad", {}, _io.BytesIO(b'{"error":"fallbacks not enabled"}')) if n == _n0 + 1
                   else {"content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn"})
check("AI send: without the fallback option on the account, the same request is sent once more without it",
      _ai.send(_req, _fake(_r400)) == "ok" and "fallbacks" not in _calls[-1][2] and len(_calls) == _n0 + 2)
_err = ""
try:
    _ai.send(_req, _fake(_ue.HTTPError(_req["url"], 401, "no", {}, _io.BytesIO(("invalid x-api-key " + _KEY).encode("utf-8")))))
except _ai.AIError as _e:
    _err = str(_e)
check("AI: errors never contain the key", "401" in _err and _KEY not in _err)
_sl = _ai.save_settings({"provider": "local", "local_url": "http://localhost:11434/v1", "local_model": "qwen2.5:14b"})
_lr = _ai.build_request(_sl, "Which model for MOFs?")
check("AI local: OpenAI-compatible chat/completions with a system message, no key header",
      _lr["url"] == "http://localhost:11434/v1/chat/completions" and _lr["payload"]["messages"][0]["role"] == "system"
      and "authorization" not in _lr["headers"])
check("AI local: answer read from choices[0].message.content",
      _ai.send(_lr, _fake({"choices": [{"message": {"content": "MACE-MP or ORB."}}]})) == "MACE-MP or ORB.")
check("AI local: addresses on this computer vs. elsewhere", _ai.is_local_url("http://127.0.0.1:1234/v1")
      and not _ai.is_local_url("https://ai.uni.edu.tr/v1"))
_ai.save_settings({"provider": "off"})


def _st(name, sid, results=None, params=None, status="ok", error=""):
    return {"name": name, "steps": [{"id": sid, "status": status, "results": results or {}, "params": params or {}, "error": error}]}


_runs = [
    {"model_variant": "MACE-MP", "structures": [_st("MIL-125", "cell", {"converged": True, "fmax_ev_a": 0.004, "volume_a3": 1000.0, "delta_vol_pct": 1.2}, {"fmax": 0.005})]},
    {"model_variant": "ORB", "structures": [_st("MIL-125", "cell", {"converged": True, "fmax_ev_a": 0.04, "volume_a3": 1040.0, "delta_vol_pct": 6.5}, {"fmax": 0.05})]},
    {"model_variant": "CHGNet", "structures": [_st("MIL-125", "opt", status="failed", error="CUDA out of memory")]},
    {"model_variant": "MACE-MP", "structures": [_st("TiO2", "eos", {"bulk_modulus_gpa": -3.0})]},
    {"model_variant": "MACE-MP", "structures": [_st("TiO2", "nve", {"energy_drift_ev_atom_ps": 0.01})]},
]
_il = _ip.interpret(_runs, "en")
_j = "\n".join(_il)
check("Interpret offline: failed jobs with their error come first", _il[1].startswith("✗") and "CUDA out of memory" in _j)
check("Interpret offline: loose fmax and a large volume change are flagged", "fmax = 0.05" in _j and "+6.5" in _j)
check("Interpret offline: the volume spread across models is reported", "differs by 3.9 %" in _j and "MACE-MP 1000.00" in _j)
check("Interpret offline: failed EOS fit and NVE energy drift", "bulk modulus -3" in _j and "energy drift 1.00e-02" in _j)
check("Interpret offline: models that agree get a check mark",
      any(l.startswith("✓") and "agrees within" in l for l in _ip.interpret([_runs[0], {"model_variant": "SevenNet", "structures": [_st("MIL-125", "cell", {"converged": True, "fmax_ev_a": 0.004, "volume_a3": 1005.0}, {"fmax": 0.005})]}], "en")))
check("Interpret offline: no finished calculation, Turkish texts", _ip.interpret([], "en")[0].startswith("No finished")
      and "denetimi" in _ip.interpret(_runs, "tr")[0])
_rd = Path(tempfile.mkdtemp())
(_rd / "job1").mkdir(); (_rd / "job1" / "results.json").write_text(_json.dumps(_runs[0]), encoding="utf-8")
(_rd / "job2").mkdir(); (_rd / "job2" / "results.json").write_text("{broken", encoding="utf-8")
check("Interpret offline: reads Runs/*/results.json and skips damaged files", len(_ip.load_runs(_rd)) == 1 and _ip.load_runs(_rd / "none") == [])
check("AI texts: every new text exists in Turkish and English",
      all(STRINGS[k].get("tr") and STRINGS[k].get("en") for k in STRINGS if k.startswith("ai_")) and "ai_preview_title" in STRINGS)

# ---- stage 19: the Help manual follows the new screens --------------------------------------------------------------
import re as _re
from gui.manual import MANUAL as _MAN
_need = {"tr": ("BAŞLANGIÇ EKRANI", "Şu an ne yapmalıyım?", "Seçili bir şey yok.", "Aktif Öğrenme sekmesi",
                "Basamakla", "Gönderilecek metin", "Yerel / kurum sunucusu", "Sonucu yorumla", "ai_settings.json", "sığdır simgesi", "KAPALI"),
         "en": ("START SCREEN", "What should I do now?", "Nothing selected.", "Active Learning tab",
                "Cascade", "What will be sent", "Local or institutional server", "Interpret Result", "ai_settings.json", "the fit icon", "OFF")}
for _lg in ("tr", "en"):
    _m = _MAN[_lg]
    _nums = [int(x) for x in _re.findall(r"^(\d+)\. \S.*\n-{20,}", _m, flags=_re.M)]
    check(f"help manual {_lg}: describes the new screens (start, strip, inspector, AL tab, windows, AI, Interpret)",
          all(k in _m for k in _need[_lg]))
    check(f"help manual {_lg}: sections numbered 1..n without gaps", _nums == list(range(1, len(_nums) + 1)) and len(_nums) >= 18)
    check(f"help manual {_lg}: no removed AI providers", "Gemini" not in _m and "OpenAI / Compatible" not in _m)
check("help: the English manual has no Turkish letters", not _re.search("[çğışöüÇĞİŞÖÜ]", _MAN["en"].replace("Türkçe", "")))
check("README: AI assistant described as off by default with a preview", "off by default" in (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8"))

# ---- stage 20: 3D view pieces that need no window --------------------------------------------------------------------
import numpy as _np
from ui.viewer import structure_3d_canvas as _s3
_b = _s3.sphere_rgba((255, 13, 13), 20.0)
check("3D ball picture: transparent corners, opaque centre", _b[0, 0, 3] == 0 and _b[_b.shape[0] // 2, _b.shape[1] // 2, 3] == 255)
_c = _b.shape[0] // 2
check("3D ball picture: lit from the upper left (brighter there than lower right)",
      int(_b[_c - 8, _c - 8, :3].sum()) > int(_b[_c + 8, _c + 8, :3].sum()) + 100)
_o, _ro = _s3.element_style("O"); _t, _rt = _s3.element_style("Ti"); _h, _rh = _s3.element_style("H")
check("3D colours and sizes: O red, H white, Ti ball larger than O larger than H", _o[0] > 200 and _o[1] < 60 and _h == (255, 255, 255)
      and _rt > _ro > _rh)
_pos = _np.array([[0, 0, 0], [1.95, 0, 0], [0, 3.0, 0], [0, 0, 1.95]], float)
check("3D bonds: Ti–O bonded, Ti–Ti at 3 Å in an oxide not", _s3.find_bonds(["Ti", "O", "Ti", "O"], _pos) == [(0, 1), (0, 3)])
check("3D bonds: metal–metal kept in a metal", _s3.find_bonds(["Cu", "Cu"], _np.array([[0, 0, 0], [2.55, 0, 0]], float)) == [(0, 1)])

# ---- stage 21: structure editor (no window) --------------------------------------------------------------------------
from ase.io import read as _aread
from core.sample_structure import write_sample as _ws
from core.structure.editor import StructureEditor as _SE, EditError as _EE, save_new as _save_new, new_structure_path as _nsp
_orig = _aread(_ws(Path(tempfile.mkdtemp())))
_e = _SE(_orig)
_e.delete([4, 5])
check("editor: delete two atoms, the original Atoms object untouched", len(_e.atoms) == 10 and len(_orig) == 12)
_e.change_element([0], "Zr")
check("editor: change element", _e.atoms[0].symbol == "Zr" and _e.atoms.get_chemical_formula() == "O6Ti3Zr")
_k = _e.add_near(1, "H")
_d = _np.linalg.norm(_e.mic(_e.atoms.positions[_k] - _e.atoms.positions[1]))
check("editor: an atom added next to a selected one sits at the bond length (sum of covalent radii)", abs(_d - (1.60 + 0.31)) < 1e-6)
check("editor: new positions are wrapped into the cell", _np.all(_e.atoms.get_scaled_positions(wrap=False)[_k] >= -1e-9)
      and _np.all(_e.atoms.get_scaled_positions(wrap=False)[_k] < 1 + 1e-9))
_w = _e.add_water(anchor=2)
_o, _h1, _h2 = (_e.atoms.positions[i] for i in _w)
_v1, _v2 = _e.mic(_h1 - _o), _e.mic(_h2 - _o)
check("editor: a water molecule with O–H 0.957 Å and H–O–H 104.5°", [_e.atoms[i].symbol for i in _w] == ["O", "H", "H"]
      and abs(_np.linalg.norm(_v1) - 0.9572) < 1e-6 and abs(_np.degrees(_np.arccos(_v1 @ _v2 / 0.9572 ** 2)) - 104.52) < 1e-6)
_b = _e.add_between(0, 1, "O")
check("editor: an atom halfway between two atoms is flagged as too close", any(_b in (i, j) for i, j, _dd in _e.close_contacts(only=[_b])))
check("editor: no false alarm for the untouched structure", _SE(_orig).close_contacts() == [])
_n = len(_e.atoms)
_e.undo(); _e.undo()
check("editor: undo twice", len(_e.atoms) == _n - 4)
_e.redo()
check("editor: redo", len(_e.atoms) == _n - 1 and _e.can_redo())
_e.change_element([0], "Ti")
check("editor: a new edit clears redo", not _e.can_redo())
_raised = 0
for _bad in (lambda: _e.change_element([0], "Xx"), lambda: _e.delete([999]), lambda: _e.delete([])):
    try:
        _bad()
    except _EE:
        _raised += 1
check("editor: a bad element or index is refused and changes nothing", _raised == 3)
_sd = Path(tempfile.mkdtemp())
(_sd / "TiO2_edit1.cif").write_text("x", encoding="utf-8")
_p = _save_new(_e.atoms, _sd, "TiO2")
check("editor: saved as a new file, never over an existing one", _p.name == "TiO2_edit2.cif" and len(_aread(_p)) == len(_e.atoms)
      and (_sd / "TiO2_edit1.cif").read_text(encoding="utf-8") == "x" and _nsp(_sd, "TiO2_edit2").name == "TiO2_edit3.cif")
from ase import Atoms as _At
_m = _SE(_At("OH2", positions=[(0, 0, 0), (0.76, 0.59, 0), (-0.76, 0.59, 0)]))
_m.add_near(0, "H")
check("editor: a molecule without a cell: no wrapping, saved as xyz", _save_new(_m.atoms, _sd, "water").suffix == ".xyz")

print(f"\n{sum(ok for _, ok in results)}/{len(results)} passed")
sys.exit(0 if all(ok for _, ok in results) else 1)
