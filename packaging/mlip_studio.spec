# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for the MLIP Active Learning Studio *interface* (Windows; also builds on Linux/macOS).
# The model engines (PyTorch, MACE, ORB, ...) are NOT bundled: they live in separate Python
# environments created by installer/install.ps1 (or install.sh) and are started as subprocesses.
#
# Build:   pyinstaller --noconfirm --clean packaging/mlip_studio.spec
# Result:  dist/MLIPStudioNext/  (folder with "MLIP Workbench.exe" and "MLIP Workbench (console).exe")
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
sys.path.insert(0, ROOT)
from core.version import __version__  # noqa: E402

hidden = ["tkinter", "matplotlib.backends.backend_tkagg", "PIL._tkinter_finder", "certifi", "tkinterdnd2"]
for pkg in ("core", "services", "ui", "gui", "active_learning"):
    hidden += collect_submodules(pkg)
# ASE loads its file-format readers by name while the program runs (ase.io.extxyz, ase.io.cif, ...), so PyInstaller cannot see them:
# without this the installed program cannot read or write .extxyz/.cif files. ASE's own tests and its GUI are not needed.
hidden += collect_submodules("ase", filter=lambda n: not (n == "ase.test" or n.startswith("ase.test.") or n == "ase.gui" or n.startswith("ase.gui.")))

datas = []
for name in ("LICENSE", "THIRD_PARTY_LICENSES.md", "README.md", "INSTALL.md", "CHANGELOG.md", "CITATION.cff", "ACTIVE_LEARNING.md"):
    p = os.path.join(ROOT, name)
    if os.path.exists(p):
        datas.append((p, "."))
datas.append((os.path.join(ROOT, "installer"), "installer"))
datas.append((os.path.join(ROOT, "assets"), "assets"))  # program icon (window icon) and logo
datas.append((os.path.join(ROOT, "services", "calculators", "mlip_worker.py"), os.path.join("services", "calculators")))
datas.append((os.path.join(ROOT, "services", "i18n", "decimals.py"), os.path.join("services", "i18n")))      # the worker reads it by its path
datas.append((os.path.join(ROOT, "services", "calculators", "xrd_tool.py"), os.path.join("services", "calculators")))
# MLIP Active Learning Studio starts its own worker script in the model environment, like mlip_worker.py.
datas.append((os.path.join(ROOT, "active_learning", "al_worker.py"), "active_learning"))
# ASE ships its own test suite data inside the package; the program never uses it.
datas += [d for d in collect_data_files("ase")
          if not any(part in ("test", "tests") for part in d[1].replace("\\", "/").split("/"))]
datas += collect_data_files("certifi")
# files dropped onto the windows (stage 28): the tkdnd library ships inside tkinterdnd2 (MIT); left out if not installed
try:
    datas += collect_data_files("tkinterdnd2")
except Exception:
    pass

# space groups (Crystal Builder, symmetry in the structure analysis): spglib keeps its C library inside its own folder
binaries = []
try:
    binaries += collect_dynamic_libs("spglib")
    hidden += collect_submodules("spglib")
except Exception:
    pass

# molecule sketcher: RDKit's own DLLs lie beside the package (rdkit.libs) and are loaded at run time; its tests and examples stay out
try:
    from PyInstaller.utils.hooks import collect_delvewheel_libs_directory

    datas, binaries = collect_delvewheel_libs_directory("rdkit", datas=datas, binaries=binaries)
    hidden += ["rdkit", "rdkit.Chem", "rdkit.Chem.rdDepictor", "rdkit.Chem.rdDistGeom", "rdkit.Chem.rdForceFieldHelpers", "rdkit.Chem.rdMolDescriptors",
               "rdkit.Geometry", "rdkit.DataStructs", "rdkit.ForceField"]
except Exception:
    pass

# the licence text of every package that is passed on with the program (PyInstaller leaves them out): folder "licenses"
sys.path.insert(0, SPECPATH)
from bundle_licenses import licence_datas  # noqa: E402
sys.path.remove(SPECPATH)
datas += licence_datas()

icon = os.path.join(SPECPATH, "icon.ico") if sys.platform.startswith("win") else None
if icon and not os.path.exists(icon):
    icon = None

EXCLUDES = ["torch", "tensorflow", "pytest", "IPython", "notebook", "jupyter",
            # voice commands (stage 40) run in the Install.bat interface environment (MLIP Start), not in this build
            "vosk", "sounddevice", "faster_whisper", "ctranslate2", "onnxruntime", "av", "tokenizers", "huggingface_hub"]

a = Analysis(
    [os.path.join(ROOT, "launch_workbench.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=EXCLUDES,
    noarchive=False,
)
b = Analysis(
    [os.path.join(ROOT, "launch_active_learning.py")],
    pathex=[ROOT],
    datas=datas,
    hiddenimports=hidden,
    excludes=EXCLUDES,
    noarchive=False,
)
# The programs share one folder and one copy of Python, Tk, numpy, scipy and ase.
MERGE((a, "launch_workbench", "MLIP Workbench"), (b, "launch_active_learning", "MLIP Active Learning Studio"))
pyz_a = PYZ(a.pure)
pyz_b = PYZ(b.pure)

exe = EXE(pyz_a, a.scripts, [], exclude_binaries=True, name="MLIP Workbench", console=False, icon=icon)
exe_console = EXE(pyz_a, a.scripts, [], exclude_binaries=True, name="MLIP Workbench (console)", console=True, icon=icon)
exe_al = EXE(pyz_b, b.scripts, [], exclude_binaries=True, name="MLIP Active Learning Studio", console=False, icon=icon)
exe_al_console = EXE(pyz_b, b.scripts, [], exclude_binaries=True, name="MLIP Active Learning Studio (console)", console=True, icon=icon)

coll = COLLECT(exe, exe_console, exe_al, exe_al_console, a.binaries, a.datas, b.binaries, b.datas,
               strip=False, upx=False, name="MLIPStudioNext")

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="MLIP Workbench.app",
        bundle_identifier="io.github.atis1672.mlipstudionext",
        info_plist={"CFBundleShortVersionString": __version__, "NSHighResolutionCapable": True},
    )
