"""The local link between the Workbench window and the MCP server (no tkinter).

The Workbench, when "Claude desktop link" is switched on, listens on 127.0.0.1 only, on a port the system picks,
and writes the port and a random token to <settings>/claude_link_port.json (readable by the user only where the
system allows it). The MCP server that Claude desktop starts reads that file and sends one JSON line per request:
{"token": ..., "tool": ..., "args": {...}}; the answer is one JSON line {"ok": true, "text": ...} or
{"ok": false, "error": ...}. Nothing listens unless the user switches the link on; nothing leaves the computer
through it.
"""
from __future__ import annotations

import json
import os
import socket
from pathlib import Path

DEFAULTS = {"enabled": "off"}
TIMEOUT_S = 900          # a confirmation dialog may wait for the user


def settings_dir() -> Path:
    root = os.environ.get("MLIP_STUDIO_SETTINGS_DIR")
    return Path(root).expanduser() if root else Path.home() / ".mlip_studio"


def settings_path() -> Path:
    return settings_dir() / "claude_link.json"


def port_path() -> Path:
    return settings_dir() / "claude_link_port.json"


def load_settings() -> dict:
    out = dict(DEFAULTS)
    try:
        data = json.loads(settings_path().read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("enabled") in ("on", "off"):
            out["enabled"] = data["enabled"]
    except (OSError, ValueError):
        pass
    return out


def save_settings(**changes) -> dict:
    data = load_settings()
    data.update({k: v for k, v in changes.items() if k in DEFAULTS})
    p = settings_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def write_port(port: int, token: str) -> Path:
    p = port_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"port": int(port), "token": token, "pid": os.getpid()}), encoding="utf-8")
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return p


def clear_port() -> None:
    try:
        port_path().unlink()
    except OSError:
        pass


class LinkError(Exception):
    pass


def call(tool: str, args: dict | None = None, timeout: float = TIMEOUT_S) -> str:
    """One request to the open Workbench; returns its text answer or raises LinkError with a readable reason."""
    try:
        info = json.loads(port_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise LinkError("MLIP Workbench is not open, or its Claude desktop link is off "
                        "(Workbench: Tools > Claude Desktop Link).") from None
    try:
        with socket.create_connection(("127.0.0.1", int(info["port"])), timeout=10) as s:
            s.settimeout(timeout)
            msg = json.dumps({"token": info.get("token", ""), "tool": tool, "args": args or {}}, ensure_ascii=False)
            s.sendall(msg.encode("utf-8") + b"\n")
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
    except (OSError, KeyError, ValueError) as exc:
        raise LinkError(f"MLIP Workbench did not answer ({type(exc).__name__}: {exc}). Is it still open with the "
                        "Claude desktop link on?") from None
    try:
        ans = json.loads(buf.decode("utf-8"))
    except ValueError:
        raise LinkError("MLIP Workbench gave an answer that could not be read.") from None
    if not ans.get("ok"):
        raise LinkError(str(ans.get("error") or "failed"))
    return str(ans.get("text", ""))
