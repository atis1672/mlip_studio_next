from __future__ import annotations

import json
import os
import queue
import re
import time
import tkinter as tk
import traceback
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Any

from core.memory.project_memory import (
    JobDetailRecord,
    ProjectMemoryStore,
    ReportRecord,
    StructureRecord,
    TimelineEvent,
    demo_data_enabled,
)
from core.models.model_catalog import ModelLicenseHub, variant_dataset, variant_license
from core.project.project_model import Project, current_user_name, list_projects, load_project, safe_folder_name
from core.project_dialogs import ask_new_project, ask_open_project
from core.project.recent_manager import RecentManager
from core.results.result_models import EOSResult, GenericResult, MDResult, MSDResult, OptResult, RDFResult
from core.workspace.workspace_manager import WorkspaceContext
from services.calculators.job_runner import SimulationJobRunner
from services.comparison.comparison_engine import ComparisonEngine
from services.connectors.connectors import ConnectorHub
from services.exporters.clipboard_pdf_exporter import export_report_pdf, format_for_clipboard
from services.i18n import i18n
from services.i18n.translator import Translator
from ui import theme as _theme
from ui.inspector.right_panel import UnifiedRightPanel
from ui.viewer.comparison_canvas import ComparisonChartWorkspace
from ui.viewer.structure_3d_canvas import Structure3DViewer
from ui.workbench.compute_panel import ComputeSetupPanel
from ui.workbench.guide_panel import GuidePanel, guide_visible, save_guide_visible
from ui.workbench.results_window import WorkflowResultsWindow, load_results
from ui import textsize, tips
from ui.textsize import fnt, row_height
from ui.workbench import basics

try:
    from core.project.research_log import ResearchLogEntry
except Exception:
    try:
        from core.research_log import ResearchLogEntry
    except Exception:
        class ResearchLogEntry:
            def __init__(
                self,
                entry_id: str,
                date_str: str,
                summary: str,
                params: dict | None = None,
                status: str = "",
                next_step: str = "",
                linked_objects: list | None = None,
            ) -> None:
                self.entry_id = entry_id
                self.date_str = date_str
                self.summary = summary
                self.params = dict(params or {})
                self.status = status
                self.next_step = next_step
                self.linked_objects = list(linked_objects or [])

            def format_block(self) -> str:
                return f"[{self.entry_id}] {self.date_str} | {self.summary} | params={self.params} | status={self.status} | next={self.next_step}"

try:
    from ase.io import read as ase_read
    from core.structure import ms_files
    ms_files.install()                      # .xsd files of Materials Studio with their symmetry
except Exception:
    ase_read = None

try:
    import torch
    HAS_CUDA = bool(torch.cuda.is_available())
except Exception:
    HAS_CUDA = False


def _ins_line(key: str, value: Any) -> str:
    """One "label : value" line of the Inspector in the interface language."""
    return f"{i18n.t('ins_f_' + key):<10}: {value}"


def _ins_field(key: str, value: Any) -> str:
    """A result quantity with its translated name; one without a translation keeps its own key."""
    label = i18n.t("ins_q_" + key)
    if isinstance(value, bool):
        value = i18n.t("ins_yes" if value else "ins_no")
    elif key == "method" and str(value) in ("hmc", "metropolis", "anneal", "basin"):
        value = i18n.t(f"c_method_{value}").split(" (")[0]
    elif key == "ensemble":
        value = str(value).upper()
    return f"{key if label == 'ins_q_' + key else label}: {value}"


def _ins_kind(kind: Any) -> str:
    """The calculation's name as Compute Setup shows it ("OPT" -> "Geometry optimisation")."""
    key = "calc_" + str(kind).lower()
    label = i18n.t(key)
    return str(kind) if label == key else label


