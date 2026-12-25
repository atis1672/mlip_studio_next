"""Licence texts of the packages inside the built program (Windows setup program).

PyInstaller copies the code of the packages but not their licence files. BSD, MIT and LGPL packages may be passed on only
together with their licence text, so mlip_studio.spec puts them into the folder "licenses" of the package, one sub-folder for
each package and version, and check_bundle.py stops the build when one is missing.
"""
from __future__ import annotations

import re
import sys
from importlib import metadata
from pathlib import Path

# Packages of installer/requirements/gui.txt that end up in the built program (the voice packages do not), and what they bring.
PACKAGES = ["numpy", "scipy", "matplotlib", "contourpy", "cycler", "fonttools", "kiwisolver", "packaging", "pyparsing", "python-dateutil", "tzdata",
            "pillow", "ase", "spglib", "rdkit", "tkinterdnd2", "certifi", "charset-normalizer", "click", "idna", "requests", "urllib3", "typing_extensions", "setuptools"]
# a build without the licence of one of these is not published
REQUIRED = ["numpy", "scipy", "matplotlib", "pillow", "ase", "spglib", "rdkit", "tkinterdnd2"]
_NAME = re.compile(r"licen[cs]e|copying|notice", re.I)


def licence_datas(packages=PACKAGES) -> list[tuple[str, str]]:
    """(file, folder in the package) for the licence files that each installed package lists in its own metadata."""
    out = []
    for name in packages:
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        for f in dist.files or []:
            # .../<name>.dist-info/LICENSE or .../<name>.dist-info/licenses/<path>; anything else is already inside the package's own folder
            parts = f.parts
            if len(parts) < 2 or not parts[0].endswith(".dist-info") or not (parts[1] == "licenses" or _NAME.search(parts[-1])):
                continue
            src = Path(dist.locate_file(f))
            if src.is_file():
                sub = parts[2:-1] if parts[1] == "licenses" else parts[1:-1]
                out.append((str(src), "/".join(("licenses", f"{name}-{dist.version}") + tuple(sub))))
    python = Path(sys.base_prefix) / "LICENSE.txt"          # python.org builds for Windows; it also holds the terms of Tcl/Tk and OpenSSL
    if python.is_file():
        out.append((str(python), "licenses/Python"))
    return out


def missing(dist) -> list[str]:
    """Names in REQUIRED without a licence file in the built package."""
    bases = [Path(dist) / "licenses", Path(dist) / "_internal" / "licenses"]
    return [n for n in REQUIRED if not any(p.is_file() for b in bases for d in b.glob(f"{n}-*") for p in d.rglob("*"))]
