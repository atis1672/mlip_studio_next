"""Locate the isolated Python environments used for each MLIP family.

Resolution order for every environment key (``gui``, ``mace``, ``orb``,
``sevenn``, ``mattersim``, ``chgnet``):

1. An explicit interpreter path in ``MLIP_<KEY>_PYTHON``
   (for example ``MLIP_MACE_PYTHON``).
2. The application's own environment folder, created by the installer:
   ``%LOCALAPPDATA%\\MLIPStudioNext\\envs\\<key>`` on Windows and
   ``~/.local/share/mlip_studio_next/envs/<key>`` elsewhere. The root folder can
   be moved with ``MLIP_STUDIO_ENVS``.
3. The legacy location used by v1.1 (``~/<key>_env``, for example
   ``~/mace_env``), so older installations keep working.

If none exists, the application-folder path is returned so that error messages
point to where the installer would create it.
"""

from __future__ import annotations

import os
from pathlib import Path

ENV_KEYS = ("gui", "mace", "orb", "sevenn", "mattersim", "chgnet")
_LEGACY_DIRS = {"mace": "mace_env", "orb": "orb_env", "sevenn": "sevenn_env", "mattersim": "mattersim_env", "chgnet": "chgnet_env"}


def _python_in(env_dir: Path) -> Path:
    if os.name == "nt":
        return env_dir / "Scripts" / "python.exe"
    return env_dir / "bin" / "python"


def envs_root() -> Path:
    override = os.environ.get("MLIP_STUDIO_ENVS")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "MLIPStudioNext" / "envs"
    return Path.home() / ".local" / "share" / "mlip_studio_next" / "envs"


def candidate_pythons(key: str) -> list[Path]:
    out: list[Path] = []
    explicit = os.environ.get(f"MLIP_{key.upper()}_PYTHON")
    if explicit:
        out.append(Path(explicit).expanduser())
    out.append(_python_in(envs_root() / key))
    legacy = _LEGACY_DIRS.get(key)
    if legacy:
        out.append(_python_in(Path.home() / legacy))
    return out


def resolve_env_python(key: str) -> Path:
    cands = candidate_pythons(key)
    for exe in cands:
        if exe.exists():
            return exe
    # Nothing installed yet: report the explicit path if the user set one,
    # otherwise the location the installer would create.
    explicit = os.environ.get(f"MLIP_{key.upper()}_PYTHON")
    if explicit:
        return Path(explicit).expanduser()
    return _python_in(envs_root() / key)


KNOWN_ENVS: dict[str, Path] = {key: resolve_env_python(key) for key in ENV_KEYS if key != "gui"}


def icet_python() -> Path:
    """Interpreter of the optional cluster-expansion environment (``MLIP_ICET_PYTHON`` or ``<envs>/icet``). It is not
    a model environment, so it is not in ``ENV_KEYS``."""
    explicit = os.environ.get("MLIP_ICET_PYTHON")
    if explicit:
        return Path(explicit).expanduser()
    return _python_in(envs_root() / "icet")


def icet_available() -> bool:
    """True when the icet environment exists or icet can be imported here (then the worker may find it in a model
    environment too; the worker checks again at run time)."""
    if icet_python().exists():
        return True
    try:
        import importlib.util

        return importlib.util.find_spec("icet") is not None
    except Exception:
        return False


def discover_environments() -> dict[str, Path]:
    return {name: exe for name, exe in KNOWN_ENVS.items() if exe.exists()}
