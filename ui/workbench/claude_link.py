"""Claude desktop link in the Workbench (plan stage 42b): the local listener, the actions it offers, and
Tools > Claude Desktop Link (switch, the snippet for Claude desktop's settings).

Requests arrive on a background thread and are carried out on the window's own thread (Tk is not thread-safe):
the listener puts each one in a queue and waits; the window takes it from the queue every 100 ms. Starting a
calculation, running the queue and stopping a job ask the user in the Workbench first; reading files is limited
to the project folder.
"""
from __future__ import annotations

import json
import os
import queue
import secrets
import socket
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from core.control import link as L
from services.i18n import i18n
from services.i18n.i18n import t
from ui.textsize import fnt

MAX_READ = 200_000
TEXT_EXT = {".csv", ".md", ".txt", ".json", ".log", ".cif", ".xyz", ".extxyz", ".vasp", ".poscar", ".in", ".out",
            ".pwo", ".tex", ".dat", ".xy", ".yaml", ".yml"}


class ControlServer:
    def __init__(self, app) -> None:
        self.app = app
        self.root = app.root
        self.sock: socket.socket | None = None
        self.port = 0
        self.token = ""
        self._q: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._busy = False                       # one request at a time (a confirmation dialog runs its own loop)
        self.tools = ControlTools(app)

    @property
    def running(self) -> bool:
        return self.sock is not None

    def start(self) -> int:
        if self.running:
            return self.port
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", 0))                 # this computer only; the system picks a free port
        s.listen(4)
        s.settimeout(0.5)
        self.sock, self.port, self.token = s, s.getsockname()[1], secrets.token_hex(16)
        self._stop.clear()
        L.write_port(self.port, self.token)
        threading.Thread(target=self._serve, daemon=True).start()
        self.root.after(100, self._pump)
        return self.port

    def stop(self) -> None:
        self._stop.set()
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock = None
        L.clear_port()

    def _serve(self) -> None:
        while not self._stop.is_set() and self.sock is not None:
            try:
                conn, _addr = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._client, args=(conn,), daemon=True).start()

    def _client(self, conn: socket.socket) -> None:
        with conn:
            conn.settimeout(30)
            buf = b""
            try:
                while not buf.endswith(b"\n"):
                    chunk = conn.recv(65536)
                    if not chunk:
                        return
                    buf += chunk
                req = json.loads(buf.decode("utf-8"))
            except (OSError, ValueError):
                return
            if not secrets.compare_digest(str(req.get("token", "")), self.token):
                ans = {"ok": False, "error": "wrong token"}
            else:
                box: dict = {}
                done = threading.Event()
                self._q.put((str(req.get("tool", "")), req.get("args") or {}, box, done))
                done.wait(L.TIMEOUT_S)
                ans = box or {"ok": False, "error": "the Workbench did not answer in time"}
            try:
                conn.sendall(json.dumps(ans, ensure_ascii=False).encode("utf-8") + b"\n")
            except OSError:
                pass

    def _pump(self) -> None:
        if not self.running:
            return
        if self._busy:                           # called again from inside a confirmation dialog: wait for it
            self.root.after(100, self._pump)
            return
        self._busy = True
        try:
            while True:
                tool, args, box, done = self._q.get_nowait()
                try:
                    box.update(ok=True, text=self.tools.call(tool, args))
                except Exception as exc:
                    box.update(ok=False, error=f"{type(exc).__name__}: {exc}")
                finally:
                    done.set()
        except queue.Empty:
            pass
        finally:
            self._busy = False
        self.root.after(100, self._pump)


