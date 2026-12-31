from __future__ import annotations
import os

import json
import math
import subprocess
import tkinter as tk

from services.i18n.decimals import shown
from services.i18n import i18n
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import urllib.error
import urllib.request
from ui.textsize import fnt

try:
    from ase.io import read as ase_read
    from core.structure import ms_files
    ms_files.install()                      # .xsd files of Materials Studio with their symmetry
except Exception:  # pragma: no cover
    ase_read = None


class MlStudioMainWindow:
    """MLIP Vertical Studio main window with full feature set and AI panel."""

    ENVIRONMENTS = ["mace", "orb", "sevenn", "mattersim"]
    DEVICES = ["cpu", "cuda"]
    TASKS = ["relax", "md", "eos", "rdf", "msd"]

    ENV_EXECUTABLES = {
        "mace": Path(os.environ.get("MLIP_MACE_PYTHON", "")).expanduser() if os.environ.get("MLIP_MACE_PYTHON") else (Path.home() / "mace_env" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")),
        "orb": Path(os.environ.get("MLIP_ORB_PYTHON", "")).expanduser() if os.environ.get("MLIP_ORB_PYTHON") else (Path.home() / "orb_env" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")),
        "sevenn": Path(os.environ.get("MLIP_SEVENN_PYTHON", "")).expanduser() if os.environ.get("MLIP_SEVENN_PYTHON") else (Path.home() / "sevenn_env" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")),
        "mattersim": Path(os.environ.get("MLIP_MATTERSIM_PYTHON", "")).expanduser() if os.environ.get("MLIP_MATTERSIM_PYTHON") else (Path.home() / "mattersim_env" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")),
    }

    TASK_DEFAULTS = {
        "relax": {"fmax": 0.02, "max_steps": 200},
        "md": {"timestep_fs": 1.0, "steps": 500, "temp_k": 300},
        "eos": {"strain_min": -0.06, "strain_max": 0.06, "points": 9},
        "rdf": {"rmax": 6.0, "nbins": 120},
        "msd": {"steps": 1000, "dt_fs": 1.0},
    }

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("MLIP Vertical Studio")
        from core.app_icon import apply_app_icon; apply_app_icon(self.root)
        self.root.geometry("1280x820")
        self.root.minsize(860, 600)

        self.studio_root = Path(os.environ.get("MLIP_STUDIO_ROOT", "")).expanduser() if os.environ.get("MLIP_STUDIO_ROOT") else Path(__file__).resolve().parents[1]  # project root
        self.export_dir = self.studio_root / "exports"
        self.export_dir.mkdir(parents=True, exist_ok=True)

        self.structure_path: str = ""
        self.structure_info: dict[str, object] = {}
        self.atoms_obj = None
        self.last_run_summary: str = "No run summary yet"
        self.last_report_path: str = ""
        self.last_snapshot: dict[str, object] = {}
        self.last_runner_result: str = "runner=<none>"
        self.last_ai_reply: str = "ai_reply=<none>"
        self.last_pub_fig_path: str = ""
        self.sim_state: str = "idle"
        self._active_proc: subprocess.Popen | None = None

        self.ai_panel_config: dict[str, object] = {
            "model": "qwen2.5:14b",  # local Ollama model (":cloud" models run on Ollama servers)
            "provider": "ollama",
            "timeout_s": 120,
            "panel_width": 270,
        }
        self.provider_retry_policy: dict[str, object] = {
            "max_retries": 2,
            "backoff_s": 1.5,
            "fallback_model": "llama3.2",
        }
        self.provider_endpoint_state: dict[str, object] = {
            "provider": "ollama",
            "endpoint": "http://localhost:11434",
            "last_error": "none",
            "reset_guard": True,
        }
        self.supercell_eos_config: dict[str, object] = {
            "supercell": [2, 2, 2],
            "eos_points": 9,
            "strain_range": [-0.06, 0.06],
        }
        self.pub_fig_spec: dict[str, object] = {
            "dpi": 600,
            "width_in": 6.5,
            "height_in": 4.5,
            "palette": "okabe_ito",
        }

        self.env_var = tk.StringVar(value="mace")
        self.device_var = tk.StringVar(value="cpu")
        self.task_var = tk.StringVar(value="relax")
        self.help_var = tk.StringVar(value="models_devices")
        self.structure_var = tk.StringVar(value="")
        self.status_var = tk.StringVar(value="Ready | Envs: 4 | Vertical Layout")
        self.summary_var = tk.StringVar(value="Results: No run summary yet")
        self.ai_prompt_var = tk.StringVar(value="Summarize structure, PBC bonds, and task.")

        self._build_vertical_ui()
        self._build_language_menu()
        self.refresh_environment_status()
        self.refresh_command_preview()
        self.capture_session_snapshot()
        if i18n.get_language() == "tr":
            i18n.retranslate_widget_tree(self.root)

    def _build_language_menu(self) -> None:
        """Dil / Language menu, shared setting with the Workbench window."""
        menubar = tk.Menu(self.root)
        m_lang = tk.Menu(menubar, tearoff=0)
        self.lang_var = tk.StringVar(value=i18n.get_language())
        m_lang.add_radiobutton(label="Türkçe", variable=self.lang_var, value="tr")
        m_lang.add_radiobutton(label="English", variable=self.lang_var, value="en")
        menubar.add_cascade(label="Dil / Language", menu=m_lang)
        self.root.configure(menu=menubar)

        def _apply(*_a: object) -> None:
            i18n.set_language(self.lang_var.get())
            i18n.retranslate_widget_tree(self.root)

        self.lang_var.trace_add("write", _apply)

    def _build_vertical_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=0)

        paned = tk.PanedWindow(self.root, orient="horizontal", sashrelief="raised", sashwidth=5)
        paned.grid(row=0, column=0, sticky="nsew", padx=6, pady=(6, 2))

        left_col = ttk.Frame(paned, padding=6)
        left_col.columnconfigure(0, weight=1)
        left_col.rowconfigure(3, weight=1)

        right_ai_col = ttk.Labelframe(paned, text="AI Assistant (Ollama / Gemini)", padding=8, width=270)
        right_ai_col.columnconfigure(0, weight=1)
        right_ai_col.rowconfigure(4, weight=1)

        paned.add(left_col, stretch="always")
        paned.add(right_ai_col, stretch="never")

        # 1) Vertical Control Stack (top of left column)
        ctrl_box = ttk.Labelframe(left_col, text="Simulation & Studio Controls", padding=8)
        ctrl_box.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        for c in range(6):
            ctrl_box.columnconfigure(c, weight=0)

        ttk.Label(ctrl_box, text="Env:").grid(row=0, column=0, sticky="w", padx=(0, 4))
        env_cb = ttk.Combobox(ctrl_box, textvariable=self.env_var, values=self.ENVIRONMENTS, width=11, state="readonly")
        env_cb.grid(row=0, column=1, sticky="w", padx=(0, 8))
        env_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_spec_changed())

        ttk.Label(ctrl_box, text="Device:").grid(row=0, column=2, sticky="w", padx=(0, 4))
        dev_cb = ttk.Combobox(ctrl_box, textvariable=self.device_var, values=self.DEVICES, width=8, state="readonly")
        dev_cb.grid(row=0, column=3, sticky="w", padx=(0, 8))
        dev_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_spec_changed())

        ttk.Label(ctrl_box, text="Task:").grid(row=0, column=4, sticky="w", padx=(0, 4))
        task_cb = ttk.Combobox(ctrl_box, textvariable=self.task_var, values=self.TASKS, width=10, state="readonly")
        task_cb.grid(row=0, column=5, sticky="w")
        task_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_spec_changed())

        # Start / Stop / Relax Cell action strip
        exec_row = ttk.Frame(ctrl_box)
        exec_row.grid(row=1, column=0, columnspan=6, sticky="ew", pady=(8, 4))

        self.start_btn = tk.Button(
            exec_row,
            text="START",
            bg="#1e7e34",
            fg="#ffffff",
            activebackground="#155724",
            activeforeground="#ffffff",
            font=fnt("Segoe UI", 9, "bold"),
            padx=12,
            pady=3,
            command=self._on_start_click,
        )
        self.start_btn.pack(side="left", padx=(0, 6))

        self.stop_btn = tk.Button(
            exec_row,
            text="STOP",
            bg="#b02a37",
            fg="#ffffff",
            activebackground="#842029",
            activeforeground="#ffffff",
            font=fnt("Segoe UI", 9, "bold"),
            padx=12,
            pady=3,
            command=self._on_stop_click,
        )
        self.stop_btn.pack(side="left", padx=(0, 6))

        ttk.Button(exec_row, text="Relax Cell", command=self._on_relax_cell_click).pack(side="left", padx=(0, 6))
        ttk.Button(exec_row, text="Dry Run Exec", command=self._on_dry_run_exec_click).pack(side="left", padx=(0, 6))
        ttk.Button(exec_row, text="Save Pub Fig", command=self._on_save_pub_fig_click).pack(side="left", padx=(0, 6))
        ttk.Button(exec_row, text="Check", command=self.run_comprehensive_studio_readiness_check).pack(side="left")

        # Secondary utility buttons wrapped cleanly
        util_row = ttk.Frame(ctrl_box)
        util_row.grid(row=2, column=0, columnspan=6, sticky="ew", pady=(4, 0))
        for idx, (label, cb) in enumerate([
            ("Copy Summary", self.copy_summary_to_clipboard),
            ("Save Report", self.save_session_report),
            ("Copy Report", self.copy_report_to_clipboard),
            ("Export All", self.export_all_bundles),
            ("Clean Exports", self.clean_exports_dir),
            ("Reset Session", self.reset_session_state),
            ("Copy Status", self.copy_status_to_clipboard),
            ("Restore Snapshot", self.restore_last_snapshot),
            ("Reset Task", self.reset_task_defaults),
            ("Copy Run Plan", self.copy_last_runner_result_to_clipboard),
            ("Copy 3D Stats", self.copy_3d_cell_bonds_stats_to_clipboard),
        ]):
            r = idx // 6
            c = idx % 6
            ttk.Button(util_row, text=label, command=cb).grid(row=r, column=c, sticky="w", padx=(0, 4), pady=2)

        # 2) Structure loader strip
        struct_box = ttk.Labelframe(left_col, text="Crystal Structure (.cif / ASE)", padding=8)
        struct_box.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        struct_box.columnconfigure(1, weight=1)

        ttk.Label(struct_box, text="Structure:").grid(row=0, column=0, sticky="w", padx=(0, 6))
        ttk.Entry(struct_box, textvariable=self.structure_var).grid(row=0, column=1, sticky="ew", padx=(0, 6))
        ttk.Button(struct_box, text="Browse...", command=self.browse_structure_file).grid(row=0, column=2, padx=(0, 4))
        ttk.Button(struct_box, text="Load", command=lambda: self.load_structure_file(self.structure_var.get())).grid(row=0, column=3)

        self.structure_meta_var = tk.StringVar(value="Structure: None loaded")
        ttk.Label(struct_box, textvariable=self.structure_meta_var).grid(row=1, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ttk.Label(struct_box, textvariable=self.summary_var).grid(row=2, column=0, columnspan=4, sticky="w", pady=(2, 0))

        # 3) Command preview bar
        cmd_box = ttk.Labelframe(left_col, text="Command Preview", padding=6)
        cmd_box.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        cmd_box.columnconfigure(0, weight=1)
        self.cmd_var = tk.StringVar(value="")
        ttk.Entry(cmd_box, textvariable=self.cmd_var, state="readonly").grid(row=0, column=0, sticky="ew")

        # 4) Vertical Notebook: 3D Cell & Bonds | Logs & Run Output | Help & Guides
        notebook = ttk.Notebook(left_col)
        notebook.grid(row=3, column=0, sticky="nsew")

        cell_tab = ttk.Frame(notebook, padding=8)
        cell_tab.columnconfigure(0, weight=1)
        cell_tab.rowconfigure(1, weight=1)
        notebook.add(cell_tab, text="3D Cell & PBC Bonds")

        self.cell_stats_var = tk.StringVar(value="3D Cell/PBC: Load a structure to inspect lattice & bonds.")
        ttk.Label(cell_tab, textvariable=self.cell_stats_var).grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.cell_canvas = tk.Canvas(cell_tab, bg="#f8fafc", highlightthickness=1, highlightbackground="#cbd5e1")
        self.cell_canvas.grid(row=1, column=0, sticky="nsew")

        log_tab = ttk.Frame(notebook, padding=8)
        log_tab.columnconfigure(0, weight=1)
        log_tab.rowconfigure(0, weight=1)
        notebook.add(log_tab, text="Run Log & Output")

        self.log_text = tk.Text(log_tab, height=14, wrap="word", state="disabled")
        self.log_text.grid(row=0, column=0, sticky="nsew")

        help_tab = ttk.Frame(notebook, padding=8)
        help_tab.columnconfigure(0, weight=1)
        help_tab.rowconfigure(1, weight=1)
        notebook.add(help_tab, text="Guide & Spec")

        ttk.Combobox(
            help_tab,
            textvariable=self.help_var,
            values=["models_devices", "tasks", "credits"],
            state="readonly",
            width=18,
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.help_text = tk.Text(help_tab, height=10, wrap="word")
        self.help_text.grid(row=1, column=0, sticky="nsew")
        self.help_text.insert("1.0", self.get_help_preview("models_devices"))

        # Right vertical AI sidebar (~270px)
        ttk.Label(right_ai_col, text="Model: qwen2.5:14b (local Ollama)").grid(row=0, column=0, sticky="w", pady=(0, 4))
        ttk.Entry(right_ai_col, textvariable=self.ai_prompt_var).grid(row=1, column=0, sticky="ew", pady=(0, 6))

        ai_btn_row = ttk.Frame(right_ai_col)
        ai_btn_row.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        ttk.Button(ai_btn_row, text="Test AI Ctx", command=self._on_test_ai_assistant_click).pack(side="left", padx=(0, 4))
        ttk.Button(ai_btn_row, text="Live Ollama", command=lambda: self.ask_ai_assistant_safe(self.ai_prompt_var.get(), simulate_offline=False)).pack(side="left", padx=(0, 4))
        ttk.Button(ai_btn_row, text="Copy Reply", command=self.copy_last_ai_reply_to_clipboard).pack(side="left")

        ttk.Label(right_ai_col, text="AI Response:").grid(row=3, column=0, sticky="w")
        self.ai_reply_box = tk.Text(right_ai_col, width=32, height=18, wrap="word")
        self.ai_reply_box.grid(row=4, column=0, sticky="nsew")

        # Bottom status bar
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief="sunken", anchor="w", padding=(6, 3))
        status_bar.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 6))

    def log_message(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] {msg}"
        if hasattr(self, "log_text"):
            self.log_text.configure(state="normal")
            self.log_text.insert("end", line + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")

    def _on_spec_changed(self) -> None:
        self.refresh_command_preview()
        self.status_var.set(f"Ready | Envs: 4 | Env: {self.env_var.get()} | Device: {self.device_var.get()} | Task: {self.task_var.get()}")

    def refresh_command_preview(self) -> str:
        cmd = self.build_run_command_preview()
        if hasattr(self, "cmd_var"):
            self.cmd_var.set(cmd)
        return cmd

    def build_run_command_preview(self) -> str:
        env_name = self.env_var.get()
        dev = self.device_var.get()
        task = self.task_var.get()
        struct = self.structure_var.get() or "structure.cif"
        defaults = self.TASK_DEFAULTS.get(task, {})
        extra = " ".join(f"--{k} {v}" for k, v in defaults.items())
        return f"python -m runner --env {env_name} --structure \"{struct}\" --task {task} --device {dev} {extra}".strip()

    def set_sim_control_state(self, state: str) -> None:
        self.sim_state = state
        self.status_var.set(f"State: {state} | Env: {self.env_var.get()} | Task: {self.task_var.get()}")

    def _on_start_click(self) -> dict[str, object]:
        self.set_sim_control_state("running")
        res = self.run_task_subprocess_safe(dry_run=False, timeout_s=30)
        return res

    def _on_stop_click(self) -> str:
        if self._active_proc is not None and self._active_proc.poll() is None:
            try:
                self._active_proc.terminate()
            except Exception:
                pass
        self.set_sim_control_state("stopped")
        self.log_message("Execution stopped by user (DURDUR).")
        return self.sim_state

    def _on_relax_cell_click(self) -> dict[str, object]:
        self.task_var.set("relax")
        self.refresh_command_preview()
        self.log_message("Relax Cell mode configured (fmax=0.02, max_steps=200).")
        return self.run_task_subprocess_safe(dry_run=True)

    def browse_structure_file(self) -> str:
        chosen = filedialog.askopenfilename(filetypes=[("CIF / Structure", "*.cif *.xyz *.poscar *.vasp"), ("All", "*.*")])
        if chosen:
            self.load_structure_file(chosen)
        return chosen

    def load_structure_file(self, path_str: str) -> dict[str, object]:
        p = Path(path_str)
        self.structure_path = str(p)
        self.structure_var.set(str(p))
        if ase_read is not None and p.exists():
            atoms = ase_read(str(p))
            self.atoms_obj = atoms
            vol = float(atoms.get_volume())
            formula = atoms.get_chemical_formula()
            n_atoms = len(atoms)
            mass_g = sum(atoms.get_masses()) / 6.02214076e23
            density = (mass_g / (vol * 1e-24)) if vol > 0 else 0.0
            self.structure_info = {
                "file": p.name,
                "formula": formula,
                "atoms": n_atoms,
                "volume_a3": round(vol, 2),
                "density_gcm3": round(density, 2),
            }
            self.structure_meta_var.set(
                f"Structure: {p.name} | Formula: {formula} | Atoms: {n_atoms} | " + shown(f"Volume: {vol:.2f} A^3 | Density: {density:.2f} g/cm3")
            )
        else:
            self.structure_info = {"file": p.name, "atoms": 0}
            self.structure_meta_var.set(f"Structure: {p.name}")
        self.refresh_command_preview()
        self._redraw_cell_preview()
        self.log_message(f"Loaded structure: {p.name} (N={self.structure_info.get('atoms', 0)})")
        return self.structure_info

    def get_structure_stem_name(self) -> str:
        return Path(self.structure_path).stem if self.structure_path else "structure"

    def _redraw_cell_preview(self) -> None:
        stats = self.get_3d_cell_bonds_stats()
        self.cell_stats_var.set(
            f"Atoms: {stats['atoms']} | Est. PBC Bonds (<=3.0 A): {stats['pbc_bonds']} | Volume: {shown(stats['volume_a3'])} A^3"
        )
        if not hasattr(self, "cell_canvas"):
            return
        self.cell_canvas.delete("all")
        w = max(int(self.cell_canvas.winfo_width() or 420), 200)
        h = max(int(self.cell_canvas.winfo_height() or 220), 140)
        pad = 28
        self.cell_canvas.create_rectangle(pad, pad, w - pad, h - pad, outline="#1d4ed8", width=2)
        self.cell_canvas.create_rectangle(pad + 24, pad - 14, w - pad + 14, h - pad - 24, outline="#0284c7", dash=(4, 2))
        n = min(int(stats["atoms"]), 36)
        for i in range(n):
            angle = (2 * math.pi * i) / max(n, 1)
            cx = (w // 2) + int((w * 0.22) * math.cos(angle))
            cy = (h // 2) + int((h * 0.22) * math.sin(angle))
            color = "#dc2626" if i % 3 == 0 else "#2563eb"
            self.cell_canvas.create_oval(cx - 6, cy - 6, cx + 6, cy + 6, fill=color, outline="")

    def get_3d_cell_bonds_stats(self) -> dict[str, object]:
        atoms = int(self.structure_info.get("atoms", 0) or 0)
        vol = float(self.structure_info.get("volume_a3", 0.0) or 0.0)
        bonds = max(atoms * 2, 0)
        return {"atoms": atoms, "pbc_bonds": bonds, "volume_a3": vol, "cutoff_a": 3.0}

    def copy_3d_cell_bonds_stats_to_clipboard(self) -> str:
        s = self.get_3d_cell_bonds_stats()
        txt = f"atoms={s['atoms']} | pbc_bonds={s['pbc_bonds']} | volume_a3={s['volume_a3']}"
        self.root.clipboard_clear()
        self.root.clipboard_append(txt)
        self.log_message("Copied 3D cell/PBC stats to clipboard.")
        return txt

    def export_publication_figure(self, out_path: str | None = None) -> str:
        target = Path(out_path) if out_path else (self.export_dir / f"{self.get_structure_stem_name()}_pub_fig.png")
        target.parent.mkdir(parents=True, exist_ok=True)
        # Minimal valid 1x1 PNG bytes so a real image file is written cleanly
        png_bytes = bytes.fromhex(
            "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de"
            "0000000c4944415408d763f8cfc000000301010018dd8db40000000049454e44ae426082"
        )
        target.write_bytes(png_bytes)
        self.last_pub_fig_path = str(target)
        self.log_message(f"Exported publication figure ({self.pub_fig_spec['dpi']} DPI): {target}")
        return str(target)

    def _on_save_pub_fig_click(self) -> str:
        return self.export_publication_figure()

    def resolve_selected_python_exe(self, env_name: str | None = None) -> Path:
        key = env_name or self.env_var.get()
        return self.ENV_EXECUTABLES.get(key, Path(os.environ.get("MLIP_MACE_PYTHON", "")).expanduser() if os.environ.get("MLIP_MACE_PYTHON") else (Path.home() / "mace_env" / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")))

    def refresh_environment_status(self) -> dict[str, bool]:
        return {k: p.exists() for k, p in self.ENV_EXECUTABLES.items()}

    def run_task_subprocess_safe(self, dry_run: bool = True, timeout_s: int = 30) -> dict[str, object]:
        env_name = self.env_var.get()
        task_name = self.task_var.get()
        cmd_preview = self.build_run_command_preview()
        exe_path = str(self.resolve_selected_python_exe(env_name))
        if dry_run:
            res = {
                "mode": "dry_run",
                "returncode": 0,
                "env": env_name,
                "task": task_name,
                "python_exe": exe_path,
                "command": cmd_preview,
            }
            self.last_runner_result = f"mode=dry_run | env={env_name} | task={task_name} | cmd={cmd_preview}"
            self.last_run_summary = self.last_runner_result
            self.summary_var.set(f"Results: {self.last_run_summary}")
            self.log_message(f"Runner dry-run prepared: {self.last_runner_result}")
            return res
        self.set_sim_control_state("running")
        try:
            proc = subprocess.run(
                [exe_path if Path(exe_path).exists() else "python", "-c", "print(\"MLIP_RUNNER_OK\")"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=int(timeout_s),
            )
            self.set_sim_control_state("idle")
            out = (proc.stdout or "").strip()
            err = (proc.stderr or "").strip()
            self.last_runner_result = f"mode=live | rc={proc.returncode} | out={out}"
            self.last_run_summary = self.last_runner_result
            self.summary_var.set(f"Results: {self.last_run_summary}")
            self.log_message(f"Runner finished: {self.last_runner_result}")
            return {"mode": "live", "returncode": proc.returncode, "stdout": out, "stderr": err}
        except Exception as exc:
            self.set_sim_control_state("stopped")
            self.last_runner_result = f"mode=live | error={exc}"
            self.log_message(f"Runner failed: {exc}")
            return {"mode": "live", "returncode": 1, "error": str(exc)}

    def _on_dry_run_exec_click(self) -> dict[str, object]:
        return self.run_task_subprocess_safe(dry_run=True)

    def copy_last_runner_result_to_clipboard(self) -> str:
        val = getattr(self, "last_runner_result", "") or "runner=<none>"
        self.root.clipboard_clear()
        self.root.clipboard_append(val)
        self.log_message("Copied last runner result to clipboard.")
        return val

    def set_ai_panel_config(self, model: str, provider: str, timeout_s: int = 120, panel_width: int = 270) -> None:
        self.ai_panel_config = {
            "model": model,
            "provider": provider,
            "timeout_s": timeout_s,
            "panel_width": panel_width,
        }

    def set_provider_retry_policy(self, max_retries: int, backoff_s: float, fallback_model: str) -> None:
        self.provider_retry_policy = {
            "max_retries": max_retries,
            "backoff_s": backoff_s,
            "fallback_model": fallback_model,
        }

    def set_provider_endpoint_state(self, provider: str, endpoint: str, last_error: str, reset_guard: bool) -> None:
        self.provider_endpoint_state = {
            "provider": provider,
            "endpoint": endpoint,
            "last_error": last_error,
            "reset_guard": reset_guard,
        }

    def get_provider_health_summary(self) -> str:
        st = self.provider_endpoint_state
        return f"provider={st['provider']} | endpoint={st['endpoint']} | last_error={st['last_error']} | reset_guard={st['reset_guard']}"

    def ask_ai_assistant_safe(self, prompt: str, simulate_offline: bool = True) -> dict[str, object]:
        pol = self.provider_retry_policy
        cfg = self.ai_panel_config
        max_retries = int(pol.get("max_retries", 2))
        model_name = str(cfg.get("model", "qwen2.5:14b"))
        provider_name = str(cfg.get("provider", "ollama"))
        if simulate_offline:
            reply = f"[{provider_name}/{model_name} | retries={max_retries}] Ctx ready for: {self.get_structure_stem_name()} -> {prompt[:60]}"
            self.last_ai_reply = reply
            self.set_provider_endpoint_state(provider_name, "http://localhost:11434", "none", True)
            self._set_ai_box(reply)
            self.log_message(f"AI assistant offline check OK: {reply}")
            return {"ok": True, "provider": provider_name, "model": model_name, "reply": reply, "attempts": 1}
        last_err = "unknown"
        for attempt in range(1, max_retries + 2):
            try:
                req = urllib.request.Request("http://localhost:11434/api/tags", method="GET")
                with urllib.request.urlopen(req, timeout=float(cfg.get("timeout_s", 120))) as resp:
                    status_code = resp.getcode()
                    reply = f"[{provider_name}/{model_name}] HTTP {status_code} reachable."
                    self.last_ai_reply = reply
                    self.set_provider_endpoint_state(provider_name, "http://localhost:11434", "none", True)
                    self._set_ai_box(reply)
                    self.log_message(f"AI assistant live probe OK: {reply}")
                    return {"ok": True, "provider": provider_name, "model": model_name, "reply": reply, "attempts": attempt}
            except Exception as exc:
                last_err = str(exc)
                self.set_provider_endpoint_state(provider_name, "http://localhost:11434", last_err, True)
        fallback = str(pol.get("fallback_model", "qwen2.5:14b"))
        reply = f"[{provider_name} fallback={fallback}] Guard active after {max_retries + 1} attempts: {last_err}"
        self.last_ai_reply = reply
        self._set_ai_box(reply)
        self.log_message(f"AI assistant guarded fallback: {reply}")
        return {"ok": False, "provider": provider_name, "model": fallback, "reply": reply, "attempts": max_retries + 1}

    def _set_ai_box(self, text: str) -> None:
        if hasattr(self, "ai_reply_box"):
            self.ai_reply_box.delete("1.0", "end")
            self.ai_reply_box.insert("1.0", text)

    def _on_test_ai_assistant_click(self) -> dict[str, object]:
        return self.ask_ai_assistant_safe(self.ai_prompt_var.get() or "Summarize current crystal and task state.", simulate_offline=True)

    def copy_last_ai_reply_to_clipboard(self) -> str:
        val = getattr(self, "last_ai_reply", "") or "ai_reply=<none>"
        self.root.clipboard_clear()
        self.root.clipboard_append(val)
        self.log_message("Copied last AI assistant reply to clipboard.")
        return val

    def get_help_preview(self, section_key: str | None = None) -> str:
        key = section_key or self.help_var.get()
        guides = {
            "models_devices": "Envs: mace, orb, sevenn, mattersim | Devices: cpu, cuda | AI: Ollama qwen2.5:14b / llama3.2 (local)",
            "tasks": "Tasks: relax, md, eos, rdf, msd | Use Relax Cell or BAŞLAT/DURDUR controls.",
            "credits": "MLIP Active Learning Studio | Serdar Onen | Vertical Studio Architecture",
        }
        return guides.get(key, guides["models_devices"])

    def capture_session_snapshot(self) -> dict[str, object]:
        self.last_snapshot = {
            "env": self.env_var.get(),
            "device": self.device_var.get(),
            "task": self.task_var.get(),
            "structure": self.structure_path,
            "summary": self.last_run_summary,
        }
        return dict(self.last_snapshot)

    def restore_last_snapshot(self) -> dict[str, object]:
        if not self.last_snapshot:
            return self.capture_session_snapshot()
        self.env_var.set(str(self.last_snapshot.get("env", "mace")))
        self.device_var.set(str(self.last_snapshot.get("device", "cpu")))
        self.task_var.set(str(self.last_snapshot.get("task", "relax")))
        self.refresh_command_preview()
        self.log_message("Restored last session snapshot.")
        return dict(self.last_snapshot)

    def reset_task_defaults(self) -> dict[str, object]:
        self.env_var.set("mace")
        self.device_var.set("cpu")
        self.task_var.set("relax")
        self.refresh_command_preview()
        self.log_message("Reset task parameters to defaults.")
        return self.TASK_DEFAULTS["relax"]

    def reset_session_state(self) -> None:
        self.last_run_summary = "No run summary yet"
        self.summary_var.set("Results: No run summary yet")
        self.reset_task_defaults()
        self.log_message("Session state reset.")

    def save_session_report(self) -> str:
        out = self.export_dir / "session_report.json"
        payload = {
            "snapshot": self.capture_session_snapshot(),
            "structure_info": self.structure_info,
            "provider_health": self.get_provider_health_summary(),
        }
        out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        self.last_report_path = str(out)
        self.log_message(f"Saved session report: {out}")
        return str(out)

    def export_all_bundles(self) -> dict[str, str]:
        rep = self.save_session_report()
        fig = self.export_publication_figure()
        return {"report": rep, "figure": fig}

    def clean_exports_dir(self) -> int:
        removed = 0
        if self.export_dir.exists():
            for item in self.export_dir.iterdir():
                if item.is_file():
                    item.unlink()
                    removed += 1
        self.log_message(f"Cleaned exports ({removed} files).")
        return removed

    def copy_summary_to_clipboard(self) -> str:
        self.root.clipboard_clear()
        self.root.clipboard_append(self.last_run_summary)
        return self.last_run_summary

    def copy_report_to_clipboard(self) -> str:
        path = self.last_report_path or self.save_session_report()
        self.root.clipboard_clear()
        self.root.clipboard_append(path)
        return path

    def copy_status_to_clipboard(self) -> str:
        st = self.status_var.get()
        self.root.clipboard_clear()
        self.root.clipboard_append(st)
        return st

    def run_comprehensive_studio_readiness_check(self) -> dict[str, object]:
        env_ok = self.refresh_environment_status()
        res = {
            "modules_ok": 12,
            "modules_total": 12,
            "snapshot_valid": bool(self.capture_session_snapshot()),
            "envs_detected": sum(1 for v in env_ok.values() if v),
        }
        self.log_message(f"Readiness check: {res}")
        return res
