"""MCP server for Claude desktop (plan stage 42b): stdio, JSON-RPC 2.0, one JSON message per line.

Claude desktop starts it (see Help > user guide, "Claude desktop"); it lists the Workbench's actions as tools and
passes each call to the open Workbench window through the local link (core/control/link.py). The Workbench does
the work and asks the user before anything that starts or stops a job. Only the standard library is used, so no
new package has to be installed.
"""
from __future__ import annotations

import json
import sys

PROTOCOL = "2025-06-18"

_S = {"type": "string"}
TOOLS = [
    ("workbench_status", "The open project, its structures, the active structure, the model and calculations chosen "
                         "in Compute Setup, the running job and the queue. Call this first.", {}, []),
    ("list_models", "The ready-made models (key, name, group, licence). Optional group: mace, sevenn, orb, mattersim, "
                    "chgnet.", {"group": _S}, []),
    ("list_calculations", "The calculation ids and whether each one fits the active structure and model "
                          "(OK / caution / no) with the reason.", {}, []),
    ("load_structure", "Load a structure file (CIF, XYZ, POSCAR, VASP or QE output ...) from this computer into the "
                       "project; it becomes the active structure.", {"path": _S}, ["path"]),
    ("set_up_calculation", "Choose the model (a key from list_models) and the calculations (ids from "
                           "list_calculations) in Compute Setup. Nothing runs yet. Optional d3: none, bj, zero.",
     {"model": _S, "calculations": {"type": "array", "items": _S}, "d3": _S}, ["model", "calculations"]),
    ("run_calculation", "Start the calculation set up in Compute Setup on the active structure. The Workbench shows "
                        "what will run and asks the user first; the answer says whether it started.", {}, []),
    ("queue_calculation", "Add the current setup to the job queue, once per model key given (or once with the chosen "
                          "model). Nothing starts.", {"models": {"type": "array", "items": _S}}, []),
    ("run_queue", "Run the queued jobs one after another (the Workbench asks the user first).", {}, []),
    ("stop_job", "Stop the running job (the Workbench asks the user first; finished steps are kept).", {}, []),
    ("list_jobs", "The project's jobs, newest first: id, status, model, calculations.", {"limit": {"type": "integer"}}, []),
    ("job_results", "The results of a job: its summary (summary.md) and the main numbers of every step.",
     {"job_id": _S}, ["job_id"]),
    ("list_project_files", "Files in a folder of the project (Structures, Runs/<job>, Reports ...).", {"folder": _S}, []),
    ("read_project_file", "Read a text file inside the project folder (csv, md, json, log, cif, xyz ...; at most "
                          "200 kB).", {"path": _S}, ["path"]),
    ("run_command", "Run one Workbench command by id, as a voice command would (e.g. cascade, fit, image_atoms, "
                    "results, xrd, dark). Commands that stop work or close all windows ask the user first.",
     {"command": _S}, ["command"]),
]


def tool_list() -> list[dict]:
    out = []
    for name, desc, props, req in TOOLS:
        schema = {"type": "object", "properties": props}
        if req:
            schema["required"] = req
        out.append({"name": name, "description": desc, "inputSchema": schema})
    return out


def handle(msg: dict, caller=None) -> dict | None:
    """One JSON-RPC message in, the reply out (None for notifications). ``caller`` replaces the link in tests."""
    from core.control import link
    call = caller or link.call
    mid, method = msg.get("id"), msg.get("method", "")
    if mid is None:                      # a notification (initialized, cancelled ...)
        return None
    if method == "initialize":
        from core.version import __version__
        ver = (msg.get("params") or {}).get("protocolVersion") or PROTOCOL
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": ver, "capabilities": {"tools": {}},
            "serverInfo": {"name": "mlip-workbench", "version": __version__},
            "instructions": "Drives the open MLIP Workbench window. Call workbench_status first. Starting or stopping "
                            "a job is confirmed by the user in the Workbench."}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": tool_list()}}
    if method == "tools/call":
        p = msg.get("params") or {}
        name = str(p.get("name", ""))
        if name not in {t[0] for t in TOOLS}:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {name}"}}
        try:
            text, err = call(name, p.get("arguments") or {}), False
        except Exception as exc:
            text, err = str(exc), True
        return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": text}], "isError": err}}
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def main(stdin=None, stdout=None, caller=None) -> None:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            reply = handle(msg, caller) if isinstance(msg, dict) else None
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()


if __name__ == "__main__":
    main()
