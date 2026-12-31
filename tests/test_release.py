"""Release-readiness tests: version, updater, help documents, installer files.

Pure Python; runs without a display (a stub replaces tkinter when it is missing).
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path

PROJ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJ))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()

def _bash_works():
    """True only for a real bash (on Windows runners bash.exe may be the WSL launcher without a distro)."""
    if not shutil.which("bash"):
        return False
    try:
        r = subprocess.run(["bash", "-c", "echo ok"], capture_output=True, timeout=20)
        return r.returncode == 0 and b"ok" in r.stdout
    except Exception:
        return False


HAVE_BASH = _bash_works()

results = []


def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)


# ── version ────────────────────────────────────────────────────────────────
from core import version as ver
from services import updater as up

check("version is x.y.z", re.fullmatch(r"\d+\.\d+\.\d+", ver.__version__) is not None)
cff = (PROJ / "CITATION.cff").read_text(encoding="utf-8-sig")
check("CITATION.cff has the same version", f'version: "{ver.__version__}"' in cff)
changelog = (PROJ / "CHANGELOG.md").read_text(encoding="utf-8-sig")
check("the authors' seal is a SHA-256, the same in the program and the README", re.fullmatch(r"[0-9a-f]{64}", ver.AUTHORSHIP_SEAL) is not None
      and f"`{ver.AUTHORSHIP_SEAL}`" in (PROJ / "README.md").read_text(encoding="utf-8-sig"))
check("CHANGELOG mentions the version", f"## {ver.__version__}" in changelog)
check("repo URL consistent", ver.REPO_URL in ver.RELEASES_URL and ver.REPO_NAME in ver.LATEST_RELEASE_API)

# ── version compare ────────────────────────────────────────────────────────
check("parse v-prefix", up.parse_version("v1.4.0") == (1, 4, 0))
check("parse suffix", up.parse_version("1.5.0-rc1") == (1, 5, 0))
check("parse junk", up.parse_version("latest") == ())
check("newer minor", up.is_newer("1.5.0", "1.4.9"))
check("newer patch", up.is_newer("v1.4.1", "1.4.0"))
check("same version not newer", not up.is_newer("1.4.0", "v1.4.0"))
check("padding 1.4 == 1.4.0", not up.is_newer("1.4", "1.4.0") and not up.is_newer("1.4.0", "1.4"))
check("older not newer", not up.is_newer("1.3.9", "1.4.0"))
check("10 > 9 numeric", up.is_newer("1.10.0", "1.9.0"))
check("junk never newer", not up.is_newer("abc", "1.0.0"))


# ── updater with a fake network ────────────────────────────────────────────
def fake(code, payload=None):
    body = json.dumps(payload).encode() if payload is not None else b""
    return lambda url, timeout: (code, body)


rel = {
    "tag_name": "v9.9.9", "html_url": "https://example.test/rel", "body": "notes", "published_at": "2030-01-02T00:00:00Z",
    "assets": [
        {"name": "MLIP_Studio_Next_Setup_9.9.9.exe", "browser_download_url": "https://example.test/setup.exe"},
        {"name": "MLIP_Studio_Next_Setup_9.9.9.exe.sha256", "browser_download_url": "https://example.test/setup.sha"},
    ],
}
i = up.check_for_updates("1.4.0", fetch=fake(200, rel), system="windows")
check("update_available", i.status == "update_available" and i.latest == "9.9.9")
check("windows asset is the .exe", i.asset_url.endswith("setup.exe") and i.asset_name.endswith(".exe"))
check("published date", i.published == "2030-01-02" and i.notes == "notes")
check("linux has no .exe asset", up.pick_asset(rel["assets"], "linux") == ("", ""))
check("up_to_date", up.check_for_updates("9.9.9", fetch=fake(200, rel)).status == "up_to_date")
check("404 -> no_release", up.check_for_updates(fetch=fake(404)).status == "no_release")
check("403 -> error", up.check_for_updates(fetch=fake(403)).status == "error")
check("500 -> error", up.check_for_updates(fetch=fake(500)).status == "error")
check("bad json -> error", up.check_for_updates(fetch=lambda u, t: (200, b"<html>")).status == "error")
check("bad tag -> error", up.check_for_updates(fetch=fake(200, {"tag_name": "nightly"})).status == "error")


def boom(url, timeout):
    raise OSError("no network")


check("network exception -> error, no raise", up.check_for_updates(fetch=boom).status == "error")
check("auto check default off", up.auto_check_enabled() is False)
up.set_auto_check(True)
check("auto check persisted", up.auto_check_enabled() is True)
up.set_auto_check(False)

# ── platform helpers ───────────────────────────────────────────────────────
from core import platform_utils as pu

check("os_label known", pu.os_label() in ("windows", "linux", "macos"))
check("project root has LICENSE", (pu.project_root() / "LICENSE").exists())
check("system_info mentions version", ver.__version__ in pu.system_info())
check("read_resource_text fallback", pu.read_resource_text("no_such_file.txt", "fb") == "fb")

# ── help documents ─────────────────────────────────────────────────────────
try:
    import tkinter  # noqa: F401
except Exception:  # headless test machine without Tk
    tk = types.ModuleType("tkinter")
    tk.ttk, tk.scrolledtext = types.ModuleType("tkinter.ttk"), types.ModuleType("tkinter.scrolledtext")
    tk.Toplevel = tk.StringVar = tk.BooleanVar = object
    sys.modules.update({"tkinter": tk, "tkinter.ttk": tk.ttk, "tkinter.scrolledtext": tk.scrolledtext})
    tk.ttk.Frame = tk.ttk.Label = tk.ttk.Button = tk.ttk.Entry = tk.ttk.Combobox = tk.ttk.Notebook = tk.ttk.Checkbutton = object
    tk.scrolledtext.ScrolledText = object
    tk.Text = object
from gui import docs_content as dc
from gui import help_window as hw
from gui.manual import MANUAL

for lg in ("tr", "en"):
    check(f"physics {lg} is substantial", len(dc.PHYSICS[lg]) > 6000)
    check(f"faq {lg} is substantial", len(dc.FAQ[lg]) > 3000)
    check(f"manual {lg} present", len(MANUAL[lg]) > 6000)
    h = hw.HelpWindow.__new__(hw.HelpWindow)
    h.lang = lg
    check(f"install doc {lg} loads and differs", len(h._doc_text("install")) > 3000)
    lic = h._doc_text("licenses")
    check(f"licences {lg} has MIT + third party + ASL", "MIT License" in lic and "ASL" in lic and "Third-party" in lic)
inst_tr = hw._split_install((PROJ / "INSTALL.md").read_text(encoding="utf-8"), "tr")
inst_en = hw._split_install((PROJ / "INSTALL.md").read_text(encoding="utf-8"), "en")
check("INSTALL.md split: TR has Türkçe, no English section", "Kurulum sihirbazı" in inst_tr and "Setup wizard" not in inst_tr)
check("INSTALL.md split: EN has English, no Turkish section", "Setup wizard" in inst_en and "Kurulum sihirbazı" not in inst_en)
for plat in ("Windows", "Linux", "macOS"):
    check(f"INSTALL.md covers {plat}", plat in inst_tr and plat in inst_en)
check("physics covers all calculation families", all(k.lower() in dc.PHYSICS["en"].lower() for k in ("Birch", "Voigt", "Verlet", "Einstein", "Hessian", "NEB", "phonon")))
check("units note present", "160.2177" in dc.PHYSICS["en"] and "160,2177" in dc.PHYSICS["tr"])
check("tab labels complete", set(hw.TAB_LABELS) == set(hw.TABS))

# ── installer / packaging files ────────────────────────────────────────────
for rel_path in ("installer/install.sh", "installer/uninstall.sh", "MLIP_Studio_Next.sh", "MLIP_Studio_Next.command", "MLIP_Start.sh", "MLIP_Start.command"):
    p = PROJ / rel_path
    check(f"{rel_path} exists, LF line endings", p.exists() and b"\r" not in p.read_bytes())
    if HAVE_BASH and p.exists():
        check(f"{rel_path} bash syntax", subprocess.run(["bash", "-n", rel_path], cwd=PROJ).returncode == 0)   # relative path: WSL bash cannot open C:/... paths
reqdir = PROJ / "installer" / "requirements"
tmp = Path(tempfile.mkdtemp()) / "f.txt"
if HAVE_BASH and (reqdir / "mace.txt").exists():
    out = subprocess.run(
        ["bash", "-c", "grep -viE '^(colorama|win32-setctime|pywin32|pywinpty)==' installer/requirements/mace.txt"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=PROJ).stdout
    check("Windows-only pins are filtered for Linux/macOS", "colorama==" not in out and "ase==" in out)
for rel_path in ("packaging/mlip_studio.spec", "packaging/windows/MLIPStudioNext.iss", "packaging/build_windows.bat", "packaging/github_workflow_release.yml", "packaging/github_workflow_macos.yml"):
    check(f"{rel_path} exists", (PROJ / rel_path).exists())
spec = (PROJ / "packaging/mlip_studio.spec").read_text(encoding="utf-8")
compile(spec, "mlip_studio.spec", "exec")
check("spec bundles worker and installer", "mlip_worker.py" in spec and '"installer"' in spec)
iss = (PROJ / "packaging/windows/MLIPStudioNext.iss").read_text(encoding="utf-8")
check("iss: per-user install and engines step", "PrivilegesRequired=lowest" in iss and "-SkipGui" in iss and "-EnginesOnly" in iss)
check("spec builds both programs in one folder", "launch_active_learning.py" in spec and "MERGE(" in spec and "al_worker.py" in spec and "MLIP Active Learning Studio" in spec)
check("spec bundles ASE's file-format modules (ase.io.extxyz / cif are loaded by name at run time)", 'collect_submodules("ase"' in spec and "ase.test" in spec)
_launcher = (PROJ / "launch_active_learning.py").read_text(encoding="utf-8")
_wf = (PROJ / "packaging/github_workflow_release.yml").read_text(encoding="utf-8")
check("the built program has a --selftest and the installer job runs it", "--selftest" in _launcher and "--selftest" in _wf and "Smoke test" in _wf)
# Stage 53: the physics laboratories are Physics Campus now; nothing of them is built, shipped, installed or tested here,
# and an update removes what 2.3.0 put on the disk and in the Start menu.
_gone_paths = ["lab_common", "particle_lab", "optics_lab", "launch_particle_lab.py", "launch_optics_lab.py", "Particle_Lab.bat",
               "Particle_Lab.sh", "Optics_Lab.bat", "Optics_Lab.sh", "PARTICLE_LAB.md", "OPTICS_LAB.md"]
# git leaves a deleted folder on the disk when Python's __pycache__ is still in it: only other files count
_still = [p for p in _gone_paths if (PROJ / p).is_file() or any(f.is_file() and f.suffix != ".pyc" for f in (PROJ / p).rglob("*"))]
check("the laboratories' code, launchers and notes are gone", not _still)
_lab_words = ("launch_particle_lab", "launch_optics_lab", "particle_lab", "optics_lab", "lab_common", "Particle_Lab.sh", "Optics_Lab.sh")
_install_ps = (PROJ / "installer/install.ps1").read_text(encoding="utf-8-sig")
_install_sh = (PROJ / "installer/install.sh").read_text(encoding="utf-8")
_bundle = (PROJ / "packaging/check_bundle.py").read_text(encoding="utf-8")
check("spec, bundle check, installers and workflow no longer name the laboratories",
      not [w for w in _lab_words for t in (spec, _bundle, _install_ps, _install_sh, _wf) if w in t]
      and "Particle Lab.exe" not in spec and '"Particle Lab"' not in iss and "Optics Lab.exe\"" not in iss.split("[Icons]")[1])
_idel = iss.split("[InstallDelete]")[1].split("\n[")[0]
check("iss: an update deletes the laboratories' programs, notes and Start-menu shortcuts of 2.3.0",
      all(f'{{app}}\\{n}' in _idel for n in ("Particle Lab.exe", "Particle Lab (console).exe", "Optics Lab.exe", "Optics Lab (console).exe"))
      and all(f'{{group}}\\{n}.lnk' in _idel for n in ("Particle Lab", "Optics Lab", "Particle Lab (konsol)", "Optics Lab (console)"))
      and "PARTICLE_LAB.md" in _idel and "OPTICS_LAB.md" in _idel)
check("install.ps1 removes the old laboratory shortcuts instead of making them",
      "'Particle Lab.lnk', 'Optics Lab.lnk'" in _install_ps and "Remove-Item" in _install_ps and 'New-AppShortcut (Join-Path $startDir "Particle Lab' not in _install_ps)
check("the bundle check fails when a laboratory program comes back", "GONE" in _bundle and "Particle Lab.exe" in _bundle.split("GONE")[1])
_imports = [str(p.relative_to(PROJ)) for p in PROJ.rglob("*.py") if ".git" not in p.parts and p.parts[len(PROJ.parts)] != "tests"
            and re.search(r"^\s*(?:from|import)\s+(?:lab_common|particle_lab|optics_lab)\b", p.read_text(encoding="utf-8", errors="replace"), re.M)]
check("no module of the program imports a laboratory package" + (": " + ", ".join(_imports) if _imports else ""), not _imports)
check("the installed-program test fails when a laboratory program is still installed", "is still installed" in _wf and "Optics Lab.exe" in _wf)
_os = next(x for x in _wf.splitlines() if x.strip().startswith("os: "))
check("workflow: a push is tested on Linux and Windows, no Mac (a busy Mac runner turned every run red)",
      "ubuntu-latest" in _os and "windows-latest" in _os and "macos" not in _os and "runs-on: macos" not in _wf)
_mac_path = PROJ / "packaging/github_workflow_macos.yml"
_mac = _mac_path.read_text(encoding="utf-8") if _mac_path.exists() else ""


def _unit_step(text):
    start = text.find("      - name: Unit tests\n")
    if start < 0:
        return ""
    end = text.find("\n      - ", start + 1)
    return text[start:] if end < 0 else text[start:end]


check("macOS workflow: started by hand only, on a Mac, with a time limit, and nothing waits for it",
      "workflow_dispatch:" in _mac and "push:" not in _mac and "schedule:" not in _mac and "runs-on: macos-latest" in _mac
      and "timeout-minutes:" in _mac and "needs:" not in _mac)
check("macOS workflow runs the same unit tests as release.yml", _unit_step(_mac) != "" and _unit_step(_mac).rstrip() == _unit_step(_wf).rstrip())
check("both macOS workflow copies are identical",
      (PROJ / ".github/workflows/macos.yml").read_text(encoding="utf-8") == _mac if (PROJ / ".github/workflows/macos.yml").exists() else True)
check("iss: the last page of the installer opens the start screen", re.search(r'Parameters: "--start"; Description: "MLIP Start"; Flags: postinstall', iss) is not None)
check("iss: shortcuts for Active Learning Studio", "MLIP Active Learning Studio.exe" in iss and "aldesktopicon" in iss)
# A "/" or "\\" in a shortcut name makes Inno create a sub-folder and the install fails (path not found).
_names = re.findall(r"^(?:turkish|english)\.(Engines|RemoveEngines|Console|AlConsole)=(.*)$", iss, re.M)
check("iss: shortcut names have no slash", len(_names) == 8 and not any(("/" in v or "\\" in v) for _, v in _names))
wf = (PROJ / "packaging/github_workflow_release.yml").read_text(encoding="utf-8")
check("workflow runs the Active Learning tests", "test_active_learning.py" in wf and "test_active_learning_gui.py" in wf and "test_worker_e2e.py" in wf)
check("both workflow copies are identical", (PROJ / ".github/workflows/release.yml").read_text(encoding="utf-8") == wf if (PROJ / ".github/workflows/release.yml").exists() else True)
from core import platform_utils as pu
cmd = pu.active_learning_command()
check("source checkout can start Active Learning Studio", cmd and Path(cmd[-1]).name == "launch_active_learning.py" and Path(cmd[-1]).exists())
ps = (PROJ / "installer/install.ps1").read_text(encoding="utf-8-sig")
check("install.ps1 has -SkipGui/-NoShortcuts", "$SkipGui" in ps and "$NoShortcuts" in ps)
ups = (PROJ / "installer/uninstall.ps1").read_text(encoding="utf-8-sig")
check("uninstall.ps1 has -EnginesOnly", "$EnginesOnly" in ups)
mt = re.search(r"\$TorchVersion\s*=\s*'([0-9.]+)'", ps)
check("torch version readable by install.sh", mt is not None)
_ish = (PROJ / "installer/install.sh").read_text(encoding="utf-8")
check("install.sh has --cli-only (cluster: command line only, no Tkinter)", "--cli-only" in _ish and "MLIP_CLI_ONLY" in _ish and "check_env.py\" cli" in _ish)
_pins = lambda f: dict(ln.split("==", 1) for ln in (reqdir / f).read_text(encoding="utf-8").splitlines() if "==" in ln and not ln.startswith("#"))
_cli, _gui = _pins("cli.txt"), _pins("gui.txt")
check("requirements/cli.txt: ase, numpy, scipy with the same pins as gui.txt", set(_cli) == {"ase", "numpy", "scipy"} and all(_gui.get(k) == v for k, v in _cli.items()))
check("check_env.py knows the cli environment", "_check_cli" in (PROJ / "installer/check_env.py").read_text(encoding="utf-8"))
check("CITATION.cff has the repository address", "repository-code:" in cff and ver.REPO_URL in cff)
check("citation text uses the DOI when set, the repository otherwise", hasattr(ver, "DOI") and (ver.DOI in ver.CITATION_TEXT if ver.DOI else ver.REPO_URL in ver.CITATION_TEXT))
_readme = (PROJ / "README.md").read_text(encoding="utf-8")
check("README has a 'How to cite' section with the current version", "How to cite" in _readme and f"version = {{{ver.__version__}}}" in _readme and f"(version {ver.__version__})" in _readme)
check("the DOI of all versions is the same in the program, CITATION.cff and README", bool(ver.DOI) and f'doi: "{ver.DOI}"' in cff and f"doi     = {{{ver.DOI}}}" in _readme
      and f"> {ver.CITATION_TEXT}" in _readme)
check("citation names as in CITATION.cff, in the program and README", ver.CITATION_TEXT.startswith("Onen, S., Genc, E. (") and "author  = {Onen, Serdar and Genc, Emre}" in _readme)
check("release date matches CITATION.cff", f'date-released: "{ver.RELEASE_DATE}"' in cff)
check("CITATION.cff starts without a byte order mark (some readers stop at it)", not (PROJ / "CITATION.cff").read_bytes().startswith(b"\xef\xbb\xbf"))
check("CITATION.cff: the surname is written Onen", 'family-names: "Onen"' in cff)


# --- guards against "works from source, breaks in the installed program" -------------------------------------------------------
# 1. sys.executable is the application itself in the packaged program: starting it with a script opens a second window instead of running
#    the script. Only reviewed files may use it; a new file fails here until someone checks it works when packaged.
_SKIP = {".git", ".buildenv", "build", "dist", "dist_installer", "tests", "__pycache__", "node_modules", ".venv", "venv"}
_users = set()
for _d, _dirs, _files in os.walk(PROJ):
    _dirs[:] = [x for x in _dirs if x not in _SKIP and not x.startswith(".")]
    for _f in _files:
        if _f.endswith(".py"):
            _path = Path(_d) / _f
            if any("sys.executable" in ln and not ln.lstrip().startswith("#") for ln in _path.read_text(encoding="utf-8", errors="replace").splitlines()):
                _users.add(_path.relative_to(PROJ).as_posix())
_REVIEWED = {"active_learning/backends.py",     # runs the Demo worker in-process when frozen
             "active_learning/gui.py",          # only hands it to ModelBackend(python_override=...)
             "active_learning/selfcheck.py",    # same
             "core/platform_utils.py",          # folder lookups, no process start
             "services/updater.py",             # install folder lookup (finds the uninstaller), no process start
             "core/reports/xrd.py",             # runs the XRD tool with it only when not frozen and pymatgen imports
             "docs/accuracy/accuracy.py",       # a script of the source tree, started by hand with a model environment's Python; not in the package
             "ui/workbench/claude_link.py"}     # only names the interpreter in Claude desktop's settings text, no process start
check("sys.executable is used only in reviewed files (it is the application itself when packaged)", _users <= _REVIEWED or print(sorted(_users - _REVIEWED)))
_bk = (PROJ / "active_learning/backends.py").read_text(encoding="utf-8")
# Tk variables must be read in the main thread: a .get() inside a background job fails when no main loop runs (and is fragile when one does).
_gsrc = (PROJ / "active_learning/gui.py").read_text(encoding="utf-8")
check("gui: no Tk variable is read inside a run_bg lambda", not [l for l in _gsrc.splitlines() if "run_bg(lambda" in l and ".get()" in l])
check("backends: a packaged program runs the Demo worker in-process", 'getattr(sys, "frozen", False)' in _bk and "run_worker_inprocess" in _bk)

# 2. packaging/check_bundle.py finds what a built package must contain
sys.path.insert(0, str(PROJ / "packaging"))
import check_bundle as _cb
import bundle_licenses as _cl
_tmp = Path(tempfile.mkdtemp())
_dist, _build = _tmp / "dist", _tmp / "build"
for _rel in _cb.REQUIRED_FILES:
    (_dist / "_internal" / _rel).parent.mkdir(parents=True, exist_ok=True)
    (_dist / "_internal" / _rel).write_text("x", encoding="utf-8")
for _rel in [g.replace("*", ".x") for g in _cb.REQUIRED_COMPILED] + ["rdkit.libs/RDKitForceFieldHelpers-0.dll"]:
    (_dist / "_internal" / _rel).parent.mkdir(parents=True, exist_ok=True)
    (_dist / "_internal" / _rel).write_text("x", encoding="utf-8")
for _lic in _cl.REQUIRED:
    (_dist / "_internal" / "licenses" / f"{_lic}-1.0").mkdir(parents=True)
    (_dist / "_internal" / "licenses" / f"{_lic}-1.0" / "LICENSE").write_text("x", encoding="utf-8")
for _exe in _cb.REQUIRED_EXES:
    (_dist / _exe).write_text("x", encoding="utf-8")
_build.mkdir(parents=True)
(_build / "PYZ-00.toc").write_text("[" + ",".join(f"('{m}', 'x.py', 'PYMODULE')" for m in _cb.REQUIRED_MODULES) + "]", encoding="utf-8")
check("check_bundle: a complete package passes", _cb.check(_dist, _build) == [] or print(_cb.check(_dist, _build)))
(_build / "PYZ-00.toc").write_text("[" + ",".join(f"('{m}', 'x.py', 'PYMODULE')" for m in _cb.REQUIRED_MODULES if m != "ase.io.extxyz") + "]", encoding="utf-8")
check("check_bundle: a missing ASE format module (the v1.5.0/v1.5.1 bug) is reported", any("ase.io.extxyz" in m for m in _cb.check(_dist, _build)))
(_build / "PYZ-00.toc").write_text("[" + ",".join(f"('{m}', 'x.py', 'PYMODULE')" for m in _cb.REQUIRED_MODULES) + "]", encoding="utf-8")
(_dist / "_internal" / "active_learning" / "al_worker.py").unlink()
check("check_bundle: a missing worker script is reported", any("al_worker.py" in m for m in _cb.check(_dist, _build)))
(_dist / "_internal" / "rdkit/Chem/rdDistGeom.x").unlink()
check("check_bundle: a missing compiled part of RDKit is reported", any("rdDistGeom" in m for m in _cb.check(_dist, _build)))
check("workflow: the built Workbench runs its compiled libraries (spglib, RDKit)", "--bundletest" in wf and "--bundletest" in (PROJ / "launch_workbench.py").read_text(encoding="utf-8"))
(_dist / "_internal" / "licenses" / "rdkit-1.0" / "LICENSE").unlink()
check("check_bundle: a missing licence text is reported", [m for m in _cb.check(_dist, _build) if "licence" in m] == ["licence text not in the package: rdkit"])
check("the licence of an installed package is found", importlib.util.find_spec("numpy") is None or any(d.startswith("licenses/numpy-") for _s, d in _cl.licence_datas(["numpy"])))
check("spec: licence texts go into the package", "datas += licence_datas()" in (PROJ / "packaging/mlip_studio.spec").read_text(encoding="utf-8"))
check("check_bundle: a missing package folder is reported", _cb.check(_tmp / "nothing", _build) != [])

# 3. the launcher and the workflow wire the checks together
for _flag in ("--selftest", "--guitest", "--version"):
    check(f"launcher understands {_flag}", _flag in _launcher)
check("selftest runs a whole round, guitest drives the window",
      "run_demo_round" in _launcher and "run_gui_check" in _launcher and (PROJ / "active_learning/selfcheck.py").exists() and (PROJ / "active_learning/guicheck.py").exists())
check("workflow: installer is built on a version tag and a manual run", "windows-installer" in wf and "startsWith(github.ref, 'refs/tags/v')" in wf and "workflow_dispatch" in wf)
check("workflow: bundle check, smoke test, silent install and window test of the installed program",
      "check_bundle.py" in wf and "--selftest" in wf and "/VERYSILENT" in wf and "--guitest" in wf and "--version" in wf)
check("workflow: the release waits for the tests and the installer checks, then attaches installer and checksum",
      "needs: [tests, windows-installer]" in wf and "download-artifact" in wf and "installer_files/*.exe" in wf and "installer_files/*.sha256" in wf and "SHA-256 (" in wf)
check("workflow: window test also runs from source on Linux", "xvfb-run -a python tests/test_active_learning_gui.py" in wf)
_gui_test = (PROJ / "tests/test_active_learning_gui.py").read_text(encoding="utf-8")
_tests = sorted(p.name for p in (PROJ / "tests").glob("test_*.py"))
_local = (PROJ / "tests/local_check.py").read_text(encoding="utf-8")
_left = [n for n in _tests if n not in wf] + [n for n in _tests if n not in _local]
check("every test file runs in the workflow and in local_check", not _left)
check("the Linux window test drives a whole round and the narrow window", "run_gui_check" in _gui_test)

print(f"\n{sum(ok for _, ok in results)}/{len(results)} passed")
sys.exit(0 if all(ok for _, ok in results) else 1)
