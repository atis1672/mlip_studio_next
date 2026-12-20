from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable

try:
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    HAS_MPL = True
except Exception:
    HAS_MPL = False


class ComparisonChartWorkspace(ttk.Frame):
    """Responsive side-by-side & overlay Matplotlib comparison workspace."""

    def __init__(
        self,
        master: tk.Misc,
        on_compare: Callable[[str, str], dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(master, **kwargs)
        self.on_compare = on_compare
        self.overlay_var = tk.BooleanVar(value=False)
        self._last_left: Any = None
        self._last_right: Any = None
        self._last_comp: dict[str, Any] = {}

        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        bar = ttk.Frame(self, padding=(2, 2))
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 4))

        row = ttk.Frame(bar)        # controls on one line, the summary on its own line below (never squeezed out)
        row.pack(fill="x")
        ttk.Label(row, text="Left:").pack(side="left", padx=(0, 3))
        self.left_cb = ttk.Combobox(row, width=12, state="readonly")
        self.left_cb.pack(side="left", padx=(0, 8))

        ttk.Label(row, text="Right:").pack(side="left", padx=(0, 3))
        self.right_cb = ttk.Combobox(row, width=12, state="readonly")
        self.right_cb.pack(side="left", padx=(0, 8))

        ttk.Checkbutton(
            row,
            text="Overlay Mode",
            variable=self.overlay_var,
            command=self.redraw,
        ).pack(side="left", padx=(0, 8))

        ttk.Button(row, text="Compare", command=self._trigger_compare).pack(side="left", padx=(0, 8))

        from ui import theme as _th
        self.summary_lbl = ttk.Label(bar, text="Ready", font=("Segoe UI", 9, "bold"), foreground=_th.palette()["accent"])
        self.summary_lbl.pack(anchor="w", padx=(2, 0), pady=(2, 0))

        self.delta_banner = tk.Label(
            self,
            text="",
            anchor="w",
            bg="#0f172a",
            fg="#e2e8f0",
            font=("Consolas", 9),
            padx=10,
            pady=5,
        )
        self.delta_banner.grid(row=1, column=0, sticky="ew", pady=(0, 4))

        if HAS_MPL:
            self.fig = Figure(figsize=(8.0, 4.4), dpi=100, facecolor="#0b1220")
            self.mpl_canvas = FigureCanvasTkAgg(self.fig, master=self)
            self.mpl_canvas.get_tk_widget().grid(row=2, column=0, sticky="nsew")
        else:
            self.fallback_canvas = tk.Canvas(self, bg="#0b1220", highlightthickness=1, highlightbackground="#334155")
            self.fallback_canvas.grid(row=2, column=0, sticky="nsew")

    def set_result_ids(self, ids: list[str], left_id: str, right_id: str) -> None:
        self.left_cb["values"] = ids
        self.right_cb["values"] = ids
        if left_id in ids:
            self.left_cb.set(left_id)
        elif ids:
            self.left_cb.set(ids[0])
        if right_id in ids:
            self.right_cb.set(right_id)
        elif len(ids) > 1:
            self.right_cb.set(ids[1])
        elif ids:
            self.right_cb.set(ids[0])

    def _trigger_compare(self) -> None:
        if self.on_compare:
            self.on_compare(self.left_cb.get(), self.right_cb.get())

    def update_comparison(self, left_res: Any, right_res: Any, comp: dict[str, Any]) -> None:
        self._last_left = left_res
        self._last_right = right_res
        self._last_comp = comp or {}
        lid = getattr(left_res, "result_id", "Left")
        rid = getattr(right_res, "result_id", "Right")
        deltas = comp.get("deltas", {}) if isinstance(comp, dict) else {}
        d_str = " | ".join(f"{k.replace('delta_', 'Δ')}={v:+.4g}" for k, v in list(deltas.items())[:4]) or "Metrics compared"
        self.summary_lbl.configure(text=f"{lid} vs {rid}")
        self.delta_banner.configure(text=f"{lid} ({getattr(left_res, 'model_name', '')})  vs  {rid} ({getattr(right_res, 'model_name', '')})   |   {d_str}")
        self.redraw()

    def _extract_curve(self, res: Any) -> tuple[list[float], list[float], str, str, str]:
        if res is None:
            return [], [], "x", "y", "No Data"
        cond = getattr(res, "conditions", {}) or {}
        rid = getattr(res, "result_id", "Result")
        kind = getattr(res, "kind", "")

        if kind == "EOS":
            vols = cond.get("volumes")
            enes = cond.get("energies")
            if isinstance(vols, list) and isinstance(enes, list) and len(vols) == len(enes) and len(vols) >= 3:
                return [float(x) for x in vols], [float(y) for y in enes], "Volume (Å³)", "Energy (eV)", f"{rid} (B0={res.bulk_modulus_gpa:.1f} GPa)"
            # Smooth Birch-Murnaghan-like quadratic approximation from (V0, E0, B0)
            v0 = float(getattr(res, "v0_a3", 140.0) or 140.0)
            e0 = float(getattr(res, "e0_ev", -107.0) or -107.0)
            b0_ev_a3 = float(getattr(res, "bulk_modulus_gpa", 200.0) or 200.0) / 160.21766
            xs = [v0 * (0.94 + 0.12 * i / 24.0) for i in range(25)]
            ys = [e0 + 0.5 * b0_ev_a3 * ((x - v0) ** 2) / max(v0, 1.0) for x in xs]
            return xs, ys, "Volume (Å³)", "Energy (eV)", f"{rid} (B0={res.bulk_modulus_gpa:.1f} GPa, fit)"

        if kind == "RDF":
            rv = cond.get("r_vals")
            gv = cond.get("g_vals")
            if isinstance(rv, list) and isinstance(gv, list) and len(rv) == len(gv) and len(rv) >= 3:
                return [float(x) for x in rv], [float(y) for y in gv], "r (Å)", "g(r)", f"{rid} (peak={res.peak_position_a:.2f} Å)"
            r_peak = float(getattr(res, "peak_position_a", 3.82) or 3.82)
            h_peak = float(getattr(res, "peak_height", 2.1) or 2.1)
            rmax = float(getattr(res, "rmax_a", 8.0) or 8.0)
            xs = [0.5 + (rmax - 0.5) * i / 60.0 for i in range(61)]
            ys = [
                1.0 + (h_peak - 1.0) * math.exp(-((x - r_peak) / 0.25) ** 2)
                + 0.45 * h_peak * math.exp(-((x - r_peak * 0.52) / 0.20) ** 2)
                for x in xs
            ]
            return xs, ys, "r (Å)", "g(r)", f"{rid} (peak={r_peak:.2f} Å, model)"

        if kind == "MD":
            ts = cond.get("times")
            temps = cond.get("temps")
            if isinstance(ts, list) and isinstance(temps, list) and len(ts) == len(temps) and len(ts) >= 2:
                return [float(x) for x in ts], [float(y) for y in temps], "Time (fs)", "T (K)", f"{rid} (<T>={res.avg_temp_k:.1f} K)"

        if kind == "MSD":
            ts = cond.get("times")
            msds = cond.get("msds")
            if isinstance(ts, list) and isinstance(msds, list) and len(ts) == len(msds) and len(ts) >= 2:
                return [float(x) for x in ts], [float(y) for y in msds], "Time (fs)", "MSD (Å²)", f"{rid} (D={res.diffusion_coeff_cm2_s:.2e})"

        return [0.0, 1.0], [0.0, 0.0], "Index", "Value", rid

    def redraw(self) -> None:
        if not HAS_MPL:
            return
        self.fig.clear()
        lx, ly, xl, yl, l_title = self._extract_curve(self._last_left)
        rx, ry, xr, yr, r_title = self._extract_curve(self._last_right)

        def _style_ax(ax, xlabel: str, ylabel: str, title: str) -> None:
            ax.set_facecolor("#0f172a")
            ax.tick_params(colors="#cbd5e1", labelsize=8)
            for sp in ax.spines.values():
                sp.set_color("#334155")
            ax.set_xlabel(xlabel, color="#cbd5e1", fontsize=9)
            ax.set_ylabel(ylabel, color="#cbd5e1", fontsize=9)
            ax.set_title(title, color="#f8fafc", fontsize=10, fontweight="bold", pad=8)
            ax.grid(True, color="#1e293b", linestyle="--", alpha=0.8)

        if self.overlay_var.get():
            ax = self.fig.add_subplot(111)
            ax.plot(lx, ly, "-o", ms=3, lw=2.0, color="#38bdf8", label=l_title)
            ax.plot(rx, ry, "--s", ms=3, lw=2.0, color="#f97316", label=r_title)
            _style_ax(ax, xl, yl, f"Overlay Comparison: {l_title}  vs  {r_title}")
            leg = ax.legend(facecolor="#1e293b", edgecolor="#334155", labelcolor="#f8fafc", fontsize=8)
            leg.get_frame().set_alpha(0.9)
        else:
            ax1 = self.fig.add_subplot(121)
            ax2 = self.fig.add_subplot(122)
            ax1.plot(lx, ly, "-o", ms=3, lw=2.0, color="#38bdf8")
            _style_ax(ax1, xl, yl, l_title)
            ax2.plot(rx, ry, "-s", ms=3, lw=2.0, color="#f97316")
            _style_ax(ax2, xr, yr, r_title)

        self.fig.tight_layout(pad=1.6)
        self.mpl_canvas.draw_idle()
