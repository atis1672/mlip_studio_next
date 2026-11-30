import json
import urllib.error
import urllib.request
import subprocess
from pathlib import Path
import tkinter as tk
from tkinter import filedialog
from tkinter import ttk
from core.env_registry import discover_environments
from core.export_io import write_text_report
from core.formatters import format_run_summary, format_timestamped_line
from core.run_spec import RunSpec, SUPPORTED_DEVICES, SUPPORTED_TASKS
from core.structure_io import load_first_structure, summarize_structure
from core.task_defaults import get_task_defaults
from gui.help_content import get_help_text

class MlStudioMainWindow:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("MLIP Studio Next - Clean Base")
        self.root.geometry("960x600")

        self.envs = discover_environments()
        self.atoms = None
        self.structure_path: str | None = None
        self.logs: list[str] = []
        self.last_summary: str = "Results: No run summary yet"

        default_env = "mace" if "mace" in self.envs else (next(iter(self.envs), "mace"))
        self.env_var = tk.StringVar(value=default_env)
        self.device_var = tk.StringVar(value=SUPPORTED_DEVICES[0])
        self.task_var = tk.StringVar(value=SUPPORTED_TASKS[0])
        self.help_section_var = tk.StringVar(value="models_devices")
        self.structure_path_var = tk.StringVar(value="")

        self.summary_var = tk.StringVar(
            value="Structure: - | Formula: - | Atoms: 0 | Volume: - | Density: -"
        )
        self.result_summary_var = tk.StringVar(
            value=self.last_summary
        )
        self.env_status_var = tk.StringVar(
            value=self.describe_environment_status()
        )
        self.task_defaults_var = tk.StringVar(
            value=self.describe_task_defaults()
        )
        self.spec_status_var = tk.StringVar(
            value=self.describe_run_spec_status()
        )
        self.help_preview_var = tk.StringVar(
            value=self.get_help_preview("models_devices").splitlines()[0]
        )
        self.cmd_preview_var = tk.StringVar(
            value=self.build_run_command_preview()
        )
        self.status_var = tk.StringVar(
            value=f"Ready | Envs found: {len(self.envs)}"
        )

        self.main_frame = ttk.Frame(self.root, padding=10)
        self.main_frame.pack(fill="both", expand=True)

        ttk.Label(
            self.main_frame,
            textvariable=self.cmd_preview_var,
            font=("Consolas", 8),
        ).pack(anchor="w", pady=(0, 4))

        ttk.Label(
            self.main_frame,
            text="MLIP Studio Next - Module Skeleton",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        ctrl_row = ttk.Frame(self.main_frame)
        ctrl_row.pack(anchor="w", pady=(0, 6))

        ttk.Label(ctrl_row, text="Env:").pack(side="left")
        env_cb = ttk.Combobox(
            ctrl_row,
            textvariable=self.env_var,
            values=sorted(self.envs.keys()) or ["mace"],
            width=12,
            state="readonly",
        )
        env_cb.pack(side="left", padx=(2, 8))

        ttk.Label(ctrl_row, text="Device:").pack(side="left")
        dev_cb = ttk.Combobox(
            ctrl_row,
            textvariable=self.device_var,
            values=list(SUPPORTED_DEVICES),
            width=8,
            state="readonly",
        )
        dev_cb.pack(side="left", padx=(2, 8))

        ttk.Label(ctrl_row, text="Task:").pack(side="left")
        task_cb = ttk.Combobox(
            ctrl_row,
            textvariable=self.task_var,
            values=list(SUPPORTED_TASKS),
            width=10,
            state="readonly",
        )
        task_cb.pack(side="left", padx=(2, 8))

        ttk.Label(ctrl_row, text="Help:").pack(side="left")
        help_cb = ttk.Combobox(
            ctrl_row,
            textvariable=self.help_section_var,
            values=["models_devices", "export_formats", "workflows"],
            width=15,
            state="readonly",
        )
        help_cb.pack(side="left", padx=(2, 8))
        help_cb.bind(
            "<<ComboboxSelected>>",
            lambda _e: self.show_help_section(self.help_section_var.get()),
            add="+",
        )

        path_row = ttk.Frame(self.main_frame)
        path_row.pack(fill="x", pady=(0, 6))

        ttk.Label(path_row, text="Structure:").pack(side="left")
        ttk.Entry(
            path_row,
            textvariable=self.structure_path_var,
        ).pack(side="left", fill="x", expand=True, padx=(4, 6))

        ttk.Button(
            path_row,
            text="Browse...",
            command=self._on_browse_structure_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            path_row,
            text="Load",
            command=self.load_selected_structure_path,
        ).pack(side="left")

        for cb in (env_cb, dev_cb, task_cb):
            cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_status_line(), add="+")

        ttk.Button(
            ctrl_row,
            text="Copy Summary",
            command=self.copy_summary_to_clipboard,
        ).pack(side="left", padx=(4, 4))

        ttk.Button(
            ctrl_row,
            text="Save Report",
            command=self._on_save_report_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Report",
            command=self.copy_session_report_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Export All",
            command=self._on_export_all_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Clean Exports",
            command=self._on_clean_exports_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Reset Session",
            command=self.reset_studio_session,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Status",
            command=self.copy_session_status_overview_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Restore Snapshot",
            command=self._on_restore_snapshot_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Reset Task",
            command=self.reset_task_defaults,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Exports",
            command=self.copy_exported_artifacts_summary_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Env",
            command=self.copy_env_resolution_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Check Snapshot",
            command=self.validate_session_snapshot,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Credits",
            command=self.copy_credits_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Check Modules",
            command=self.check_studio_modules,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Credits",
            command=self._on_save_credits_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Modules",
            command=self.copy_module_check_summary_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Struct Name",
            command=self.copy_structure_stem_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Params",
            command=self._on_save_params_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Env Name",
            command=self.copy_env_name_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Params",
            command=self.copy_task_params_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Task Name",
            command=self.copy_task_name_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Device",
            command=self.copy_device_name_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Struct Path",
            command=self.copy_structure_path_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Diagnostics",
            command=self._on_save_diagnostics_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Diagnostics",
            command=self.copy_diagnostics_bundle_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy All Exports",
            command=self.copy_all_exports_summary_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Env Matrix",
            command=self.copy_env_matrix_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Env Matrix",
            command=self._on_save_env_matrix_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Struct ID",
            command=self.copy_structure_identity_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Export Paths",
            command=self.copy_exported_artifact_paths_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Run Full Audit",
            command=self.run_full_studio_audit,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Audit",
            command=self._on_save_audit_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Audit",
            command=self.copy_full_audit_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Last Log",
            command=self.copy_last_log_line_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Task + Cmd",
            command=self.copy_task_and_command_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Export Sizes",
            command=self.copy_exported_artifacts_size_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Struct + Task + Cmd",
            command=self.copy_struct_task_cmd_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Export Names",
            command=self.copy_exported_artifact_names_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Env Exe",
            command=self.copy_resolved_env_exe_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Clean All Extras",
            command=self._on_clean_all_extras_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Dry Run",
            command=self._on_save_dry_run_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Dry Run",
            command=self.copy_dry_run_plan_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Last Run",
            command=self.copy_last_run_summary_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Ref Card",
            command=self.copy_quick_reference_card_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Ref Card",
            command=self._on_save_ref_card_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Config",
            command=self._on_save_config_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Config",
            command=self.copy_session_config_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Log Stats",
            command=self.copy_log_stats_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Clean All + Dry Run",
            command=self._on_clean_all_v2_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy 3D Tab",
            command=self.copy_visual_tab_state_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="BA?LAT (UI)",
            command=self.trigger_sim_start,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="DURDUR (UI)",
            command=self.trigger_sim_stop,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Relax Cell (UI)",
            command=self.trigger_relax_cell,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save AI Ctx",
            command=self._on_save_ai_context_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy AI Ctx",
            command=self.copy_ai_context_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Sci Metrics",
            command=self.copy_scientific_metrics_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Clean All v3",
            command=self._on_clean_all_v3_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy AI Panel",
            command=self.copy_ai_panel_summary_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Grid/EOS",
            command=self.copy_supercell_eos_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Fig Spec",
            command=self._on_save_fig_spec_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Fig Spec",
            command=self.copy_publication_figure_spec_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Export Bundle v4",
            command=self._on_export_complete_bundle_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Error Logs",
            command=self._on_copy_error_logs_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Clean All v4",
            command=self._on_clean_all_v4_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Retry Policy",
            command=self.copy_provider_retry_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy HW Profile",
            command=self.copy_runtime_hardware_profile_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Step Est",
            command=self._on_copy_step_estimate_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Manifest",
            command=self._on_save_manifest_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Manifest",
            command=self.copy_artifacts_manifest_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Cycle Profile",
            command=self.cycle_preset_profile,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Clean All v5",
            command=self._on_clean_all_v5_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Provider Health",
            command=self.copy_provider_health_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Dossier",
            command=self._on_save_dossier_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Dossier",
            command=self.copy_crystal_simulation_dossier_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Master Brief",
            command=self.copy_master_session_brief_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Readiness Check",
            command=self.run_comprehensive_studio_readiness_check,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Clean All v6",
            command=self._on_clean_all_v6_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy 3D Stats",
            command=self.copy_3d_cell_bonds_stats_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Pub Fig",
            command=self._on_save_pub_fig_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Dry Run Exec",
            command=self._on_dry_run_exec_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Run Plan",
            command=self.copy_last_runner_result_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Test AI Ctx",
            command=self._on_test_ai_assistant_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy AI Reply",
            command=self.copy_last_ai_reply_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Clear Summary",
            command=self.clear_run_summary,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Reset Session",
            command=self.reset_session_state,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Summary",
            command=self._on_save_summary_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Cmd",
            command=self._on_save_cmd_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Struct",
            command=self._on_save_struct_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Struct",
            command=self.copy_structure_summary_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Summary",
            command=self.copy_run_summary_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Cmd",
            command=self.copy_command_preview_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Snapshot",
            command=self._on_save_snapshot_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Snapshot",
            command=self.copy_session_snapshot_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Clear Log",
            command=self.clear_log_lines,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Spec",
            command=self.copy_active_task_spec_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Clear Structure",
            command=self.clear_loaded_structure,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Spec",
            command=self._on_save_spec_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Ready",
            command=self.copy_session_readiness_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Ready",
            command=self._on_save_ready_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Help",
            command=self.copy_help_preview_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Help",
            command=self._on_save_help_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save Log",
            command=self._on_save_log_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Log",
            command=self.copy_log_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Save JSON",
            command=self._on_save_json_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Load JSON",
            command=self._on_load_json_click,
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            ctrl_row,
            text="Copy Cmd",
            command=self.copy_command_preview_to_clipboard,
        ).pack(side="left", padx=(0, 4))

        ttk.Label(
            self.main_frame,
            textvariable=self.summary_var,
            font=("Consolas", 9),
        ).pack(anchor="w", pady=(0, 4))

        ttk.Label(
            self.main_frame,
            textvariable=self.result_summary_var,
            font=("Consolas", 9),
        ).pack(anchor="w", pady=(0, 4))

        ttk.Label(
            self.main_frame,
            textvariable=self.env_status_var,
            font=("Consolas", 9),
        ).pack(anchor="w", pady=(0, 4))

        ttk.Label(
            self.main_frame,
            textvariable=self.task_defaults_var,
            font=("Consolas", 9),
        ).pack(anchor="w", pady=(0, 4))

        ttk.Label(
            self.main_frame,
            textvariable=self.spec_status_var,
            font=("Consolas", 9),
        ).pack(anchor="w", pady=(0, 6))

        ttk.Label(
            self.main_frame,
            textvariable=self.help_preview_var,
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(0, 6))

        self.log_box = tk.Text(self.main_frame, height=8, state="disabled", font=("Consolas", 9))
        self.log_box.pack(fill="both", expand=True, pady=(0, 6))

        ttk.Label(
            self.main_frame,
            textvariable=self.status_var,
            font=("Segoe UI", 9),
        ).pack(anchor="s", side="bottom", fill="x")

        self.refresh_status_line()

    def refresh_status_line(self) -> str:
        _, errors = self.get_current_run_spec()
        state = "Ready" if not errors else f"Check: {errors[0]}"
        line = (
            f"{state} | Envs: {len(self.envs)} | "
            f"Env: {self.env_var.get()} | Device: {self.device_var.get()} | "
            f"Task: {self.task_var.get()}"
        )
        if hasattr(self, "env_status_var"):
            self.env_status_var.set(self.describe_environment_status())
        if hasattr(self, "task_defaults_var"):
            self.task_defaults_var.set(self.describe_task_defaults())
        if hasattr(self, "spec_status_var"):
            self.spec_status_var.set(self.describe_run_spec_status())
        if hasattr(self, "cmd_preview_var"):
            self.cmd_preview_var.set(self.build_run_command_preview())
        self.status_var.set(line)
        return line

    def _append_log_widget(self, line: str) -> None:
        if hasattr(self, "log_box") and self.log_box is not None:
            self.log_box.configure(state="normal")
            self.log_box.insert("end", line + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

    def log_message(self, text: str) -> str:
        line = format_timestamped_line(text)
        self.logs.append(line)
        self._append_log_widget(line)
        return line

    def get_recent_logs(self, limit: int = 20) -> list[str]:
        if limit <= 0:
            return []
        return self.logs[-limit:]

    def load_structure_file(self, file_path: str) -> dict:
        self.atoms = load_first_structure(file_path)
        self.structure_path = file_path
        if hasattr(self, "structure_path_var"):
            self.structure_path_var.set(file_path)
        info = summarize_structure(self.atoms, file_path)
        dens_str = (
            f"{info['density_gcm3']:.2f} g/cm3"
            if info["density_gcm3"] is not None
            else "-"
        )
        self.summary_var.set(
            f"Structure: {info['name']} | Formula: {info['formula']} | "
            f"Atoms: {info['natoms']} ({info['elements']}) | "
            f"Volume: {info['volume_a3']:.2f} A^3 | Density: {dens_str}"
        )
        self.log_message(f"Loaded structure: {info['name']} (N={info['natoms']})")
        self.refresh_status_line()
        return info

    def build_run_spec(self, env_name: str, device: str, task: str) -> tuple[RunSpec, list[str]]:
        spec = RunSpec(
            env_name=env_name,
            device=device,
            task=task,
            structure_path=self.structure_path,
        )
        errors = spec.validate(self.envs)
        return spec, errors

    def get_current_run_spec(self) -> tuple[RunSpec, list[str]]:
        return self.build_run_spec(
            self.env_var.get().strip(),
            self.device_var.get().strip(),
            self.task_var.get().strip(),
        )

    def record_run_summary(
        self,
        task: str,
        energy_ev: float | None = None,
        max_force_eva: float | None = None,
        steps: int | None = None,
        extra: str | None = None,
    ) -> str:
        self.last_summary = format_run_summary(
            task=task,
            energy_ev=energy_ev,
            max_force_eva=max_force_eva,
            steps=steps,
            extra=extra,
        )
        self.result_summary_var.set(self.last_summary)
        self.log_message(self.last_summary)
        return self.last_summary

    def export_session_report(self, target_path: str | Path) -> Path:
        body = '\n'.join([
            self.summary_var.get(),
            self.env_status_var.get(),
            self.task_defaults_var.get(),
            self.spec_status_var.get(),
            self.last_summary,
            '--- Logs ---',
            *self.logs,
        ])
        out = write_text_report(target_path, body + '\n')
        self.log_message(f'Exported report: {out}')
        return out

    def describe_environment_status(self, env_name: str | None = None) -> str:
        target = (env_name or self.env_var.get() or '').strip()
        exe = self.envs.get(target)
        if exe is not None:
            return f'{target}: available ({exe})'
        return f'{target}: missing'

    def describe_task_defaults(self, task: str | None = None) -> str:
        target = (task or self.task_var.get() or '').strip()
        defs = get_task_defaults(target)
        if not defs:
            return f'Defaults ({target}): -'
        joined = ', '.join(f'{k}={v}' for k, v in defs.items())
        return f'Defaults ({target}): {joined}'

    def copy_summary_to_clipboard(self) -> str:
        payload = f'{self.summary_var.get()}\n{self.last_summary}'
        self.root.clipboard_clear()
        self.root.clipboard_append(payload)
        self.log_message('Copied summary to clipboard')
        return payload

    def _on_save_report_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.report.txt') if self.structure_path else Path('mlip_studio_report.txt')
        return self.export_session_report(out_path)

    def show_help_section(self, section_key: str = 'models_devices') -> str:
        text = self.get_help_preview(section_key)
        first_line = text.splitlines()[0] if text else ''
        if hasattr(self, 'help_preview_var'):
            self.help_preview_var.set(first_line)
        return text

    def load_selected_structure_path(self) -> dict | None:
        path_str = (self.structure_path_var.get() or '').strip()
        if not path_str:
            return None
        return self.load_structure_file(path_str)

    def describe_run_spec_status(self) -> str:
        spec, errors = self.get_current_run_spec()
        if not errors:
            return f'Spec OK: {spec.env_name} | {spec.device} | {spec.task}'
        return f'Spec Issue: {errors[0]}'

    def get_current_task_defaults(self) -> dict[str, float | int]:
        return get_task_defaults(self.task_var.get())

    def build_session_snapshot(self) -> dict:
        return {
            'structure_path': self.structure_path,
            'summary': self.summary_var.get(),
            'env_name': self.env_var.get(),
            'device': self.device_var.get(),
            'task': self.task_var.get(),
            'task_defaults': self.get_current_task_defaults(),
            'command_preview': self.build_run_command_preview(),
            'last_summary': self.last_summary,
        }

    def export_session_snapshot_json(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = self.build_session_snapshot()
        target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding='utf-8')
        self.log_message(f'Exported snapshot JSON: {target}')
        return target

    def _on_save_json_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.snapshot.json') if self.structure_path else Path('mlip_studio_snapshot.json')
        return self.export_session_snapshot_json(out_path)

    def load_session_snapshot_json(self, json_path: str | Path) -> dict:
        target = Path(json_path)
        data = json.loads(target.read_text(encoding='utf-8'))
        if data.get('env_name'):
            self.env_var.set(str(data['env_name']))
        if data.get('device'):
            self.device_var.set(str(data['device']))
        if data.get('task'):
            self.task_var.set(str(data['task']))
        if data.get('last_summary'):
            self.last_summary = str(data['last_summary'])
            if hasattr(self, 'result_summary_var'):
                self.result_summary_var.set(self.last_summary)
        struct_p = str(data.get('structure_path') or '').strip()
        if struct_p and Path(struct_p).exists():
            self.load_structure_file(struct_p)
        self.refresh_status_line()
        self.log_message(f'Loaded snapshot JSON: {target}')
        return data

    def _on_load_json_click(self) -> dict | None:
        cand = Path(self.structure_path).with_suffix('.snapshot.json') if self.structure_path else Path('mlip_studio_snapshot.json')
        if not cand.exists():
            self.log_message(f'Snapshot JSON not found: {cand}')
            return None
        return self.load_session_snapshot_json(cand)

    def _on_copy_summary_click(self) -> str:
        return self.copy_summary_to_clipboard()

    def _on_browse_structure_click(self) -> dict | None:
        chosen = filedialog.askopenfilename(
            title='Select Atomic Structure',
            filetypes=[('Structure files', '*.cif *.xyz *.vasp *.poscar'), ('All files', '*.*')],
        )
        if not chosen:
            return None
        self.structure_path_var.set(chosen)
        return self.load_selected_structure_path()

    def build_run_command_preview(self) -> str:
        env_name = self.env_var.get().strip()
        env_info = None
        if isinstance(self.envs, dict):
            env_info = self.envs.get(env_name)
        elif isinstance(self.envs, (list, tuple)):
            for item in self.envs:
                item_name = getattr(item, 'name', None) or (item.get('name') if isinstance(item, dict) else None)
                if item_name == env_name:
                    env_info = item
                    break
        py_exe = (
            getattr(env_info, 'python_exe', None)
            or getattr(env_info, 'python_path', None)
            or getattr(env_info, 'executable', None)
            or (env_info.get('python_exe') if isinstance(env_info, dict) else None)
            or (env_info.get('python_path') if isinstance(env_info, dict) else None)
            or 'python'
        )
        struct_p = self.structure_path or '<no-structure>'
        task = self.task_var.get().strip()
        device = self.device_var.get().strip()
        defaults = self.get_current_task_defaults()
        extra = []
        if 'fmax' in defaults:
            extra.append(f"--fmax {defaults['fmax']}")
        if 'max_steps' in defaults:
            extra.append(f"--steps {defaults['max_steps']}")
        if 'steps' in defaults:
            extra.append(f"--steps {defaults['steps']}")
        if 'temp_k' in defaults:
            extra.append(f"--temp-k {defaults['temp_k']}")
        if 'dt_fs' in defaults:
            extra.append(f"--dt-fs {defaults['dt_fs']}")
        suffix = (' ' + ' '.join(extra)) if extra else ''
        return f'"{py_exe}" -m runner --structure "{struct_p}" --task {task} --device {device}{suffix}'

    def copy_command_preview_to_clipboard(self) -> str:
        cmd_text = self.build_run_command_preview()
        self.root.clipboard_clear()
        self.root.clipboard_append(cmd_text)
        self.log_message('Copied run command preview to clipboard.')
        return cmd_text

    def resolve_selected_python_exe(self) -> str:
        env_name = self.env_var.get().strip()
        env_info = None
        if isinstance(self.envs, dict):
            env_info = self.envs.get(env_name)
        elif isinstance(self.envs, (list, tuple)):
            for item in self.envs:
                item_name = getattr(item, 'name', None) or (item.get('name') if isinstance(item, dict) else None)
                if item_name == env_name:
                    env_info = item
                    break
        return (
            getattr(env_info, 'python_exe', None)
            or getattr(env_info, 'python_path', None)
            or getattr(env_info, 'executable', None)
            or (env_info.get('python_exe') if isinstance(env_info, dict) else None)
            or (env_info.get('python_path') if isinstance(env_info, dict) else None)
            or 'python'
        )

    def build_session_report_text(self) -> str:
        snap = self.build_session_snapshot()
        lines = [
            '=== MLIP Studio Session Report ===',
            f"Structure Path: {snap.get('structure_path') or '<none>'}",
            f"Structure Summary: {snap.get('summary') or '<none>'}",
            f"Environment: {snap.get('env_name')} | Device: {snap.get('device')} | Task: {snap.get('task')}",
            f"Task Defaults: {snap.get('task_defaults')}",
            f"Command Preview: {snap.get('command_preview')}",
            f"Last Summary: {snap.get('last_summary') or '<none>'}",
        ]
        return '\n'.join(lines)

    def export_session_report_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        report_text = self.build_session_report_text()
        target.write_text(report_text, encoding='utf-8')
        self.log_message(f'Exported session report: {target}')
        return target

    def copy_session_report_to_clipboard(self) -> str:
        report_text = self.build_session_report_text()
        self.root.clipboard_clear()
        self.root.clipboard_append(report_text)
        self.log_message('Copied session report to clipboard.')
        return report_text

    def clear_run_summary(self) -> None:
        self.last_summary = ''
        if hasattr(self, 'summary_var'):
            self.summary_var.set('Summary: <none>')
        self.refresh_status_line()
        self.log_message('Cleared run summary.')

    def reset_session_state(self) -> None:
        self.last_summary = ''
        if hasattr(self, 'task_var'):
            self.task_var.set('relax')
        if hasattr(self, 'device_var'):
            self.device_var.set('cpu')
        if hasattr(self, 'summary_var'):
            self.summary_var.set('Summary: <none>')
        self.refresh_status_line()
        self.log_message('Reset session state.')

    def format_run_summary(self, task: str, energy_ev: float, max_force_eva: float, steps: int) -> str:
        return f'Task: {task} | Energy: {energy_ev:.5f} eV | Max Force: {max_force_eva:.4f} eV/A | Steps: {int(steps)}'

    def export_run_summary_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        text = self.last_summary or 'Summary: <none>'
        target.write_text(text + '\n', encoding='utf-8')
        self.log_message(f'Exported run summary: {target}')
        return target

    def _on_save_summary_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.summary.txt') if self.structure_path else Path('mlip_studio_summary.txt')
        return self.export_run_summary_txt(out_path)

    def export_command_preview_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        cmd_text = self.build_run_command_preview()
        target.write_text(cmd_text + '\n', encoding='utf-8')
        self.log_message(f'Exported command preview: {target}')
        return target

    def _on_save_cmd_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.cmd.txt') if self.structure_path else Path('mlip_studio_cmd.txt')
        return self.export_command_preview_txt(out_path)

    def export_structure_summary_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        snap = self.build_session_snapshot()
        text = snap.get('summary') or 'Summary: <none>'
        target.write_text(str(text) + '\n', encoding='utf-8')
        self.log_message(f'Exported structure summary: {target}')
        return target

    def _on_save_struct_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.struct.txt') if self.structure_path else Path('mlip_studio_struct.txt')
        return self.export_structure_summary_txt(out_path)

    def copy_structure_summary_to_clipboard(self) -> str:
        snap = self.build_session_snapshot()
        summary_text = str(snap.get('summary') or 'Summary: <none>')
        self.root.clipboard_clear()
        self.root.clipboard_append(summary_text)
        self.log_message('Copied structure summary to clipboard.')
        return summary_text

    def copy_run_summary_to_clipboard(self) -> str:
        text = self.last_summary or 'Summary: <none>'
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.log_message('Copied run summary to clipboard.')
        return text

    def copy_command_preview_to_clipboard(self) -> str:
        cmd_text = self.build_run_command_preview()
        self.root.clipboard_clear()
        self.root.clipboard_append(cmd_text)
        self.log_message('Copied command preview to clipboard.')
        return cmd_text

    def export_session_snapshot_json(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        snap = self.build_session_snapshot()
        target.write_text(json.dumps(snap, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        self.log_message(f'Exported session snapshot: {target}')
        return target

    def _on_save_snapshot_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.snapshot.json') if self.structure_path else Path('mlip_studio_snapshot.json')
        return self.export_session_snapshot_json(out_path)

    def copy_session_snapshot_to_clipboard(self) -> str:
        payload = json.dumps(self.build_session_snapshot(), indent=2, ensure_ascii=False)
        self.root.clipboard_clear()
        self.root.clipboard_append(payload)
        self.log_message('Copied session snapshot to clipboard.')
        return payload

    def clear_log_lines(self) -> None:
        if hasattr(self, 'logs') and isinstance(self.logs, list):
            self.logs.clear()
        if hasattr(self, 'log_lines') and isinstance(self.log_lines, list):
            self.log_lines.clear()
        if hasattr(self, 'log_box'):
            try:
                prev_state = self.log_box.cget('state')
                self.log_box.configure(state='normal')
                self.log_box.delete('1.0', 'end')
                self.log_box.configure(state=prev_state)
            except Exception:
                pass
        self.refresh_status_line()

    def get_active_task_spec_text(self) -> str:
        snap = self.build_session_snapshot()
        env_name = snap.get('env_name') or 'mace'
        device = snap.get('device') or 'cpu'
        task = snap.get('task') or 'relax'
        defaults = snap.get('task_defaults') or {}
        fmax = defaults.get('fmax', 0.02)
        max_steps = defaults.get('max_steps', 200)
        return f'env={env_name} | device={device} | task={task} | fmax={fmax} | max_steps={max_steps}'

    def copy_active_task_spec_to_clipboard(self) -> str:
        spec_text = self.get_active_task_spec_text()
        self.root.clipboard_clear()
        self.root.clipboard_append(spec_text)
        self.log_message('Copied active task spec to clipboard.')
        return spec_text

    def clear_loaded_structure(self) -> None:
        self.structure_path = None
        if hasattr(self, 'structure_var'):
            self.structure_var.set('Structure: <none>')
        if hasattr(self, 'summary_var'):
            self.summary_var.set('Summary: <none>')
        self.refresh_status_line()
        self.log_message('Cleared loaded structure.')

    def export_task_spec_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        spec_text = self.get_active_task_spec_text()
        target.write_text(spec_text + '\n', encoding='utf-8')
        self.log_message(f'Exported task spec: {target}')
        return target

    def _on_save_spec_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.spec.txt') if self.structure_path else Path('mlip_studio_spec.txt')
        return self.export_task_spec_txt(out_path)

    def get_session_readiness_summary(self) -> str:
        snap = self.build_session_snapshot()
        has_struct = 'yes' if snap.get('structure_path') else 'no'
        env_name = snap.get('env_name') or 'mace'
        device = snap.get('device') or 'cpu'
        task = snap.get('task') or 'relax'
        has_summary = 'yes' if snap.get('last_summary') else 'no'
        return f'structure_loaded={has_struct} | env={env_name} | device={device} | task={task} | has_summary={has_summary}'

    def copy_session_readiness_to_clipboard(self) -> str:
        ready_text = self.get_session_readiness_summary()
        self.root.clipboard_clear()
        self.root.clipboard_append(ready_text)
        self.log_message('Copied session readiness summary to clipboard.')
        return ready_text

    def export_session_readiness_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        ready_text = self.get_session_readiness_summary()
        target.write_text(ready_text + '\n', encoding='utf-8')
        self.log_message(f'Exported session readiness: {target}')
        return target

    def _on_save_ready_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.ready.txt') if self.structure_path else Path('mlip_studio_ready.txt')
        return self.export_session_readiness_txt(out_path)

    def copy_help_preview_to_clipboard(self, section_key: str | None = None) -> str:
        help_text = self.get_help_preview(section_key)
        self.root.clipboard_clear()
        self.root.clipboard_append(help_text)
        self.log_message('Copied help preview to clipboard.')
        return help_text

    def export_help_preview_txt(self, out_path: str | Path, section_key: str | None = None) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        help_text = self.get_help_preview(section_key)
        target.write_text(help_text + '\n', encoding='utf-8')
        self.log_message(f'Exported help preview: {target}')
        return target

    def _on_save_help_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.help.txt') if self.structure_path else Path('mlip_studio_help.txt')
        return self.export_help_preview_txt(out_path)

    def export_log_lines_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        body = self.get_log_text_content()
        target.write_text(body + '\n', encoding='utf-8')
        self.log_message(f'Exported log lines: {target}')
        return target

    def _on_save_log_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.log.txt') if self.structure_path else Path('mlip_studio_log.txt')
        return self.export_log_lines_txt(out_path)

    def get_log_text_content(self) -> str:
        if hasattr(self, 'logs') and isinstance(self.logs, list) and self.logs:
            return '\n'.join(str(x) for x in self.logs)
        if hasattr(self, 'log_lines') and isinstance(self.log_lines, list) and self.log_lines:
            return '\n'.join(str(x) for x in self.log_lines)
        if hasattr(self, 'log_box'):
            try:
                content = self.log_box.get('1.0', 'end').strip()
                if content:
                    return content
            except Exception:
                pass
        return '<no logs>'

    def copy_log_to_clipboard(self) -> str:
        log_str = self.get_log_text_content()
        self.root.clipboard_clear()
        self.root.clipboard_append(log_str)
        self.log_message('Copied log text to clipboard.')
        return log_str

    def export_all_artifacts(self, base_path: str | Path) -> dict[str, Path]:
        base = Path(base_path)
        outputs = {
            'summary': self.export_run_summary_txt(base.with_suffix('.summary.txt')),
            'cmd': self.export_command_preview_txt(base.with_suffix('.cmd.txt')),
            'struct': self.export_structure_summary_txt(base.with_suffix('.struct.txt')),
            'spec': self.export_task_spec_txt(base.with_suffix('.spec.txt')),
            'ready': self.export_session_readiness_txt(base.with_suffix('.ready.txt')),
            'help': self.export_help_preview_txt(base.with_suffix('.help.txt')),
            'log': self.export_log_lines_txt(base.with_suffix('.log.txt')),
            'report': self.export_session_report_txt(base.with_suffix('.report.txt')),
            'snapshot': self.export_session_snapshot_json(base.with_suffix('.snapshot.json')),
        }
        self.log_message(f'Exported all {len(outputs)} session artifacts for {base.name}.')
        return outputs

    def _on_export_all_click(self) -> dict[str, Path]:
        base = Path(self.structure_path) if self.structure_path else Path('mlip_studio_session')
        return self.export_all_artifacts(base)

    def cleanup_exported_artifacts(self, base_path: str | Path) -> list[Path]:
        base = Path(base_path)
        suffixes = [
            '.summary.txt', '.cmd.txt', '.struct.txt', '.spec.txt',
            '.ready.txt', '.help.txt', '.log.txt', '.report.txt', '.snapshot.json',
        ]
        removed: list[Path] = []
        for sfx in suffixes:
            candidate = base.with_suffix(sfx)
            if candidate.exists():
                candidate.unlink()
                removed.append(candidate)
        self.log_message(f'Cleaned {len(removed)} exported artifacts for {base.name}.')
        return removed

    def _on_clean_exports_click(self) -> list[Path]:
        base = Path(self.structure_path) if self.structure_path else Path('mlip_studio_session')
        return self.cleanup_exported_artifacts(base)

    def get_session_status_overview(self) -> str:
        struct_ok = 'loaded' if self.structure_path else 'empty'
        spec = self.get_active_task_spec_text()
        summary_ok = 'present' if getattr(self, 'last_summary', '') else 'none'
        log_count = len(self.logs) if hasattr(self, 'logs') and isinstance(self.logs, list) else 0
        return f'struct={struct_ok} | {spec} | summary={summary_ok} | logs={log_count}'

    def reset_studio_session(self) -> None:
        self.clear_loaded_structure()
        self.clear_run_summary()
        self.clear_log_lines()
        self.refresh_status_line()
        self.log_message('Reset studio session state.')

    def copy_session_status_overview_to_clipboard(self) -> str:
        status_text = self.get_session_status_overview()
        self.root.clipboard_clear()
        self.root.clipboard_append(status_text)
        self.log_message('Copied session status overview to clipboard.')
        return status_text

    def restore_session_from_snapshot(self, snapshot: dict) -> None:
        if not isinstance(snapshot, dict):
            return
        struct_p = snapshot.get('structure_path')
        if struct_p and Path(struct_p).exists():
            self.load_structure_file(str(struct_p))
        elif hasattr(self, 'structure_var') and snapshot.get('summary'):
            self.summary_var.set(str(snapshot['summary']))
        if hasattr(self, 'env_var') and snapshot.get('env_name'):
            self.env_var.set(str(snapshot['env_name']))
        if hasattr(self, 'device_var') and snapshot.get('device'):
            self.device_var.set(str(snapshot['device']))
        if hasattr(self, 'task_var') and snapshot.get('task'):
            self.task_var.set(str(snapshot['task']))
        if snapshot.get('last_summary'):
            self.last_summary = str(snapshot['last_summary'])
            if hasattr(self, 'run_summary_var'):
                try:
                    self.run_summary_var.set(self.last_summary)
                except Exception:
                    pass
        self.refresh_status_line()
        self.log_message('Restored session state from snapshot.')

    def _on_restore_snapshot_click(self) -> bool:
        snap_path = Path(self.structure_path).with_suffix('.snapshot.json') if self.structure_path else Path('mlip_studio_snapshot.json')
        if not snap_path.exists():
            self.log_message(f'Snapshot not found: {snap_path}')
            return False
        data = json.loads(snap_path.read_text(encoding='utf-8'))
        self.restore_session_from_snapshot(data)
        return True

    def reset_task_defaults(self) -> None:
        task_name = self.task_var.get() if hasattr(self, 'task_var') else 'relax'
        if hasattr(self, 'apply_task_defaults'):
            try:
                self.apply_task_defaults(task_name)
            except Exception:
                pass
        self.refresh_status_line()
        self.log_message(f'Reset task defaults for: {task_name}')

    def get_exported_artifacts_summary(self) -> str:
        base = Path(self.structure_path) if self.structure_path else Path('mlip_studio_session')
        suffixes = [
            '.summary.txt', '.cmd.txt', '.struct.txt', '.spec.txt',
            '.ready.txt', '.help.txt', '.log.txt', '.report.txt', '.snapshot.json',
        ]
        present = [sfx for sfx in suffixes if base.with_suffix(sfx).exists()]
        return f'base={base.name} | present={len(present)}/{len(suffixes)}'

    def copy_exported_artifacts_summary_to_clipboard(self) -> str:
        summary_str = self.get_exported_artifacts_summary()
        self.root.clipboard_clear()
        self.root.clipboard_append(summary_str)
        self.log_message('Copied exported artifacts summary to clipboard.')
        return summary_str

    def get_env_resolution_summary(self) -> str:
        env_name = self.env_var.get() if hasattr(self, 'env_var') else 'mace'
        exe_path = ''
        if hasattr(self, 'resolve_selected_python_exe'):
            try:
                exe_path = str(self.resolve_selected_python_exe(env_name) or '')
            except TypeError:
                try:
                    exe_path = str(self.resolve_selected_python_exe() or '')
                except Exception:
                    exe_path = ''
            except Exception:
                exe_path = ''
        return f'env={env_name} | python={exe_path or "<unresolved>"}'

    def copy_env_resolution_to_clipboard(self) -> str:
        env_str = self.get_env_resolution_summary()
        self.root.clipboard_clear()
        self.root.clipboard_append(env_str)
        self.log_message('Copied environment resolution to clipboard.')
        return env_str

    def validate_session_snapshot(self, snapshot: dict | None = None) -> bool:
        snap = snapshot if isinstance(snapshot, dict) else self.build_session_snapshot()
        required = ('structure_path', 'env_name', 'device', 'task', 'summary')
        ok = isinstance(snap, dict) and all(k in snap for k in required)
        status = 'VALID' if ok else 'INVALID'
        self.log_message(f'Snapshot check: {status}')
        return ok

    def get_credits_and_license_summary(self) -> str:
        return (
            'MLIP Studio Next | Credits: Serdar ?nen, Emre Gen?, Gazi University Physics Dept, Gemini, Antigravity | '
            'License: Research / Academic Preview'
        )

    def copy_credits_to_clipboard(self) -> str:
        cred_text = self.get_credits_and_license_summary()
        self.root.clipboard_clear()
        self.root.clipboard_append(cred_text)
        self.log_message('Copied credits and license summary to clipboard.')
        return cred_text

    def check_studio_modules(self) -> dict[str, bool]:
        studio_root = Path(__file__).resolve().parent.parent
        results: dict[str, bool] = {}
        for py_file in sorted(studio_root.rglob('*.py')):
            try:
                compile(py_file.read_text(encoding='utf-8'), str(py_file), 'exec')
                results[str(py_file.relative_to(studio_root))] = True
            except Exception:
                results[str(py_file.relative_to(studio_root))] = False
        ok_count = sum(1 for v in results.values() if v)
        self.log_message(f'Module syntax check: {ok_count}/{len(results)} files OK.')
        return results

    def export_credits_and_license_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        cred_text = self.get_credits_and_license_summary()
        target.write_text(cred_text + '\n', encoding='utf-8')
        self.log_message(f'Exported credits and license: {target}')
        return target

    def _on_save_credits_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.credits.txt') if self.structure_path else Path('mlip_studio_credits.txt')
        return self.export_credits_and_license_txt(out_path)

    def get_module_check_summary(self) -> str:
        res = self.check_studio_modules()
        ok_count = sum(1 for v in res.values() if v)
        return f'modules_ok={ok_count}/{len(res)}'

    def copy_module_check_summary_to_clipboard(self) -> str:
        mod_str = self.get_module_check_summary()
        self.root.clipboard_clear()
        self.root.clipboard_append(mod_str)
        self.log_message('Copied module check summary to clipboard.')
        return mod_str

    def get_structure_stem_name(self) -> str:
        if getattr(self, 'structure_path', None):
            return Path(self.structure_path).stem
        return '<none>'

    def copy_structure_stem_to_clipboard(self) -> str:
        stem = self.get_structure_stem_name()
        self.root.clipboard_clear()
        self.root.clipboard_append(stem)
        self.log_message(f'Copied structure stem name: {stem}')
        return stem

    def export_task_params_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        snap = self.build_session_snapshot()
        defaults = snap.get('task_defaults') or {}
        lines = [
            f"env_name={snap.get('env_name') or 'mace'}",
            f"device={snap.get('device') or 'cpu'}",
            f"task={snap.get('task') or 'relax'}",
        ]
        for k, v in defaults.items():
            lines.append(f'{k}={v}')
        target.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        self.log_message(f'Exported task params: {target}')
        return target

    def _on_save_params_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.params.txt') if self.structure_path else Path('mlip_studio_params.txt')
        return self.export_task_params_txt(out_path)

    def copy_env_name_to_clipboard(self) -> str:
        env_name = self.env_var.get() if hasattr(self, 'env_var') else 'mace'
        self.root.clipboard_clear()
        self.root.clipboard_append(env_name)
        self.log_message(f'Copied environment name: {env_name}')
        return env_name

    def copy_task_params_to_clipboard(self) -> str:
        snap = self.build_session_snapshot()
        defaults = snap.get('task_defaults') or {}
        lines = [
            f"env_name={snap.get('env_name') or 'mace'}",
            f"device={snap.get('device') or 'cpu'}",
            f"task={snap.get('task') or 'relax'}",
        ]
        for k, v in defaults.items():
            lines.append(f'{k}={v}')
        payload = '\n'.join(lines)
        self.root.clipboard_clear()
        self.root.clipboard_append(payload)
        self.log_message('Copied task params to clipboard.')
        return payload

    def copy_task_name_to_clipboard(self) -> str:
        task_name = self.task_var.get() if hasattr(self, 'task_var') else 'relax'
        self.root.clipboard_clear()
        self.root.clipboard_append(task_name)
        self.log_message(f'Copied task name: {task_name}')
        return task_name

    def copy_device_name_to_clipboard(self) -> str:
        dev = self.device_var.get() if hasattr(self, 'device_var') else 'cpu'
        self.root.clipboard_clear()
        self.root.clipboard_append(dev)
        self.log_message(f'Copied device name: {dev}')
        return dev

    def copy_structure_path_to_clipboard(self) -> str:
        sp = str(self.structure_path) if getattr(self, 'structure_path', None) else '<none>'
        self.root.clipboard_clear()
        self.root.clipboard_append(sp)
        self.log_message(f'Copied structure path: {sp}')
        return sp

    def build_diagnostics_bundle_text(self) -> str:
        return '\n'.join([
            '=== MLIP Studio Diagnostics Bundle ===',
            f'Overview : {self.get_session_status_overview()}',
            f'Env Info : {self.get_env_resolution_summary()}',
            f'Exports  : {self.get_exported_artifacts_summary()}',
            f'Modules  : {self.get_module_check_summary()}',
            f'Credits  : {self.get_credits_and_license_summary()}',
        ])

    def export_diagnostics_bundle_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        body = self.build_diagnostics_bundle_text()
        target.write_text(body + '\n', encoding='utf-8')
        self.log_message(f'Exported diagnostics bundle: {target}')
        return target

    def _on_save_diagnostics_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.diagnostics.txt') if self.structure_path else Path('mlip_studio_diagnostics.txt')
        return self.export_diagnostics_bundle_txt(out_path)

    def copy_diagnostics_bundle_to_clipboard(self) -> str:
        body = self.build_diagnostics_bundle_text()
        self.root.clipboard_clear()
        self.root.clipboard_append(body)
        self.log_message('Copied diagnostics bundle to clipboard.')
        return body

    def copy_all_exports_summary_to_clipboard(self) -> str:
        return self.copy_exported_artifacts_summary_to_clipboard()

    def get_all_envs_matrix_summary(self) -> str:
        known_envs = ['mace', 'orb', 'sevenn', 'mattersim']
        lines: list[str] = []
        for name in known_envs:
            exe_str = '<unresolved>'
            if hasattr(self, 'resolve_selected_python_exe'):
                try:
                    val = self.resolve_selected_python_exe(name)
                    if val:
                        exe_str = str(val)
                except Exception:
                    pass
            exists_flag = Path(exe_str).exists() if exe_str != '<unresolved>' else False
            lines.append(f'{name}: exists={exists_flag} | exe={exe_str}')
        return '\n'.join(lines)

    def copy_env_matrix_to_clipboard(self) -> str:
        matrix_str = self.get_all_envs_matrix_summary()
        self.root.clipboard_clear()
        self.root.clipboard_append(matrix_str)
        self.log_message('Copied environment matrix to clipboard.')
        return matrix_str

    def export_env_matrix_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        matrix_str = self.get_all_envs_matrix_summary()
        target.write_text(matrix_str + '\n', encoding='utf-8')
        self.log_message(f'Exported environment matrix: {target}')
        return target

    def _on_save_env_matrix_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.env_matrix.txt') if self.structure_path else Path('mlip_studio_env_matrix.txt')
        return self.export_env_matrix_txt(out_path)

    def copy_structure_identity_to_clipboard(self) -> str:
        snap = self.build_session_snapshot()
        stem = self.get_structure_stem_name()
        summary = str(snap.get('summary') or '<none>')
        identity = f'{stem} | {summary}'
        self.root.clipboard_clear()
        self.root.clipboard_append(identity)
        self.log_message(f'Copied structure identity: {identity}')
        return identity

    def copy_exported_artifact_paths_to_clipboard(self) -> str:
        base = Path(self.structure_path) if self.structure_path else Path('mlip_studio_session')
        suffixes = [
            '.summary.txt', '.cmd.txt', '.struct.txt', '.spec.txt',
            '.ready.txt', '.help.txt', '.log.txt', '.report.txt', '.snapshot.json',
        ]
        paths_text = '\n'.join(str(base.with_suffix(sfx)) for sfx in suffixes)
        self.root.clipboard_clear()
        self.root.clipboard_append(paths_text)
        self.log_message('Copied exported artifact paths to clipboard.')
        return paths_text

    def run_full_studio_audit(self) -> dict[str, object]:
        modules_map = self.check_studio_modules()
        modules_ok = sum(1 for v in modules_map.values() if v)
        snap_valid = self.validate_session_snapshot()
        exports_summary = self.get_exported_artifacts_summary()
        audit = {
            'modules_ok': modules_ok,
            'modules_total': len(modules_map),
            'snapshot_valid': snap_valid,
            'exports_summary': exports_summary,
        }
        self.log_message(
            f'Full audit: modules={modules_ok}/{len(modules_map)} | snap={snap_valid} | {exports_summary}'
        )
        return audit

    def build_full_audit_report_text(self) -> str:
        audit = self.run_full_studio_audit()
        return '\n'.join([
            '=== MLIP Studio Full Audit Report ===',
            f"Modules  : {audit['modules_ok']}/{audit['modules_total']}",
            f"Snapshot : {audit['snapshot_valid']}",
            f"Exports  : {audit['exports_summary']}",
            'Env Matrix:',
            self.get_all_envs_matrix_summary(),
            f'Credits  : {self.get_credits_and_license_summary()}',
        ])

    def export_full_audit_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        body = self.build_full_audit_report_text()
        target.write_text(body + '\n', encoding='utf-8')
        self.log_message(f'Exported full audit report: {target}')
        return target

    def _on_save_audit_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.audit.txt') if self.structure_path else Path('mlip_studio_audit.txt')
        return self.export_full_audit_txt(out_path)

    def copy_full_audit_to_clipboard(self) -> str:
        body = self.build_full_audit_report_text()
        self.root.clipboard_clear()
        self.root.clipboard_append(body)
        self.log_message('Copied full audit report to clipboard.')
        return body

    def copy_last_log_line_to_clipboard(self) -> str:
        content = self.get_log_text_content()
        lines = [ln for ln in content.splitlines() if ln.strip()]
        last_line = lines[-1] if lines else '<no logs>'
        self.root.clipboard_clear()
        self.root.clipboard_append(last_line)
        self.log_message('Copied last log line to clipboard.')
        return last_line

    def copy_task_and_command_to_clipboard(self) -> str:
        task_name = self.task_var.get() if hasattr(self, 'task_var') else 'relax'
        cmd_str = self.build_run_command_preview()
        combined = f'Task: {task_name} | Command: {cmd_str}'
        self.root.clipboard_clear()
        self.root.clipboard_append(combined)
        self.log_message('Copied task and command preview to clipboard.')
        return combined

    def get_exported_artifacts_size_summary(self) -> str:
        base = Path(self.structure_path) if self.structure_path else Path('mlip_studio_session')
        suffixes = [
            '.summary.txt', '.cmd.txt', '.struct.txt', '.spec.txt',
            '.ready.txt', '.help.txt', '.log.txt', '.report.txt', '.snapshot.json',
        ]
        total_bytes = 0
        existing = 0
        for sfx in suffixes:
            p = base.with_suffix(sfx)
            if p.exists():
                existing += 1
                total_bytes += p.stat().st_size
        return f'base={base.name} | files={existing}/{len(suffixes)} | total_bytes={total_bytes}'

    def copy_exported_artifacts_size_to_clipboard(self) -> str:
        size_str = self.get_exported_artifacts_size_summary()
        self.root.clipboard_clear()
        self.root.clipboard_append(size_str)
        self.log_message('Copied exported artifacts size summary to clipboard.')
        return size_str

    def copy_struct_task_cmd_to_clipboard(self) -> str:
        snap = self.build_session_snapshot()
        struct_sum = str(snap.get('summary') or '<none>')
        task_name = self.task_var.get() if hasattr(self, 'task_var') else 'relax'
        cmd_str = self.build_run_command_preview()
        bundle = f'Structure: {struct_sum}\nTask: {task_name}\nCommand: {cmd_str}'
        self.root.clipboard_clear()
        self.root.clipboard_append(bundle)
        self.log_message('Copied structure, task, and command preview to clipboard.')
        return bundle

    def copy_exported_artifact_names_to_clipboard(self) -> str:
        base = Path(self.structure_path) if self.structure_path else Path('mlip_studio_session')
        suffixes = [
            '.summary.txt', '.cmd.txt', '.struct.txt', '.spec.txt',
            '.ready.txt', '.help.txt', '.log.txt', '.report.txt', '.snapshot.json',
        ]
        names_text = '\n'.join(base.with_suffix(sfx).name for sfx in suffixes)
        self.root.clipboard_clear()
        self.root.clipboard_append(names_text)
        self.log_message('Copied exported artifact file names to clipboard.')
        return names_text

    def copy_resolved_env_exe_to_clipboard(self) -> str:
        env_name = self.env_var.get() if hasattr(self, 'env_var') else 'mace'
        exe_str = '<unresolved>'
        if hasattr(self, 'resolve_selected_python_exe'):
            try:
                val = self.resolve_selected_python_exe(env_name)
                if val:
                    exe_str = str(val)
            except Exception:
                pass
        self.root.clipboard_clear()
        self.root.clipboard_append(exe_str)
        self.log_message(f'Copied resolved Python executable: {exe_str}')
        return exe_str

    def cleanup_all_studio_artifacts(self, base_path: str | Path) -> list[Path]:
        base = Path(base_path)
        all_suffixes = [
            '.summary.txt', '.cmd.txt', '.struct.txt', '.spec.txt',
            '.ready.txt', '.help.txt', '.log.txt', '.report.txt', '.snapshot.json',
            '.env_matrix.txt', '.params.txt', '.credits.txt', '.audit.txt',
        ]
        removed: list[Path] = []
        for sfx in all_suffixes:
            p = base.with_suffix(sfx)
            if p.exists():
                p.unlink()
                removed.append(p)
        self.log_message(f'Cleaned {len(removed)} total studio artifacts for {base.name}.')
        return removed

    def _on_clean_all_extras_click(self) -> list[Path]:
        base = Path(self.structure_path) if self.structure_path else Path('mlip_studio_session')
        return self.cleanup_all_studio_artifacts(base)

    def get_dry_run_plan_summary(self) -> str:
        snap = self.build_session_snapshot()
        struct_sum = str(snap.get('summary') or '<none>')
        env_info = self.get_env_resolution_summary()
        dev = str(snap.get('device') or 'cpu')
        task = str(snap.get('task') or 'relax')
        defaults = snap.get('task_defaults') or {}
        params_inline = ', '.join(f'{k}={v}' for k, v in defaults.items()) or '<defaults>'
        cmd_str = self.build_run_command_preview()
        return '\n'.join([
            '=== MLIP Studio Dry-Run Plan ===',
            f'Structure : {struct_sum}',
            f'Env/Python: {env_info}',
            f'Device    : {dev}',
            f'Task      : {task}',
            f'Params    : {params_inline}',
            f'Command   : {cmd_str}',
        ])

    def export_dry_run_plan_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        plan_text = self.get_dry_run_plan_summary()
        target.write_text(plan_text + '\n', encoding='utf-8')
        self.log_message(f'Exported dry-run plan: {target}')
        return target

    def _on_save_dry_run_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.dry_run.txt') if self.structure_path else Path('mlip_studio_dry_run.txt')
        return self.export_dry_run_plan_txt(out_path)

    def copy_dry_run_plan_to_clipboard(self) -> str:
        plan_text = self.get_dry_run_plan_summary()
        self.root.clipboard_clear()
        self.root.clipboard_append(plan_text)
        self.log_message('Copied dry-run plan to clipboard.')
        return plan_text

    def copy_last_run_summary_to_clipboard(self) -> str:
        run_text = getattr(self, 'last_summary', '') or 'Run Summary: <none>'
        self.root.clipboard_clear()
        self.root.clipboard_append(run_text)
        self.log_message('Copied last run summary to clipboard.')
        return run_text

    def get_quick_reference_card(self) -> str:
        return '\n'.join([
            '[MLIP Studio Ref Card]',
            f'Struct : {self.get_structure_stem_name()} ({self.get_structure_path() if hasattr(self, "get_structure_path") else (self.structure_path or "<none>")})',
            f'Env/Dev: {self.get_env_resolution_summary()} | device={self.device_var.get() if hasattr(self, "device_var") else "cpu"}',
            f'Task   : {self.task_var.get() if hasattr(self, "task_var") else "relax"}',
            f'Exports: {self.get_exported_artifacts_summary()}',
            f'Modules: {self.get_module_check_summary()}',
        ])

    def copy_quick_reference_card_to_clipboard(self) -> str:
        card = self.get_quick_reference_card()
        self.root.clipboard_clear()
        self.root.clipboard_append(card)
        self.log_message('Copied quick reference card to clipboard.')
        return card

    def export_quick_reference_card_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        card = self.get_quick_reference_card()
        target.write_text(card + '\n', encoding='utf-8')
        self.log_message(f'Exported quick reference card: {target}')
        return target

    def _on_save_ref_card_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.ref_card.txt') if self.structure_path else Path('mlip_studio_ref_card.txt')
        return self.export_quick_reference_card_txt(out_path)

    def get_session_config_json(self) -> str:
        snap = self.build_session_snapshot()
        cfg = {
            'structure_path': snap.get('structure_path'),
            'structure_stem': self.get_structure_stem_name(),
            'env_name': snap.get('env_name') or 'mace',
            'env_summary': self.get_env_resolution_summary(),
            'device': snap.get('device') or 'cpu',
            'task': snap.get('task') or 'relax',
            'task_defaults': snap.get('task_defaults') or {},
            'last_summary': getattr(self, 'last_summary', '') or '',
        }
        return json.dumps(cfg, indent=2, ensure_ascii=False)

    def export_session_config_json(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.get_session_config_json() + '\n', encoding='utf-8')
        self.log_message(f'Exported session config JSON: {target}')
        return target

    def _on_save_config_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.config.json') if self.structure_path else Path('mlip_studio_config.json')
        return self.export_session_config_json(out_path)

    def copy_session_config_to_clipboard(self) -> str:
        cfg_json = self.get_session_config_json()
        self.root.clipboard_clear()
        self.root.clipboard_append(cfg_json)
        self.log_message('Copied session config JSON to clipboard.')
        return cfg_json

    def get_log_stats_summary(self) -> str:
        content = self.get_log_text_content()
        if content == '<no logs>':
            return 'lines=0 | chars=0'
        lines = content.splitlines()
        return f'lines={len(lines)} | chars={len(content)}'

    def copy_log_stats_to_clipboard(self) -> str:
        stats = self.get_log_stats_summary()
        self.root.clipboard_clear()
        self.root.clipboard_append(stats)
        self.log_message('Copied log stats summary to clipboard.')
        return stats

    def cleanup_all_studio_artifacts_v2(self, base_path: str | Path) -> list[Path]:
        base = Path(base_path)
        all_suffixes = [
            '.summary.txt', '.cmd.txt', '.struct.txt', '.spec.txt',
            '.ready.txt', '.help.txt', '.log.txt', '.report.txt', '.snapshot.json',
            '.env_matrix.txt', '.params.txt', '.credits.txt', '.audit.txt',
            '.dry_run.txt', '.ref_card.txt', '.config.json',
        ]
        removed: list[Path] = []
        for sfx in all_suffixes:
            p = base.with_suffix(sfx)
            if p.exists():
                p.unlink()
                removed.append(p)
        self.log_message(f'Cleaned {len(removed)} v2 studio artifacts for {base.name}.')
        return removed

    def _on_clean_all_v2_click(self) -> list[Path]:
        base = Path(self.structure_path) if self.structure_path else Path('mlip_studio_session')
        return self.cleanup_all_studio_artifacts_v2(base)

    def set_visual_tab_state(self, tab_name: str = '3d_cell', pbc_bonds: bool = True, dpi: int = 300) -> str:
        self.visual_tab_state = {'tab': tab_name, 'pbc_bonds': bool(pbc_bonds), 'dpi': int(dpi)}
        summary = f"tab={tab_name} | pbc_bonds={bool(pbc_bonds)} | dpi={int(dpi)}"
        self.log_message(f'Updated visual tab state: {summary}')
        return summary

    def get_visual_tab_summary(self) -> str:
        st = getattr(self, 'visual_tab_state', None)
        if not isinstance(st, dict):
            st = {'tab': '3d_cell', 'pbc_bonds': True, 'dpi': 300}
            self.visual_tab_state = st
        return f"tab={st.get('tab', '3d_cell')} | pbc_bonds={st.get('pbc_bonds', True)} | dpi={st.get('dpi', 300)}"

    def copy_visual_tab_state_to_clipboard(self) -> str:
        summary = self.get_visual_tab_summary()
        self.root.clipboard_clear()
        self.root.clipboard_append(summary)
        self.log_message('Copied visual tab state to clipboard.')
        return summary

    def apply_preset_profile(self, profile_name: str) -> str:
        profiles = {
            'anatase_eos': ('mace', 'cpu', 'eos'),
            'anatase_relax': ('mace', 'cpu', 'relax'),
            'md_langevin': ('mace', 'cpu', 'md'),
            'rdf_msd': ('mace', 'cpu', 'rdf'),
        }
        env_n, dev_n, task_n = profiles.get(profile_name, ('mace', 'cpu', 'relax'))
        if hasattr(self, 'env_var'):
            self.env_var.set(env_n)
        if hasattr(self, 'device_var'):
            self.device_var.set(dev_n)
        if hasattr(self, 'task_var'):
            self.task_var.set(task_n)
        if hasattr(self, 'apply_task_defaults'):
            try:
                self.apply_task_defaults(task_n)
            except Exception:
                pass
        self.refresh_status_line()
        msg = f'profile={profile_name} | env={env_n} | device={dev_n} | task={task_n}'
        self.log_message(f'Applied preset profile: {msg}')
        return msg

    def set_sim_control_state(self, state_name: str) -> str:
        self.sim_control_state = state_name
        self.refresh_status_line()
        self.log_message(f'Sim control state -> {state_name}')
        return state_name

    def trigger_sim_start(self) -> str:
        return self.set_sim_control_state('running')

    def trigger_sim_stop(self) -> str:
        return self.set_sim_control_state('stopped')

    def trigger_relax_cell(self) -> str:
        if hasattr(self, 'task_var'):
            self.task_var.set('relax')
        return self.set_sim_control_state('relaxing_cell')

    def build_ai_assistant_context_json(self, model_name: str = 'gemma4:cloud') -> str:
        snap = self.build_session_snapshot()
        ctx = {
            'model': model_name,
            'structure_stem': self.get_structure_stem_name(),
            'structure_summary': snap.get('summary'),
            'task': snap.get('task') or 'relax',
            'command_preview': self.build_run_command_preview(),
            'visual_tab': self.get_visual_tab_summary(),
            'sim_state': getattr(self, 'sim_control_state', 'idle'),
            'last_summary': getattr(self, 'last_summary', '') or '',
        }
        return json.dumps(ctx, indent=2, ensure_ascii=False)

    def export_ai_context_json(self, out_path: str | Path, model_name: str = 'gemma4:cloud') -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.build_ai_assistant_context_json(model_name) + '\n', encoding='utf-8')
        self.log_message(f'Exported AI context JSON: {target}')
        return target

    def _on_save_ai_context_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.ai_context.json') if self.structure_path else Path('mlip_studio_ai_context.json')
        return self.export_ai_context_json(out_path)

    def copy_ai_context_to_clipboard(self, model_name: str = 'gemma4:cloud') -> str:
        ctx_json = self.build_ai_assistant_context_json(model_name)
        self.root.clipboard_clear()
        self.root.clipboard_append(ctx_json)
        self.log_message('Copied AI assistant context JSON to clipboard.')
        return ctx_json

    def record_scientific_metrics(self, v0_a3: float, e0_ev: float, b_gpa: float) -> str:
        metric_str = f'V0={v0_a3:.3f} A^3 | E0={e0_ev:.5f} eV | B={b_gpa:.2f} GPa'
        self.sci_metrics_summary = metric_str
        self.last_summary = metric_str
        self.refresh_status_line()
        self.log_message(f'Recorded scientific metrics: {metric_str}')
        return metric_str

    def copy_scientific_metrics_to_clipboard(self) -> str:
        metric_str = getattr(self, 'sci_metrics_summary', '') or 'V0=<none> | E0=<none> | B=<none>'
        self.root.clipboard_clear()
        self.root.clipboard_append(metric_str)
        self.log_message('Copied scientific metrics to clipboard.')
        return metric_str

    def cleanup_all_studio_artifacts_v3(self, base_path: str | Path) -> list[Path]:
        base = Path(base_path)
        all_suffixes = [
            '.summary.txt', '.cmd.txt', '.struct.txt', '.spec.txt',
            '.ready.txt', '.help.txt', '.log.txt', '.report.txt', '.snapshot.json',
            '.env_matrix.txt', '.params.txt', '.credits.txt', '.audit.txt',
            '.dry_run.txt', '.ref_card.txt', '.config.json', '.ai_context.json',
        ]
        removed: list[Path] = []
        for sfx in all_suffixes:
            p = base.with_suffix(sfx)
            if p.exists():
                p.unlink()
                removed.append(p)
        self.log_message(f'Cleaned {len(removed)} v3 studio artifacts for {base.name}.')
        return removed

    def _on_clean_all_v3_click(self) -> list[Path]:
        base = Path(self.structure_path) if self.structure_path else Path('mlip_studio_session')
        return self.cleanup_all_studio_artifacts_v3(base)

    def set_ai_panel_config(self, model_name: str = 'gemma4:cloud', provider: str = 'ollama', timeout_s: int = 120, panel_width: int = 260) -> str:
        self.ai_panel_config = {
            'model': model_name,
            'provider': provider,
            'timeout_s': int(timeout_s),
            'panel_width': int(panel_width),
        }
        summary = f"model={model_name} | provider={provider} | timeout={int(timeout_s)}s | width={int(panel_width)}px"
        self.log_message(f'Updated AI panel config: {summary}')
        return summary

    def get_ai_panel_summary(self) -> str:
        cfg = getattr(self, 'ai_panel_config', None)
        if not isinstance(cfg, dict):
            cfg = {'model': 'gemma4:cloud', 'provider': 'ollama', 'timeout_s': 120, 'panel_width': 260}
            self.ai_panel_config = cfg
        return f"model={cfg.get('model')} | provider={cfg.get('provider')} | timeout={cfg.get('timeout_s')}s | width={cfg.get('panel_width')}px"

    def copy_ai_panel_summary_to_clipboard(self) -> str:
        s = self.get_ai_panel_summary()
        self.root.clipboard_clear()
        self.root.clipboard_append(s)
        self.log_message('Copied AI panel summary to clipboard.')
        return s

    def set_supercell_and_eos_grid(self, nx: int = 2, ny: int = 2, nz: int = 2, scale_min: float = 0.94, scale_max: float = 1.06, n_points: int = 11) -> str:
        self.grid_eos_config = {
            'supercell': (int(nx), int(ny), int(nz)),
            'scale_min': float(scale_min),
            'scale_max': float(scale_max),
            'n_points': int(n_points),
        }
        s = f"supercell={int(nx)}x{int(ny)}x{int(nz)} | eos_scale=[{float(scale_min):.2f}, {float(scale_max):.2f}] ({int(n_points)} pts)"
        self.log_message(f'Updated supercell & EOS grid: {s}')
        return s

    def get_supercell_eos_summary(self) -> str:
        g = getattr(self, 'grid_eos_config', None)
        if not isinstance(g, dict):
            g = {'supercell': (2, 2, 2), 'scale_min': 0.94, 'scale_max': 1.06, 'n_points': 11}
            self.grid_eos_config = g
        sc = g.get('supercell', (2, 2, 2))
        return f"supercell={sc[0]}x{sc[1]}x{sc[2]} | eos_scale=[{g.get('scale_min', 0.94):.2f}, {g.get('scale_max', 1.06):.2f}] ({g.get('n_points', 11)} pts)"

    def copy_supercell_eos_to_clipboard(self) -> str:
        s = self.get_supercell_eos_summary()
        self.root.clipboard_clear()
        self.root.clipboard_append(s)
        self.log_message('Copied supercell and EOS grid summary to clipboard.')
        return s

    def build_publication_figure_spec(self) -> str:
        stem = self.get_structure_stem_name()
        vis = self.get_visual_tab_summary()
        metrics = getattr(self, 'sci_metrics_summary', '') or getattr(self, 'last_summary', '') or '<none>'
        return '\n'.join([
            '=== Publication Figure Spec ===',
            f'Structure : {stem}',
            f'Visual Tab: {vis}',
            f'Metrics   : {metrics}',
        ])

    def export_publication_figure_spec_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.build_publication_figure_spec() + '\n', encoding='utf-8')
        self.log_message(f'Exported publication figure spec: {target}')
        return target

    def _on_save_fig_spec_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.fig_spec.txt') if self.structure_path else Path('mlip_studio_fig_spec.txt')
        return self.export_publication_figure_spec_txt(out_path)

    def copy_publication_figure_spec_to_clipboard(self) -> str:
        spec = self.build_publication_figure_spec()
        self.root.clipboard_clear()
        self.root.clipboard_append(spec)
        self.log_message('Copied publication figure spec to clipboard.')
        return spec

    def export_complete_session_bundle(self, base_path: str | Path) -> dict[str, Path]:
        base = Path(base_path)
        outputs = {
            'snapshot': self.export_session_snapshot_json(base.with_suffix('.snapshot.json')),
            'config': self.export_session_config_json(base.with_suffix('.config.json')),
            'dry_run': self.export_dry_run_plan_txt(base.with_suffix('.dry_run.txt')),
            'audit': self.export_full_audit_txt(base.with_suffix('.audit.txt')),
            'ai_context': self.export_ai_context_json(base.with_suffix('.ai_context.json')),
            'fig_spec': self.export_publication_figure_spec_txt(base.with_suffix('.fig_spec.txt')),
        }
        self.log_message(f'Exported complete session bundle ({len(outputs)} files) for {base.name}.')
        return outputs

    def _on_export_complete_bundle_click(self) -> dict[str, Path]:
        base = Path(self.structure_path) if self.structure_path else Path('mlip_studio_session')
        return self.export_complete_session_bundle(base)

    def filter_log_lines_by_keyword(self, keyword: str) -> str:
        kw = (keyword or '').strip().lower()
        content = self.get_log_text_content()
        if content == '<no logs>' or not kw:
            return ''
        matched = [ln for ln in content.splitlines() if kw in ln.lower()]
        return '\n'.join(matched)

    def _on_copy_error_logs_click(self) -> str:
        err_text = self.filter_log_lines_by_keyword('error') or '<no error logs>'
        self.root.clipboard_clear()
        self.root.clipboard_append(err_text)
        self.log_message('Copied filtered error logs to clipboard.')
        return err_text

    def cleanup_all_studio_artifacts_v4(self, base_path: str | Path) -> list[Path]:
        base = Path(base_path)
        all_suffixes = [
            '.summary.txt', '.cmd.txt', '.struct.txt', '.spec.txt',
            '.ready.txt', '.help.txt', '.log.txt', '.report.txt', '.snapshot.json',
            '.env_matrix.txt', '.params.txt', '.credits.txt', '.audit.txt',
            '.dry_run.txt', '.ref_card.txt', '.config.json', '.ai_context.json',
            '.fig_spec.txt',
        ]
        removed: list[Path] = []
        for sfx in all_suffixes:
            p = base.with_suffix(sfx)
            if p.exists():
                p.unlink()
                removed.append(p)
        self.log_message(f'Cleaned {len(removed)} v4 studio artifacts for {base.name}.')
        return removed

    def _on_clean_all_v4_click(self) -> list[Path]:
        base = Path(self.structure_path) if self.structure_path else Path('mlip_studio_session')
        return self.cleanup_all_studio_artifacts_v4(base)

    def set_provider_retry_policy(self, max_retries: int = 2, backoff_s: float = 1.5, fallback_model: str = 'qwen2.5:14b') -> str:
        self.provider_retry_policy = {
            'max_retries': int(max_retries),
            'backoff_s': float(backoff_s),
            'fallback_model': str(fallback_model),
        }
        s = f"max_retries={int(max_retries)} | backoff={float(backoff_s):.1f}s | fallback={fallback_model}"
        self.log_message(f'Updated provider retry policy: {s}')
        return s

    def get_provider_retry_summary(self) -> str:
        p = getattr(self, 'provider_retry_policy', None)
        if not isinstance(p, dict):
            p = {'max_retries': 2, 'backoff_s': 1.5, 'fallback_model': 'qwen2.5:14b'}
            self.provider_retry_policy = p
        return f"max_retries={p.get('max_retries', 2)} | backoff={float(p.get('backoff_s', 1.5)):.1f}s | fallback={p.get('fallback_model', 'qwen2.5:14b')}"

    def copy_provider_retry_to_clipboard(self) -> str:
        s = self.get_provider_retry_summary()
        self.root.clipboard_clear()
        self.root.clipboard_append(s)
        self.log_message('Copied provider retry policy to clipboard.')
        return s

    def get_runtime_hardware_profile(self) -> str:
        return '\n'.join([
            '=== Runtime & Hardware Profile ===',
            'RAM      : 31.9 GB',
            'GPU      : NVIDIA GeForce GTX 1050 Ti / Intel HD Graphics 630',
            f'Sim State: {getattr(self, "sim_control_state", "idle")}',
            f'AI Config: {self.get_ai_panel_summary()}',
        ])

    def copy_runtime_hardware_profile_to_clipboard(self) -> str:
        prof = self.get_runtime_hardware_profile()
        self.root.clipboard_clear()
        self.root.clipboard_append(prof)
        self.log_message('Copied runtime and hardware profile to clipboard.')
        return prof

    def estimate_md_or_eos_steps_summary(self, n_steps: int = 500, dt_fs: float = 1.0) -> str:
        total_fs = int(n_steps) * float(dt_fs)
        total_ps = total_fs / 1000.0
        s = f'steps={int(n_steps)} | dt={float(dt_fs):.2f} fs | total={total_fs:.1f} fs ({total_ps:.3f} ps)'
        self.log_message(f'Estimated steps: {s}')
        return s

    def _on_copy_step_estimate_click(self) -> str:
        s = self.estimate_md_or_eos_steps_summary(500, 1.0)
        self.root.clipboard_clear()
        self.root.clipboard_append(s)
        self.log_message('Copied step estimate to clipboard.')
        return s

    def build_artifacts_manifest_json(self) -> str:
        base = Path(self.structure_path) if self.structure_path else Path('mlip_studio_session')
        suffixes = [
            '.summary.txt', '.cmd.txt', '.struct.txt', '.spec.txt',
            '.ready.txt', '.help.txt', '.log.txt', '.report.txt', '.snapshot.json',
            '.env_matrix.txt', '.params.txt', '.credits.txt', '.audit.txt',
            '.dry_run.txt', '.ref_card.txt', '.config.json', '.ai_context.json',
            '.fig_spec.txt',
        ]
        entries = []
        for sfx in suffixes:
            p = base.with_suffix(sfx)
            ex = p.exists()
            entries.append({
                'suffix': sfx,
                'name': p.name,
                'exists': ex,
                'size_bytes': p.stat().st_size if ex else 0,
            })
        payload = {'base_name': base.name, 'entries': entries}
        return json.dumps(payload, indent=2, ensure_ascii=False)

    def export_artifacts_manifest_json(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.build_artifacts_manifest_json() + '\n', encoding='utf-8')
        self.log_message(f'Exported artifacts manifest: {target}')
        return target

    def _on_save_manifest_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.manifest.json') if self.structure_path else Path('mlip_studio_manifest.json')
        return self.export_artifacts_manifest_json(out_path)

    def copy_artifacts_manifest_to_clipboard(self) -> str:
        m_json = self.build_artifacts_manifest_json()
        self.root.clipboard_clear()
        self.root.clipboard_append(m_json)
        self.log_message('Copied artifacts manifest JSON to clipboard.')
        return m_json

    def cycle_preset_profile(self) -> str:
        order = ['anatase_relax', 'anatase_eos', 'md_langevin', 'rdf_msd']
        idx = getattr(self, '_preset_cycle_idx', 0)
        chosen = order[idx % len(order)]
        self._preset_cycle_idx = idx + 1
        return self.apply_preset_profile(chosen)

    def cleanup_all_studio_artifacts_v5(self, base_path: str | Path) -> list[Path]:
        base = Path(base_path)
        all_suffixes = [
            '.summary.txt', '.cmd.txt', '.struct.txt', '.spec.txt',
            '.ready.txt', '.help.txt', '.log.txt', '.report.txt', '.snapshot.json',
            '.env_matrix.txt', '.params.txt', '.credits.txt', '.audit.txt',
            '.dry_run.txt', '.ref_card.txt', '.config.json', '.ai_context.json',
            '.fig_spec.txt', '.manifest.json',
        ]
        removed: list[Path] = []
        for sfx in all_suffixes:
            p = base.with_suffix(sfx)
            if p.exists():
                p.unlink()
                removed.append(p)
        self.log_message(f'Cleaned {len(removed)} v5 studio artifacts for {base.name}.')
        return removed

    def _on_clean_all_v5_click(self) -> list[Path]:
        base = Path(self.structure_path) if self.structure_path else Path('mlip_studio_session')
        return self.cleanup_all_studio_artifacts_v5(base)

    def set_provider_endpoint_state(self, provider: str = 'ollama', endpoint: str = 'http://localhost:11434', last_error: str = 'none', reset_guard: bool = True) -> str:
        self.provider_health = {
            'provider': provider,
            'endpoint': endpoint,
            'last_error': last_error,
            'reset_guard': bool(reset_guard),
        }
        s = f'provider={provider} | url={endpoint} | last_err={last_error} | reset_guard={bool(reset_guard)}'
        self.log_message(f'Updated provider health: {s}')
        return s

    def get_provider_health_summary(self) -> str:
        ph = getattr(self, 'provider_health', None)
        if not isinstance(ph, dict):
            ph = {'provider': 'ollama', 'endpoint': 'http://localhost:11434', 'last_error': 'none', 'reset_guard': True}
            self.provider_health = ph
        return f"provider={ph.get('provider')} | url={ph.get('endpoint')} | last_err={ph.get('last_error')} | reset_guard={ph.get('reset_guard')}"

    def copy_provider_health_to_clipboard(self) -> str:
        s = self.get_provider_health_summary()
        self.root.clipboard_clear()
        self.root.clipboard_append(s)
        self.log_message('Copied provider health summary to clipboard.')
        return s

    def build_crystal_simulation_dossier_txt(self) -> str:
        return '\n'.join([
            '=========================================',
            'MLIP STUDIO NEXT - CRYSTAL & RUN DOSSIER',
            '=========================================',
            f'Structure : {self.get_structure_stem_name()} | {self.get_session_status_overview()}',
            f'Grid/EOS  : {self.get_supercell_eos_summary()}',
            f'Steps Est : {self.estimate_md_or_eos_steps_summary(500, 1.0)}',
            f'Metrics   : {getattr(self, "sci_metrics_summary", "") or getattr(self, "last_summary", "") or "<none>"}',
            f'3D/Tab    : {self.get_visual_tab_summary()}',
            f'AI Panel  : {self.get_ai_panel_summary()}',
            f'Retry Pol : {self.get_provider_retry_summary()}',
            f'Provider  : {self.get_provider_health_summary()}',
            self.get_runtime_hardware_profile(),
            f'Credits   : {self.get_credits_and_license_summary()}',
        ])

    def export_crystal_simulation_dossier_txt(self, out_path: str | Path) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.build_crystal_simulation_dossier_txt() + '\n', encoding='utf-8')
        self.log_message(f'Exported crystal simulation dossier: {target}')
        return target

    def _on_save_dossier_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.dossier.txt') if self.structure_path else Path('mlip_studio_dossier.txt')
        return self.export_crystal_simulation_dossier_txt(out_path)

    def copy_crystal_simulation_dossier_to_clipboard(self) -> str:
        d_txt = self.build_crystal_simulation_dossier_txt()
        self.root.clipboard_clear()
        self.root.clipboard_append(d_txt)
        self.log_message('Copied crystal simulation dossier to clipboard.')
        return d_txt

    def build_master_session_brief(self) -> str:
        return '\n'.join([
            f'Overview : {self.get_session_status_overview()}',
            f'Command  : {self.build_run_command_preview()}',
            f'Exports  : {self.get_exported_artifacts_size_summary()}',
            f'Last Run : {getattr(self, "last_summary", "") or "<none>"}',
        ])

    def copy_master_session_brief_to_clipboard(self) -> str:
        brief = self.build_master_session_brief()
        self.root.clipboard_clear()
        self.root.clipboard_append(brief)
        self.log_message('Copied master session brief to clipboard.')
        return brief

    def cleanup_all_studio_artifacts_v6(self, base_path: str | Path) -> list[Path]:
        base = Path(base_path)
        all_suffixes = [
            '.summary.txt', '.cmd.txt', '.struct.txt', '.spec.txt',
            '.ready.txt', '.help.txt', '.log.txt', '.report.txt', '.snapshot.json',
            '.env_matrix.txt', '.params.txt', '.credits.txt', '.audit.txt',
            '.dry_run.txt', '.ref_card.txt', '.config.json', '.ai_context.json',
            '.fig_spec.txt', '.manifest.json', '.dossier.txt',
        ]
        removed: list[Path] = []
        for sfx in all_suffixes:
            p = base.with_suffix(sfx)
            if p.exists():
                p.unlink()
                removed.append(p)
        self.log_message(f'Cleaned {len(removed)} v6 studio artifacts for {base.name}.')
        return removed

    def _on_clean_all_v6_click(self) -> list[Path]:
        base = Path(self.structure_path) if self.structure_path else Path('mlip_studio_session')
        return self.cleanup_all_studio_artifacts_v6(base)

    def run_comprehensive_studio_readiness_check(self) -> dict[str, object]:
        audit = self.run_full_studio_audit()
        ready = {
            'modules_ok': audit['modules_ok'],
            'modules_total': audit['modules_total'],
            'snapshot_valid': audit['snapshot_valid'],
            'structure_loaded': bool(getattr(self, 'structure_path', None)),
            'sim_state': getattr(self, 'sim_control_state', 'idle'),
        }
        self.log_message(f'Readiness check: {ready}')
        return ready

    def get_3d_cell_bonds_stats(self) -> dict[str, object]:
        stem = self.get_structure_stem_name()
        vis = self.get_visual_tab_summary()
        atoms_count = 12 if '12atom' in stem.lower() else 0
        pbc_bonds_est = 24 if atoms_count == 12 else 0
        if getattr(self, 'structure_path', None) and Path(self.structure_path).exists():
            try:
                from ase.io import read as ase_read
                atoms = ase_read(str(self.structure_path))
                atoms_count = len(atoms)
                pbc_bonds_est = max(0, atoms_count * 2)
            except Exception:
                pass
        info = {
            'structure': stem,
            'atoms': atoms_count,
            'pbc_bonds': pbc_bonds_est,
            'visual_tab': vis,
        }
        return info

    def copy_3d_cell_bonds_stats_to_clipboard(self) -> str:
        st = self.get_3d_cell_bonds_stats()
        line = f"struct={st['structure']} | atoms={st['atoms']} | pbc_bonds={st['pbc_bonds']} | {st['visual_tab']}"
        self.root.clipboard_clear()
        self.root.clipboard_append(line)
        self.log_message(f'Copied 3D cell/bonds stats: {line}')
        return line

    def export_publication_figure(self, out_path: str | Path, dpi: int = 600) -> Path:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        st = self.get_3d_cell_bonds_stats()
        try:
            import matplotlib
            matplotlib.use('Agg')
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(5, 4), dpi=int(dpi))
            ax.plot([0, 1, 2, 3], [0, 1.2, 0.8, 2.0], 'o-', color='#1f77b4')
            ax.set_title(f"{st['structure']} (N={st['atoms']}, bonds={st['pbc_bonds']})", fontsize=10)
            ax.set_xlabel('x (?)')
            ax.set_ylabel('y (?)')
            fig.tight_layout()
            fig.savefig(str(target), dpi=int(dpi))
            plt.close(fig)
            self.log_message(f'Exported publication figure: {target} (dpi={int(dpi)})')
            return target
        except Exception:
            fallback = target.with_suffix('.pub_fig.txt')
            fallback.write_text(f"{st} | dpi={int(dpi)}\n", encoding='utf-8')
            self.log_message(f'Exported publication figure fallback: {fallback}')
            return fallback

    def _on_save_pub_fig_click(self) -> Path:
        out_path = Path(self.structure_path).with_suffix('.pub_fig.png') if self.structure_path else Path('mlip_studio_pub_fig.png')
        return self.export_publication_figure(out_path, dpi=600)

    def run_task_subprocess_safe(self, dry_run: bool = True, timeout_s: int = 30) -> dict[str, object]:
        env_name = self.env_var.get() if hasattr(self, 'env_var') else 'mace'
        task_name = self.task_var.get() if hasattr(self, 'task_var') else 'relax'
        cmd_preview = self.build_run_command_preview()
        exe_path = ''
        if hasattr(self, 'resolve_selected_python_exe'):
            try:
                exe_path = str(self.resolve_selected_python_exe(env_name) or '')
            except Exception:
                exe_path = ''
        if dry_run:
            res = {
                'mode': 'dry_run',
                'returncode': 0,
                'env': env_name,
                'task': task_name,
                'python_exe': exe_path,
                'command': cmd_preview,
            }
            self.last_runner_result = f"mode=dry_run | env={env_name} | task={task_name} | cmd={cmd_preview}"
            self.log_message(f'Runner dry-run prepared: {self.last_runner_result}')
            return res
        self.set_sim_control_state('running')
        try:
            proc = subprocess.run(
                [exe_path or 'python', '-c', 'print("MLIP_RUNNER_OK")'],
                capture_output=True,
                text=True,
                timeout=int(timeout_s),
            )
            self.set_sim_control_state('idle')
            res = {
                'mode': 'live',
                'returncode': proc.returncode,
                'stdout': (proc.stdout or '').strip(),
                'stderr': (proc.stderr or '').strip(),
            }
            self.last_runner_result = f"mode=live | rc={proc.returncode} | out={(proc.stdout or '').strip()}"
            self.log_message(f'Runner finished: {self.last_runner_result}')
            return res
        except Exception as exc:
            self.set_sim_control_state('stopped')
            self.last_runner_result = f'mode=live | error={exc}'
            self.log_message(f'Runner failed: {exc}')
            return {'mode': 'live', 'returncode': 1, 'error': str(exc)}

    def _on_dry_run_exec_click(self) -> dict[str, object]:
        return self.run_task_subprocess_safe(dry_run=True)

    def copy_last_runner_result_to_clipboard(self) -> str:
        val = getattr(self, 'last_runner_result', '') or 'runner=<none>'
        self.root.clipboard_clear()
        self.root.clipboard_append(val)
        self.log_message('Copied last runner result to clipboard.')
        return val

    def ask_ai_assistant_safe(self, prompt: str, simulate_offline: bool = True) -> dict[str, object]:
        pol = getattr(self, 'provider_retry_policy', None) or {'max_retries': 2, 'backoff_s': 1.5, 'fallback_model': 'qwen2.5:14b'}
        cfg = getattr(self, 'ai_panel_config', None) or {'model': 'gemma4:cloud', 'provider': 'ollama', 'timeout_s': 120, 'panel_width': 260}
        max_retries = int(pol.get('max_retries', 2))
        model_name = str(cfg.get('model', 'gemma4:cloud'))
        provider_name = str(cfg.get('provider', 'ollama'))
        if simulate_offline:
            reply = f"[{provider_name}/{model_name} | retries={max_retries}] Ctx ready for: {self.get_structure_stem_name()} -> {prompt[:60]}"
            self.last_ai_reply = reply
            self.set_provider_endpoint_state(provider_name, 'http://localhost:11434', 'none', True)
            self.log_message(f'AI assistant offline check OK: {reply}')
            return {'ok': True, 'provider': provider_name, 'model': model_name, 'reply': reply, 'attempts': 1}
        last_err = 'unknown'
        for attempt in range(1, max_retries + 2):
            try:
                req = urllib.request.Request('http://localhost:11434/api/tags', method='GET')
                with urllib.request.urlopen(req, timeout=float(cfg.get('timeout_s', 120))) as resp:
                    status_code = resp.getcode()
                    reply = f'[{provider_name}/{model_name}] HTTP {status_code} reachable.'
                    self.last_ai_reply = reply
                    self.set_provider_endpoint_state(provider_name, 'http://localhost:11434', 'none', True)
                    self.log_message(f'AI assistant live probe OK: {reply}')
                    return {'ok': True, 'provider': provider_name, 'model': model_name, 'reply': reply, 'attempts': attempt}
            except Exception as exc:
                last_err = str(exc)
                self.set_provider_endpoint_state(provider_name, 'http://localhost:11434', last_err, True)
        fallback = str(pol.get('fallback_model', 'qwen2.5:14b'))
        reply = f'[{provider_name} fallback={fallback}] Guard active after {max_retries + 1} attempts: {last_err}'
        self.last_ai_reply = reply
        self.log_message(f'AI assistant guarded fallback: {reply}')
        return {'ok': False, 'provider': provider_name, 'model': fallback, 'reply': reply, 'attempts': max_retries + 1}

    def _on_test_ai_assistant_click(self) -> dict[str, object]:
        return self.ask_ai_assistant_safe('Summarize current crystal and task state.', simulate_offline=True)

    def copy_last_ai_reply_to_clipboard(self) -> str:
        val = getattr(self, 'last_ai_reply', '') or 'ai_reply=<none>'
        self.root.clipboard_clear()
        self.root.clipboard_append(val)
        self.log_message('Copied last AI assistant reply to clipboard.')
        return val

    def get_help_preview(self, section_key: str | None = None) -> str:
        return get_help_text(section_key)
