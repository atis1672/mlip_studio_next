from __future__ import annotations

import tkinter as tk
from tkinter import scrolledtext, ttk
from typing import Any, Callable


MODEL_VARIANTS = {
    "MACE_MP": ["medium", "small", "large", "medium-mpa-0", "medium-omat-0", "mace-matpes-r2scan-0", "medium-0b2", "medium-0b3"],
    "MACE_OFF23": ["medium", "small", "large"],
    "MACE_POLAR": ["polar-1-m", "polar-1-s", "polar-1-l"],
    "SevenNet": ["7net-0", "7net-mf-ompa"],
    "ORB_v2": ["orb-v2"],
    "MatterSim": ["MatterSim-v1.0.0-5M"],
}

WORKFLOW_SPECS = {
    "Optimization": [
        ("Algorithm", "BFGS"),
        ("fmax (eV/A)", "0.01"),
        ("Max Steps", "200"),
        ("Cell Relax", "True"),
        ("Vibrations/ZPE", "False"),
    ],
    "EOS": [
        ("Strain Range", "0.04"),
        ("Points", "7"),
        ("Relax Ions/Cell", "True"),
        ("fmax (eV/A)", "0.02"),
    ],
    "MD": [
        ("Thermostat", "Langevin"),
        ("Temp (K)", "300"),
        ("Steps", "200"),
        ("dt (fs)", "1.0"),
        ("Supercell", "1"),
    ],
    "RDF": [
        ("rmax (A)", "6.5"),
        ("nbins", "120"),
    ],
    "MSD": [
        ("Thermostat", "Langevin"),
        ("Temp (K)", "600"),
        ("Steps", "200"),
        ("dt (fs)", "1.0"),
        ("Supercell", "1"),
    ],
}