class ControlTools:
    """The actions Claude desktop can ask for. Each returns text for Claude (English, plain)."""

    def __init__(self, app) -> None:
        self.app = app

    def call(self, tool: str, args: dict) -> str:
        fn = getattr(self, "t_" + tool, None)
        if fn is None:
            raise ValueError(f"unknown tool {tool}")
        self.app.status_var.set(t("cl_request", t=tool))
        return fn(**{k: v for k, v in (args or {}).items() if v is not None})

    # ---- helpers
    @property
    def project_dir(self) -> Path:
        return Path(self.app.project.project_dir).resolve()

    def _inside(self, path: str) -> Path:
        p = Path(path)
        p = (p if p.is_absolute() else self.project_dir / p).resolve()
        if p != self.project_dir and self.project_dir not in p.parents:
            raise PermissionError("only files inside the project folder can be read")
        return p

    def _confirm(self, what: str) -> bool:
        try:
            self.app.root.deiconify()
            self.app.root.lift()
        except tk.TclError:
            pass
        return messagebox.askyesno(t("cl_title"), t("cl_confirm", w=what), parent=self.app.root, icon="warning",
                                   default="no")

    def _setup_text(self) -> str:
        p = self.app.compute_panel
        m = p.model
        calcs = ", ".join(p.selected) or "(none)"
        return (f"model {m.key} ({m.name}), calculations: {calcs}, D3: {getattr(p, 'd3', 'none')}, "
                f"structure: {p.structure_label() if hasattr(p, 'structure_label') else ''}")

    # ---- tools
    def t_workbench_status(self) -> str:
        a = self.app
        jobs = a.all_jobs()
        running = [j for j in jobs if j.get("status") == "Running"]
        queued = [j for j in jobs if j.get("status") == "Queued"]
        lines = [f"Project: {a.project.name}  ({self.project_dir})",
                 f"Structures loaded: {', '.join(a.loaded_atoms) or '(none)'}",
                 f"Active structure: {getattr(a, 'active_structure_id', '') or '(none)'}",
                 f"Compute Setup: {self._setup_text()}",
                 f"Running job: {running[0]['id'] if running else '(none)'}",
                 f"Queued jobs: {len(queued)}",
                 f"Jobs in the project: {len(jobs)}"]
        return "\n".join(lines)

    def t_list_models(self, group: str = "") -> str:
        from core.models.model_registry import MODELS
        rows = [f"{m.key} | {m.name} | {m.group} | {m.license}" for m in MODELS
                if not m.custom and (not group or m.group == group)]
        return "key | name | group | licence\n" + "\n".join(rows)

    def t_list_calculations(self) -> str:
        from core.workflow.calc_catalog import CALCS
        p = self.app.compute_panel
        rows = []
        for c in CALCS:
            if not c.implemented:
                continue
            try:
                cap = p.capability_of(c.id)
                st, why = cap.status, _reason(cap)
            except Exception:
                st, why = "?", ""
            rows.append(f"{c.id} | {t('calc_' + c.id)} | {st} | {why}")
        return "id | name | status for the active structure and model | reason\n" + "\n".join(rows)

    def t_load_structure(self, path: str) -> str:
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(f"no such file: {path}")
        self.app.shortcuts._load_structure(str(p))
        return f"Loaded {p.name}. Active structure: {getattr(self.app, 'active_structure_id', '')}"

    def t_set_up_calculation(self, model: str, calculations: list, d3: str = "") -> str:
        from core.models.model_registry import get_model
        from core.workflow.calc_catalog import CALC_BY_ID
        p = self.app.compute_panel
        if get_model(model) is None:
            raise ValueError(f"unknown model key {model!r}; see list_models")
        bad = [c for c in calculations if c not in CALC_BY_ID]
        if bad:
            raise ValueError(f"unknown calculation ids {bad}; see list_calculations")
        p.select_model(model)
        if d3 in ("none", "bj", "zero"):
            p.d3 = d3
        p.set_selection(list(calculations))
        notes = []
        for c in calculations:
            try:
                cap = p.capability_of(c)
                if cap.status != "ok":
                    notes.append(f"{c}: {cap.status} ({_reason(cap)})")
            except Exception:
                pass
        return "Set up: " + self._setup_text() + ("\nNotes: " + "; ".join(notes) if notes else "")

    def t_run_calculation(self) -> str:
        if not self._confirm(t("cl_run", s=self._setup_text())):
            return "The user said no; nothing was started."
        started = self.app.compute_panel.run(self.app.root)
        return "Started; follow it with list_jobs / workbench_status." if started else "Not started (the pre-run check stopped it or the user cancelled)."

    def t_queue_calculation(self, models: list | None = None) -> str:
        p = self.app.compute_panel
        if models:
            ok, skipped = p.queue_models(list(models), self.app.root)
            return f"Queued {len(ok)} job(s): {', '.join(ok)}" + (f"; skipped: {skipped}" if skipped else "")
        return "Queued." if p.queue(self.app.root) else "Not queued (the pre-run check stopped it)."

    def t_run_queue(self) -> str:
        self.app.run_queued_jobs()       # lists the queued jobs and asks the user itself
        return "Asked the user; if they said yes the queued jobs are running (see list_jobs)."

    def t_stop_job(self) -> str:
        self.app.shortcuts.do_stop(ask=True)
        return "Asked the user to stop the running job (finished steps are kept)."

    def t_list_jobs(self, limit: int = 20) -> str:
        from ui.workbench.job_files import job_description
        rows = []
        for j in self.app.all_jobs()[: max(1, int(limit))]:
            try:
                desc = job_description(j)
            except Exception:
                desc = ""
            rows.append(f"{j.get('id')} | {j.get('status')} | {desc}")
        return "id | status | description\n" + ("\n".join(rows) or "(no jobs)")

    def t_job_results(self, job_id: str) -> str:
        from ui.workbench.job_files import read_results
        d = self._inside(str(Path("Runs") / str(job_id)))
        if not d.is_dir():
            raise FileNotFoundError(f"no job folder Runs/{job_id}")
        parts = []
        summary = d / "summary.md"
        if summary.is_file():
            parts.append(summary.read_text(encoding="utf-8", errors="replace")[:MAX_READ])
        res = read_results(d)
        if res:
            parts.append("results.json (main numbers):\n" + json.dumps(_headline(res), ensure_ascii=False, indent=1)[:20000])
        return "\n\n".join(parts) or "No results yet (the job may still be running)."

    def t_list_project_files(self, folder: str = "") -> str:
        d = self._inside(folder or ".")
        if not d.is_dir():
            raise FileNotFoundError(f"no folder {folder}")
        rows = []
        for c in sorted(d.iterdir(), key=lambda c: (not c.is_dir(), c.name.lower()))[:400]:
            rows.append(f"{c.name}/" if c.is_dir() else f"{c.name}  ({c.stat().st_size} B)")
        return f"{d.relative_to(self.project_dir) if d != self.project_dir else '.'}:\n" + "\n".join(rows)

    def t_read_project_file(self, path: str) -> str:
        p = self._inside(path)
        if p.suffix.lower() not in TEXT_EXT and p.name not in ("POSCAR", "CONTCAR", "OUTCAR"):
            raise ValueError("only text files can be read (csv, md, json, log, cif, xyz ...)")
        data = p.read_bytes()[:MAX_READ]
        return data.decode("utf-8", errors="replace") + ("\n[cut at 200 kB]" if p.stat().st_size > MAX_READ else "")

    def t_run_command(self, command: str) -> str:
        from core.voice import commands as C
        cmd = C.BY_ID.get(command)
        ctl = getattr(self.app, "voice", None)
        if cmd is None or ctl is None:
            raise ValueError(f"unknown command {command!r}; ids: {', '.join(C.BY_ID)}")
        if cmd.confirm and not self._confirm(t(f"vc_do_{command}")):
            return "The user said no."
        if command == "stop":
            self.app.shortcuts.do_stop(ask=False)
        else:
            ctl.actions()[command]()
        return f"Done: {command}"


