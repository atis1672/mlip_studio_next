from pathlib import Path

KNOWN_ENVS = {
    "mace": Path(r"C:\Users\Serdar\mace_env\Scripts\python.exe"),
    "orb": Path(r"C:\Users\Serdar\orb_env\Scripts\python.exe"),
    "sevenn": Path(r"C:\Users\Serdar\sevenn_env\Scripts\python.exe"),
    "mattersim": Path(r"C:\Users\Serdar\mattersim_env\Scripts\python.exe"),
}

def discover_environments() -> dict[str, Path]:
    return {name: exe for name, exe in KNOWN_ENVS.items() if exe.exists()}
