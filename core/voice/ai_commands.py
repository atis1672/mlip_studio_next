"""Free-form voice commands through the AI provider of the AI settings (plan stage 42a; no tkinter).

When the fixed command matcher finds nothing in what was said, and the user switched this on in Tools > Voice
Commands, the sentence goes to the provider chosen in the AI settings (Claude with the user's key, or a local /
institutional OpenAI-compatible server) together with the list of program actions. The model answers with a short
plan of at most five steps; the Workbench shows the plan and runs it only after the user says yes.

What is sent: the spoken sentence, the list of actions, the model and calculation ids. No structure, file or
project data. Nothing is sent when the provider is off.
"""
from __future__ import annotations

import json
import re

from core.voice import commands as C

MAX_STEPS = 5
# what each fixed command does, for the model (English, short)
COMMAND_HELP = {
    "run": "run the calculation set up in Compute Setup (asks before starting)",
    "stop": "stop the running job",
    "queue": "run the queued jobs one after another",
    "setup": "open the Compute Setup window",
    "load": "open the file dialog to load a structure",
    "results": "open the last workflow's results",
    "cascade": "cascade the child windows",
    "tile": "tile the child windows",
    "close_all": "close all child windows",
    "close": "close the child window in front",
    "fit": "fit the 3D view",
    "rotate": "rotate the 3D view by 30 degrees",
    "cell_only": "3D view: show the cell only",
    "image_atoms": "3D view: show image atoms (neighbours across the cell)",
    "file_atoms": "3D view: show only the atoms of the file",
    "labels_on": "3D view: show element labels",
    "labels_off": "3D view: hide labels",
    "save": "save what is not saved",
    "report": "write the project report",
    "help": "open the user manual",
    "shortcuts": "open the keyboard shortcut list",
    "commands": "open the Voice Commands window (command list)",
    "dark": "dark theme",
    "light": "light theme",
    "al": "open the Active Learning workspace",
    "jobs": "show or hide the Jobs panel",
    "analysis": "open structure and trajectory analysis (diffusion, hydrogen bonds, g(r), coordination, defects)",
    "xrd": "open powder XRD",
    "pores": "open pore analysis (MOF)",
    "screening": "open batch screening",
    "builder": "open the slab and defect builder",
    "crystal": "open the crystal builder (a new crystal from space group, cell and atoms)",
    "molecule": "open the molecule sketcher (draw a molecule or type its SMILES, put it in a box, on a surface or in a void)",
}


def system_prompt(models: list[tuple[str, str]], calcs: list[str], lang: str) -> str:
    """The instructions: the actions, the model keys and calculation ids, and the JSON answer to give."""
    cmds = "\n".join(f"- {c.id}: {COMMAND_HELP.get(c.id, c.id)}" for c in C.COMMANDS)
    mods = "; ".join(f"{k} ({n})" for k, n in models[:80])
    return (
        "You turn a spoken request to the MLIP Workbench desktop program (materials calculations with machine-learning "
        "interatomic potentials) into program steps. Answer with ONE JSON object and nothing else:\n"
        '{"steps": [ ... at most 5 ... ], "say": "<one short sentence for the user, in '
        + ("Turkish" if lang == "tr" else "English") + '>"}\n'
        "A step is one of:\n"
        '  {"do": "<command id>"}                    a program command from the list below\n'
        '  {"do": "select_model", "model": "<key>"}  choose the model in Compute Setup (a key from the model list)\n'
        '  {"do": "select_calcs", "calcs": ["<id>", ...]}  choose the calculations in Compute Setup\n'
        "Rules: use only the ids and keys given here; keep the user's order; when the request asks to set up and run "
        "a calculation, put select_model and select_calcs before run; when nothing fits, give an empty steps list and "
        "say why in 'say'. Never invent file names.\n\n"
        f"Commands:\n{cmds}\n\nModel keys: {mods}\n\nCalculation ids: {', '.join(calcs)}"
    )


def parse_reply(text: str, model_keys: set[str], calc_ids: set[str]) -> tuple[list[dict], str]:
    """The model's answer as checked steps (unknown ids dropped) and the sentence for the user."""
    raw = str(text or "")
    m = re.search(r"\{.*\}", raw, flags=re.S)
    if not m:
        return [], raw.strip()[:300]
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return [], raw.strip()[:300]
    steps = []
    for st in (data.get("steps") or [])[:MAX_STEPS]:
        if not isinstance(st, dict):
            continue
        do = str(st.get("do") or "")
        if do == "select_model" and str(st.get("model")) in model_keys:
            steps.append({"do": do, "model": str(st["model"])})
        elif do == "select_calcs":
            calcs = [str(c) for c in (st.get("calcs") or []) if str(c) in calc_ids]
            if calcs:
                steps.append({"do": do, "calcs": calcs})
        elif do in C.BY_ID:
            steps.append({"do": do})
    return steps, str(data.get("say") or "").strip()[:300]


def needs_care(steps: list[dict]) -> bool:
    """True when a step starts or stops work or closes windows (the plan is then shown with a warning)."""
    return any(st["do"] in ("run", "queue", "stop", "close_all") for st in steps)