def _reason(cap) -> str:
    try:
        return t(cap.key, **(cap.kw or {}))
    except Exception:
        return str(cap.key)


def _headline(res: dict) -> dict:
    """The parts of results.json that say what came out (not the long arrays)."""
    keep = {}
    for k in ("model_family", "model_variant", "counts", "elapsed_s"):
        if k in res:
            keep[k] = res[k]
    sts = []
    for s in (res.get("structures") or [])[:10]:
        steps = []
        for st in (s.get("steps") or [])[:30]:
            r = st.get("result") or st.get("results") or {}
            small = {k: v for k, v in (r.items() if isinstance(r, dict) else []) if isinstance(v, (int, float, str, bool))}
            steps.append({"id": st.get("id"), "status": st.get("status"), **dict(list(small.items())[:20])})
        sts.append({"name": s.get("name"), "steps": steps})
    keep["structures"] = sts
    return keep


# --------------------------------------------------------------------------------------------- the window
def claude_config(python_exe: str, program_dir: str) -> dict:
    """The part of Claude desktop's claude_desktop_config.json that starts this program's MCP server."""
    return {"mcpServers": {"mlip-workbench": {"command": python_exe,
                                              "args": [str(Path(program_dir) / "mlip_mcp.py")]}}}


def interface_python() -> str:
    """The interface environment's python.exe (the console one: pythonw has no standard input for Claude)."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
        exe = exe.parent / "python.exe"
    return str(exe)


def claude_config_path() -> Path:
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", str(Path.home()))) / "Claude" / "claude_desktop_config.json"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    return Path.home() / ".config" / "Claude" / "claude_desktop_config.json"


class ClaudeLinkWindow(tk.Toplevel):
    """Tools > Claude Desktop Link: switch the local link on or off and copy the snippet for Claude desktop."""

    def __init__(self, master, app) -> None:
        super().__init__(master)
        self.app = app
        self.title(t("cl_title"))
        self.transient(master.winfo_toplevel())
        self.geometry("820x560")
        self.minsize(560, 420)
        frm = ttk.Frame(self, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(5, weight=1)
        intro = ttk.Label(frm, text=t("cl_intro"), justify="left")
        intro.grid(row=0, column=0, sticky="ew")
        self.on = tk.BooleanVar(master=self, value=app.claude_server.running)
        ttk.Checkbutton(frm, text=t("cl_enable"), variable=self.on, command=self._toggle).grid(row=1, column=0, sticky="w",
                                                                                                pady=(10, 2))
        self.state = ttk.Label(frm, text="", style="Muted.TLabel", justify="left")
        self.state.grid(row=2, column=0, sticky="ew")
        frozen = bool(getattr(sys, "frozen", False))
        steps = ttk.Label(frm, text=t("cl_frozen") if frozen else t("cl_steps", p=str(claude_config_path())), justify="left")
        steps.grid(row=3, column=0, sticky="ew", pady=(10, 4))
        bar = ttk.Frame(frm)
        bar.grid(row=4, column=0, sticky="ew")
        ttk.Button(bar, text=t("cl_copy"), command=self.copy).pack(side="left")
        self.copied = ttk.Label(bar, text="", style="Muted.TLabel")
        self.copied.pack(side="left", padx=8)
        self.snippet = tk.Text(frm, height=8, wrap="none", relief="flat", borderwidth=0, font=fnt("Consolas", 10))
        self.snippet.grid(row=5, column=0, sticky="nsew", pady=(6, 6))
        self.snippet.insert("1.0", self.snippet_text())
        self.snippet.configure(state="disabled")
        tools = ttk.Label(frm, text=t("cl_tools"), style="Muted.TLabel", justify="left")
        tools.grid(row=6, column=0, sticky="ew")
        ttk.Button(frm, text=t("po_close"), command=self.destroy).grid(row=7, column=0, sticky="e", pady=(8, 0))
        frm.bind("<Configure>", lambda e: [w.configure(wraplength=max(300, e.width - 30))
                                           for w in (intro, steps, self.state, tools)],
                 add="+")
        self.after_idle(self._fit)
        self._sync()
        try:
            from ui import theme
            theme.follow(self)
            p = theme.palette()
            self.snippet.configure(bg=p["surface"], fg=p["ink"], insertbackground=p["ink"])
        except Exception:
            pass

    def _fit(self) -> None:
        """The text to copy keeps at least four lines: with large letters the window opens higher."""
        if not self.winfo_exists():
            return
        if not self.winfo_ismapped() or self.winfo_width() < 100:              # not on the screen yet
            self.after(50, self._fit)
            return
        import tkinter.font as tkfont
        lack = 4 * tkfont.Font(root=self, font=self.snippet.cget("font")).metrics("linespace") - self.snippet.winfo_height()
        if lack > 0:
            high = min(self.winfo_height() + lack, self.winfo_screenheight() - 80)
            self.geometry(f"{self.winfo_width()}x{high}")
            self.minsize(self.winfo_width(), high)

    def snippet_text(self) -> str:
        root_dir = Path(__file__).resolve().parents[2]
        return json.dumps(claude_config(interface_python(), str(root_dir)), indent=2)

    def copy(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(self.snippet_text())
        self.copied.configure(text=t("cl_copied"))

    def _toggle(self) -> None:
        L.save_settings(enabled="on" if self.on.get() else "off")
        if self.on.get():
            self.app.claude_server.start()
        else:
            self.app.claude_server.stop()
        self._sync()

    def _sync(self) -> None:
        srv = self.app.claude_server
        self.state.configure(text=t("cl_state_on", p=srv.port) if srv.running else t("cl_state_off"))
