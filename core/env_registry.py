import os
from pathlib import Path

KNOWN_ENVS = {
    "mace": Path(os.environ.get("MLIP_MACE_PYTHON", "")).expanduser() if os.environ.get("MLIP_MACE_PYTHON") else (Path.home() / "mace_env" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")),
    "orb": Path(os.environ.get("MLIP_ORB_PYTHON", "")).expanduser() if os.environ.get("MLIP_ORB_PYTHON") else (Path.home() / "orb_env" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")),
    "sevenn": Path(os.environ.get("MLIP_SEVENN_PYTHON", "")).expanduser() if os.environ.get("MLIP_SEVENN_PYTHON") else (Path.home() / "sevenn_env" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")),
    "mattersim": Path(os.environ.get("MLIP_MATTERSIM_PYTHON", "")).expanduser() if os.environ.get("MLIP_MATTERSIM_PYTHON") else (Path.home() / "mattersim_env" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")),
}

def discover_environments() -> dict[str, Path]:
    return {name: exe for name, exe in KNOWN_ENVS.items() if exe.exists()}