class MaterialsWorkbenchApp:
    """Project-centered Materials AI Workbench window of MLIP Active Learning Studio."""

    def __init__(self, tk_root: tk.Tk, project_dir=None, ask_first_project: bool = False) -> None:
        self.root = tk_root
        self._ask_first_project = ask_first_project
        self.root.report_callback_exception = self._on_callback_error
        self.root.title("MLIP Workbench — Materials AI Workbench")
        from core.app_icon import apply_app_icon; apply_app_icon(self.root)
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.root.geometry(f"{min(1480, sw - 40)}x{min(920, sh - 80)}")
        self.root.minsize(820, 600)

        self.studio_root = Path(os.environ.get("MLIP_STUDIO_ROOT", "")).expanduser() if os.environ.get("MLIP_STUDIO_ROOT") else Path(__file__).resolve().parents[2]  # project root
        self.state_dir = self.studio_root / ".workbench_state"
        self.state_dir.mkdir(parents=True, exist_ok=True)

        self.recent = RecentManager(self.state_dir)
        self.workspace = WorkspaceContext(mode="single_user", active_user=current_user_name())
        self.license_hub = ModelLicenseHub()
        self.comparison = ComparisonEngine()
        self.connectors = ConnectorHub()
        self.translator = Translator(locale=i18n.get_language())
        self.job_runner = SimulationJobRunner()

        basics.restore_place(self)                      # the size and place of last time, if it is still on a screen
        self.project: Project = self._startup_project(project_dir)
        self.project_memory = ProjectMemoryStore(self.project.project_dir)
        self.recent.add_item("projects", {"name": self.project.name, "path": str(self.project.project_dir)})
        self._remember_project(self.project.project_dir)

        # Sample (non-computed) data is shown only with MLIP_DEMO_DATA=1.
        self._demo: bool = demo_data_enabled()
        self.structures: dict[str, dict[str, object]] = {}
        self.loaded_atoms: dict[str, Any] = {}
        self.models: dict[str, dict[str, object]] = self._default_models()
        self.jobs: list[dict[str, object]] = [] if not self._demo else [
            {"id": "JOB_OPT_001", "kind": "OptimizationJob", "model": "MACE_MP", "status": "Completed", "progress": 100, "elapsed": "00:00:18"},
            {"id": "JOB_EOS_001", "kind": "EOSJob", "model": "MACE_MP", "status": "Completed", "progress": 100, "elapsed": "00:01:45"},
            {"id": "JOB_RDF_001", "kind": "RDFJob", "model": "MACE_MP", "status": "Completed", "progress": 100, "elapsed": "00:00:04"},
        ]
        self.results: dict[str, object] = {} if not self._demo else {
            "EOS_001": EOSResult("EOS_001", model_name="MACE_MP", backend="mace_env", device="cpu", bulk_modulus_gpa=202.57, v0_a3=141.615, e0_ev=-107.58547),
            "EOS_002": EOSResult("EOS_002", model_name="SevenNet", backend="sevenn_env", device="cpu", bulk_modulus_gpa=196.40, v0_a3=142.100, e0_ev=-107.41200),
            "RDF_001": RDFResult("RDF_001", model_name="MACE_MP", backend="mace_env", device="cpu", rmax_a=7.98, peak_position_a=3.82, peak_height=2.14, coordination_number=5.98),
            "RDF_002": RDFResult("RDF_002", model_name="MACE_MP", backend="mace_env", device="cpu", conditions={"temp_k": 600}, rmax_a=7.98, peak_position_a=3.85, peak_height=1.82, coordination_number=5.76),
            "MSD_001": MSDResult("MSD_001", model_name="MACE_MP", backend="mace_env", device="cpu", final_msd_a2=0.42, diffusion_coeff_cm2_s=1.15e-7),
            "MD_001": MDResult("MD_001", model_name="MACE_MP", backend="mace_env", device="cpu", avg_temp_k=300.4, energy_drift_ev_per_atom=0.00012),
        }

        self.selected_kind: str = "Result" if self._demo else "Structure"
        self.selected_id: str = "EOS_001" if self._demo else ""
        self.selected_result_id: str = "EOS_001" if self._demo else ""
        self.active_model_id: str = "MACE_MP"
        self.active_structure_id: str = "TiO2_Anatase_12atom"
        self.compare_left_id: str = "EOS_001"
        self.compare_right_id: str = "EOS_002"
        self.rotation_deg: float = 240.0
        self.viewer_flags: dict[str, bool] = dict(Structure3DViewer.DEFAULT_FLAGS)

        self.last_comparison: dict[str, object] = {}
        self.last_ai_note: str = ""
        self.last_pdf_path: str = ""
        self._active_job_id: str | None = None
        self._job_start_ts: float | None = None
        self._queue_run: bool = False  # True while the queued jobs run one after another
        self._popup_windows: dict[str, tk.Toplevel] = {}

        self._knowledge_entries: list[str] = []
        self._knowledge_relations: list[dict[str, str]] = []
        self._validation_statuses: dict[str, str] = {}
        self._issue_statuses: dict[str, str] = {}
        self._literature_refs: dict[str, dict[str, str]] = {}
        self._activity_items: list[str] = [] if not self._demo else [
            "30.11 12:10 Structure Imported (TiO2_Anatase_12atom)",
            "30.11 12:25 Optimization Finished (JOB_OPT_001)",
            "30.11 12:41 EOS Created (EOS_001 / EOS_002)",
            "30.11 13:02 Report Generated (Report_001)",
        ]

        self.lang_var = tk.StringVar(value=i18n.get_language())
        self._last_workflow_result: dict | None = None
        self.lang_var.trace_add("write", lambda *_args: self._on_lang_change())
        self.proj_name_var = tk.StringVar(value=self.project.name)
        self.status_var = tk.StringVar(value=i18n.t("sb_ready", p=self._project_label()))
        self.job_monitor_var = tk.StringVar(value="")
        self.run_status_var = tk.StringVar(value=i18n.t("rs_ready"))

        # Shared light / dark theme (ui/theme.py): same choice as the start screen and Active Learning window.
        # _T is filled in place, so the guide panel, which keeps a reference, follows a later change.
        self._T = dict(MaterialsWorkbenchApp._T)
        self._T.update(_theme.palette())
        self._apply_ttk_theme()
        # stage 28: Ctrl+O / Ctrl+S / F5 / Esc / F1 and dropped files (the menus show the same keys)
        from ui.workbench.shortcuts import Shortcuts
        self.shortcuts = Shortcuts(self)
        from ui.workbench.voice import VoiceController
        self.voice = VoiceController(self)
        from ui.workbench.claude_link import ControlServer
        self.claude_server = ControlServer(self)       # stage 42b: Claude desktop link (off unless switched on)
        self._build_menu()
        self._build_ui()
        self._load_persisted_memory()
        self._seed_default_notebook()
        self._refresh_explorer()

        try:
            if hasattr(self, "v1_1_force_fill_inspector_text"):
                self.v1_1_force_fill_inspector_text()
                if getattr(self, "root", None) is not None and self.root.winfo_exists():
                    for _d in (100, 350, 800):
                        self.root.after(_d, self.v1_1_force_fill_inspector_text)
        except Exception:
            pass
        self._refresh_overview_tab()
        self._refresh_inspector_panel()
        self._refresh_job_monitor()
        self.run_dual_comparison()

        if i18n.get_language() == "tr":
            try:
                i18n.retranslate_widget_tree(self.root)
            except Exception:
                pass

        if _theme.effective() == "dark":
            _theme.recolor_tree(self.root, self._T, old=_theme.LIGHT)
        self._sync_menubar()
        tips.explain(self.root, "main")

        self.root.after(200, self._refresh_guide)
        self.root.after(120, self._poll_job_runner)
        self.root.after(500, self._tick_job_timer)
        self.root.after(4000, self._startup_update_check)
        # stage 25: queued / interrupted jobs of the last session; closing while a job runs asks first
        self._job_state_ready = False
        self.root.after(300, self._check_unfinished_jobs)
        self.shortcuts.install()
        self.root._root().bind("<<TextSize>>", self._on_text_size, add="+")
        self.voice.install()                 # hold-to-talk key for voice commands (stage 40, 40b)
        try:
            from core.control import link as _link
            if _link.load_settings()["enabled"] == "on":
                self.claude_server.start()   # the user switched the Claude desktop link on earlier
        except Exception:
            pass
        self._sync_voice_button()
        try:
            self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        except tk.TclError:
            pass

    @staticmethod
    def _default_models() -> dict[str, dict[str, object]]:
        dev = "cuda" if HAS_CUDA else "cpu"
        return {
            "MACE_MP": {
                "id": "MACE_MP",
                "training_dataset": "Varies by checkpoint (MPtrj, sAlex, OMat24, MATPES)",
                "version": "mace-torch 0.3.17",
                "license": "Varies by checkpoint: MIT (MACE-MP-0, 0b2, 0b3, MPA-0) / ASL (OMAT-0, MATPES)",
                "elements": "89 elements",
                "checkpoint": "medium (MACE-MP-0)",
                "rmse": "0.020 eV/atom",
                "backend": "mace",
                "device": dev,
                "status": "Ready",
            },
            "SevenNet": {
                "id": "SevenNet",
                "training_dataset": "MPtrj (7net-0) / MPtrj + sAlex + OMat24 (7net-mf-ompa)",
                "version": "sevenn 0.13.0",
                "license": "MIT",
                "elements": "89 elements",
                "checkpoint": "7net-0",
                "rmse": "0.024 eV/atom",
                "backend": "sevenn",
                "device": dev,
                "status": "Available",
            },
            "ORB_v2": {
                "id": "ORB_v2",
                "training_dataset": "MPtrj + Alexandria",
                "version": "orb-models 0.5.5 (Orb-v2)",
                "license": "Apache-2.0",
                "elements": "89 elements",
                "checkpoint": "orb-v2",
                "rmse": "0.021 eV/atom",
                "backend": "orb",
                "device": dev,
                "status": "Available",
            },
            "MatterSim": {
                "id": "MatterSim",
                "training_dataset": "MatterSim training set",
                "version": "mattersim 1.2.5",
                "license": "MIT",
                "elements": "89 elements",
                "checkpoint": "MatterSim-v1.0.0-1M / 5M",
                "rmse": "0.019 eV/atom",
                "backend": "mattersim",
                "device": dev,
                "status": "Available",
            },
            "CHGNet": {
                "id": "CHGNet",
                "training_dataset": "MPtrj (0.3.0) / MP-r2SCAN (r2scan)",
                "version": "chgnet 0.4.2",
                "license": "BSD-3-Clause (LBNL Modified BSD)",
                "elements": "89 elements",
                "checkpoint": "0.3.0 / r2scan / 0.2.0",
                "rmse": "MAE 29 meV/atom, 68 meV/A (0.3.0 test set, from checkpoint name)",
                "backend": "chgnet",
                "device": dev,
                "status": "Available",
            },
        }

    # Design tokens (one accent; green/red only for job state).
    _T = {
        "bg": "#F4F5F7", "surface": "#FFFFFF", "ink": "#1B2430", "muted": "#5A6575",
        "line": "#D9DEE5", "accent": "#2459D6", "accent_dk": "#1D4AB3", "ok": "#1E8E5A",
        "err": "#C0392B", "sel": "#E3EBFB", "hover": "#EEF1F5",
    }

    def _apply_ttk_theme(self) -> None:
        t = self._T
        ff = "Segoe UI"
        _theme.apply_ttk(self.root, t)           # the shared styles first: a live switch must change the button and list text too
        _theme.install_auto_follow(self.root)    # child windows (Help, Interpret, reports...) follow the dark theme
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        self.root.configure(bg=t["bg"])
        style.configure(".", font=fnt(ff, 9), background=t["bg"], foreground=t["ink"])
        style.configure("TFrame", background=t["bg"])
        style.configure("TLabel", background=t["bg"], foreground=t["ink"])
        style.configure("Muted.TLabel", background=t["bg"], foreground=t["muted"])
        style.configure("TLabelframe", background=t["bg"], bordercolor=t["line"])
        style.configure("TLabelframe.Label", background=t["bg"], foreground=t["muted"], font=fnt(ff, 9, "bold"))
        style.configure("TNotebook", background=t["bg"], bordercolor=t["line"])
        style.configure("TNotebook.Tab", padding=(14, 7), font=fnt(ff, 9), background=t["bg"], foreground=t["muted"])
        style.map("TNotebook.Tab", background=[("selected", t["surface"])], foreground=[("selected", t["ink"])])
        style.configure("TButton", padding=(10, 5), background=t["surface"], bordercolor=t["line"], relief="flat")
        style.map("TButton", background=[("active", t["hover"]), ("disabled", t["bg"])], foreground=[("disabled", t["muted"])],
                  relief=[("disabled", "solid")], bordercolor=[("disabled", t["line"])])   # disabled: framed, not a bare label
        # Run is green, Stop is red (filled while a job runs, quiet when there is nothing to stop)
        run_bg, run_dk = t.get("run_bg", "#1E8E5A"), t.get("run_dk", "#176F46")
        stop_bg, stop_dk = t.get("stop_bg", "#C0392B"), t.get("stop_dk", "#9E2E22")
        style.configure("Run.TButton", padding=(12, 5), background=run_bg, foreground="#FFFFFF",
                        bordercolor=run_bg, font=fnt(ff, 9, "bold"))
        style.map("Run.TButton", background=[("disabled", t["bg"]), ("active", run_dk)],
                  foreground=[("disabled", t["muted"])], bordercolor=[("disabled", t["line"])])
        style.configure("Stop.TButton", padding=(12, 5), background=stop_bg, foreground="#FFFFFF",
                        bordercolor=stop_bg, font=fnt(ff, 9, "bold"))
        style.map("Stop.TButton", background=[("disabled", t["bg"]), ("active", stop_dk)],
                  foreground=[("disabled", t["muted"])], bordercolor=[("disabled", t["line"])])
        # primary blue (Send, Save in the AI windows), same as the start screen
        style.configure("Accent.TButton", padding=(12, 5), background=t["accent"], foreground="#FFFFFF",
                        bordercolor=t["accent"], font=fnt(ff, 9, "bold"))
        style.map("Accent.TButton", background=[("disabled", t["bg"]), ("active", t.get("accent_dk", t["accent"]))],
                  foreground=[("disabled", t["muted"])])
        style.configure("Treeview", font=fnt(ff, 9), rowheight=row_height(), background=t["surface"],
                        fieldbackground=t["surface"], bordercolor=t["line"])
        style.map("Treeview", background=[("selected", t["sel"])], foreground=[("selected", t["ink"])])
        style.configure("Horizontal.TProgressbar", troughcolor=t["line"], background=t["accent"], bordercolor=t["line"],
                        lightcolor=t["accent"], darkcolor=t["accent"])
        dark = _theme.effective() == "dark"
        thumb, thumb_on = (t["line"], t["hover"]) if dark else ("#C3CBD6", "#A9B4C3")
        style.configure("TScrollbar", background=thumb, troughcolor=t["bg"], bordercolor=t["line"], arrowcolor=t["muted"],
                        lightcolor=thumb, darkcolor=thumb)
        style.map("TScrollbar", background=[("disabled", t["bg"]), ("active", thumb_on)],
                  lightcolor=[("disabled", t["bg"])], darkcolor=[("disabled", t["bg"])], arrowcolor=[("disabled", t["line"])])
        for name in ("TEntry", "TCombobox", "TSpinbox"):      # clam's inner bevel is white: use the theme's line colour
            style.configure(name, lightcolor=t["line"], darkcolor=t["line"])
        style.configure("TCheckbutton", indicatorbackground=t["surface"], indicatorforeground=t["ink"])
        style.configure("TRadiobutton", indicatorbackground=t["surface"], indicatorforeground=t["ink"])
        style.configure("TCombobox", fieldbackground=t["surface"], background=t["surface"], foreground=t["ink"],
                        arrowcolor=t["muted"], bordercolor=t["line"])
        style.map("TCombobox", fieldbackground=[("readonly", t["surface"])], foreground=[("readonly", t["ink"])],
                  selectbackground=[("readonly", t["surface"])], selectforeground=[("readonly", t["ink"])])
        style.configure("TEntry", fieldbackground=t["surface"], foreground=t["ink"], bordercolor=t["line"], insertcolor=t["ink"])
        style.map("TEntry", fieldbackground=[("readonly", t["bg"])], foreground=[("readonly", t["ink"])])
        style.configure("TSpinbox", fieldbackground=t["surface"], foreground=t["ink"], bordercolor=t["line"],
                        arrowcolor=t["muted"], insertcolor=t["ink"])
        _theme.combobox_lists(self.root)          # the drop-down lists of comboboxes follow the theme too

    def _build_menu(self) -> None:
        menubar = tk.Menu(self.root)

        m_file = tk.Menu(menubar, tearoff=0)
        m_file.add_command(label="New Project", command=self.create_new_project, accelerator="Ctrl+N")
        m_file.add_command(label="Open Project...", command=self.open_project)
        m_file.add_cascade(label="Recent Projects", menu=basics.recent_menu(self, m_file, "projects"))
        m_file.add_separator()
        m_file.add_command(label="Load Structure (CIF/XYZ/POSCAR)...", command=self.browse_structure, accelerator="Ctrl+O")
        m_file.add_cascade(label="Recent Structures", menu=basics.recent_menu(self, m_file, "structures"))
        m_file.add_command(label="Find a Structure Online (COD)...", command=self.open_online)
        m_file.add_command(label="Save", command=lambda: self.shortcuts.do_save(), accelerator="Ctrl+S")
        m_file.add_command(label="Save Structure As...", command=lambda: self.shortcuts.do_saveas(), accelerator="Ctrl+Shift+S")
        m_file.add_separator()
        m_file.add_command(label="Save Notebook Note", command=self.save_notebook_note)
        m_file.add_command(label="Print Report...", command=self.generate_project_report_pdf, accelerator="Ctrl+P")
        # the report format lives here (it was a box on the top bar, which then needed a second row on a laptop)
        self.print_format_var = tk.StringVar(value="PDF")
        m_fmt = tk.Menu(m_file, tearoff=0)
        for _f in ("PDF", "LaTeX", "Markdown", "JSON"):
            m_fmt.add_radiobutton(label=_f, value=_f, variable=self.print_format_var)
        m_file.add_cascade(label="Report Format", menu=m_fmt)
        m_file.add_separator()
        m_file.add_command(label="Exit", command=self._on_close, accelerator="Ctrl+Q")

        from ui.workbench.main_edit import edit_menu
        m_edit = edit_menu(self, menubar)

        m_tools = tk.Menu(menubar, tearoff=0)
        m_tools.add_command(label="Run Job", command=lambda: self.shortcuts.do_run(), accelerator="F5")
        m_tools.add_command(label="Stop Job...", command=lambda: self.shortcuts.do_stop(), accelerator="Esc")
        m_tools.add_separator()
        m_tools.add_command(label="Copy Context to Clipboard", command=self.copy_inspector_to_clipboard)
        m_tools.add_command(label="Sync to Obsidian / Markdown", command=self.sync_to_obsidian)
        m_tools.add_separator()
        m_tools.add_command(label="Simulation & Workspace Settings...", command=self.open_simulation_settings_window)
        m_tools.add_command(label="AI Settings...", command=self.open_ai_settings)
        m_tools.add_command(label="MD / EOS / RDF / MSD Plots...", command=lambda: self.open_plots_window("EOS"))
        m_tools.add_command(label="Workflow Results...", command=self.open_last_workflow_results)
        m_tools.add_command(label="Geometry Comparison Report...", command=self.open_geometry_compare)
        m_tools.add_command(label="Compare Models with a Reference...", command=self.open_reference_compare)
        m_tools.add_command(label="Structure and Trajectory Analysis...", command=self.open_analysis)
        m_tools.add_command(label="Powder XRD...", command=self.open_xrd)
        m_tools.add_command(label="Pore Analysis (MOF)...", command=self.open_pores)
        m_tools.add_command(label="Competing Phases (Materials Project)...", command=self.open_mp_refs)
        m_tools.add_command(label="Crystal Builder...", command=self.open_crystal)
        m_tools.add_command(label="Molecule Sketcher...", command=self.open_molecule)
        m_tools.add_command(label="Slab and Defect Builder...", command=self.open_builder)
        m_tools.add_command(label="Interface Builder...", command=self.open_interface)
        m_tools.add_command(label="Fill the Pores with Molecules...", command=self.open_fill)
        m_tools.add_command(label="Batch Screening...", command=self.open_screening)
        m_tools.add_command(label="Kinetic Monte Carlo (NEB barriers)...", command=self.open_kmc)
        m_tools.add_separator()
        m_tools.add_command(label="Compute Setup...", command=lambda: self.compute_panel.open_setup_window())
        m_tools.add_command(label="Model Catalogue...", command=lambda: self.compute_panel.open_catalog())
        m_tools.add_command(label="Model Weights (Offline Use)...", command=self.open_weights_window)
        m_tools.add_command(label="Voice Commands...", command=self.open_voice_window)
        m_tools.add_command(label="Claude Desktop Link...", command=self.open_claude_link)
        m_tools.add_command(label="Compatibility Table...", command=lambda: self.compute_panel.open_matrix())
        m_tools.add_separator()
        m_tools.add_command(label="Active Learning Studio", command=self.open_al_workspace)
        m_tools.add_command(label="Active Learning in Its Own Window...", command=self.open_active_learning_program)
        m_tools.add_command(label="Send Structures to Active Learning...", command=self.send_to_active_learning)
        m_tools.add_separator()
        m_tools.add_command(label="Physics Laboratories: Physics Campus...", command=self.open_physics_campus)

        # Window: the same Active Learning place as Tools and step 4 of the strip, its views as child windows,
        # and arranging every child window (hybrid MDI: the explorer and the 3D view stay fixed).
        from ui.workbench.child_windows import ChildWindows
        self.child_windows = ChildWindows(self)
        m_window = tk.Menu(menubar, tearoff=0)
        m_window.add_command(label="Active Learning Workspace", command=self.open_al_workspace)
        m_window.add_command(label="Active Learning Cascade", command=self.open_al_cascade)
        m_views = tk.Menu(m_window, tearoff=0)
        for _key, _label in (("pool", "Pool View"), ("models", "Models View"), ("uncertainty", "Uncertainty View"),
                             ("selection", "Selection View"), ("dft", "DFT View"), ("finetune", "Fine-tune View"),
                             ("report", "Report View"), ("log", "Log View")):
            m_views.add_command(label=_label, command=lambda k=_key: self.child_windows.open_view(k))
        m_window.add_cascade(label="Active Learning Views", menu=m_views)
        m_window.add_separator()
        m_window.add_command(label="Live View...", command=self.open_live_view)
        m_window.add_separator()
        m_window.add_command(label="Cascade", command=lambda: self.child_windows.cascade())
        m_window.add_command(label="Tile Horizontally", command=lambda: self.child_windows.tile("horizontal"))
        m_window.add_command(label="Tile Vertically", command=lambda: self.child_windows.tile("vertical"))
        m_window.add_command(label="Close All", command=lambda: self.child_windows.close_all())
        self.menu_window = m_window
        m_size = tk.Menu(m_window, tearoff=0)
        for _label, _what, _key in (("Larger", "larger", "Ctrl++"), ("Smaller", "smaller", "Ctrl+-"), ("Normal Size", "normal", "Ctrl+0")):
            m_size.add_command(label=_label, command=lambda w=_what: textsize.change(self.root, w), accelerator=_key)
        m_window.add_separator()
        m_window.add_cascade(label="Text Size", menu=m_size)

        # Language: the variable's trace applies the change (no command, to avoid doing it twice).
        m_lang = tk.Menu(menubar, tearoff=0)
        m_lang.add_radiobutton(label="Türkçe", variable=self.lang_var, value="tr")
        m_lang.add_radiobutton(label="English", variable=self.lang_var, value="en")

        # Theme: in sight, next to the language (it was only in a settings window under Tools)
        self._theme_choice = tk.StringVar(master=self.root, value=_theme.get_mode())
        m_theme = tk.Menu(menubar, tearoff=0)
        m_theme.add_radiobutton(label="Light", variable=self._theme_choice, value="light", command=lambda: self.set_theme("light"))
        m_theme.add_radiobutton(label="Dark", variable=self._theme_choice, value="dark", command=lambda: self.set_theme("dark"))
        m_theme.add_radiobutton(label="Same as the System", variable=self._theme_choice, value="system", command=lambda: self.set_theme("system"))

        m_help = tk.Menu(menubar, tearoff=0)
        m_help.add_command(label="Show Guide", command=self.show_guide)
        m_help.add_command(label="Path to a Paper...", command=self.open_paper_path)
        m_help.add_separator()
        m_help.add_command(label="Workbench Help...", command=self.open_help_window, accelerator="F1")
        m_help.add_command(label="Keyboard Shortcuts...", command=lambda: self.shortcuts.do_list(), accelerator="Ctrl+/")
        m_help.add_command(label="Physics & Mathematics Background...", command=lambda: self.open_help_window("physics"))
        m_help.add_command(label="Installation Guide...", command=lambda: self.open_help_window("install"))
        m_help.add_command(label="FAQ / Troubleshooting...", command=lambda: self.open_help_window("faq"))
        m_help.add_command(label="Licences...", command=lambda: self.open_help_window("licenses"))
        m_help.add_separator()
        m_help.add_command(label="Check for Updates...", command=self.open_update_window)
        m_help.add_command(label="Report a Problem...", command=self.open_report_window)
        m_help.add_command(label="About MLIP Workbench", command=self._open_about_dialog)

        menubar.add_cascade(label="File", menu=m_file)
        menubar.add_cascade(label="Edit", menu=m_edit)
        menubar.add_cascade(label="Tools", menu=m_tools)
        menubar.add_cascade(label="Window", menu=m_window)
        menubar.add_cascade(label="Dil / Language", menu=m_lang)
        menubar.add_cascade(label="Theme", menu=m_theme)
        menubar.add_cascade(label="Help", menu=m_help)
        self.root.configure(menu=menubar)
        self._menubar = menubar
        self._themed_menubar = None

    def _use_themed_menubar(self) -> bool:
        """Windows draws its own (always light) menu bar; in the dark theme a Tk-drawn bar with the same menus is
        used instead. MLIP_THEMED_MENUBAR=1 turns it on elsewhere too (tests)."""
        import sys as _sys

        forced = os.environ.get("MLIP_THEMED_MENUBAR") == "1"
        return _theme.effective() == "dark" and (_sys.platform.startswith("win") or forced)

    def _sync_menubar(self) -> None:
        """Native menu bar in the light theme, the themed one in the dark theme on Windows."""
        menubar = getattr(self, "_menubar", None)
        holder = getattr(self, "_top_bar", None)
        if menubar is None or holder is None:
            return
        try:
            if self._use_themed_menubar():
                from ui.widgets import ThemedMenuBar

                if self._themed_menubar is None or not self._themed_menubar.winfo_exists():
                    self._themed_menubar = ThemedMenuBar(holder, menubar, self._T)
                else:
                    self._themed_menubar.refresh(self._T)
                self.root.configure(menu="")
                if not self._themed_menubar.winfo_ismapped():
                    self._themed_menubar.pack(side="top", fill="x", pady=(0, 4), before=self.top_flow)
            else:
                if self._themed_menubar is not None and self._themed_menubar.winfo_exists():
                    self._themed_menubar.pack_forget()
                self.root.configure(menu=menubar)
        except Exception:
            self.root.configure(menu=menubar)

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(2, weight=1)

        # 1. Clean Top Action Bar (only high-frequency core controls)
        top_bar = ttk.Frame(self.root, padding=(8, 6))
        top_bar.grid(row=0, column=0, sticky="ew")
        self._top_bar = top_bar

        # The top bar wraps onto a second line on a narrow screen instead of pushing buttons out of the window.
        from ui.widgets import FlowFrame, Tooltip
        _bg = ttk.Style(self.root).lookup("TFrame", "background") or self._T["bg"]
        bar = FlowFrame(top_bar, gap=4, bg=_bg)
        bar.pack(fill="x")
        self.top_flow = bar
        bar.add(ttk.Label(bar, text="Project:", font=fnt("Segoe UI", 9, "bold")))
        # The project folder's name (not its whole path); the full path is in the tooltip.
        self.proj_name_var.set(self._project_label())
        # a framed label sized to the name, so the name is never cut at either end (a read-only entry scrolled it)
        self.proj_entry = ttk.Label(bar, textvariable=self.proj_name_var, relief="solid", borderwidth=1, padding=(6, 2))
        bar.add(self.proj_entry)
        self.proj_tip = Tooltip(self.proj_entry, lambda: str(self.project.project_dir))
        bar.add(ttk.Button(bar, text="+ New", width=-6, command=self.create_new_project))
        bar.add(ttk.Button(bar, text="Open Project", command=self.open_project))
        bar.add(ttk.Button(bar, text="📂 Load Structure", command=self.browse_structure), gap=10)
        # undo, redo, cut, copy, paste: on what has the keyboard (ui/edit_actions.py, ui/workbench/main_edit.py)
        from ui.edit_actions import EditStrip
        self.edit_strip = bar.add(EditStrip(bar), gap=12, middle=True)
        # Setup on the left, then Run and Stop side by side.
        bar.add(ttk.Button(bar, text="⚙ Compute Setup", command=lambda: self.compute_panel.open_setup_window()), gap=8)
        self.btn_run_top = ttk.Button(bar, text="▶ Run", style="Run.TButton", command=self.run_active_compute_job)
        bar.add(self.btn_run_top)
        self.btn_stop_top = ttk.Button(bar, text="⏹ Stop", style="Stop.TButton", command=self.stop_active_compute_job, state="disabled")
        bar.add(self.btn_stop_top)
        # Runs the jobs added with "Add to queue", one after another.
        self.btn_queue_top = ttk.Button(bar, text="⏭ Queue", command=self.run_queued_jobs)
        bar.add(self.btn_queue_top, gap=8)
        # ◉ Listen: voice commands (stage 40); on the bar only while a recogniser is chosen in Tools > Voice Commands
        self.btn_voice = ttk.Button(bar, text=i18n.t("vc_listen"), command=lambda: self.voice.on_button())
        try:
            from ui.widgets import Tooltip as _Tip
            _Tip(self.btn_voice, lambda: i18n.t("vc_listen_tip", k=self.voice.key_name()))
        except Exception:
            pass
        bar.add(ttk.Label(bar, textvariable=self.run_status_var, font=fnt("Segoe UI", 9, "bold")), gap=14)
        # Print (with its format) and Settings are in the File and Tools menus, so the bar stays one row on a laptop

        for w in (*(i[0] for i in bar.items), self.btn_voice):          # buttons as wide as their text: one row also with ◉ Listen
            if isinstance(w, ttk.Button):
                w.configure(width=-6)

        # 2. The panes: explorer | tabs | Inspector, and the jobs table under them. The side panels and the jobs table can
        # be closed and opened (layout.py); a closed side panel leaves a strip at the window's edge.
        from ui.workbench import layout as _layout
        self._layout = _layout.load(self.state_dir)
        self.body = ttk.Frame(self.root)
        self.body.grid(row=2, column=0, sticky="nsew", padx=6, pady=2)
        self.body.columnconfigure(1, weight=1)
        self.body.rowconfigure(0, weight=1)
        self.left_strip = _layout.EdgeStrip(self.body, "lo_left", "▸", self._T, lambda: self.set_panel("left", True))
        self.right_strip = _layout.EdgeStrip(self.body, "lo_right", "◂", self._T, lambda: self.set_panel("right", True))
        self.v_paned = tk.PanedWindow(self.body, orient="vertical", bg=self._T["sash"])
        self.v_paned.grid(row=0, column=1, sticky="nsew")
        self.main_paned = tk.PanedWindow(self.v_paned, orient="horizontal", bg=self._T["sash"])
        self.v_paned.add(self.main_paned, minsize=260, stretch="always")
        for _p in (self.v_paned, self.main_paned):
            _layout.grip(_p)
            _p.bind("<ButtonRelease-1>", lambda _e: self._remember_sizes(), add="+")

        # Left Pane: Full-height Project Explorer (what is selected there is described in the Inspector)
        left_pane = ttk.Frame(self.main_paned)
        self._left_pane = left_pane
        left_pane.columnconfigure(0, weight=1)
        left_pane.rowconfigure(0, weight=1)
        exp_box = ttk.Labelframe(left_pane, text="Project Explorer", padding=6)
        exp_box.grid(row=0, column=0, sticky="nsew")
        exp_box.columnconfigure(0, weight=1)
        exp_box.rowconfigure(1, weight=1)

        search_bar = ttk.Frame(exp_box)
        search_bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        search_bar.columnconfigure(0, weight=1)

        self._tree_search_var = tk.StringVar()
        self._tree_search_var.trace_add("write", lambda *_: self._refresh_explorer())
        search_entry = ttk.Entry(search_bar, textvariable=self._tree_search_var)
        search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.search_entry = search_entry                 # Ctrl+F
        Tooltip(search_entry, lambda: i18n.t("ba_search_tip"))

        clear_btn = ttk.Button(
            search_bar,
            text="Clear",
            width=-6,                                   # at least 6 letters: "Temizle" is longer and was cut
            command=lambda: self._tree_search_var.set(""),
        )
        clear_btn.grid(row=0, column=1, sticky="e")
        self.btn_close_left = ttk.Button(search_bar, text="✕", width=-2, style="Tool.TButton", command=lambda: self.set_panel("left", False))
        self.btn_close_left.grid(row=0, column=2, padx=(4, 0))
        Tooltip(self.btn_close_left, lambda: i18n.t("lo_close_tip"))

        self.tree = ttk.Treeview(exp_box, show="tree")
        ysb = ttk.Scrollbar(exp_box, orient="vertical", command=self.tree.yview)
        xsb = ttk.Scrollbar(exp_box, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        self.tree.grid(row=1, column=0, sticky="nsew")
        ysb.grid(row=1, column=1, sticky="ns")
        xsb.grid(row=2, column=0, sticky="ew")
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<<TreeviewOpen>>", self._on_tree_open, add="+")
        self.tree.bind("<<TreeviewClose>>", self._on_tree_close, add="+")
        self.tree.bind("<Double-1>", self._on_tree_double, add="+")
        self.explorer_menu = basics.ExplorerMenu(self)   # right click, F2, Delete
        self._open_job_nodes: set[str] = set()          # job folders the user has opened (kept over refreshes)
        self._tint_tree()

        # Center Pane: 4 Workspace Tabs
        center_pane = ttk.Frame(self.main_paned)
        self._center_pane = center_pane
        center_pane.columnconfigure(0, weight=1)
        center_pane.rowconfigure(0, weight=1)

        self.center_tabs = ttk.Notebook(center_pane)
        self.center_tabs.grid(row=0, column=0, sticky="nsew")

        # Tab 1: 3D Visualization Workspace
        self.viewer_3d = Structure3DViewer(
            self.center_tabs,
            on_flags_changed=self._on_viewer_flags_changed,
            on_save_structure=self._save_edited_structure,
            padding=4,
        )
        self.canvas_3d = self.viewer_3d.canvas
        self.center_tabs.add(self.viewer_3d, text="3D View")

        # Tab 2: Comparison Workspace
        self.comp_workspace = ComparisonChartWorkspace(
            self.center_tabs,
            on_compare=self._on_compare_requested,
            padding=6,
        )
        self.comp_workspace.set_result_ids(list(self.results.keys()), self.compare_left_id, self.compare_right_id)
        self.center_tabs.add(self.comp_workspace, text="Comparison")

        # Tab 3: Project Overview
        self._project_overview_frame = ttk.Frame(self.center_tabs, padding=8)
        self._build_overview_tab(self._project_overview_frame)
        self.center_tabs.add(self._project_overview_frame, text="Project Overview")

        # Tab 4: the running job's log and what is chosen to run (it is chosen in Compute Setup, on the top bar)
        self.compute_panel = ComputeSetupPanel(
            self.center_tabs,
            default_device=("cuda" if HAS_CUDA else "cpu"),
            on_queue_job=self._queue_job_from_spec,
            on_run_job=self._run_job_from_spec,
            structures_provider=lambda: [str(v.get("path", "")) for v in self.structures.values()],
        )
        self.center_tabs.add(self.compute_panel, text="Job Log")
        self.compute_panel.on_open_results = self.open_last_workflow_results
        self.compute_panel.on_live_view = self.open_live_view
        self.compute_panel.on_open_analysis = self.open_analysis

        # Tab 5: Active Learning Workspace (the Active Learning window inside the Workbench, built when first shown)
        from ui.workbench.al_workspace import ALWorkspace
        self.al_workspace = ALWorkspace(self.center_tabs, self)
        self.center_tabs.add(self.al_workspace, text=i18n.t("alw_tab"))
        self.center_tabs.bind("<<NotebookTabChanged>>", self._on_center_tab_changed, add="+")

        from ui.edit_actions import provide
        from ui.workbench.main_edit import MainEdit
        provide(self.root, MainEdit(self))

        # Right Pane: Clean 3-tab Unified Panel (Inspector | Knowledge | AI Assistant)
        right_pane = ttk.Frame(self.main_paned)
        self._right_pane = right_pane
        right_pane.columnconfigure(0, weight=1)
        right_pane.rowconfigure(0, weight=1)

        self.right_panel = UnifiedRightPanel(
            right_pane,
            on_copy_context=self.copy_inspector_to_clipboard,
            on_analyze_ai=self.analyze_selected_with_ai,
            on_interpret=self.interpret_selected_result,
            on_step_selected=self._on_inspector_step_selected,
            on_license_check=self.check_model_license,
            on_add_knowledge=self._add_knowledge_from_panel,
            on_save_note=self.save_notebook_note,
            context_provider=self._build_ai_context_summary,
        )
        self.right_panel.grid(row=0, column=0, sticky="nsew")
        self.right_panel.add_close_button(lambda: self.set_panel("right", False), lambda: i18n.t("lo_close_tip"))

        # Compatibility aliases for legacy callers
        self._inspector_nb = self.right_panel.nb
        self.model_inspector_text = self.right_panel.inspector_text
        self.result_inspector_text = self.right_panel.inspector_text
        self._result_ins_txt = self.right_panel.inspector_text
        self._ke_list_txt = self.right_panel.ke_list_txt
        self.notebook_text = self.right_panel.notebook_text
        try:
            self.v1_1_populate_right_panel_inspector()
            if getattr(self, "root", None) is not None and self.root.winfo_exists():
                self.root.after(150, self.v1_1_populate_right_panel_inspector)
        except Exception:
            pass

        self.main_paned.add(center_pane, minsize=420, stretch="always")   # the side panels are added by _apply_layout

        # 3. Bottom Job Monitor Bar (no prototype Step Progress button)
        # one line: the title, the counters, the ▾ button and the progress bar (a framed box took a line more)
        job_mon = ttk.Frame(self.root, padding=(8, 2))
        job_mon.grid(row=3, column=0, sticky="ew", padx=6, pady=(2, 0))
        self._jm_title = ttk.Label(job_mon, text="Job Monitor", font=fnt("Segoe UI", 9, "bold"))
        self._jm_title.pack(side="left", padx=(0, 14))
        self._jm_dots: dict[str, ttk.Label] = {}
        self._jm_texts: dict[str, ttk.Label] = {}
        for _key in ("run", "queued", "done", "failed"):
            _cell = ttk.Frame(job_mon)
            _cell.pack(side="left", padx=(0, 16))
            _dot = ttk.Label(_cell, text="\u25cf", foreground=self._T["muted"])
            _dot.pack(side="left", padx=(0, 5))
            _txt = ttk.Label(_cell, text="")
            _txt.pack(side="left")
            self._jm_dots[_key], self._jm_texts[_key] = _dot, _txt
        self.job_progress = ttk.Progressbar(job_mon, length=150, mode="determinate", value=0)
        self.job_progress.pack(side="right", padx=(8, 0))
        # the jobs table (folded away on short screens; the arrow opens and closes it)
        from ui.workbench.job_files import JobsPanel
        self.btn_jobs_toggle = ttk.Button(job_mon, width=3, command=self.toggle_jobs_panel)
        self.btn_jobs_toggle.pack(side="right", padx=(8, 0))
        self.jobs_panel = JobsPanel(self.v_paned, self._T, {
            "stop": self._jobs_stop, "open_folder": self._jobs_open_folder, "rerun": self._jobs_rerun, "show": self._jobs_show,
            "resume": self._jobs_resume, "can_resume": self._can_resume,
            "methods": self._jobs_methods, "has_results": self._has_results})
        # 4. The status line shares the row with the job counters: one row less under the 3D view
        self.status_lbl = ttk.Label(job_mon, textvariable=self.status_var, anchor="w", style="Muted.TLabel", padding=(8, 0))
        self.status_lbl.pack(side="left", fill="x", expand=True)
        Tooltip(self.status_lbl, lambda: self.status_var.get())
        self._session_open: dict[str, bool] = {}
        self._panel_open = {"left": False, "right": False, "jobs": False}
        self._panel_vars = {k: tk.BooleanVar(master=self.root, value=False) for k in ("left", "right", "jobs", "guide")}
        self._apply_layout()
        self.root.bind("<Configure>", lambda e: self._on_window_size() if e.widget is self.root else None, add="+")
        m = self.menu_window
        m.insert_separator(0)
        for _i, (_k, _label) in enumerate((("left", "Project Explorer"), ("right", "Inspector"), ("jobs", "Jobs Table"), ("guide", "Guide"))):
            m.insert_checkbutton(_i, label=_label, variable=self._panel_vars[_k],
                                 command=lambda k=_k: self._panel_from_menu(k))

        # 5. Guide for new users (row 1, between the top bar and the panes): step strip + "What should I do now? / Do it".
        self.guide_panel = GuidePanel(self.root, self, self._T, padding=(8, 0, 8, 4))
        self.guide_panel.grid(row=1, column=0, sticky="ew", padx=6)
        shown = guide_visible(self.state_dir)
        self._panel_vars["guide"].set(shown)
        if not shown:
            self.guide_panel.grid_remove()

    def _tint_tree(self) -> None:
        """The colours of the job marks in the explorer."""
        for st, col in (("Completed", "ok"), ("Failed", "err"), ("Running", "accent"), ("Queued", "muted")):
            self.tree.tag_configure(f"st_{st}", foreground=self._T[col])

    # ── Panels that open and close ───────────────────────────────────────────

    def _window_size(self) -> tuple[int, int]:
        w, h = self.root.winfo_width(), self.root.winfo_height()
        if w <= 1 or h <= 1:                                   # not shown yet: the size asked for
            try:
                w, h = (int(v) for v in self.root.geometry().split("+")[0].split("x"))
            except ValueError:
                w = h = 1
            if w <= 1:
                w, h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        return w, h

    def _apply_layout(self) -> None:
        from ui.workbench import layout
        w, h = self._window_size()
        choice = {**self._session_open, **self._layout}
        for part in ("left", "right", "jobs"):
            self._show_panel(part, layout.is_open(choice, part, w, h))

    def _on_window_size(self) -> None:
        """Until the user opens or closes a panel, the size of the window decides which are open."""
        size = self._window_size()
        if size != getattr(self, "_last_size", None):
            self._last_size = size
            self._apply_layout()

    def panel_open(self, part: str) -> bool:
        return bool(self._panel_open.get(part))

    def set_panel(self, part: str, on: bool) -> None:
        """Open or close a panel ("left", "right", "jobs") and remember it."""
        from ui.workbench import layout
        self._remember_sizes()
        self._layout = layout.save(self.state_dir, **{part: bool(on)})
        self._show_panel(part, bool(on))

    def _panel_from_menu(self, part: str) -> None:
        on = bool(self._panel_vars[part].get())
        if part == "guide":
            self.set_guide_visible(on)
        else:
            self.set_panel(part, on)

    def _show_panel(self, part: str, on: bool) -> None:
        from ui.workbench import layout
        self._panel_vars[part].set(on)
        if self._panel_open[part] == on and getattr(self, "_layout_done", {}).get(part):
            return
        self._layout_done = {**getattr(self, "_layout_done", {}), part: True}
        self._panel_open[part] = on
        size = {k: self._layout.get(k, v) for k, v in layout.DEFAULTS.items()}
        if part == "jobs":
            self.btn_jobs_toggle.configure(text="▾" if on else "▸")
            if on:
                self.v_paned.add(self.jobs_panel.frame, minsize=80, height=size["jobs_h"], stretch="never")
                self._fill_jobs_panel()
            elif str(self.jobs_panel.frame) in map(str, self.v_paned.panes()):
                self.v_paned.forget(self.jobs_panel.frame)
            return
        pane, strip, col = ((self._left_pane, self.left_strip, 0) if part == "left" else (self._right_pane, self.right_strip, 2))
        if on:
            strip.grid_remove()
            kw = {"before": self._center_pane} if part == "left" else {"after": self._center_pane}
            self.main_paned.add(pane, minsize=200 if part == "left" else 240, stretch="never",
                                width=size["left_w" if part == "left" else "right_w"], **kw)
        else:
            if str(pane) in map(str, self.main_paned.panes()):
                self.main_paned.forget(pane)
            strip.grid(row=0, column=col, sticky="ns", padx=(0, 4) if part == "left" else (4, 0))

    def _remember_sizes(self) -> None:
        """The widths and the height the user dragged the dividers to."""
        from ui.workbench import layout
        now = {}
        for part, key, w, dim in (("left", "left_w", self._left_pane, "width"), ("right", "right_w", self._right_pane, "width"),
                                  ("jobs", "jobs_h", self.jobs_panel.frame, "height")):
            if self._panel_open[part] and w.winfo_ismapped():
                px = w.winfo_width() if dim == "width" else w.winfo_height()
                if abs(px - self._layout.get(key, layout.DEFAULTS[key])) > 3:
                    now[key] = px
        if now:
            self._layout = layout.save(self.state_dir, **now)

    def show_right(self, tab=None, ask: bool = False) -> None:
        """Bring a tab of the right panel to the front. ``ask``: the user asked for something that is shown there, so a
        closed panel opens. A selection in the explorer opens it only while the user has not closed it themselves."""
        if tab is not None:
            self.right_panel.nb.select(tab)
        if not self.panel_open("right") and (ask or "right" not in self._layout):
            self._session_open["right"] = True              # for this session; the file keeps only the user's own choices
            self._show_panel("right", True)

    def _build_overview_tab(self, ov_frame: ttk.Frame) -> None:
        ov_frame.columnconfigure(0, weight=1)
        ov_frame.rowconfigure(3, weight=1)

        self._ov_cards_lbl = ttk.Label(ov_frame, text="", font=fnt("Segoe UI", 10, "bold"))
        self._ov_cards_lbl.grid(row=0, column=0, sticky="ew", pady=(0, 2))

        self._ov_tl_lbl = ttk.Label(ov_frame, text="", font=fnt("Segoe UI", 9))
        self._ov_tl_lbl.grid(row=1, column=0, sticky="ew", pady=(0, 6))

        s_bar = ttk.Frame(ov_frame)
        s_bar.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        s_bar.columnconfigure(3, weight=1)
        ttk.Label(s_bar, text="Search:", font=fnt("Segoe UI", 9, "bold")).grid(row=0, column=0, padx=(0, 4))
        self._search_var = tk.StringVar(value="")
        s_ent = ttk.Entry(s_bar, textvariable=self._search_var, width=18)
        s_ent.grid(row=0, column=1, padx=(0, 4))
        s_ent.bind("<Return>", lambda _e: self._run_workbench_search())
        ttk.Button(s_bar, text="Find", command=self._run_workbench_search).grid(row=0, column=2, padx=(0, 8))
        self._search_res_txt = tk.Text(s_bar, height=2, width=12, relief="solid", borderwidth=1, wrap="word", font=fnt("Consolas", 8))
        self._search_res_txt.grid(row=0, column=3, sticky="ew")

        mid_box = ttk.Frame(ov_frame)
        mid_box.grid(row=3, column=0, sticky="nsew")
        mid_box.columnconfigure(0, weight=1, minsize=110)
        mid_box.columnconfigure(1, weight=3, minsize=150)
        mid_box.columnconfigure(2, weight=2, minsize=130)
        mid_box.rowconfigure(0, weight=1)

        rep_box = ttk.Labelframe(mid_box, text="Reports & Recent Results", padding=6)
        rep_box.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        rep_box.columnconfigure(0, weight=1)
        rep_box.rowconfigure(0, weight=1)
        self._ov_reports_txt = tk.Text(rep_box, width=12, relief="flat", wrap="word", font=fnt("Consolas", 9))
        self._ov_reports_txt.grid(row=0, column=0, sticky="nsew")

        kg_box = ttk.Labelframe(mid_box, text="Research Knowledge Graph", padding=6)
        kg_box.grid(row=0, column=1, sticky="nsew", padx=4)
        kg_box.columnconfigure(0, weight=1)
        kg_box.rowconfigure(0, weight=1)
        self._ov_kg_txt = tk.Text(kg_box, width=16, relief="flat", wrap="word", font=fnt("Segoe UI", 9))
        self._ov_kg_txt.grid(row=0, column=0, sticky="nsew")
        self._ov_kg_txt.tag_configure("kg_link", foreground=self._T["sky_ink"], underline=True)
        self._ov_kg_txt.tag_bind("kg_link", "<Button-1>", self._on_kg_click)

        feed_box = ttk.Labelframe(mid_box, text="Global Activity Feed", padding=6)
        feed_box.grid(row=0, column=2, sticky="nsew", padx=(4, 0))
        feed_box.columnconfigure(0, weight=1)
        feed_box.rowconfigure(1, weight=1)
        self._feed_filter_var = tk.StringVar(value="All")
        flt_cb = ttk.Combobox(
            feed_box,
            textvariable=self._feed_filter_var,
            values=["All", "Structure", "Optimization", "EOS", "MD", "RDF", "Report", "Knowledge"],
            state="readonly",
            width=14,
        )
        flt_cb.grid(row=0, column=0, sticky="w", pady=(0, 4))
        flt_cb.bind("<<ComboboxSelected>>", lambda _e: self._refresh_activity_feed())
        self._ov_feed_txt = tk.Text(feed_box, width=14, relief="flat", wrap="word", font=fnt("Consolas", 8))
        self._ov_feed_txt.grid(row=1, column=0, sticky="nsew")

        cmp_box = ttk.Labelframe(ov_frame, text="Comparison Analytics", padding=6)
        cmp_box.grid(row=4, column=0, sticky="ew", pady=(6, 0))
        cmp_box.columnconfigure(0, weight=1)
        self._ov_cmp_txt = tk.Text(cmp_box, height=2, width=20, relief="flat", wrap="word", font=fnt("Consolas", 9))
        self._ov_cmp_txt.grid(row=0, column=0, sticky="ew")

    # ── Event & Navigation Handlers ──────────────────────────────────────────

    def _apply_locale_to_ui(self) -> None:
        root = getattr(self, "root", None)
        if root is None or not root.winfo_exists():
            return
        def _walk(w):
            try:
                if w.winfo_class() == "TNotebook":
                    tab_map = {
                        "3D Visualization Workspace": "3D View",
                        "3D Workspace": "3D View",
                        "Comparison Workspace": "Comparison",
                        "Project Overview": "Project Overview",
                        "Dashboard": "Project Overview",
                        "Notebook": "Notebook",
                        "Scientific Notebook": "Notebook",
                    }
                    for tid in list(w.tabs()):
                        cur = w.tab(tid, "text")
                        if cur in tab_map:
                            w.tab(tid, text=tab_map[cur])
            except Exception:
                pass
            try:
                txt = w.cget("text")
                btn_map = {
                    "Kopyala": "Copy Context",
                    "Copy": "Copy Context",
                    "PDF Olarak Dışa Aktar": "Export PDF",
                    "Sonucu Yorumla": "Interpret Result",
                    "Yayın Raporu Üret": "Generate Report",
                }
                if txt in btn_map:
                    w.configure(text=btn_map[txt])
            except Exception:
                pass
            for ch in w.winfo_children():
                _walk(ch)
        _walk(root)

    def _on_lang_change(self) -> None:
        loc = self.lang_var.get()
        if loc not in ("tr", "en"):
            return
        self.translator.set_locale(loc)
        i18n.set_language(loc)  # listeners rebuild the compute panel
        try:
            i18n.retranslate_widget_tree(self.root)
        except Exception:
            pass
        self.status_var.set(f"{i18n.t('lang_changed')} | {self.project.name}")
        try:
            self.center_tabs.tab(self.al_workspace, text=i18n.t("alw_tab"))
            self.al_workspace.set_language(loc)
        except Exception:
            pass
        try:
            i18n.retranslate_widget_tree(self._menubar)   # also when the themed bar shows it (root has no menu then)
        except Exception:
            pass
        self._sync_menubar()
        try:
            self.left_strip.draw()
            self.right_strip.draw()
            self.jobs_panel.retranslate()
            self._refresh_explorer()
            self.jobs_panel.fill([], self._run_dir)       # status words are translated: rebuild the rows
            self._fill_jobs_panel()
        except Exception:
            pass
        self._refresh_guide()
        self._sync_voice_button()

    def _on_viewer_flags_changed(self, flags: dict[str, bool]) -> None:
        self.viewer_flags = dict(flags)

    def _on_kg_click(self, event) -> None:
        idx = self._ov_kg_txt.index(f"@{event.x},{event.y}")
        line = self._ov_kg_txt.get(f"{idx} linestart", f"{idx} lineend")
        for tok in ("FND_001", "ISS_001", "DEC_001", "EOS_001", "EOS_002", "RDF_001", "Report_001", "JOB_EOS_001"):
            if tok in line:
                self.open_related_object(tok)
                return

    def _refresh_explorer(self) -> None:
        query = (self._tree_search_var.get() if hasattr(self, "_tree_search_var") else "").strip().lower()
        def _match(label: str, *extra: str) -> bool:
            if not query:
                return True
            return query in " ".join([label, *extra]).lower()
        self.tree.delete(*self.tree.get_children())
        # Structures and Jobs first (what a project is about); Models folded; Results, Reports only when there are any
        p_node = self.tree.insert("", "end", text=i18n.t("ex_project", p=self._project_label()), open=True,
                                  values=("Project", self.project.name))

        s_node = self.tree.insert(p_node, "end", text=i18n.t("ex_structures"), open=True)
        if self.structures:
            for sid, sinfo in self.structures.items():
                lbl = f"{sid} ({sinfo.get('formula', '')}, N={sinfo.get('atoms', '?')})"
                if _match(lbl, str(sid)):
                    self.tree.insert(s_node, "end", text=lbl, values=("Structure", sid))
        elif self._demo:
            if _match("TiO2_Anatase_12atom (O8Ti4, N=12)", "TiO2_Anatase_12atom"):
                self.tree.insert(s_node, "end", text="TiO2_Anatase_12atom (O8Ti4, N=12)", values=("Structure", "TiO2_Anatase_12atom"))

        j_node = self.tree.insert(p_node, "end", text=i18n.t("ex_jobs"), open=True)
        from ui.workbench.job_files import STATUS_ICON, job_description, status_text
        for job in self.all_jobs():
            st = str(job.get("status", ""))
            key = st.split(" ")[0].lower()
            # a short label: the status is its mark and colour (the full status is in the Inspector and the jobs table)
            icon = STATUS_ICON.get(key, "·") if "with failures" not in st else "⚠"
            j_lbl = f"{icon} {job_description(job, short=True)}"
            if _match(j_lbl, str(job.get("id", "")), st, status_text(st), job_description(job)):
                node = self.tree.insert(j_node, "end", text=j_lbl, values=("Job", job["id"]),
                                        tags=(f"st_{st.split(' ')[0]}",), open=False)
                if self._run_dir(str(job["id"])).is_dir():          # its folder: files appear when the node is opened
                    if str(job["id"]) in getattr(self, "_open_job_nodes", set()):
                        self._fill_dir_node(node, self._run_dir(str(job["id"])))
                        self.tree.item(node, open=True)
                    else:
                        self.tree.insert(node, "end", text="…", values=("Placeholder", ""))

        m_node = self.tree.insert(p_node, "end", text=i18n.t("ex_models"), open=bool(query))
        for mid in self.models:
            if _match(str(mid)):
                self.tree.insert(m_node, "end", text=mid, values=("Model", mid))

        res_ids = [rid for rid in self.results if _match(str(rid))]
        if res_ids:
            r_node = self.tree.insert(p_node, "end", text=i18n.t("ex_results"), open=True)
            for rid in res_ids:
                self.tree.insert(r_node, "end", text=rid, values=("Result", rid))

        rep_ids = [r for r in (list(self.project_memory.reports.keys()) or (["Report_001"] if self._demo else [])) if _match(str(r))]
        if rep_ids:
            rep_node = self.tree.insert(p_node, "end", text=i18n.t("ex_reports"), open=True)
            for rep_id in rep_ids:
                self.tree.insert(rep_node, "end", text=rep_id, values=("Report", rep_id))

        k_node = self.tree.insert(p_node, "end", text=i18n.t("ex_knowledge"), open=False)
        for sub, key in (("Findings", "ex_k_findings"), ("Issues", "ex_k_issues"), ("Decisions", "ex_k_decisions"),
                         ("Next Steps", "ex_k_next")):
            if _match(str(sub), i18n.t(key)):
                self.tree.insert(k_node, "end", text=i18n.t(key), values=("Knowledge", sub))
        self._fit_tree_column()

    # ── Job folders, Properties and the Jobs panel (stage 24) ──────────────
    def _job_results_text(self, job_id: str) -> str:
        """One line per step: its name and headline (the step's key numbers), from the job's results.json."""
        from ui.workbench.job_files import read_results, status_text
        res = read_results(self._run_dir(job_id))
        lines: list[str] = []
        structs = res.get("structures") or []
        for s_ in structs:
            if len(structs) > 1:
                lines.append(f"{s_.get('name', '')} ({s_.get('formula', '')})")
            for i, st in enumerate(s_.get("steps") or [], 1):
                mark = "✓" if st.get("status") == "ok" else ("✗" if st.get("status") == "failed" else "–")
                head = st.get("headline") or (st.get("error") or "")
                lines.append(f"{mark} {i}. {st.get('name', st.get('id', ''))}")
                if head:
                    lines.append(f"    {head}")
        if not lines:
            job = next((j for j in self.all_jobs() if str(j.get("id")) == job_id), {})
            st = status_text(str(job.get("status", "")))
            return (f"{st}\n\n" if st else "") + i18n.t("ins_job_none")
        return "\n".join(lines) + "\n\n" + i18n.t("ins_job_more")

    def _run_dir(self, job_id: str) -> Path:
        return Path(self.project.project_dir) / "Runs" / str(job_id)

    def all_jobs(self) -> list[dict[str, Any]]:
        """The jobs of this session plus the job folders of earlier sessions found in Runs/ (newest first)."""
        from ui.workbench.job_files import disk_jobs
        known = {str(j.get("id")) for j in self.jobs}
        try:
            return list(self.jobs) + disk_jobs(self.project.project_dir, known)
        except Exception:
            return list(self.jobs)

    def _fit_tree_column(self) -> None:
        """The explorer's column as wide as its longest open label, so a long job or file name is never cut: the
        horizontal scroll bar reaches the rest when the explorer is narrower than that."""
        try:
            import tkinter.font as tkfont
            spec = ttk.Style(self.root).lookup("Treeview", "font") or "TkDefaultFont"
            font = tkfont.Font(root=self.root, font=spec)
        except Exception:
            return
        need = 0

        def walk(parent: str, depth: int) -> None:
            nonlocal need
            for c in self.tree.get_children(parent):
                need = max(need, font.measure(self.tree.item(c, "text")) + 20 * (depth + 1) + 24)
                if self.tree.item(c, "open"):
                    walk(c, depth + 1)

        walk("", 0)
        self.tree.column("#0", minwidth=need, width=max(need, self.tree.winfo_width() - 2), stretch=True)

    def _fill_dir_node(self, node: str, folder: Path) -> None:
        from ui.workbench.job_files import file_kind, list_dir
        icons = {"folder": "■ ", "structure": "◆ ", "image": "▣ ", "text": "≡ ", "other": "· "}
        self.tree.delete(*self.tree.get_children(node))
        for entry in list_dir(folder):
            kind = file_kind(entry)
            child = self.tree.insert(node, "end", text=icons.get(kind, "") + entry.name,
                                     values=("JobDir" if kind == "folder" else "JobFile", str(entry)))
            if kind == "folder" and any(True for _ in list_dir(entry)):
                self.tree.insert(child, "end", text="…", values=("Placeholder", ""))

    def _on_tree_open(self, _event=None) -> None:
        node = self.tree.focus()
        vals = self.tree.item(node, "values") if node else ()
        if len(vals) < 2:
            return
        kind, item = str(vals[0]), str(vals[1])
        if kind == "Job" and self._run_dir(item).is_dir():
            self._open_job_nodes.add(item)
            self._fill_dir_node(node, self._run_dir(item))
        elif kind == "JobDir":
            self._fill_dir_node(node, Path(item))
        self.root.after_idle(self._fit_tree_column)        # the opened node's labels count once it is open

    def _on_tree_close(self, _event=None) -> None:
        node = self.tree.focus()
        vals = self.tree.item(node, "values") if node else ()
        if len(vals) >= 2 and str(vals[0]) == "Job":
            self._open_job_nodes.discard(str(vals[1]))

    def _on_tree_double(self, event=None):
        node = self.tree.identify_row(event.y) if event is not None else self.tree.focus()
        vals = self.tree.item(node, "values") if node else ()
        if len(vals) >= 2 and str(vals[0]) == "JobFile":
            if Path(str(vals[1])).name == "results.json":       # stage 36: the job's results, not the raw file
                if self.open_job_results(str(Path(str(vals[1])).parent)):
                    return "break"
            self.open_file_window(str(vals[1]))
            return "break"
        if len(vals) >= 2 and str(vals[0]) == "Job":             # stage 36: a job opens its results window
            if self.open_job_results(str(self._run_dir(str(vals[1])))):
                return "break"
        return None

    def open_job_results(self, run_dir: str) -> bool:
        """The results window of a finished job folder (results.json); False when the job has none yet."""
        rj = Path(run_dir) / "results.json"
        if not rj.exists():
            self.status_var.set(i18n.t("jf_no_results"))
            return False
        try:
            self.open_workflow_results(load_results(str(rj)))
            return True
        except Exception as exc:
            messagebox.showerror(i18n.t("r_title"), str(exc))
            return False

    def open_live_view(self):
        """The atoms of the running calculation as they move (Window → Live View, or the button under the live log)."""
        from ui.workbench.live_window import LiveWindow
        old = self._popup_windows.get("live")
        if old is not None and old.winfo_exists():
            old.deiconify()
            old.lift()
            return old
        win = LiveWindow(self)
        self._popup_windows["live"] = win
        win.protocol("WM_DELETE_WINDOW", lambda: (self._popup_windows.pop("live", None), win.destroy()))
        try:
            from ui.workbench.child_windows import place
            x, y, w, h = self.child_windows.area()
            room = self.root.winfo_rooty() + self.root.winfo_height() - y - 60      # over the Jobs panel too: the atoms need height
            place(win, (x + 10, y + 6, max(640, int(w * 0.85)), max(h, min(room, 620))))
        except Exception:
            pass
        return win

    def open_file_window(self, path: str):
        """A job file in its own child window (text, picture or a 3D view), cascaded like the other child windows."""
        from ui.workbench.job_files import FileWindow
        from ui import window_layout
        fw = FileWindow(self, path)
        win = fw.toplevel
        key = f"file:{path}"
        old = self._popup_windows.get(key)
        if old is not None and old.winfo_exists():
            old.destroy()
        self._popup_windows[key] = win
        win.protocol("WM_DELETE_WINDOW", lambda: (self._popup_windows.pop(key, None), win.destroy()))
        try:
            from ui.workbench.job_files import file_kind
            n = len(self.child_windows.windows())
            area = self.child_windows.area()
            if file_kind(path) == "structure":   # a 3D view needs room to be useful
                size = (max(720, int(area[2] * 0.7)), max(520, int(area[3] * 0.8)))
            else:
                size = (720, 520)
            from ui.workbench.child_windows import place
            place(win, window_layout.cascade(n, area, size=size)[-1])     # frame included, as Cascade does
        except Exception:
            pass
        return fw

    def item_properties(self, kind: str, item_id: str) -> list[tuple[str, str]]:
        """Property / value rows of a job, a file or a loaded structure, for the Inspector."""
        from ui.workbench import job_files as jf
        try:
            if kind == "Job":
                job = next((j for j in self.all_jobs() if str(j.get("id")) == item_id), {"id": item_id})
                return jf.job_properties(job, self._run_dir(item_id) if self._run_dir(item_id).is_dir() else None)
            if kind in ("JobFile", "JobDir"):
                rows = jf.file_properties(item_id)
                if jf.file_kind(item_id) == "structure" and Path(item_id).stat().st_size < 5_000_000:
                    atoms = jf.read_structure(item_id)
                    if atoms is not None:
                        rows += jf.structure_properties(atoms)
                return rows
            if kind == "Structure":
                atoms = self.loaded_atoms.get(item_id)
                return jf.structure_properties(atoms) if atoms is not None else []
        except Exception:
            pass
        return []

    def toggle_jobs_panel(self) -> None:
        self.set_panel("jobs", not self.panel_open("jobs"))

    def _fill_jobs_panel(self) -> None:
        panel = getattr(self, "jobs_panel", None)
        if panel is None or not self.panel_open("jobs"):
            return
        try:
            panel.fill(self.all_jobs(), self._run_dir)
        except Exception:
            pass

    def _jobs_stop(self, job_id: str, ask: bool = True) -> None:
        """Right-click Stop: the running job is stopped; a queued job is taken out of the queue (it stays listed as
        Stopped and can be run again). Both ask first, because a stopped run cannot be resumed from here."""
        job = next((j for j in self.jobs if str(j.get("id")) == job_id), None)
        if job is None or job.get("status") not in ("Running", "Queued"):
            return
        if ask and not messagebox.askyesno(i18n.t("jf_m_stop"), i18n.t("jf_stop_confirm", j=job_id)):
            return
        if job_id == self._active_job_id:
            self.stop_active_compute_job()
        elif job.get("status") == "Queued":
            job["status"] = "Stopped"
            self._activity_items.append(f"{datetime.now().strftime('%d.%m %H:%M')} {job_id} Stopped (queue)")
            self._refresh_explorer()
            self._refresh_job_monitor()

    def _jobs_open_folder(self, job_id: str) -> None:
        from ui.workbench.job_files import _open_path
        d = self._run_dir(job_id)
        _open_path(d if d.exists() else d.parent)

    def _jobs_rerun(self, job_id: str) -> str | None:
        job = next((j for j in self.jobs if str(j.get("id")) == job_id), None)
        spec = dict((job or {}).get("spec") or {})
        if not spec or not spec.get("structure_path"):
            messagebox.showinfo(i18n.t("jf_jobs"), i18n.t("jf_rerun_none"))
            return None
        spec.pop("job_id", None)
        spec.pop("output_dir", None)
        new_id = self._queue_job_from_spec(spec)
        self.status_var.set(i18n.t("jf_rerun_done", j=job_id, n=new_id))
        return new_id

    def _has_results(self, job_id: str) -> bool:
        return (self._run_dir(job_id) / "results.json").exists()

    def _jobs_methods(self, job_id: str):
        """Right-click "Methods text": (re)write methods.txt from the job's results and open it."""
        from core.reports import methods_text
        spec = next((j.get("spec") for j in self.jobs if str(j.get("id")) == job_id), None)
        path = methods_text.write(self._run_dir(job_id), spec, job_id)
        if path is None:
            messagebox.showinfo(i18n.t("jf_m_methods"), i18n.t("mt_none", j=job_id))
            return None
        self._refresh_explorer()
        return self.open_file_window(str(path))

    def _jobs_show(self, job_id: str) -> None:
        """Select the job in the Project Explorer and open its folder there."""
        for top in self.tree.get_children(""):
            for grp in self.tree.get_children(top):
                for node in self.tree.get_children(grp):
                    vals = self.tree.item(node, "values")
                    if len(vals) >= 2 and str(vals[0]) == "Job" and str(vals[1]) == job_id:
                        self.tree.see(node)
                        self.tree.selection_set(node)
                        self.tree.focus(node)
                        if self._run_dir(job_id).is_dir():
                            self._open_job_nodes.add(job_id)
                            self._fill_dir_node(node, self._run_dir(job_id))
                            self.tree.item(node, open=True)
                        self.tree.see(node)
                        return

    def _on_tree_select(self, _event=None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        vals = self.tree.item(sel[0], "values")
        if len(vals) < 2:
            return
        kind, item_id = str(vals[0]), str(vals[1])
        if kind == "Placeholder":
            return
        if kind in ("JobFile", "JobDir"):          # described in the Inspector; the selected result stays the same
            self.right_panel.set_opt_steps([])
            self.right_panel.set_inspector_content(Path(item_id).name, self._rows_text(self.item_properties(kind, item_id)))
            self.show_right(self.right_panel.tab_inspector)
            return
        if kind == "Structure" and basics.unsaved(self):
            if item_id == self.active_structure_id:      # the structure being edited: its changes stay on the screen
                self.selected_kind, self.selected_id = kind, item_id
                self._refresh_inspector_panel()
                return
            if not basics.keep_edits(self):              # stay: the explorer shows the structure in the view again
                self._select_structure_node(self.active_structure_id)
                return
        self.selected_kind = kind
        self.selected_id = item_id

        if kind == "Structure":
            self.active_structure_id = item_id
            atoms = self.loaded_atoms.get(item_id)
            if atoms is not None:
                self.viewer_3d.set_atoms(atoms, name=item_id)
            sinfo = self.structures.get(item_id, {})
            self.compute_panel.set_structure(item_id, str(sinfo.get("path", "")))
        elif kind == "Model":
            self.active_model_id = item_id
        elif kind == "Result":
            self.selected_result_id = item_id
        elif kind == "Knowledge":
            self.show_right(self.right_panel.tab_knowledge)
            return

        self._refresh_inspector_panel()
        if kind == "Structure":                    # loading a structure must not take room from its picture
            self.right_panel.nb.select(self.right_panel.tab_inspector)
        else:
            self.show_right(self.right_panel.tab_inspector)

    def _on_text_size(self, _event=None) -> None:
        """The fonts have changed already; what is measured or drawn from them follows."""
        try:
            if not self.root.winfo_exists():
                return
            self.status_var.set(i18n.t("ba_size", s=i18n.t(f"ba_size_{textsize.step()}")))
            self.root.update_idletasks()
            self.top_flow.relayout()
            self.left_strip.draw()
            self.right_strip.draw()
            self.jobs_panel.retranslate()
            self._fit_tree_column()
        except tk.TclError:
            pass

    def _select_structure_node(self, sid: str) -> None:
        for top in self.tree.get_children(""):
            for grp in self.tree.get_children(top):
                for node in self.tree.get_children(grp):
                    if tuple(map(str, self.tree.item(node, "values"))) == ("Structure", str(sid)):
                        self.tree.selection_set(node)
                        self.tree.focus(node)
                        self.tree.see(node)
                        return

    @staticmethod
    def _rows_text(rows: list[tuple[str, str]]) -> str:
        return "\n".join(f"{k:<10}: {v}" for k, v in rows)

    def _refresh_inspector_panel(self) -> None:
        kind = self.selected_kind
        item_id = self.selected_id

        if kind == "Structure":
            if not item_id:
                self.right_panel.show_empty_state("Inspector", i18n.t("insp_nothing"), i18n.t("insp_hint"), [
                    (i18n.t("insp_step1"), self.browse_structure),
                    (i18n.t("insp_step2"), lambda: self.compute_panel.open_setup_window()),
                    (i18n.t("insp_step3"), None)])
                self.right_panel.set_opt_steps([])
                return
            s = self.structures.get(item_id)
            rows = self.item_properties("Structure", item_id) if s else []
            if rows:                                             # cell lengths and angles, volume, density, periodicity
                txt = "\n".join([_ins_line("structure", item_id), _ins_line("file", s.get("file", "-")),
                                 _ins_line("elements", s.get("elements", "-")), self._rows_text(rows)])
            elif s:
                txt = "\n".join([
                    _ins_line("structure", item_id),
                    _ins_line("file", s.get("file", "-")),
                    _ins_line("formula", s.get("formula", "-")),
                    _ins_line("atoms", s.get("atoms", "-")),
                    _ins_line("elements", s.get("elements", "-")),
                    _ins_line("volume", f"{s.get('volume_a3', '-')} Å³"),
                    _ins_line("density", f"{s.get('density_gcm3', '-')} g/cm³"),
                    _ins_line("cell", s.get("cell_lengths_a", "-")),
                ])
            else:
                fields = self.get_structure_inspector_fields(item_id)
                txt = "\n".join(f"{k}: {v}" for k, v in fields.items()) or f"Structure: {item_id}"
            self.right_panel.set_inspector_content(f"{i18n.t('ins_structure')} — {item_id}", txt)
            return

        if kind == "Model":
            m = self.models.get(item_id) or next(iter(self.models.values()))
            txt = "\n".join([
                _ins_line("model", m["id"]),
                _ins_line("dataset", m["training_dataset"]),
                _ins_line("version", m["version"]),
                _ins_line("license", m["license"]),
                *self._selected_variant_license_lines(str(m['id'])),
                _ins_line("elements", m["elements"]),
                _ins_line("checkpoint", m["checkpoint"]),
                _ins_line("rmse", m["rmse"]),
                _ins_line("backend", f"{m['backend']} ({m['device']})"),
            ])
            self.right_panel.set_inspector_content(f"{i18n.t('ins_model')} — {m['id']}", txt)
            return

        if kind == "Job":
            # what came out, then the job's settings, times and folder
            self.right_panel.set_opt_steps([])
            self.right_panel.set_inspector_content(i18n.t("ins_job_title", j=item_id), self._job_results_text(item_id)
                                                   + "\n\n" + self._rows_text(self.item_properties("Job", item_id)))
            return

        if kind == "Report":
            fields = self.get_report_inspector_fields(item_id)
            txt = "\n".join(f"{k}: {v}" for k, v in fields.items()) or f"Report: {item_id}\nProject: {self.project.name}"
            self.right_panel.set_inspector_content(f"{i18n.t('ins_report')} — {item_id}", txt)
            return

        # Default: Result Inspector
        rid = item_id if item_id in self.results else self.selected_result_id
        if rid not in self.results:
            rid = next(iter(self.results.keys()), None)
        if rid is None:
            self.right_panel.set_inspector_content(i18n.t("ins_result"), i18n.t("ins_result_none"))
            self.right_panel.set_opt_steps([])
            return
        r = self.results[rid]
        cond = getattr(r, "conditions", {}) or {}
        lines = [
            _ins_line("result", rid),
            _ins_line("type", _ins_kind(getattr(r, "kind", ""))),
            _ins_line("model", getattr(r, "model_name", "")),
            _ins_line("device", getattr(r, "device", "cpu")),
            _ins_line("created", str(getattr(r, "created_at", "-")).replace("T", " ")),
            "",
        ]
        for k, v in r.summary_dict().items():
            if k not in ("id", "kind", "model", "backend", "device"):
                lines.append(_ins_field(k, v))
        if cond:
            lines.append("")
            for ck, cv in cond.items():
                if not isinstance(cv, list):
                    lines.append(_ins_field(ck, _ins_kind(cv) if ck == "step" else cv))
            opt_steps = cond.get("opt_steps") or []
            if isinstance(opt_steps, list) and opt_steps:
                lines.append("")
                lines.append(i18n.t("ins_opt_steps", n=len(opt_steps)))
                for st in opt_steps:
                    lines.append(
                        f"  {i18n.t('ins_step')} {st.get('step', '?'):>3}: "
                        f"E={st.get('energy_ev', '-')} eV | "
                        f"fmax={st.get('fmax_ev_a', '-')} eV/Å | "
                        f"V={st.get('volume_a3', '-')} Å³"
                    )
        self.right_panel.set_inspector_content(f"{i18n.t('ins_result')} — {rid}", "\n".join(lines))
        opt_steps_cur = cond.get("opt_steps") or []
        if isinstance(opt_steps_cur, list) and opt_steps_cur:
            self.right_panel.set_opt_steps(opt_steps_cur)
            self._apply_opt_step_to_viewer(opt_steps_cur, len(opt_steps_cur) - 1)
        else:
            self.right_panel.set_opt_steps([])

    def _on_inspector_step_selected(self, idx: int, _step_data: dict) -> None:
        rid = self.selected_result_id or next(iter(self.results.keys()), None)
        res = self.results.get(rid) if rid else None
        if res is None:
            return
        if isinstance(res, dict):
            cond = res.get("conditions") or res.get("condition") or res.get("metrics") or {}
            steps = cond.get("opt_steps") or res.get("opt_steps") or []
        else:
            cond = getattr(res, "conditions", None) or {}
            steps = cond.get("opt_steps") or getattr(res, "opt_steps", None) or []
        if isinstance(steps, list) and steps:
            self._apply_opt_step_to_viewer(steps, idx)

    def _apply_opt_step_to_viewer(self, opt_steps: list[dict], idx: int) -> None:
        if not opt_steps or not hasattr(self, "viewer_3d") or not hasattr(self.viewer_3d, "apply_step_positions"):
            return
        clamped = max(0, min(idx, len(opt_steps) - 1))
        st = opt_steps[clamped]
        self.viewer_3d.apply_step_positions(st.get("positions"), st.get("cell"))

    def _refresh_inspectors(self) -> None:
        self._refresh_inspector_panel()

    def _refresh_dashboard(self) -> None:
        self._refresh_overview_tab()

    def _refresh_overview_tab(self) -> None:
        s_cnt = max(1 if self._demo else 0, len(self.structures) or len(self.project_memory.structures))
        m_cnt = len(self.models)
        j_cnt = len(self.jobs)
        r_cnt = len(self.results)
        rep_cnt = max(1 if self._demo else 0, len(self.project_memory.reports))
        self._ov_cards_lbl.configure(
            text=f"Structures: {s_cnt}   |   Models: {m_cnt}   |   Jobs: {j_cnt}   |   Results: {r_cnt}   |   Reports: {rep_cnt}"
        )

        tl = self.project_memory.timeline
        tl_str = " → ".join(ev.stage for ev in tl[-4:]) if tl else ("Structure Imported → Optimization → EOS → Report Generated" if self._demo else "no events yet")
        self._ov_tl_lbl.configure(text=f"Timeline: {tl_str}")

        self._ov_reports_txt.delete("1.0", "end")
        recent_r = ", ".join(list(self.results.keys())[-4:]) or "-"
        rep_ids_txt = ", ".join(self.project_memory.reports.keys()) or "-"
        self._ov_reports_txt.insert(
            "1.0",
            f"Reports: {rep_ids_txt}\nRecent Results:\n  {recent_r}\nModels:\n  {', '.join(self.models.keys())}\n",
        )

        self._ov_kg_txt.delete("1.0", "end")
        _kg_demo = (
            f"Structure ({self.active_structure_id})\n"
            "  ↓ (produces)\n"
            "Job (JOB_EOS_001 -> EOS_001 / EOS_002)\n"
            "  ↓ (links to findings & decisions)\n"
            "Result -> Finding (FND_001) & Issue (ISS_001)\n"
            "  └─ Decision (DEC_001)\n"
            "       ├─ Report_001\n"
            "       └─ Next Step (NEXT_001)\n"
        )
        _job_ids = ", ".join(str(j["id"]) for j in self.jobs) or "-"
        _res_ids = ", ".join(list(self.results.keys())[-6:]) or "-"
        kg_body = _kg_demo if self._demo else (
            f"Structure ({self.active_structure_id})\n"
            "  ↓ (produces)\n"
            f"Jobs: {_job_ids}\n"
            "  ↓ (results)\n"
            f"Results: {_res_ids}\n"
            "  ↓ (reported in)\n"
            f"Reports: {rep_ids_txt}\n"
        )
        self._ov_kg_txt.insert("1.0", kg_body)
        for tok in ("FND_001", "ISS_001", "DEC_001", "EOS_001", "EOS_002", "Report_001"):
            pos = self._ov_kg_txt.search(tok, "1.0", stopindex="end")
            if pos:
                self._ov_kg_txt.tag_add("kg_link", pos, f"{pos}+{len(tok)}c")

        self._refresh_activity_feed()
        self._run_workbench_search()

        l_id, r_id = self.compare_left_id, self.compare_right_id
        if l_id in self.results and r_id in self.results:
            comp = self.comparison.compare(self.results[l_id], self.results[r_id])
            d_str = "  |  ".join(f"{k.replace('delta_', 'Δ')}={v:+.4g}" for k, v in comp.get("deltas", {}).items())
            self._ov_cmp_txt.delete("1.0", "end")
            self._ov_cmp_txt.insert("1.0", f"{l_id} vs {r_id}  |  {d_str}")

    def _refresh_activity_feed(self) -> None:
        if not hasattr(self, "_ov_feed_txt") or not self._ov_feed_txt.winfo_exists():
            return
        flt = self._feed_filter_var.get() if hasattr(self, "_feed_filter_var") else "All"
        items = self._activity_items if flt in ("", "All") else [x for x in self._activity_items if flt.lower() in x.lower()]
        self._ov_feed_txt.delete("1.0", "end")
        self._ov_feed_txt.insert("1.0", "\n".join(items) if items else ("No activity yet." if flt in ("", "All") else f"No activity matching '{flt}'"))

    def _run_workbench_search(self) -> None:
        q = self._search_var.get().strip().lower() if hasattr(self, "_search_var") else ""
        corpus = [
            f"[Structure] {self.active_structure_id}",
            *[f"[Model] {m}" for m in self.models],
            *[f"[Result] {rid} | {r.summary_dict()}" for rid, r in self.results.items()],
            *[f"[Job] {j['id']} | {j['status']}" for j in self.jobs],
            *[f"[Knowledge] {e}" for e in self._knowledge_entries],
        ]
        matches = [line for line in corpus if (not q or q in line.lower())]
        self._search_res_txt.delete("1.0", "end")
        self._search_res_txt.insert("1.0", "\n".join(matches[:6]) if matches else f"No match for '{q}'")

    # ── Job Queue & Real Execution ───────────────────────────────────────────

    def _next_job_id(self, workflow: str) -> str:
        prefix = {"EOS": "JOB_EOS", "MD": "JOB_MD", "RDF": "JOB_RDF", "MSD": "JOB_MSD", "Workflow": "JOB_WF"}.get(workflow, "JOB_OPT")
        existing = {j["id"] for j in self.jobs}
        try:   # results folders of earlier sessions too: a new job must never write into an old job's folder
            existing |= {d.name for d in (Path(self.project.project_dir) / "Runs").iterdir() if d.is_dir()}
        except OSError:
            pass
        idx = 1
        while f"{prefix}_{idx:03d}" in existing:
            idx += 1
        return f"{prefix}_{idx:03d}"

    def _next_result_id(self, workflow: str) -> str:
        prefix = {"Optimization": "OPT", "EOS": "EOS", "MD": "MD", "RDF": "RDF", "MSD": "MSD", "Workflow": "WF"}.get(workflow, "RES")
        idx = 1
        while f"{prefix}_{idx:03d}" in self.results:
            idx += 1
        return f"{prefix}_{idx:03d}"

    def _queue_job_from_spec(self, spec: dict[str, Any]) -> str:
        wf = str(spec.get("workflow", "EOS"))
        jid = self._next_job_id(wf)
        self.jobs.append({
            "id": jid,
            "kind": f"{wf}Job",
            "model": spec.get("model_family", "MACE_MP"),
            "status": "Queued",
            "progress": 0,
            "elapsed": "00:00:00",
            "spec": spec,
        })
        self._activity_items.append(f"{datetime.now().strftime('%d.%m %H:%M')} {wf} Queued ({jid})")
        self._refresh_explorer()
        self._refresh_overview_tab()
        self._refresh_job_monitor()
        self.status_var.set(i18n.t("sb_queued", j=jid, w=wf, m=spec.get('model_family')))
        return jid

    def queue_compute_setup_job(self) -> str:
        return self._queue_job_from_spec(self.compute_panel.get_job_spec())

    def run_active_compute_job(self) -> None:
        if not self.compute_panel.plan.steps:
            self.compute_panel.open_setup_window()
            return
        self.compute_panel.run(self.root)

    def _run_job_from_spec(self, spec: dict[str, Any]) -> None:
        if self.job_runner.is_running():
            messagebox.showinfo("Job Runner", i18n.t("ui_already_running"))
            return
        # Restricted (ASL) checkpoints need the user's explicit, informed acceptance.
        if not self._confirm_license(str(spec.get("model_family", "")), str(spec.get("model_variant", ""))):
            return
        struct_path = str(spec.get("structure_path") or "").strip()
        if not struct_path or not Path(struct_path).exists():
            messagebox.showwarning("Missing Structure", "Please load a valid CIF/XYZ/POSCAR structure file first.")
            return

        wf = str(spec.get("workflow", "EOS"))
        jid = self._next_job_id(wf)
        job = {
            "id": jid,
            "kind": f"{wf}Job",
            "model": spec.get("model_family", "MACE_MP"),
            "status": "Running",
            "progress": 0,
            "elapsed": "00:00:00",
            "spec": dict(spec),
        }
        self.jobs.insert(0, job)
        self._start_job(job)

    def _start_job(self, job: dict[str, Any]) -> None:
        """Start one entry of ``self.jobs`` (already in the list) under its own id; output goes to Runs/<job id>."""
        jid = str(job["id"])
        spec = dict(job.get("spec") or {})
        spec["job_id"] = jid
        spec["output_dir"] = str(self.project.project_dir / "Runs" / jid)
        job["spec"] = spec
        job["status"] = "Running"
        job["progress"] = 0
        job["started"] = time.time()
        self._active_job_id = jid
        self._job_start_ts = time.time()
        self.btn_run_top.configure(state="disabled")
        self.btn_stop_top.configure(state="normal")
        self.compute_panel.set_running(True)
        try:
            self.compute_panel.set_progress(0, 1)
        except Exception:
            pass
        self.run_status_var.set(i18n.t("rs_running", j=jid))
        self.job_progress.configure(mode="indeterminate")
        self.job_progress.start(12)
        self.center_tabs.select(self.compute_panel)
        self._refresh_explorer()
        self._refresh_job_monitor()
        self._refresh_guide()

        try:
            self.job_runner.start(spec)
        except Exception as exc:
            self._finish_job_ui(jid, "Failed")
            messagebox.showerror("Runner Error", str(exc))

    # ── Queue: run the queued jobs one after another ────────────────────────
    def run_queued_jobs(self) -> None:
        """Top-bar Queue button: list the queued jobs, ask once, then run them in the order they were added."""
        if self.job_runner.is_running():
            messagebox.showinfo("Job Runner", i18n.t("ui_already_running"))
            return
        queued = [j for j in self.jobs if j.get("status") == "Queued"]
        if not queued:
            messagebox.showinfo(i18n.t("rq_title"), i18n.t("rq_empty"))
            return
        lines = []
        for j in queued[:15]:
            sp = j.get("spec") or {}
            model = sp.get("model_name") or sp.get("model_family") or j.get("model", "")
            lines.append(f"• {j['id']}  ·  {model}  ·  {sp.get('structure_name') or Path(str(sp.get('structure_path') or '')).name}")
        if len(queued) > 15:
            lines.append(f"… +{len(queued) - 15}")
        if not messagebox.askyesno(i18n.t("rq_title"), i18n.t("rq_confirm", n=len(queued), jobs="\n".join(lines))):
            return
        # Licences are asked now, not halfway through an unattended queue.
        for j in queued:
            sp = j.get("spec") or {}
            if not self._confirm_license(str(sp.get("model_family", "")), str(sp.get("model_variant", ""))):
                self._skip_queued(j, i18n.t("rq_skip_license"))
        self._queue_run = True
        self._start_next_queued()

    def _skip_queued(self, job: dict[str, Any], reason: str) -> None:
        job["status"] = "Skipped"
        self._activity_items.append(f"{datetime.now().strftime('%d.%m %H:%M')} {job['id']} Skipped: {reason}")
        try:
            self.compute_panel.append_log(f"\n[SKIPPED] {job['id']}: {reason}\n")
        except Exception:
            pass

    def _start_next_queued(self) -> None:
        if not self._queue_run or self.job_runner.is_running():
            return
        for j in self.jobs:
            if j.get("status") != "Queued":
                continue
            sp = j.get("spec") or {}
            path = str(sp.get("structure_path") or "").strip()
            if not path or not Path(path).exists():
                self._skip_queued(j, i18n.t("rq_skip_structure"))
                continue
            self._start_job(j)
            return
        self._queue_run = False
        self.status_var.set(i18n.t("rq_finished"))
        self._refresh_explorer()
        self._refresh_overview_tab()
        self._refresh_job_monitor()

    def stop_active_compute_job(self) -> None:
        self._queue_run = False  # Stop also ends the queue; the jobs not started stay Queued
        self.job_runner.stop()
        self.run_status_var.set(i18n.t("rs_stopping"))

    def _finish_job_ui(self, job_id: str, final_status: str) -> None:
        self._active_job_id = None
        self._job_start_ts = None
        self.job_progress.stop()
        self.job_progress.configure(mode="determinate", value=(100 if final_status == "Completed" else 0))
        self.btn_run_top.configure(state="normal")
        self.btn_stop_top.configure(state="disabled")
        self.compute_panel.set_running(False)
        from ui.workbench.job_files import status_text
        self.run_status_var.set(i18n.t("rs_final", s=status_text(final_status), j=job_id))
        for j in self.jobs:
            if j["id"] == job_id:
                j["status"] = final_status
                j["progress"] = 100 if final_status == "Completed" else j.get("progress", 0)
                break
        self._refresh_explorer()
        self._refresh_overview_tab()
        self._refresh_job_monitor()
        self._refresh_guide()
        if final_status == "Stopped":
            self._queue_run = False
        elif self._queue_run:
            # a failed job does not stop the rest; the next one starts once this callback has returned
            self.root.after(300, self._start_next_queued)

    def _tick_job_timer(self) -> None:
        if self._active_job_id and self._job_start_ts is not None:
            sec = int(time.time() - self._job_start_ts)
            el_str = f"{sec // 3600:02d}:{(sec % 3600) // 60:02d}:{sec % 60:02d}"
            for j in self.jobs:
                if j["id"] == self._active_job_id:
                    j["elapsed"] = el_str
                    break
            self._refresh_job_monitor()
        self.root.after(500, self._tick_job_timer)

    def _poll_job_runner(self) -> None:
        try:
            while True:
                kind, payload = self.job_runner.msg_queue.get_nowait()
                if kind == "log":
                    self.compute_panel.append_log(str(payload))
                elif kind == "progress":
                    done, total = payload
                    self.compute_panel.set_progress(done, total)
                    for j in self.jobs:
                        if j["id"] == self._active_job_id:
                            j["progress"] = int(100 * done / max(1, total))
                            break
                elif kind == "download":            # stage 29: weights being downloaded before the job starts
                    done, total = payload
                    self.run_status_var.set(i18n.t("wt_job_downloading").format(
                        done=f"{done / 1e6:.1f}", total=(f" / {total / 1e6:.1f}" if total else ""),
                        pct=(f" ({100 * done / total:.0f}%)" if total else "")))
                    self._downloaded_in_job = done
                elif kind == "finished":
                    self._handle_job_finished(payload)
                elif kind == "stopped":
                    jid = str(payload.get("job_id", self._active_job_id or ""))
                    self.compute_panel.append_log(f"\n[STOPPED] {jid} terminated by user.\n")
                    self._finish_job_ui(jid, "Stopped")
                elif kind == "failed":
                    jid = str(payload.get("job_id", self._active_job_id or ""))
                    self.compute_panel.append_log(f"\n[FAILED] {jid}: {payload}\n")
                    self._finish_job_ui(jid, "Failed")
        except queue.Empty:
            pass
        self.root.after(120, self._poll_job_runner)

    def _handle_job_finished(self, data: dict[str, Any]) -> None:
        if str(data.get("workflow")) == "Workflow":
            self._handle_workflow_finished(data)
            return
        jid = str(data.get("job_id", self._active_job_id or "JOB"))
        wf = str(data.get("workflow", "EOS"))
        model = str(data.get("model_family", "MACE_MP"))
        dev = str(data.get("device", "cpu"))
        rid = self._next_result_id(wf)

        if wf == "EOS":
            res = EOSResult(
                rid,
                model_name=model,
                backend="mace_env",
                device=dev,
                bulk_modulus_gpa=float(data.get("bulk_modulus_gpa", 0.0)),
                v0_a3=float(data.get("v0_a3", 0.0)),
                e0_ev=float(data.get("e0_ev", 0.0)),
                conditions={"source_job": jid, "volumes": data.get("volumes", []), "energies": data.get("energies", [])},
            )
            self.results[rid] = res
        elif wf == "RDF":
            res = RDFResult(
                rid,
                model_name=model,
                backend="mace_env",
                device=dev,
                rmax_a=float(data.get("rmax_a", 0.0)),
                peak_position_a=float(data.get("peak_position_a", 0.0)),
                peak_height=float(data.get("peak_height", 0.0)),
                coordination_number=float(data.get("coordination_number", 0.0)),
                conditions={"source_job": jid, "r_vals": data.get("r_vals", []), "g_vals": data.get("g_vals", [])},
            )
            self.results[rid] = res
        elif wf in ("MD", "MSD"):
            res_md = MDResult(
                rid if wf == "MD" else f"{rid}_MD",
                model_name=model,
                backend="mace_env",
                device=dev,
                avg_temp_k=float(data.get("avg_temp_k", 0.0)),
                energy_drift_ev_per_atom=float(data.get("energy_drift_ev_per_atom", 0.0)),
                conditions={"source_job": jid, "times": data.get("times", []), "temps": data.get("temps", []), "epots": data.get("epots", [])},
            )
            res_msd = MSDResult(
                rid if wf == "MSD" else f"{rid}_MSD",
                model_name=model,
                backend="mace_env",
                device=dev,
                final_msd_a2=float(data.get("final_msd_a2", 0.0)),
                diffusion_coeff_cm2_s=float(data.get("diffusion_coeff_cm2_s", 0.0)),
                conditions={"source_job": jid, "times": data.get("times", []), "msds": data.get("msds", [])},
            )
            self.results[res_md.result_id] = res_md
            self.results[res_msd.result_id] = res_msd
            rid = res_md.result_id if wf == "MD" else res_msd.result_id
        else:
            # Optimization
            opt_file = str(data.get("output_file", ""))
            if opt_file and Path(opt_file).exists():
                self.load_structure(opt_file, show=not basics.unsaved(self))
            res = OptResult(
                rid,
                model_name=model,
                backend="mace_env",
                device=dev,
                final_energy_ev=float(data.get("final_energy_ev", 0.0)),
                volume_a3=float(data.get("volume_a3", 0.0) or 0.0),
                fmax_ev_a=float(data.get("fmax_ev_a", 0.0) or 0.0),
                conditions={
                    "source_job": jid,
                    "steps": data.get("steps", 0),
                    "space_group": data.get("space_group", "-"),
                    **({"space_group_tight": data["space_group_tight"]} if data.get("space_group_tight") else {}),
                    "delta_e_ev": data.get("delta_e_ev", 0.0),
                    "opt_steps": data.get("opt_steps", []),
                },
            )
            self.results[rid] = res

        self.selected_kind = "Result"
        self.selected_id = rid
        self.selected_result_id = rid
        self.comp_workspace.set_result_ids(list(self.results.keys()), self.compare_left_id, rid)
        self.compare_right_id = rid
        self.run_dual_comparison()
        self._activity_items.append(f"{datetime.now().strftime('%d.%m %H:%M')} {wf} Completed ({jid} -> {rid})")
        self._finish_job_ui(jid, "Completed")
        self._refresh_inspector_panel()
        self.status_var.set(i18n.t("sb_job_done", j=jid, r=rid))

    def _handle_workflow_finished(self, data: dict[str, Any]) -> None:
        """Register each finished step as a result and open the results window."""
        jid = str(data.get("job_id", self._active_job_id or "JOB"))
        # stage 26: a ready methods paragraph with versions, weight-file hash and settings, next to results.json
        try:
            from core.reports import methods_text
            spec = next((j.get("spec") for j in self.jobs if str(j.get("id")) == jid), None)
            methods_text.write(Path(str(data.get("output_dir") or self._run_dir(jid))), spec, jid)
        except Exception as exc:
            try:
                self.compute_panel.append_log(f"\n[WARN] methods.txt: {exc}\n")
            except Exception:
                pass
        # stage 35: a job with several structures gets one row per structure in screening.csv
        try:
            from core.reports import screening
            p = screening.write_for_results(data, Path(str(data.get("output_dir") or self._run_dir(jid))))
            if p is not None:
                self.compute_panel.append_log(f"\n[INFO] screening.csv: {p}\n")
        except Exception as exc:
            try:
                self.compute_panel.append_log(f"\n[WARN] screening.csv: {exc}\n")
            except Exception:
                pass
        # stage 29: the weight files this job read are on disk now, so the model can run offline
        try:
            from core.models import weights as _weights
            spec = next((j.get("spec") for j in self.jobs if str(j.get("id")) == jid), None) or {}
            _weights.record_from_results(str(spec.get("model_key") or ""), data)
        except Exception:
            pass
        model = f"{data.get('model_family', '')}/{data.get('model_variant', '')}"
        dev = str(data.get("device", "cpu"))
        last_rid = None
        for s in data.get("structures", []):
            for r in s.get("steps", []):
                if r.get("status") != "ok":
                    continue
                res = r.get("results") or {}
                sid = r.get("id")
                rid = self._next_result_id("Workflow")
                cond = {"source_job": jid, "structure": s.get("name"), "step": sid, "headline": r.get("headline", "")}
                try:
                    if sid in ("opt", "cell"):
                        tight = {"space_group_tight": res["space_group_tight"]} if res.get("space_group_tight") else {}
                        obj = OptResult(rid, kind="CELL" if sid == "cell" else "OPT", model_name=model, backend=sid, device=dev,
                                        final_energy_ev=float(res.get("final_energy_ev", 0.0)),
                                        volume_a3=float(res.get("volume_a3", 0.0) or 0.0), fmax_ev_a=float(res.get("fmax_ev_a", 0.0) or 0.0),
                                        conditions={**cond, "steps": res.get("steps", 0),
                                                    "space_group": res.get("space_group", "-"), **tight, "delta_e_ev": res.get("delta_e_ev", 0.0),
                                                    "opt_steps": res.get("opt_steps", [])})
                    elif sid == "eos":
                        obj = EOSResult(rid, model_name=model, backend="eos", device=dev,
                                        bulk_modulus_gpa=float(res.get("bulk_modulus_gpa", 0.0)), v0_a3=float(res.get("v0_a3", 0.0)),
                                        e0_ev=float(res.get("e0_ev", 0.0)),
                                        conditions={**cond, "volumes": res.get("volumes", []), "energies": res.get("energies", [])})
                    elif sid in ("nvt", "npt", "nve"):
                        ser = res.get("series") or {}
                        obj = MDResult(rid, model_name=model, backend=sid, device=dev,
                                       avg_temp_k=float(res.get("avg_temperature_k", 0.0)),
                                       energy_drift_ev_per_atom=float(res.get("energy_drift_ev_atom_ps", 0.0) or 0.0),
                                       conditions={**cond, "times": ser.get("time_fs", []), "temps": ser.get("temperature_k", []),
                                                   "epots": ser.get("epot_ev_atom", [])})
                        msd = res.get("msd") or {}
                        lags = msd.get("lag_fs", [])
                        if msd.get("per_molecule"):                             # a guest in a frame: its own curve, not the mean over all atoms
                            msd = max(msd["per_molecule"].values(), key=lambda v: float(v.get("D_cm2_s") or 0.0))
                        if msd.get("D_cm2_s") is not None:
                            self.results[f"{rid}_MSD"] = MSDResult(f"{rid}_MSD", model_name=model, backend=sid, device=dev,
                                                                   final_msd_a2=float((msd.get("msd_a2") or [0.0])[-1]),
                                                                   diffusion_coeff_cm2_s=float(msd["D_cm2_s"]),
                                                                   conditions={**cond, "times": lags, "msds": msd.get("msd_a2", [])})
                        rdf = res.get("rdf") or {}
                        if rdf.get("g_total"):
                            g, rr = rdf["g_total"], rdf["r_a"]
                            k = max(range(len(g)), key=lambda i: g[i])
                            self.results[f"{rid}_RDF"] = RDFResult(f"{rid}_RDF", model_name=model, backend=sid, device=dev,
                                                                   rmax_a=float(rdf.get("rmax_a", 0.0)), peak_position_a=float(rr[k]),
                                                                   peak_height=float(g[k]), coordination_number=0.0,
                                                                   conditions={**cond, "r_vals": rr, "g_vals": g})
                    else:
                        obj = GenericResult(rid, kind=str(sid).upper(), model_name=model, backend=str(sid), device=dev,
                                            headline=str(r.get("headline", "")), values=res, conditions=cond)
                    self.results[rid] = obj
                    last_rid = rid
                except Exception as exc:
                    self.compute_panel.append_log(f"[WARN] could not register result for {sid}: {exc}\n")
        final = None
        if data.get("structures"):
            final = data["structures"][0].get("final_structure")
        if final and Path(final).exists():
            try:
                self.load_structure(final, show=not basics.unsaved(self))      # not over a structure being edited
            except Exception:
                pass
        if last_rid:
            self.selected_kind = "Result"
            self.selected_id = last_rid
            self.selected_result_id = last_rid
            self.comp_workspace.set_result_ids(list(self.results.keys()), self.compare_left_id, last_rid)
        c = data.get("counts", {})
        self._activity_items.append(f"{datetime.now().strftime('%d.%m %H:%M')} Workflow {jid}: {c.get('ok', 0)} ok, {c.get('failed', 0)} failed")
        self._finish_job_ui(jid, "Completed" if c.get("ok", 0) and not c.get("failed", 0) else ("Failed" if not c.get("ok", 0) else "Completed"))
        self._refresh_inspector_panel()
        self.status_var.set(i18n.t("r_finished", ok=c.get("ok", 0), failed=c.get("failed", 0), skipped=c.get("skipped", 0)))
        self._last_workflow_result = data
        self._refresh_guide()
        self.open_workflow_results(data)

    def open_workflow_results(self, data: dict[str, Any] | None = None) -> None:
        data = data or self._last_workflow_result
        if not data:
            return
        try:
            win = WorkflowResultsWindow(self.root, data, on_load_structure=self.load_structure,
                                        on_send_md=self.send_trajectory_to_active_learning, on_paper_project=self._paper_project,
                                        on_analyse=self.open_analysis)
        except Exception as exc:
            messagebox.showerror(i18n.t("r_title"), str(exc))
            return
        # a child window like the file windows: it fills the work area (right of the explorer, above the jobs),
        # reaching down over the Jobs panel only when that area is too short to read the results in
        key = f"results:{data.get('output_dir') or id(win)}"
        old = self._popup_windows.get(key)
        if old is not None and old is not win:
            try:
                old.destroy()
            except tk.TclError:
                pass
        self._popup_windows[key] = win
        win.fill_area = self.child_windows.area
        win.protocol("WM_DELETE_WINDOW", lambda: (self._popup_windows.pop(key, None), win.close()))
        try:
            from ui import window_layout
            x, y, w, h = self.child_windows.area()
            wx, wy, ww, wh = self.child_windows._window_area()
            least = int(580 * max(1.0, float(self.root.tk.call("tk", "scaling")) / 1.3333))     # more on a screen at 125 %
            if h < least:
                h = min(least, wy + wh - y)
            n = len(self.child_windows.windows()) - 1
            from ui.workbench.child_windows import place
            place(win, window_layout.cascade(n + 1, (x, y, w, h), size=(w - 28 * min(n, 3), h - 28 * min(n, 3)))[-1])
        except Exception:
            pass

    def open_last_workflow_results(self) -> None:
        if self._last_workflow_result:
            self.open_workflow_results(self._last_workflow_result)
            return
        path = filedialog.askopenfilename(title=i18n.t("r_title"), filetypes=[("results.json", "results.json"), ("JSON", "*.json")])
        if path:
            try:
                self.open_workflow_results(load_results(path))
            except Exception as exc:
                messagebox.showerror(i18n.t("r_title"), str(exc))

    def _save_job_state(self) -> None:
        if getattr(self, "_job_state_ready", False):
            from ui.workbench import job_state
            job_state.save(self.project.project_dir, self.jobs)

    def _check_unfinished_jobs(self) -> None:
        """At start: jobs that were queued or cut off when the Workbench last closed. One question: resume now,
        keep them in the queue, or drop them."""
        from ui.workbench import job_state
        proj = self.project.project_dir
        try:
            pend = job_state.pending(proj, known={str(j.get("id")) for j in self.jobs})
            if not pend:
                return
            choice = job_state.ask(self.root, pend)
            if choice == "drop":
                job_state.clear(proj)
                return
            for j in pend:
                self.jobs.append(job_state.restore(j))
            self._refresh_explorer()
            if choice == "resume" and not self.job_runner.is_running():
                for j in self.jobs:
                    if j.get("status") == "Queued":
                        sp = j.get("spec") or {}
                        if not self._confirm_license(str(sp.get("model_family", "")), str(sp.get("model_variant", ""))):
                            self._skip_queued(j, i18n.t("rq_skip_license"))
                self._queue_run = True
                self._start_next_queued()
            else:
                self.status_var.set(i18n.t("rs_kept", n=len(pend)))
        finally:
            self._job_state_ready = True
            self._refresh_job_monitor()

    def _can_resume(self, job_id: str) -> bool:
        from ui.workbench import job_state
        job = next((j for j in self.jobs if str(j.get("id")) == job_id), None)
        return (job is not None and job.get("status") in ("Stopped", "Failed", "Interrupted")
                and job_state.resumable(self.project.project_dir, job_id))

    def _jobs_resume(self, job_id: str) -> None:
        """Right-click "Resume where it stopped": the same job, same id and folder, with the worker's resume on."""
        if not self._can_resume(job_id):
            return
        job = next(j for j in self.jobs if str(j.get("id")) == job_id)
        job["spec"] = dict(job.get("spec") or {}, resume=True)
        job["status"] = "Queued"
        if self.job_runner.is_running():
            self.status_var.set(i18n.t("rs_busy", j=job_id))
            self._refresh_job_monitor()
            return
        sp = job["spec"]
        if not self._confirm_license(str(sp.get("model_family", "")), str(sp.get("model_variant", ""))):
            return
        self._start_job(job)

    def _on_close(self) -> None:
        """Closing the window (its X, File > Exit, Ctrl+Q): asks about a structure edited and not saved and about running
        work. A job that runs is stopped (it can be resumed next time); the job list is kept."""
        if not basics.keep_edits(self):
            return
        if getattr(getattr(self, "al_workspace", None), "busy", False) and not messagebox.askyesno(
                i18n.t("rs_close_title"), i18n.t("ba_al_close"), parent=self.root, icon="warning", default="no"):
            return
        running = next((j for j in self.jobs if j.get("status") == "Running"), None)
        if running is not None and self.job_runner.is_running():
            if not messagebox.askyesno(i18n.t("rs_close_title"), i18n.t("rs_close_body", j=running["id"]), parent=self.root):
                return
            self._job_state_ready = True
            self._save_job_state()          # saved as running: the next start offers to resume it
            self._job_state_ready = False   # what the stop changes from here on is not saved over it
            try:
                self.job_runner.stop()
            except Exception:
                pass
        else:
            self._save_job_state()
        self._save_on_leave()
        try:
            self.claude_server.stop()
        except Exception:
            pass
        self.root.destroy()

    def _save_on_leave(self) -> None:
        """What is kept without a question when the window goes away: notes, project memory, the place of the window."""
        basics.save_notes(self)
        basics.remember_place(self)
        try:
            self._save_persisted_memory()
        except Exception:
            pass

    def _refresh_job_monitor(self) -> None:
        self._save_job_state()
        running = next((j for j in self.jobs if j["status"] == "Running"), None)
        queued_cnt = sum(1 for j in self.jobs if j["status"] == "Queued")
        # finished jobs of earlier sessions (job folders on disk) count too, as they are listed in the panel
        everything = self.all_jobs()
        failed_cnt = sum(1 for j in everything if str(j.get("status", "")).startswith("Failed"))
        done_cnt = sum(1 for j in everything if str(j.get("status", "")).startswith("Completed"))
        if running:
            txt = (
                f"🟢 Running: {running['id']} ({running.get('elapsed', '00:00:00')})   |   "
                f"🟡 Queued: {queued_cnt}   |   ✅ Completed: {done_cnt}   |   🔴 Failed: {failed_cnt}"
            )
        else:
            txt = f"⚪ Idle   |   🟡 Queued: {queued_cnt}   |   ✅ Completed: {done_cnt}   |   🔴 Failed: {failed_cnt}"
        self.job_monitor_var.set(txt)  # kept for callers that read it
        self._fill_jobs_panel()
        try:
            T = self._T
            self._jm_title.configure(text=i18n.t("jm_title"))
            self._jm_texts["run"].configure(text=(i18n.t("jm_running", j=running['id'], t=running.get('elapsed', '00:00:00'))
                                                  if running else i18n.t("jm_idle")))
            self._jm_dots["run"].configure(foreground=(T["accent"] if running else T["muted"]))
            self._jm_texts["queued"].configure(text=i18n.t("jm_queued", n=queued_cnt))
            self._jm_dots["queued"].configure(foreground=T["muted"])
            self._jm_texts["done"].configure(text=i18n.t("jm_done", n=done_cnt))
            self._jm_dots["done"].configure(foreground=(T["ok"] if done_cnt else T["muted"]))
            self._jm_texts["failed"].configure(text=i18n.t("jm_failed", n=failed_cnt))
            self._jm_dots["failed"].configure(foreground=(T["err"] if failed_cnt else T["muted"]))
        except Exception:
            pass

    # ── Comparison & 3D Compatibility Helpers ────────────────────────────────

    def _on_compare_requested(self, left_id: str, right_id: str) -> dict[str, object]:
        self.compare_left_id = left_id
        self.compare_right_id = right_id
        return self.run_dual_comparison()

    def run_dual_comparison(self) -> dict[str, object]:
        l_id = self.compare_left_id
        r_id = self.compare_right_id
        if l_id not in self.results or r_id not in self.results:
            return {"kind_match": False}
        l_res = self.results[l_id]
        r_res = self.results[r_id]
        comp = self.comparison.compare(l_res, r_res)
        self.last_comparison = comp
        self.comp_workspace.update_comparison(l_res, r_res, comp)
        self._refresh_overview_tab()
        return comp

    def apply_comparison_scenario(self, scenario_name: str) -> dict[str, object]:
        presets = {
            "EOS_001 vs EOS_002": ("EOS_001", "EOS_002"),
            "MACE vs SevenNet": ("EOS_001", "EOS_002"),
            "RDF_001 vs RDF_002": ("RDF_001", "RDF_002"),
        }
        self.compare_left_id, self.compare_right_id = presets.get(scenario_name, ("EOS_001", "EOS_002"))
        self.comp_workspace.set_result_ids(list(self.results.keys()), self.compare_left_id, self.compare_right_id)
        return self.run_dual_comparison()

    def build_comparison_summary_card(
        self, label_a: str = "EOS_001", val_a: float = 202.6, label_b: str = "EOS_002", val_b: float = 208.8, unit: str = "GPa"
    ) -> dict[str, object]:
        diff = round(val_b - val_a, 3)
        rel_pct = round(((val_b - val_a) / abs(val_a)) * 100.0, 2) if val_a else 0.0
        return {
            "Title": f"{label_a} vs {label_b}",
            label_a: f"{val_a} {unit}",
            label_b: f"{val_b} {unit}",
            "Difference": f"{diff:+} {unit}",
            "Relative Difference": f"{rel_pct:+}%",
        }

    def rotate_3d(self) -> None:
        self.viewer_3d.rotate_step(30.0)
        self.rotation_deg = self.viewer_3d.yaw_deg

    def toggle_viewer_flag(self, key: str) -> None:
        self.viewer_3d.toggle_flag(key)
        self.viewer_flags = dict(self.viewer_3d.flags)

    def render_3d_visualization_canvas(self, _canvas=None) -> None:
        self.viewer_3d.redraw()

    def step_running_job(self) -> None:
        pass

    def set_v1_1_run_state(self, running: bool) -> str:
        if running:
            self.run_active_compute_job()
        else:
            self.stop_active_compute_job()
        return self.run_status_var.get()

    def apply_clean_workbench_ergonomics(self) -> None:
        pass

    def refresh_v1_ready_widgets(self) -> None:
        self.viewer_3d.redraw()
        self.comp_workspace.redraw()

    def apply_v1_rc_live_bindings(self) -> None:
        pass

    def render_sprint_memory_panels(self) -> None:
        self._refresh_overview_tab()

    # ── Project, File, Knowledge, Export Actions ─────────────────────────────

    def _startup_project(self, project_dir) -> Project:
        """The project to open: the one asked for, else the last used one, else the newest one there is. On the very first
        start there is none: the user is asked for a name ("Later" gives a neutral one)."""
        candidates = []
        if project_dir:
            candidates.append(Path(project_dir))
        try:
            last = json.loads((self.state_dir / "last_project.json").read_text(encoding="utf-8")).get("path")
            if last:
                candidates.append(Path(last))
        except (OSError, ValueError, AttributeError):
            pass
        for c in candidates:
            pj = load_project(c)
            if pj is not None:
                return pj
        location = self.studio_root / "projects"
        for old in list_projects(location):              # projects are there but the last one is not known: the newest
            pj = load_project(old["path"])
            if pj is not None:
                return pj
        name = i18n.t("first_project_name")
        if self._ask_first_project:                      # the very first start: the user names the project
            texts = {**self._dialog_texts("new"), "title": i18n.t("ui_first_title"), "cancel": i18n.t("ui_first_later")}
            res = ask_new_project(self.root, texts, location, safe_folder_name)
            if res:
                name, location = res
        default_proj = Project(name=name, location=location, owner=current_user_name())
        default_proj.initialize()
        return default_proj

    def _remember_project(self, folder) -> None:
        try:
            (self.state_dir / "last_project.json").write_text(json.dumps({"path": str(folder)}), encoding="utf-8")
        except OSError:
            pass

    def _on_callback_error(self, exc_type, exc, tb) -> None:
        """An error in a button handler used to vanish silently; log it and show one box at a time."""
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            with open(Path.home() / ".mlip_workbench_error.log", "a", encoding="utf-8") as fh:
                fh.write(datetime.now().isoformat(timespec="seconds") + "\n" + text + "\n")
        except Exception:
            pass
        now = time.time()
        if now - getattr(self, "_last_error_box", 0.0) < 3.0:
            return
        self._last_error_box = now
        try:
            from gui.update_dialog import ErrorDialog

            ErrorDialog(self.root, i18n.get_language(), i18n.t("ui_err_body", msg=str(exc)), text, "MLIP Workbench")
        except Exception:
            try:
                messagebox.showerror(i18n.t("ui_err_title"), i18n.t("ui_err_body", msg=str(exc)))
            except Exception:
                pass

    def _dialog_texts(self, kind: str) -> dict[str, str]:
        keys = {
            "new": {"title": "ui_newproj_title", "name": "ui_np_name", "where": "ui_np_where", "change": "ui_np_change",
                    "create": "ui_np_create", "cancel": "ui_np_cancel", "empty": "ui_np_empty", "exists": "ui_np_exists"},
            "open": {"title": "ui_op_title", "where": "ui_op_where", "hint": "ui_op_hint", "open": "ui_op_open",
                     "other": "ui_op_other", "cancel": "ui_np_cancel", "none": "ui_op_none", "notproj": "ui_op_notproj"},
        }[kind]
        return {k: i18n.t(v) for k, v in keys.items()}

    def _can_leave_project(self) -> bool:
        """Switching project closes this window and opens it again, so a running job blocks it and loaded content is confirmed."""
        title = i18n.t("ui_newproj_title")
        if self._active_job_id or getattr(getattr(self, "al_workspace", None), "busy", False):
            messagebox.showinfo(title, i18n.t("ui_switch_busy"))
            return False
        if not basics.keep_edits(self):
            return False
        if self.structures or self.jobs or self.results:
            return messagebox.askyesno(title, i18n.t("ui_switch_confirm"))
        return True

    def _switch_project(self, folder) -> None:
        folder = Path(folder)
        if load_project(folder) is None:
            messagebox.showerror(i18n.t("ui_newproj_title"), i18n.t("ui_op_notproj"))
            return
        self._save_on_leave()
        self._remember_project(folder)
        self.root._next_project = str(folder)
        self.root.destroy()

    def create_new_project(self) -> None:
        if not self._can_leave_project():
            return
        location = self.studio_root / "projects"
        res = ask_new_project(self.root, self._dialog_texts("new"), location, safe_folder_name)
        if not res:
            return
        name, parent = res
        proj = Project(name=name, location=parent, owner=self.workspace.active_user)
        try:
            proj.initialize()
        except OSError as exc:
            messagebox.showerror(i18n.t("ui_err_title"), str(exc))
            return
        self._switch_project(proj.project_dir)

    def open_project(self) -> None:
        if not self._can_leave_project():
            return
        location = self.studio_root / "projects"
        here = Path(self.project.project_dir)
        items = [d for d in list_projects(location) if Path(d["path"]) != here]
        path = ask_open_project(self.root, self._dialog_texts("open"), location, items,
                                lambda f: Path(f) if load_project(f) is not None else None)
        if path:
            self._switch_project(path)

    def browse_structure(self) -> str:
        if not basics.keep_edits(self):
            return ""
        path_str = filedialog.askopenfilename(
            filetypes=[("Atomic Structures", "*.cif *.xyz *.extxyz *.poscar *.vasp *.pdb *.xsd *.car"), ("All", "*.*")]
        )
        if path_str:
            self.load_structure(path_str)
        return path_str

    def load_structure(self, path_str: str, show: bool = True) -> dict[str, object]:
        """``show=False``: only onto the list, the structure in the 3D view stays (it is being edited)."""
        if show:
            basics.keep_edits(self, cancel=False)
        p = Path(path_str)
        sid = p.stem
        atoms = None
        if ase_read is not None and p.exists():
            atoms = ase_read(str(p))
            vol = float(atoms.get_volume()) if atoms.cell.volume > 0 else 0.0
            formula = atoms.get_chemical_formula()
            n_atoms = len(atoms)
            mass_g = sum(atoms.get_masses()) / 6.02214076e23
            density = (mass_g / (vol * 1e-24)) if vol > 0 else 0.0
            cell_lens = [round(float(x), 3) for x in atoms.cell.lengths()] if vol > 0 else [0.0, 0.0, 0.0]
            info: dict[str, object] = {
                "file": p.name,
                "path": str(p),
                "formula": formula,
                "atoms": n_atoms,
                "elements": ", ".join(sorted(set(atoms.get_chemical_symbols()))),
                "volume_a3": round(vol, 3),
                "density_gcm3": round(density, 3),
                "cell_lengths_a": cell_lens,
            }
            self.loaded_atoms[sid] = atoms
            if show:
                self.viewer_3d.set_atoms(atoms, name=sid)
        else:
            info = {"file": p.name, "path": str(p)}
            if self._demo:
                info.update({"formula": "O8Ti4", "atoms": 12, "volume_a3": 141.615, "density_gcm3": 3.89})

        self.structures[sid] = info
        self.recent.add_item("structures", {"name": sid, "path": str(p)}, limit=10)
        if show:
            self.active_structure_id = sid
            self.selected_kind, self.selected_id = "Structure", sid
            self.compute_panel.set_structure(sid, str(p))
        self._activity_items.append(f"{datetime.now().strftime('%d.%m %H:%M')} Structure Loaded ({sid})")
        self._refresh_explorer()
        self._refresh_overview_tab()
        self._refresh_inspector_panel()
        self.status_var.set(i18n.t("sb_loaded", f=p.name, fo=info.get('formula', ''), n=info.get('atoms', '?')))
        if atoms is not None:                                          # a measured file may hold half-filled sites, no hydrogen...
            from core.structure.online import check_structure
            notes = [i18n.t(k, **kw) for k, kw in check_structure(atoms)]
            if notes:
                info["warning"] = " ".join(notes)
                self.status_var.set("⚠ " + info["warning"])
                self._refresh_inspector_panel()
        self._refresh_guide()
        return info

    def _save_edited_structure(self, atoms, stem: str):
        """The 3D editor's result as a NEW file in the project's Structures folder (<name>_editN.cif), loaded as
        the active structure. The original file is never overwritten."""
        from core.structure.editor import save_new
        path = save_new(atoms, Path(self.project.project_dir) / "Structures", stem or "structure")
        was, self._keeping = getattr(self, "_keeping", False), True      # the changes are in the file now: nothing to ask
        try:
            self.load_structure(str(path))
        finally:
            self._keeping = was
        self._activity_items.append(f"{datetime.now().strftime('%d.%m %H:%M')} Edited structure saved ({path.name})")
        return path

    def load_sample_structure(self) -> dict[str, object]:
        """Writes the 12-atom anatase sample into the project's Structures folder (kept if already there) and loads it."""
        from core.sample_structure import write_sample

        return self.load_structure(str(write_sample(Path(self.project.project_dir) / "Structures")))

    # ------------------------------------------------------------------ guide for new users
    def _refresh_guide(self) -> None:
        """Never lets the guide break the window."""
        try:
            if getattr(self, "guide_panel", None) is not None and self.guide_panel.winfo_exists():
                self.guide_panel.refresh()
        except Exception:
            pass

    def show_guide(self) -> None:
        """Help > Show Guide: the whole box, also when it was collapsed to one line (it looked as if nothing happened)."""
        self.set_guide_visible(True)
        self.guide_panel.set_collapsed(False)

    def set_guide_visible(self, visible: bool) -> None:
        save_guide_visible(self.state_dir, visible)
        self._panel_vars["guide"].set(bool(visible))
        if visible:
            self.guide_panel.grid()
            self._refresh_guide()
        else:
            self.guide_panel.grid_remove()

    def open_analysis(self, path: str = ""):
        """Bonds, coordination, g(r), hydrogen bonds, diffusion, defects... with ready sets for common topics (stage 48)."""
        from ui.workbench.analysis_window import AnalysisWindow
        old = self._popup_windows.get("analysis")
        if old is not None and old.winfo_exists():
            old.lift()
            if path:
                old.set_file(path)
            return old
        structure = ""
        if self.active_structure_id in self.structures:
            structure = str(self.structures[self.active_structure_id].get("path") or "")
        win = AnalysisWindow(self.root, self.project.project_dir, path or structure, app=self)
        self._popup_windows["analysis"] = win
        return win

    def open_xrd(self, structure: str = ""):
        """Powder pattern of a structure, an experimental pattern on top, matched peaks (stage 31)."""
        from ui.workbench.xrd_window import XRDWindow
        old = self._popup_windows.get("xrd")
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        if not structure and self.active_structure_id in self.structures:
            structure = str(self.structures[self.active_structure_id].get("path") or "")
        win = XRDWindow(self.root, self.project.project_dir, structure, app=self)
        self._popup_windows["xrd"] = win
        return win

    def open_pores(self, structure: str = ""):
        """Largest cavity, pore-limiting diameter, void fraction, surface area, pore sizes (stage 32)."""
        from ui.workbench.pores_window import PoresWindow
        old = self._popup_windows.get("pores")
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        if not structure and self.active_structure_id in self.structures:
            structure = str(self.structures[self.active_structure_id].get("path") or "")
        win = PoresWindow(self.root, self.project.project_dir, structure, app=self)
        self._popup_windows["pores"] = win
        return win

    def open_screening(self):
        """Many structures through the current setup, one CSV (stage 35)."""
        from ui.workbench.screening_window import ScreeningWindow
        old = self._popup_windows.get("screening")
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        win = ScreeningWindow(self.root, self.project.project_dir, app=self)
        self._popup_windows["screening"] = win
        return win

    def open_builder(self, structure: str = ""):
        """Slabs with every termination and point defects in a supercell (stage 34)."""
        from ui.workbench.builder_window import BuilderWindow
        old = self._popup_windows.get("builder")
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        if not structure and self.active_structure_id in self.structures:
            structure = str(self.structures[self.active_structure_id].get("path") or "")
        win = BuilderWindow(self.root, self.project.project_dir, structure, app=self)
        self._popup_windows["builder"] = win
        return win

    def open_interface(self, structure: str = ""):
        """Two surfaces joined on a common cell: a film on a substrate or a periodic stack (stage 71)."""
        from ui.workbench.interface_window import InterfaceWindow
        old = self._popup_windows.get("interface")
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        if not structure and self.active_structure_id in self.structures:
            structure = str(self.structures[self.active_structure_id].get("path") or "")
        win = InterfaceWindow(self.root, self.project.project_dir, structure, app=self)
        self._popup_windows["interface"] = win
        return win

    def open_fill(self, structure: str = ""):
        """Molecules in the free space of the loaded structure: a start for a relaxation or an MD (stage 63)."""
        from ui.workbench.fill_window import FillWindow
        old = self._popup_windows.get("fill")
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        if not structure and self.active_structure_id in self.structures:
            structure = str(self.structures[self.active_structure_id].get("path") or "")
        win = FillWindow(self.root, self.project.project_dir, structure, app=self)
        self._popup_windows["fill"] = win
        return win

    def open_crystal(self):
        """A new crystal from its space group, cell and the atoms of the asymmetric unit."""
        from ui.workbench.crystal_window import CrystalWindow
        old = self._popup_windows.get("crystal")
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        win = CrystalWindow(self.root, self.project.project_dir, app=self)
        self._popup_windows["crystal"] = win
        return win

    def open_molecule(self):
        """Draw a molecule or type its SMILES; into an empty box, onto a loaded surface or into a crystal's void (stage 49)."""
        from ui.workbench.molecule_window import MoleculeWindow
        old = self._popup_windows.get("molecule")
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        win = MoleculeWindow(self.root, self.project.project_dir, app=self)
        self._popup_windows["molecule"] = win
        return win

    def open_online(self):
        """Search the Crystallography Open Database or the Materials Project and load a structure (stage 49)."""
        from ui.workbench.online_window import OnlineWindow
        old = self._popup_windows.get("online")
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        win = OnlineWindow(self.root, self.project.project_dir, app=self)
        self._popup_windows["online"] = win
        return win

    def open_mp_refs(self):
        """Structures of competing phases from the Materials Project for the hull step (stage 33, optional)."""
        from ui.workbench.mp_refs_window import MPRefsWindow
        old = self._popup_windows.get("mp_refs")
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        els = ()
        try:
            path = str(self.structures[self.active_structure_id].get("path") or "")
            if path:
                from ase.io import read
                els = tuple(read(path).get_chemical_symbols())
        except Exception:
            pass
        win = MPRefsWindow(self.root, self.project.project_dir, els, app=self)
        self._popup_windows["mp_refs"] = win
        return win

    def open_weights_window(self):
        """Which models run without the internet; download the others ahead of time (stage 29)."""
        from ui.workbench.weights_window import WeightsWindow
        old = self._popup_windows.get("weights")
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        win = WeightsWindow(self.root, app=self)
        self._popup_windows["weights"] = win
        return win

    def open_voice_window(self):
        """Tools > Voice Commands: off / Vosk / Whisper, the model download and the list of commands (stage 40)."""
        from ui.workbench.voice import VoiceWindow
        old = self._popup_windows.get("voice")
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        win = VoiceWindow(self.root, app=self)
        self._popup_windows["voice"] = win
        return win

    def open_claude_link(self):
        """Tools > Claude Desktop Link: the local link for Claude desktop's MCP server (stage 42b)."""
        from ui.workbench.claude_link import ClaudeLinkWindow
        old = self._popup_windows.get("claude_link")
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        win = ClaudeLinkWindow(self.root, app=self)
        self._popup_windows["claude_link"] = win
        return win

    def _sync_voice_button(self) -> None:
        """The ◉ Listen button is on the top bar only while a recogniser is chosen (so the bar stays short)."""
        from core.voice import models as _vm
        btn, bar = getattr(self, "btn_voice", None), getattr(self, "top_flow", None)
        if btn is None or bar is None:
            return
        on = _vm.load_settings()["engine"] != "off"
        present = any(w is btn for w, _g in bar.items)
        if on and not present:
            # just before the job runner's status, after ⏭ Queue
            idx = next((i for i, (w, _g) in enumerate(bar.items) if w is getattr(self, "btn_queue_top", None)), len(bar.items) - 1)
            bar.items.insert(idx + 1, (btn, 8))
            bar.relayout()
        elif not on and present:
            bar.items = [(w, g) for w, g in bar.items if w is not btn]
            btn.place_forget()
            bar.relayout()
        btn.configure(text=i18n.t("vc_listen"))

    def open_reference_compare(self, ref_path: str = ""):
        """One reference (VASP / Quantum ESPRESSO / any structure) against several models' results, in one report."""
        from ui.workbench.reference_compare_dialog import ReferenceCompareDialog
        old = self._popup_windows.get("refcompare")
        if old is not None and old.winfo_exists():
            old.lift()
            return old
        win = ReferenceCompareDialog(self.root, self.project.project_dir, ref_path, app=self)
        self._popup_windows["refcompare"] = win
        return win

    def open_geometry_compare(self) -> None:
        """Reference structure (for example the client's VASP result) vs the MLIP result: cell, RMSD, bonds."""
        from ui.workbench.geometry_compare_dialog import GeometryCompareDialog

        test = ""
        try:
            test = str(self.structures.get(self.active_structure_id, {}).get("path", "") or "")
        except Exception:
            pass
        out_dir = None
        try:
            out_dir = Path(self.project.project_dir) / "Reports"
        except Exception:
            pass
        GeometryCompareDialog(self.root, test_path=test, out_dir=out_dir)

    def open_kmc(self) -> None:
        """Kinetic Monte Carlo from NEB barriers: diffusion coefficient, site occupation, Arrhenius fit."""
        from ui.workbench.kmc_dialog import KMCDialog

        out_dir = None
        try:
            out_dir = Path(self.project.project_dir) / "Reports"
        except Exception:
            pass
        KMCDialog(self.root, out_dir=out_dir)

    def open_paper_path(self) -> None:
        from ui.start_window import show_paper_path

        show_paper_path(self.root)

    def _add_knowledge_from_panel(self, ktype: str, text: str) -> None:
        entry = f"[{ktype}] {text}"
        if entry not in self._knowledge_entries:
            self._knowledge_entries.append(entry)
        self.right_panel.set_knowledge_entries(self._knowledge_entries)
        self._save_persisted_memory()
        self._activity_items.append(f"{datetime.now().strftime('%d.%m %H:%M')} Knowledge [{ktype}] Added")
        self._refresh_activity_feed()
        self._run_workbench_search()

    def _build_ai_context_summary(self) -> str:
        s = self.structures.get(self.active_structure_id, {})
        insp = self.right_panel.inspector_text.get("1.0", "end").strip()
        return (
            f"Project: {self.project.name}\n"
            f"Active Structure: {self.active_structure_id} ({s.get('formula', '')}, N={s.get('atoms', '')})\n"
            f"Inspector Snapshot:\n{insp[:1800]}"
        )

    def analyze_selected_with_ai(self) -> str:
        rid = self.selected_result_id
        note = f"[AI Context Analysis -> {rid}] Project={self.project.name}"
        self.last_ai_note = note
        return note

    def interpret_lines(self) -> list[str]:
        """Offline checks of this project's finished calculations (no network, works with the AI off)."""
        from services.ai import interpret
        runs = interpret.load_runs(self.project.project_dir / "Runs")
        return interpret.interpret(runs, i18n.get_language())

    def interpret_selected_result(self) -> str:
        """Interpret Result: the offline checks in their own window; "Ask the AI too..." only when an AI is set up,
        and then through the window that shows exactly what will be sent."""
        from ui.inspector.ai_dialogs import InterpretWindow
        rid = self.selected_result_id
        lines = self.interpret_lines()
        note = f"[Finding] [Interpret Result -> {rid}] " + " | ".join(lines[1:4] or lines)
        self.last_ai_note = note

        def to_notes(_lines) -> None:
            if note not in self._knowledge_entries:
                self._knowledge_entries.append(note)
                self.right_panel.set_knowledge_entries(self._knowledge_entries)
                self._save_persisted_memory()
            self.show_right(self.right_panel.tab_knowledge, ask=True)

        def ask_ai(ls) -> None:
            self.show_right(self.right_panel.tab_ai, ask=True)
            ctx = self._build_ai_context_summary() + "\n\nOffline checks:\n" + "\n".join(ls)
            self.right_panel.ask_ai("Interpret these MLIP results. What is reliable, what needs a DFT check, and what "
                                    "should I run next?", context=ctx)

        self.interpret_window = InterpretWindow(self.root, lines, on_ask=ask_ai, on_note=to_notes)
        return note

    def open_ai_settings(self):
        return self.right_panel.open_ai_settings()

    def _selected_family_variant(self) -> tuple[str, str]:
        try:
            m = self.compute_panel.model
            return str(m.family), str(m.variant)
        except Exception:
            return str(self.active_model_id), ""

    def _selected_variant_license_lines(self, family: str) -> list[str]:
        fam, var = self._selected_family_variant()
        if fam != family:
            return []
        lic = variant_license(fam, var)
        lines = [
            f"Selected  : {fam} / {var}",
            f"  Dataset : {variant_dataset(fam, var)}",
            f"  License : {lic.name}",
            f"  Lisans  : {lic.summary_tr}",
        ]
        if lic.requires_acceptance:
            state = "accepted" if self.license_hub.is_accepted(lic.key) else "NOT accepted yet"
            lines.append(f"  Status  : {state} ({lic.url})")
        return lines

    def _confirm_license(self, family: str, variant: str) -> bool:
        """Ask the user to accept a restricted licence. Returns True if allowed to run."""
        lic = variant_license(family, variant)
        if not lic.requires_acceptance or self.license_hub.is_accepted(lic.key):
            return True
        ok = messagebox.askyesno(
            "Lisans onayı / Licence acceptance",
            f"{family} / {variant}\n\n"
            f"Lisans: {lic.name}\n{lic.url}\n\n"
            f"{lic.summary_tr}\n\n{lic.summary_en}\n\n"
            "Bu lisansın koşullarını okudum ve kabul ediyorum.\n"
            "I have read and accept the terms of this licence.",
            icon="warning",
            default="no",
        )
        if ok:
            self.license_hub.accept_license(lic.key)
            self.status_var.set(i18n.t("sb_lic_ok", l=lic.name))
        else:
            self.status_var.set(i18n.t("sb_lic_no", l=lic.name))
        return bool(ok)

    def check_model_license(self) -> tuple[bool, str]:
        fam, var = self._selected_family_variant()
        lic = variant_license(fam, var)
        if lic.requires_acceptance and not self.license_hub.is_accepted(lic.key):
            ok = self._confirm_license(fam, var)
            msg = f"{fam}/{var}: {lic.name} ({'accepted' if ok else 'not accepted'})"
        else:
            ok = True
            note = "accepted" if lic.requires_acceptance else "commercial use allowed"
            msg = f"{fam}/{var}: {lic.name} ({note})"
            messagebox.showinfo(
                "Model lisansı / Model licence",
                f"{fam} / {var}\n\nLisans: {lic.name}\n{lic.url}\n\n{lic.summary_tr}\n\n{lic.summary_en}",
            )
        self.status_var.set(f"License [{fam}/{var}]: {msg}")
        return ok, msg

    def _seed_default_notebook(self) -> None:
        sample = f"Project Notes - {self.project.name}\n"
        if self._demo:
            sample += "Model Comparison: MACE_MP vs SevenNet\nLinked Results: EOS_001, EOS_002, RDF_001\n"
        try:                                             # the notes written before (they were never read back, and Save wrote over them)
            sample = self._notes_file().read_text(encoding="utf-8").strip() or sample
        except (OSError, UnicodeDecodeError):
            pass
        self.right_panel.notebook_text.delete("1.0", "end")
        self.right_panel.notebook_text.insert("1.0", sample)
        self._notes_saved = self._notes_now()

    def _notes_file(self) -> Path:
        return Path(self.project.project_dir) / "Notes" / "project_notebook.md"

    def _notes_now(self) -> str:
        return self.right_panel.notebook_text.get("1.0", "end").strip()

    def notes_changed(self) -> bool:
        return self._notes_now() != getattr(self, "_notes_saved", "")

    def save_notebook_note(self) -> Path:
        notes_dir = self.project.project_dir / "Notes"
        notes_dir.mkdir(parents=True, exist_ok=True)
        out = notes_dir / "project_notebook.md"
        content = self.right_panel.notebook_text.get("1.0", "end").strip()
        out.write_text(content, encoding="utf-8")
        self._notes_saved = content
        self.status_var.set(i18n.t("sb_note_saved", p=out))
        return out

    def copy_inspector_to_clipboard(self) -> str:
        txt = format_for_clipboard(
            self.project.name,
            {
                "inspector": self.right_panel.inspector_text.get("1.0", "end").strip(),
                "knowledge": "\n".join(self._knowledge_entries[:10]),
            },
        )
        self.root.clipboard_clear()
        self.root.clipboard_append(txt)
        self.status_var.set(i18n.t("sb_copied"))
        return txt

    def generate_project_report_pdf(self) -> Path:
        import json as _json
        from datetime import datetime as _dt

        reports_dir = self.project.project_dir / "Reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        base_name = f"{self.project.name.replace(' ', '_')}_Report"
        fmt_widget = getattr(self, "print_format_var", None)
        chosen_fmt = fmt_widget.get() if fmt_widget is not None else "PDF"

        sections = [
            ("Project & Structure", f"Project: {self.project.name}\nStructure: {self.active_structure_id}"),
            ("Active Inspector", self.right_panel.inspector_text.get("1.0", "end").strip()),
            ("Knowledge Entries", "\n".join(self._knowledge_entries)),
            ("Scientific Notebook", self.right_panel.notebook_text.get("1.0", "end").strip()),
        ]
        title = f"MLIP Workbench Report - {self.project.name}"

        if chosen_fmt == "LaTeX":
            out_path = reports_dir / f"{base_name}.tex"
            def _tex_esc(s: str) -> str:
                return (
                    s.replace("\\", "\\textbackslash{}")
                    .replace("&", "\\&")
                    .replace("%", "\\%")
                    .replace("$", "\\$")
                    .replace("#", "\\#")
                    .replace("_", "\\_")
                    .replace("{", "\\{")
                    .replace("}", "\\}")
                    .replace("~", "\\textasciitilde{}")
                    .replace("^", "\\textasciicircum{}")
                )
            tex_parts = [
                "\\documentclass[11pt,a4paper]{article}",
                "\\usepackage[utf8]{inputenc}",
                "\\usepackage[margin=1in]{geometry}",
                "\\usepackage{verbatim}",
                f"\\title{{{_tex_esc(title)}}}",
                "\\date{\\today}",
                "\\begin{document}",
                "\\maketitle",
            ]
            for sec_title, sec_body in sections:
                tex_parts.append(f"\\section{{{_tex_esc(sec_title)}}}")
                tex_parts.append("\\begin{verbatim}")
                tex_parts.append(sec_body or "(empty)")
                tex_parts.append("\\end{verbatim}")
            tex_parts.append("\\end{document}")
            out_path.write_text("\n".join(tex_parts) + "\n", encoding="utf-8")
        elif chosen_fmt == "Markdown":
            out_path = reports_dir / f"{base_name}.md"
            md_parts = [f"# {title}", ""]
            for sec_title, sec_body in sections:
                md_parts.append(f"## {sec_title}")
                md_parts.append("")
                md_parts.append(sec_body or "_(empty)_")
                md_parts.append("")
            out_path.write_text("\n".join(md_parts), encoding="utf-8")
        elif chosen_fmt == "JSON":
            out_path = reports_dir / f"{base_name}.json"
            payload = {
                "title": title,
                "generated_at": _dt.now().isoformat(),
                "project": self.project.name,
                "active_structure_id": self.active_structure_id,
                "sections": [{"title": k, "content": v} for k, v in sections],
            }
            out_path.write_text(_json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        else:
            out_path = reports_dir / f"{base_name}.pdf"
            export_report_pdf(out_path, title, sections)

        self.last_pdf_path = str(out_path)
        opened_msg = ""
        try:
            from core.platform_utils import open_path as _open_path

            if _open_path(out_path):
                opened_msg = " (Opened)"
        except Exception as _open_exc:
            opened_msg = f" (Open skipped: {_open_exc})"
        self.status_var.set(i18n.t("sb_printed", f=chosen_fmt, p=out_path, o=opened_msg))
        return out_path

    def sync_to_obsidian(self, vault_dir: str | None = None) -> dict[str, object]:
        import os as _os

        target_dir = vault_dir or _os.environ.get("OBSIDIAN_VAULT_DIR") or str(self.project.project_dir / "Exports")
        body = (
            f"# {self.project.name}\n\n"
            f"## Inspector\n{self.right_panel.inspector_text.get('1.0', 'end').strip()}\n\n"
            f"## Knowledge\n" + "\n".join(f"- {e}" for e in self._knowledge_entries) + "\n\n"
            f"## Notebook\n{self.right_panel.notebook_text.get('1.0', 'end').strip()}\n"
        )
        res = self.connectors.sync_obsidian_note(self.project.name, body, vault_dir=target_dir)
        self.status_var.set(i18n.t("sb_md_export", p=res.get('path', res)))
        return res

    # ── Popups (Settings / Plots / Help / About) ─────────────────────────────

    def _focus_or_create_popup(self, key: str, title: str, geometry: str) -> tuple[tk.Toplevel, bool]:
        existing = self._popup_windows.get(key)
        if existing is not None and existing.winfo_exists():
            existing.deiconify()
            existing.lift()
            existing.focus_force()
            return existing, False
        win = tk.Toplevel(self.root)
        win.title(i18n.translate_text(title))
        win.geometry(geometry)
        win.bind("<Escape>", lambda _e: win.destroy())
        # Translate the popup's literal labels once it is built.
        win.after(50, lambda: win.winfo_exists() and i18n.get_language() == "tr" and i18n.retranslate_widget_tree(win))
        win.protocol("WM_DELETE_WINDOW", lambda: (self._popup_windows.pop(key, None), win.destroy()))
        self._popup_windows[key] = win

        try:
            import tkinter as _tk
            summary_lines = (
                "Active Structure: TiO2_Anatase_12atom (I41/amd, 12 atoms: O8Ti4)\n"
                "Completed Jobs: JOB_OPT_001, JOB_EOS_001, JOB_RDF_001\n"
                "Key Results: EOS_001 (B0=207.47 GPa, V0=140.64 Å³) | EOS_002 (B0=209.87 GPa, V0=139.79 Å³) | RDF_001 (r=3.82 Å)\n"
                "Knowledge Chain: Finding (FND_001) & Issue (ISS_001) -> Decision (DEC_001) -> Report_001"
            )
            def _walk_tk(n):
                if n is None or not getattr(n, "winfo_exists", lambda: False)():
                    return
                yield n
                for c in n.winfo_children():
                    yield from _walk_tk(c)
            for w in _walk_tk(win):
                if isinstance(w, _tk.Text) and w.winfo_exists():
                    cur_s = str(w.get("1.0", "end") or "").strip()
                    if self._demo and len(cur_s) < 25 and "Dry-Run:" not in cur_s:
                        w.configure(state="normal")
                        w.delete("1.0", "end")
                        w.insert("1.0", summary_lines)
        except Exception:
            pass


        try:
            import tkinter as _tk
            from tkinter import ttk as _ttk

            def _walk_btns(n):
                if n is None or not getattr(n, "winfo_exists", lambda: False)():
                    return
                yield n
                for c in n.winfo_children():
                    yield from _walk_btns(c)

            for w in _walk_btns(win):
                if isinstance(w, (_tk.Button, _ttk.Button)) and w.winfo_exists():
                    btxt = str(w.cget("text") or "").strip()
                    if "Run Simulation Now" in btxt:
                        w.configure(command=self.v1_1_run_simulation_now_with_log)
                    elif btxt.startswith("Queue Job"):
                        w.configure(command=self.v1_1_queue_job_with_log)
            self._v1_1_find_dark_log_widget()
        except Exception:
            pass


        try:
            self._v1_1_attach_comparison_overlay_bar(win)
        except Exception:
            pass


        try:
            import tkinter as _tk
            from tkinter import ttk as _ttk

            def _walk_fp(n):
                if n is None or not getattr(n, "winfo_exists", lambda: False)():
                    return
                yield n
                for c in n.winfo_children():
                    yield from _walk_fp(c)

            for w in _walk_fp(win):
                # 1. Widen narrow middle column in Project Overview grid/pack containers
                if isinstance(w, (_tk.Frame, _ttk.Frame, _tk.LabelFrame, _ttk.Labelframe)) and w.winfo_exists():
                    try:
                        mgr = w.winfo_manager()
                        if mgr == "grid":
                            info = w.grid_info()
                            col_idx = int(info.get("column", -1))
                            parent = w.master
                            if col_idx == 1 and parent is not None:
                                parent.grid_columnconfigure(1, weight=3, minsize=150)
                                w.grid_configure(sticky="nsew", padx=6)

                    except Exception:
                        pass

                # 2. Compact long comparison summary labels to prevent right-edge clipping
                if isinstance(w, (_tk.Label, _ttk.Label)) and w.winfo_exists():
                    ltxt = str(w.cget("text") or "")
                    if "ΔB0=" in ltxt or "ΔV0=" in ltxt or "ΔE0=" in ltxt:
                        short_l = (
                            ltxt.replace("ΔB0=", "ΔB0=")
                            .replace("ΔV0=", "ΔV0=")
                            .replace("ΔE0=", "ΔE0=")
                        )
                        w.configure(text=short_l)
        except Exception:
            pass


        try:
            import tkinter as _tk
            from tkinter import ttk as _ttk

            def _walk_mc(n):
                if n is None or not getattr(n, "winfo_exists", lambda: False)():
                    return
                yield n
                for c in n.winfo_children():
                    yield from _walk_mc(c)

            for w in _walk_mc(win):
                if isinstance(w, (_tk.Label, _ttk.Label)) and w.winfo_exists():
                    txt = str(w.cget("text") or "")
                    if "TiO2_Anatase_12atom" in txt and ("JOB_EOS_001" in txt or "FND_001" in txt or "produces" in txt):
                        try:
                            w.configure(wraplength=340, justify="left")
                        except Exception:
                            pass
        except Exception:
            pass


        try:
            if hasattr(self, "_ov_kg_txt") and self._ov_kg_txt.winfo_exists():
                self._ov_kg_txt.configure(font=fnt("Segoe UI", 9), wrap="word")
                if self._ov_kg_txt.master is not None and self._ov_kg_txt.master.master is not None:
                    mb = self._ov_kg_txt.master.master
                    mb.columnconfigure(0, weight=1, minsize=170)
                    mb.columnconfigure(1, weight=3, minsize=290)
                    mb.columnconfigure(2, weight=2, minsize=210)
        except Exception:
            pass


        try:
            self.v1_1_fill_inspector_bottom_boxes(getattr(self, "root", None))
            if getattr(self, "root", None) is not None and self.root.winfo_exists():
                self.root.after(150, lambda: self.v1_1_fill_inspector_bottom_boxes(getattr(self, "root", None)))
                self.root.bind("<<NotebookTabChanged>>", lambda _e: self.root.after(80, lambda: self.v1_1_fill_inspector_bottom_boxes(getattr(self, "root", None))), add="+")
        except Exception:
            pass


        try:
            self.v1_1_force_fill_inspector_text()
            if getattr(self, "root", None) is not None and self.root.winfo_exists():
                for delay_ms in (120, 400):
                    self.root.after(delay_ms, self.v1_1_force_fill_inspector_text)
        except Exception:
            pass

        return win, True

    def open_simulation_settings_window(self) -> None:
        win, created = self._focus_or_create_popup("settings", "Simulation & Workspace Settings", "480x370")
        if not created:
            return
        frm = ttk.Frame(win, padding=14)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text="Language:").grid(row=0, column=0, sticky="w", pady=6)
        names = {"tr": "Türkçe", "en": "English"}
        shown = tk.StringVar(master=win, value=names.get(self.lang_var.get(), "English"))
        lang = ttk.Combobox(frm, textvariable=shown, values=list(names.values()), state="readonly", width=20)
        lang.grid(row=0, column=1, sticky="w", pady=6)
        lang.bind("<<ComboboxSelected>>", lambda _e: self.lang_var.set(next(k for k, v in names.items() if v == shown.get())))
        ttk.Label(frm, text="Active CUDA:").grid(row=2, column=0, sticky="w", pady=6)
        ttk.Label(frm, text="Available" if HAS_CUDA else "Not available (using CPU)").grid(row=2, column=1, sticky="w", pady=6)

        tr = i18n.get_language() == "tr"
        labels = {"dark": "Koyu" if tr else "Dark Mode", "system": "Sistem" if tr else "System",
                  "light": "A\u00e7\u0131k" if tr else "Light Mode"}
        self.theme_var = tk.StringVar(master=self.root, value=labels[_theme.get_mode()])

        def _apply_theme_mode(*_args) -> None:
            self.set_theme(_theme.mode_from_label(self.theme_var.get()))

        ttk.Label(frm, text="Theme:").grid(row=3, column=0, sticky="w", pady=6)
        _theme_cb = ttk.Combobox(
            frm,
            textvariable=self.theme_var,
            values=[labels["dark"], labels["system"], labels["light"]],
            state="readonly",
            width=20,
        )
        _theme_cb.grid(row=3, column=1, sticky="w", pady=6)
        _theme_cb.bind("<<ComboboxSelected>>", _apply_theme_mode)
        ttk.Label(frm, text="AI Assistant:").grid(row=4, column=0, sticky="w", pady=6)
        ttk.Button(frm, text="AI Settings...", command=self.open_ai_settings).grid(row=4, column=1, sticky="w", pady=6)
        ttk.Button(frm, text="Close", command=win.destroy).grid(row=5, column=1, sticky="e", pady=(18, 0))
        win.geometry("")                                # as large as its few rows need; filling the screen with them makes no sense
        win.resizable(False, False)
        win.transient(self.root)

        def small() -> None:
            """Windows opened it over the whole screen on one computer: back to its own size."""
            if win.winfo_exists() and win.state() == "zoomed":
                win.state("normal")
                win.geometry("")
        for ms in (30, 300):
            win.after(ms, small)

    def set_theme(self, mode: str) -> None:
        """Light / dark / system for this window and its open child windows; stored for all windows."""
        old = dict(self._T)
        _theme.set_mode(mode)
        self._theme_choice.set(_theme.get_mode())                # the tick in the Theme menu, also after a voice command
        new = _theme.palette()
        self._T.update(new)
        self._apply_ttk_theme()
        _theme.recolor_tree(self.root, new, old=old)
        for p_ in (self.v_paned, self.main_paned):              # the dividers have a colour of their own
            p_.configure(bg=new["sash"])
        for s_ in (self.left_strip, self.right_strip):
            s_.retint()
        try:
            from ui.workbench import ui_kit as _kit
            _kit.refresh_palette()
            self._tint_tree()
            self.jobs_panel.tint(new)
            self.compute_panel.wf_tree.tag_configure("auto", foreground=_kit.C["blue"])
        except Exception:
            pass
        try:
            self.guide_panel.refresh()
            self.al_workspace.follow_theme()
        except Exception:
            pass
        try:
            self.viewer_3d.redraw()          # the 3D view takes its background and text colours from the theme
        except Exception:
            pass
        self._sync_menubar()
        _theme.update_titlebars(self.root)
        help_win = self._popup_windows.get("help")
        if help_win is not None and getattr(help_win, "_help_ctl", None) is not None:
            try:
                help_win._help_ctl.style_texts()
            except Exception:
                pass
        if hasattr(self, "status_var"):
            self.status_var.set(f"Theme: {_theme.get_mode()} ({_theme.effective()})")

    def open_plots_window(self, kind: str = "EOS") -> None:
        self.center_tabs.select(self.comp_workspace)
        self.status_var.set(i18n.t("sb_compare", k=kind))

    def _project_label(self) -> str:
        """Short name for the top bar: the project folder's name, middle-shortened when long."""
        name = Path(self.project.project_dir).name or str(self.project.name)
        name = name.strip().strip("/\\") or name      # a folder name, never a path: no leading slash
        return name if len(name) <= 30 else name[:16] + "…" + name[-12:]

    def _on_center_tab_changed(self, _event=None) -> None:
        try:
            if self.center_tabs.select() == str(self.al_workspace):
                self.al_workspace.ensure()
        except Exception:
            pass

    def open_al_workspace(self, project=None) -> None:
        """The one place for Active Learning: the "Active Learning Workspace" tab (step 4 of the strip, Tools → Active
        Learning Studio, Window → Active Learning Workspace). With ``project`` that Active Learning project is opened."""
        self.center_tabs.select(self.al_workspace)
        self.al_workspace.ensure()
        if project:
            self.al_workspace.open_project(project)
        try:
            self.status_var.set(i18n.t("alw_opened"))
        except Exception:
            pass

    def open_al_cascade(self) -> None:
        """Window → Active Learning Cascade: the Active Learning workspace tab plus its Pool, Models, Uncertainty and
        Selection views as child windows, cascaded over the Workbench."""
        self.child_windows.open_al_cascade()

    def open_active_learning_program(self) -> None:
        """Starts MLIP Active Learning Studio (separate program, same installation and model environments)."""
        from core.platform_utils import open_active_learning
        try:
            open_active_learning()
        except Exception as exc:
            messagebox.showerror("MLIP Active Learning Studio", f"{exc}", parent=self.root)

    def open_physics_campus(self):
        """The physics laboratories moved to Physics Campus (stage 52): a small window that says so and opens its page."""
        from ui.physics_campus import show_physics_campus
        return show_physics_campus(self.root)

    def send_to_active_learning(self) -> None:
        """Puts the structures loaded in this window into an Active Learning pool (new or existing project) and offers to open it."""
        if not self.loaded_atoms:
            messagebox.showinfo(i18n.t("ui_al_title"), i18n.t("ui_al_none"), parent=self.root)
            return
        self._send_to_al(dict(self.loaded_atoms), str(getattr(self.project, "name", "") or "Workbench"))

    def send_trajectory_to_active_learning(self, path: str) -> bool:
        """Takes evenly spaced frames from an MD trajectory and puts them into an Active Learning pool.
        Returns True when the frames were added to a project."""
        title = i18n.t("ui_al_title")
        try:
            from tkinter import simpledialog
            from active_learning.bridge import trajectory_frames
            n = simpledialog.askinteger(title, i18n.t("r_send_md_n"), initialvalue=20, minvalue=1, maxvalue=200, parent=self.root)
            if not n:
                return False
            frames = trajectory_frames(path, max_frames=n)
        except Exception as exc:
            messagebox.showerror(title, f"{exc}", parent=self.root)
            return False
        ok = self._send_to_al(frames, str(getattr(self.project, "name", "") or "Workbench") + " MD")
        self._refresh_guide()
        return ok

    def _paper_project(self, parent=None) -> str | None:
        """The Active Learning project whose paper package gets Workbench results; the last choice is offered again."""
        from active_learning.project import default_projects_root, list_projects as al_list, resolve_project_folder
        title = i18n.t("r_add_paper")
        last = getattr(self, "_paper_al_project", None)
        if last and resolve_project_folder(last) is not None:
            if messagebox.askyesno(title, i18n.t("r_add_paper_same", p=str(last)), parent=parent or self.root):
                return str(last)
        root = default_projects_root()
        path = ask_open_project(parent or self.root, self._dialog_texts("open"), root, al_list(root), lambda f: resolve_project_folder(f))
        if not path:
            return None
        folder = resolve_project_folder(path)
        self._paper_al_project = str(folder) if folder is not None else None
        return self._paper_al_project

    def _ask_al_target(self, n: int, title: str) -> str | None:
        """Small window with two clear buttons. Returns "new", "existing" or None."""
        win = tk.Toplevel(self.root)
        win.title(title)
        win.transient(self.root)
        win.resizable(False, False)
        ttk.Label(win, text=i18n.t("ui_al_choose", n=n), wraplength=380, justify="left").pack(padx=16, pady=(14, 10))
        result: list[str | None] = [None]

        def pick(v: str | None) -> None:
            result[0] = v
            win.destroy()

        row = ttk.Frame(win)
        row.pack(padx=16, pady=(0, 14))
        ttk.Button(row, text=i18n.t("ui_al_btn_new"), command=lambda: pick("new")).pack(side="left", padx=4)
        ttk.Button(row, text=i18n.t("ui_al_btn_existing"), command=lambda: pick("existing")).pack(side="left", padx=4)
        ttk.Button(row, text=i18n.t("ui_al_btn_cancel"), command=lambda: pick(None)).pack(side="left", padx=4)
        win.protocol("WM_DELETE_WINDOW", lambda: pick(None))
        win.update_idletasks()
        try:
            win.grab_set()
        except tk.TclError:
            pass
        self.root.wait_window(win)
        return result[0]

    def _send_to_al(self, structures: dict, name: str) -> bool:
        """Returns True when the structures were added to an Active Learning project."""
        title = i18n.t("ui_al_title")
        try:
            from active_learning.bridge import existing_project_for, send_structures
            from active_learning.project import default_projects_root, list_projects as al_list, resolve_project_folder
            choice = self._ask_al_target(len(structures), title)
            if choice is None:
                return False
            if choice == "new":
                same = existing_project_for(name)
                if same is not None:
                    # a project with this name exists: never an error, ask whether to add to it
                    if not messagebox.askyesno(title, i18n.t("ui_al_exists", name=name, p=str(same)), parent=self.root):
                        return False
                    res = send_structures(structures, project=same)
                else:
                    res = send_structures(structures, new_name=name)
            else:
                root = default_projects_root()
                path = ask_open_project(self.root, self._dialog_texts("open"), root, al_list(root),
                                        lambda f: resolve_project_folder(f))
                if not path:
                    return False
                res = send_structures(structures, project=path)
        except Exception as exc:
            messagebox.showerror(title, f"{exc}", parent=self.root)
            return False
        msg = i18n.t("ui_al_done", a=len(res["added"]), d=res["duplicates"], r=len(res["rejected"]), p=res["folder"])
        if res.get("rejected_details"):
            from active_learning.pool import rejection_lines
            lang = "tr" if i18n.get_language() == "tr" else "en"
            msg = "\n".join(rejection_lines(res["rejected_details"], lang)) + "\n\n" + msg
        if messagebox.askyesno(title, msg, parent=self.root):
            try:
                self.open_al_workspace(project=res["folder"])
            except Exception as exc:
                messagebox.showerror(title, f"{exc}", parent=self.root)
        return True

    def open_help_window(self, tab: str | None = None, check_updates: bool = False) -> None:
        """Help window: guide, physics & maths, installation, FAQ, licences, about / updates."""
        win, created = self._focus_or_create_popup("help", "MLIP Workbench — Help", "1060x740")
        if created:
            from gui.help_window import populate_help

            win._help_ctl = populate_help(win, tab=tab, check_updates=check_updates)  # type: ignore[attr-defined]
            return
        ctl = getattr(win, "_help_ctl", None)
        if ctl is not None:
            ctl.show(tab or "guide", check_updates)

    def _open_about_dialog(self) -> None:
        self.open_help_window("about")

    def _startup_update_check(self) -> None:
        """Only in a window the launcher opened (not in tests): ask once whether to look for updates at start-up; when
        allowed, look in the background and open the update window only if there is something new (plan stage 9)."""
        if not getattr(self.root, "_mlip_startup_checks", False):
            return
        try:
            from gui.update_dialog import startup_check

            startup_check(self.root, i18n.get_language, "wb", can_quit=lambda: not self._active_job_id, status=self.status_var.set)
        except Exception:
            pass

    def open_update_window(self) -> None:
        """Help > Check for Updates: the update window looks itself (a release, or GitHub's branch for a git copy)."""
        from gui.update_dialog import UpdateDialog

        UpdateDialog(self.root, i18n.get_language(), restart="wb", can_quit=lambda: not self._active_job_id)

    def open_report_window(self, error_text: str = "", where: str = "") -> None:
        """Help > Report a Problem: a report to read, edit, copy or put into a GitHub issue form (nothing is sent)."""
        from gui.update_dialog import ReportDialog
        from services.error_report import tail

        ReportDialog(self.root, i18n.get_language(), error_text, where or "MLIP Workbench",
                     tail(Path.home() / ".mlip_workbench_error.log", 40))

    # ── Persisted Memory & Research Intelligence Compatibility API ───────────

    def _memory_json_path(self) -> Path:
        return self.project.project_dir / "workbench_memory.json"

    def _load_persisted_memory(self) -> None:
        p = self._memory_json_path()
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self._knowledge_entries = list(data.get("knowledge_entries", self._knowledge_entries))
                    self._knowledge_relations = list(data.get("knowledge_relations", self._knowledge_relations))
                    self._validation_statuses = dict(data.get("validation_statuses", self._validation_statuses))
                    self._issue_statuses = dict(data.get("issue_statuses", self._issue_statuses))
                    self._literature_refs = dict(data.get("literature_refs", self._literature_refs))
            except Exception:
                pass
        if not self._demo:
            _seed = (
                "[Finding] FND_001: TiO2 Anatase bulk modulus B0 ~202.6 GPa aligns with DFT/PBE benchmark.",
                "[Decision] DEC_001: MACE_MP selected as reference potential for EOS & MD.",
            )
            self._knowledge_entries = [e for e in self._knowledge_entries if e not in _seed]
        if self._demo and not self._knowledge_entries:
            self._knowledge_entries = [
                "[Finding] FND_001: TiO2 Anatase bulk modulus B0 ~202.6 GPa aligns with DFT/PBE benchmark.",
                "[Decision] DEC_001: MACE_MP selected as reference potential for EOS & MD.",
            ]
        self.right_panel.set_knowledge_entries(self._knowledge_entries)

    def _save_persisted_memory(self) -> None:
        try:
            self.save_research_state(str(self._memory_json_path()))
        except Exception:
            pass

    def save_research_state(self, filepath: str = "project_memory.json") -> bool:
        try:
            Path(filepath).write_text(
                json.dumps(
                    {
                        "knowledge_entries": self._knowledge_entries,
                        "knowledge_relations": self._knowledge_relations,
                        "validation_statuses": self._validation_statuses,
                        "issue_statuses": self._issue_statuses,
                        "literature_refs": self._literature_refs,
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            return True
        except Exception:
            return False

    def load_research_state(self, filepath: str = "project_memory.json") -> bool:
        p = Path(filepath)
        if not p.exists():
            return False
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self._knowledge_entries = list(data.get("knowledge_entries", self._knowledge_entries))
                self._knowledge_relations = list(data.get("knowledge_relations", self._knowledge_relations))
                self._validation_statuses = dict(data.get("validation_statuses", self._validation_statuses))
                self._issue_statuses = dict(data.get("issue_statuses", self._issue_statuses))
                self._literature_refs = dict(data.get("literature_refs", self._literature_refs))
                self.right_panel.set_knowledge_entries(self._knowledge_entries)
                return True
        except Exception:
            pass
        return False

    def get_project_overview_cards(self) -> dict[str, int]:
        return {
            "Structures": max(1 if self._demo else 0, len(self.structures) or len(self.project_memory.structures)),
            "Jobs": len(self.jobs),
            "Results": len(self.results),
            "Reports": max(1 if self._demo else 0, len(self.project_memory.reports)),
        }

    def get_structure_inspector_fields(self, structure_name: str = "TiO2_Anatase_12atom") -> dict[str, object]:
        rec = self.project_memory.structures.get(structure_name)
        if not rec:
            return {}
        return {
            "Formula": rec.formula,
            "Atoms": rec.atoms,
            "Volume": f"{rec.volume_a3:.3f} A^3",
            "Density": f"{rec.density_g_cm3:.2f} g/cm^3",
            "Space Group": rec.space_group,
            "Created Date": rec.created_date,
            "Last Modified": rec.last_modified,
            "Source File": rec.source_file,
        }

    def get_job_inspector_fields(self, job_id: str = "JOB_OPT_001") -> dict[str, object]:
        rec = self.project_memory.jobs.get(job_id)
        if not rec:
            return {}
        return {
            "Job Type": rec.job_type,
            "Structure": rec.structure_name,
            "Model": rec.model_name,
            "Started": rec.started,
            "Finished": rec.finished,
            "Duration": rec.duration,
            "Status": rec.status,
            "Output Files": ", ".join(rec.output_files),
        }

    def get_report_inspector_fields(self, report_id: str = "Report_001") -> dict[str, object]:
        rec = self.project_memory.reports.get(report_id)
        if not rec:
            return {}
        return {
            "Report ID": rec.report_id,
            "Title": rec.title,
            "Created Date": rec.created_date,
            "Included Results": ", ".join(rec.included_results),
            "PDF Path": rec.pdf_path,
            "Summary": rec.summary,
        }

    def get_timeline_flow(self) -> list[dict[str, str]]:
        return [
            {
                "event_id": ev.event_id,
                "date_label": ev.date_label,
                "stage": ev.stage,
                "detail": ev.detail,
                "related_id": ev.related_id,
            }
            for ev in self.project_memory.timeline
        ]

    def register_report_object(
        self, title: str, pdf_path: str, included_results: list[str] | None = None, summary: str = ""
    ) -> ReportRecord:
        return self.project_memory.add_report(title=title, pdf_path=pdf_path, included_results=included_results, summary=summary)

    def add_log_entry(
        self, date_str: str, summary: str, params: dict[str, object] | None = None, status: str = "", next_step: str = ""
    ) -> ResearchLogEntry:
        if not hasattr(self, "research_logs"):
            self.research_logs = []
        idx = len(self.research_logs) + 1
        entry = ResearchLogEntry(f"LOG_{idx:03d}", date_str, summary, params=dict(params or {}), status=status, next_step=next_step)
        self.research_logs.append(entry)
        self.right_panel.notebook_text.delete("1.0", "end")
        self.right_panel.notebook_text.insert("1.0", "\n".join(x.format_block() for x in self.research_logs))
        return entry

    def open_related_object(self, token: str) -> dict[str, str]:
        tok = (token or "").strip().strip(".,:;()[]")
        if tok in self.results:
            self.selected_kind, self.selected_id, self.selected_result_id = "Result", tok, tok
            self._refresh_inspector_panel()
            self.show_right(self.right_panel.tab_inspector, ask=True)
            return {"status": "ok", "kind": "result", "id": tok}
        if tok in self.models:
            self.selected_kind, self.selected_id, self.active_model_id = "Model", tok, tok
            self._refresh_inspector_panel()
            self.show_right(self.right_panel.tab_inspector, ask=True)
            return {"status": "ok", "kind": "model", "id": tok}
        if any(j["id"] == tok for j in self.jobs):
            self.selected_kind, self.selected_id = "Job", tok
            self._refresh_inspector_panel()
            self.show_right(self.right_panel.tab_inspector, ask=True)
            return {"status": "ok", "kind": "job", "id": tok}
        if "REPORT" in tok.upper():
            self.selected_kind, self.selected_id = "Report", tok
            self._refresh_inspector_panel()
            self.show_right(self.right_panel.tab_inspector, ask=True)
            return {"status": "ok", "kind": "report", "id": tok}
        if tok in ("FND_001", "ISS_001", "DEC_001", "NEXT_001"):
            self.show_right(self.right_panel.tab_knowledge, ask=True)
            return {"status": "ok", "kind": "knowledge", "id": tok}
        return {"status": "missing", "kind": "unknown", "id": tok}

    def run_unified_global_search(self, query: str = "") -> dict[str, list[str]]:
        q = (query or "").strip().lower()
        res_m = [rid for rid in self.results if not q or q in rid.lower() or q in "bulk modulus" or q in "rdf"]
        k_m = [e for e in self._knowledge_entries if not q or q in e.lower()]
        rep_m = [r for r in (list(self.project_memory.reports.keys()) or (["Report_001"] if self._demo else [])) if not q or q in r.lower()]
        return {"Results": res_m, "Knowledge": k_m, "Reports": rep_m}

    def select_v1_1_knowledge_node(self, node_id: str) -> str:
        self.show_right(self.right_panel.tab_knowledge, ask=True)
        return f"Knowledge Node: {node_id}"

    def set_validation_status(self, item_key: str, status: str) -> dict[str, str]:
        self._validation_statuses[item_key] = status
        return {"item": item_key, "validation_status": status}

    def get_validation_status(self, item_key: str) -> str:
        return self._validation_statuses.get(item_key, "Draft")

    def add_knowledge_relation(self, source_id: str, relation_type: str, target_id: str) -> dict[str, str]:
        rel = {"source_id": source_id, "relation_type": relation_type, "target_id": target_id}
        if rel not in self._knowledge_relations:
            self._knowledge_relations.append(rel)
        return rel

    def get_knowledge_relations(self, item_id: str = "") -> list[dict[str, str]]:
        if not item_id:
            return list(self._knowledge_relations)
        k = item_id.lower()
        return [r for r in self._knowledge_relations if k in r["source_id"].lower() or k in r["target_id"].lower()]

    def set_issue_status(self, issue_label: str, status: str) -> dict[str, str]:
        self._issue_statuses[issue_label] = status
        return {"issue": issue_label, "status": status}

    def get_project_health_summary(self) -> dict[str, object]:
        done = sum(1 for j in self.jobs if j["status"] == "Completed")
        failed = sum(1 for j in self.jobs if j["status"] == "Failed")
        tot = done + failed
        rate = round((done / tot) * 100.0, 1) if tot else 100.0
        return {"completed_jobs": done, "failed_jobs": failed, "success_rate": f"{rate:.1f}%"}

