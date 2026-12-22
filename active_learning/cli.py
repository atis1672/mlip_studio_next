"""Command line for a cluster, no window: pack, status, import, goon, limits.

    python -m active_learning.cli pack   <project folder> [--out FILE.zip]
    python -m active_learning.cli status <project folder>
    python -m active_learning.cli import <project folder> <results.zip | folder> [--energy-kind free_energy|energy]
    python -m active_learning.cli goon   <project folder>       (stop waiting, go on with the results that came back)
    python -m active_learning.cli limits <project folder> [--local N] [--external N] [--mc-start N]

Needs only ASE, NumPy and SciPy (no Tkinter, no model package). The project folder is the Active Learning project
(the folder that holds project.json). Exit code 0 = done, 1 = refused (the reason is printed), 2 = wrong arguments.
"""
from __future__ import annotations

import argparse
import json
import sys


def _session(folder, lang):
    from active_learning.engine import ALSession
    from active_learning.project import ALProject, resolve_project_folder
    root = resolve_project_folder(folder)
    if root is None:
        raise SystemExit(f"not an Active Learning project: {folder}")
    return ALSession(ALProject.open(root), None, None, lang=lang)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m active_learning.cli", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lang", choices=("tr", "en"), default="en")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pack", help="write the HPC package of the current round")
    p.add_argument("project"); p.add_argument("--out")
    p = sub.add_parser("status", help="show what the waiting round has received")
    p.add_argument("project")
    p = sub.add_parser("import", help="import results (zip or folder, partial is fine)")
    p.add_argument("project"); p.add_argument("source"); p.add_argument("--energy-kind", default="free_energy", choices=("free_energy", "energy"))
    p = sub.add_parser("goon", help="stop waiting for the rest, go on with the results that came back")
    p.add_argument("project")
    p = sub.add_parser("limits", help="show or set the atom limits")
    p.add_argument("project"); p.add_argument("--local", type=int); p.add_argument("--external", type=int); p.add_argument("--mc-start", type=int)
    a = ap.parse_args(argv)
    from active_learning.engine import SessionError
    from active_learning.hpc import HPCError, import_results, make_package
    s = _session(a.project, a.lang)
    try:
        if a.cmd == "pack":
            r = make_package(s, a.out)
            print(json.dumps(r, indent=1))
        elif a.cmd == "status":
            print(json.dumps(s.external_status(), indent=1, ensure_ascii=False))
            print(s.next_action()["text"])
        elif a.cmd == "import":
            r = import_results(s, a.source, a.energy_kind)
            r.pop("results", None)
            print(json.dumps(r, indent=1, ensure_ascii=False, default=str))
        elif a.cmd == "goon":
            print(json.dumps(s.stop_waiting(), indent=1, ensure_ascii=False))
            print(s.next_action()["text"])
        elif a.cmd == "limits":
            kw = {k: v for k, v in (("local_dft_max_atoms", a.local), ("external_max_atoms", a.external), ("mc_start_max_atoms", a.mc_start)) if v is not None}
            print(json.dumps(s.set_limits(**kw) if kw else s.limits(), indent=1))
    except (HPCError, SessionError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):                                # a Windows console (cp1254) cannot show R̂ or ≈: "?" instead of a failed step
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(errors="replace")
    sys.exit(main())