class ComputeSetupPanel(ttk.Frame):
    """Clean Model & Hardware + Dynamic Workflow Parameters + Live Output Runner tab."""

    def __init__(
        self,
        master: tk.Misc,
        default_device: str = "cpu",
        on_queue_job: Callable[[dict[str, Any]], Any] | None = None,
        on_run_job: Callable[[dict[str, Any]], Any] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(master, **kwargs)
        self.on_queue_job = on_queue_job
        self.on_run_job = on_run_job
        self.active_structure_name = "TiO2_Anatase_12atom"
        self.active_structure_path = ""

        self.family_var = tk.StringVar(value="MACE_MP")
        self.variant_var = tk.StringVar(value="medium")
        self.device_var = tk.StringVar(value=default_device)
        self.precision_var = tk.StringVar(value="float64")
        self.d3_var = tk.StringVar(value="none")
        self.workflow_var = tk.StringVar(value="EOS")
        self.param_vars: dict[str, tk.StringVar] = {}

        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        self._build_ui()
        self._on_family_change()
        self._rebuild_workflow_params()

    def _build_ui(self) -> None:
        # 1. Model & Hardware
        mf = ttk.Labelframe(self, text="Model & Hardware", padding=8)
        mf.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 4))
        mf.columnconfigure(1, weight=1)
        mf.columnconfigure(3, weight=1)

        ttk.Label(mf, text="Model Family:").grid(row=0, column=0, sticky="w", padx=(2, 6), pady=3)
        self.family_cb = ttk.Combobox(
            mf, textvariable=self.family_var, values=list(MODEL_VARIANTS.keys()), state="readonly", width=18
        )
        self.family_cb.grid(row=0, column=1, sticky="ew", padx=(0, 14), pady=3)
        self.family_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_family_change())

        ttk.Label(mf, text="Model Variant:").grid(row=0, column=2, sticky="w", padx=(2, 6), pady=3)
        self.variant_cb = ttk.Combobox(mf, textvariable=self.variant_var, state="readonly", width=20)
        self.variant_cb.grid(row=0, column=3, sticky="ew", pady=3)
        self.variant_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_preview())

        ttk.Label(mf, text="Device:").grid(row=1, column=0, sticky="w", padx=(2, 6), pady=3)
        self.device_cb = ttk.Combobox(mf, textvariable=self.device_var, values=["cpu", "cuda"], state="readonly", width=18)
        self.device_cb.grid(row=1, column=1, sticky="ew", padx=(0, 14), pady=3)
        self.device_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_preview())

        ttk.Label(mf, text="Precision:").grid(row=1, column=2, sticky="w", padx=(2, 6), pady=3)
        self.precision_cb = ttk.Combobox(mf, textvariable=self.precision_var, values=["float64", "float32"], state="readonly", width=20)
        self.precision_cb.grid(row=1, column=3, sticky="ew", pady=3)
        self.precision_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_preview())

        ttk.Label(mf, text="D3 Dispersion:").grid(row=2, column=0, sticky="w", padx=(2, 6), pady=3)
        self.d3_cb = ttk.Combobox(mf, textvariable=self.d3_var, values=["none", "bj", "zero"], state="readonly", width=18)
        self.d3_cb.grid(row=2, column=1, sticky="ew", padx=(0, 14), pady=3)
        self.d3_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_preview())

        ttk.Label(mf, text="Workflow:").grid(row=2, column=2, sticky="w", padx=(2, 6), pady=3)
        self.wf_cb = ttk.Combobox(mf, textvariable=self.workflow_var, values=list(WORKFLOW_SPECS.keys()), state="readonly", width=20)
        self.wf_cb.grid(row=2, column=3, sticky="ew", pady=3)
        self.wf_cb.bind("<<ComboboxSelected>>", lambda _e: self._rebuild_workflow_params())

        # 2. Workflow Parameters (dynamic)
        self.wf_frame = ttk.Labelframe(self, text="Workflow Parameters", padding=8)
        self.wf_frame.grid(row=1, column=0, sticky="ew", padx=8, pady=4)

        # 3. Job Preview & Live Log
        log_f = ttk.Labelframe(self, text="Job Preview & Live Execution Log", padding=6)
        log_f.grid(row=2, column=0, sticky="nsew", padx=8, pady=4)
        log_f.columnconfigure(0, weight=1)
        log_f.rowconfigure(1, weight=1)

        self.preview_text = tk.Text(log_f, height=4, wrap="word", font=("Consolas", 9), bg="#f8fafc", relief="solid", borderwidth=1)
        self.preview_text.grid(row=0, column=0, sticky="ew", pady=(0, 6))

        self.live_log = scrolledtext.ScrolledText(
            log_f, height=10, wrap="word", font=("Consolas", 9), bg="#0f172a", fg="#e2e8f0", relief="solid", borderwidth=1
        )
        self.live_log.grid(row=1, column=0, sticky="nsew")

        # 4. Actions
        act = ttk.Frame(self, padding=(8, 4, 8, 8))
        act.grid(row=3, column=0, sticky="ew")
        ttk.Button(act, text="Clear Log", command=self.clear_log).pack(side="left")
        self.btn_run_now = tk.Button(
            act,
            text="▶ Run Simulation Now",
            bg="#15803d",
            fg="#ffffff",
            font=("Segoe UI", 9, "bold"),
            padx=12,
            pady=4,
            command=self._handle_run,
        )
        self.btn_run_now.pack(side="right", padx=(6, 0))
        ttk.Button(act, text="Queue Job", command=self._handle_queue).pack(side="right")

    def _on_family_change(self) -> None:
        opts = MODEL_VARIANTS.get(self.family_var.get(), ["medium"])
        self.variant_cb["values"] = opts
        if self.variant_var.get() not in opts:
            self.variant_var.set(opts[0])
        self.refresh_preview()

    def _rebuild_workflow_params(self) -> None:
        for ch in self.wf_frame.winfo_children():
            ch.destroy()
        self.param_vars.clear()
        wf = self.workflow_var.get()
        specs = WORKFLOW_SPECS.get(wf, WORKFLOW_SPECS["EOS"])
        self.wf_frame.columnconfigure(1, weight=1)
        self.wf_frame.columnconfigure(3, weight=1)

        for idx, (label, default_val) in enumerate(specs):
            r = idx // 2
            c = (idx % 2) * 2
            ttk.Label(self.wf_frame, text=f"{label}:").grid(row=r, column=c, sticky="w", padx=(2, 6), pady=3)
            var = tk.StringVar(value=default_val)
            self.param_vars[label] = var
            if label == "Algorithm":
                w = ttk.Combobox(self.wf_frame, textvariable=var, values=["BFGS", "LBFGS", "FIRE"], state="readonly", width=16)
            elif label == "Thermostat":
                w = ttk.Combobox(self.wf_frame, textvariable=var, values=["Langevin", "NVT-Berendsen", "NVE-VelocityVerlet"], state="readonly", width=16)
            elif label in ("Cell Relax", "Relax Ions/Cell", "Vibrations/ZPE"):
                w = ttk.Combobox(self.wf_frame, textvariable=var, values=["True", "False"], state="readonly", width=16)
            else:
                w = ttk.Entry(self.wf_frame, textvariable=var, width=18)
            w.grid(row=r, column=c + 1, sticky="ew", padx=(0, 14), pady=3)
            var.trace_add("write", lambda *_args: self.refresh_preview())

        self.refresh_preview()

    def set_structure(self, name: str, path: str) -> None:
        self.active_structure_name = name
        self.active_structure_path = path
        self.refresh_preview()

    def get_job_spec(self) -> dict[str, Any]:
        return {
            "structure_name": self.active_structure_name,
            "structure_path": self.active_structure_path,
            "model_family": self.family_var.get(),
            "model_variant": self.variant_var.get(),
            "device": self.device_var.get(),
            "precision": self.precision_var.get(),
            "d3_dispersion": self.d3_var.get(),
            "workflow": self.workflow_var.get(),
            "params": {k: v.get() for k, v in self.param_vars.items()},
        }

    def refresh_preview(self) -> None:
        spec = self.get_job_spec()
        p_str = " | ".join(f"{k}={v}" for k, v in spec["params"].items())
        txt = (
            f"Structure: {spec['structure_name']} ({spec['structure_path'] or 'no path'})\n"
            f"Model    : {spec['model_family']} / {spec['model_variant']} | Device: {spec['device']} | Precision: {spec['precision']} | D3: {spec['d3_dispersion']}\n"
            f"Workflow : {spec['workflow']} -> {p_str}"
        )
        self.preview_text.configure(state="normal")
        self.preview_text.delete("1.0", "end")
        self.preview_text.insert("1.0", txt)
        self.preview_text.configure(state="disabled")

    def append_log(self, text: str) -> None:
        self.live_log.insert("end", text)
        self.live_log.see("end")

    def clear_log(self) -> None:
        self.live_log.delete("1.0", "end")

    def _handle_queue(self) -> None:
        if self.on_queue_job:
            self.on_queue_job(self.get_job_spec())

    def _handle_run(self) -> None:
        if self.on_run_job:
            self.on_run_job(self.get_job_spec())
