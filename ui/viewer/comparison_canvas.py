from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Callable

try:
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    HAS_MPL = True
except Exception:
    HAS_MPL = False

from services.i18n import decimals
from services.i18n.decimals import shown
from services.i18n.i18n import t
from ui.textsize import fnt


def difference_text(comp: dict[str, Any], limit: int = 0, sep: str = "  |  ") -> str:
    """"ΔFinal energy = -0.12 eV  |  …": the differences of a comparison under the names the Inspector uses for the quantities."""
    out = []
    for key, v in list((comp or {}).get("deltas", {}).items())[:limit or None]:
        key = key.replace("delta_", "", 1)
        name = t("ins_q_" + key)
        name, _, unit = (key if name == "ins_q_" + key else name).partition(" (")
        out.append(shown(f"Δ{name} = {v:+.4g}{' ' + unit[:-1] if unit.endswith(')') else ''}"))
    return sep.join(out)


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

        from ui import theme as _th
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

        ttk.Button(row, text="Compare", command=self._trigger_compare, style="Accent.TButton").pack(side="left", padx=(0, 8))

        self.summary_lbl = ttk.Label(bar, text="Ready", font=fnt("Segoe UI", 9, "bold"), foreground=_th.palette()["accent"])
        self.summary_lbl.pack(anchor="w", padx=(2, 0), pady=(2, 0))

        self.delta_banner = tk.Label(
            self,
            text="",
            anchor="w",
            bg=_th.palette()["surface"],
            fg=_th.palette()["ink"],
            font=fnt("Consolas", 9),
            padx=10,
            pady=5,
            justify="left",
        )
        self.delta_banner.bind("<Configure>", lambda e: self.delta_banner.configure(wraplength=max(200, e.width - 24)), add="+")
        self.delta_banner.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        self.delta_banner.grid_remove()                      # shown with the first comparison

        if HAS_MPL:
            self.fig = Figure(figsize=(8.0, 4.4), dpi=100, facecolor=_th.palette()["surface"])
            self.mpl_canvas = FigureCanvasTkAgg(self.fig, master=self)
            self.mpl_canvas.get_tk_widget().configure(bg=_th.palette()["surface"], highlightthickness=0)
            self.mpl_canvas.get_tk_widget().grid(row=2, column=0, sticky="nsew")
            self.bind("<<ThemeChanged>>", lambda _e: self.after_idle(lambda: self.winfo_exists() and self.redraw()), add="+")
        else:
            self.fallback_canvas = tk.Canvas(self, bg=_th.palette()["surface"], highlightthickness=1, highlightbackground=_th.palette()["line"])
            self.fallback_canvas.grid(row=2, column=0, sticky="nsew")
        self.redraw()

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
        self.summary_lbl.configure(text=f"{lid} ↔ {rid}")
        self.delta_banner.grid()
        self.redraw()

    def _banner(self) -> str:
        """The two results and the differences of their first numbers, in the language of the window."""
        sides = [f"{getattr(r, 'result_id', '?')} ({getattr(r, 'model_name', '')})" for r in (self._last_left, self._last_right)]
        return "  ↔  ".join(sides) + "   |   " + (difference_text(self._last_comp, 4, " | ") or t("cmp_no_numbers"))

    def _extract_curve(self, res: Any) -> tuple[list[float], list[float], str, str, str]:
        if res is None:
            return self._no_curve("—")
        cond = getattr(res, "conditions", {}) or {}
        rid = getattr(res, "result_id", "Result")
        kind = getattr(res, "kind", "")

        if kind == "EOS":
            vols = cond.get("volumes")
            enes = cond.get("energies")
            if isinstance(vols, list) and isinstance(enes, list) and len(vols) == len(enes) and len(vols) >= 3:
                return [float(x) for x in vols], [float(y) for y in enes], t("cmp_ax_volume"), t("cmp_ax_energy"), f"{rid} (B0={res.bulk_modulus_gpa:.1f} GPa)"
            return self._no_curve(rid)

        if kind in ("OPT", "CELL"):
            steps = [x for x in (cond.get("opt_steps") or []) if x.get("energy_ev") is not None]
            if len(steps) >= 2:
                return ([float(x.get("step", i)) for i, x in enumerate(steps)], [float(x["energy_ev"]) for x in steps],
                        t("cmp_ax_step"), "E (eV)", f"{rid} (E={res.final_energy_ev:.5f} eV)")
            return self._no_curve(rid)

        if kind == "RDF":
            rv = cond.get("r_vals")
            gv = cond.get("g_vals")
            if isinstance(rv, list) and isinstance(gv, list) and len(rv) == len(gv) and len(rv) >= 3:
                return [float(x) for x in rv], [float(y) for y in gv], "r (Å)", "g(r)", f"{rid} ({t('cmp_peak')}={res.peak_position_a:.2f} Å)"
            return self._no_curve(rid)

        if kind == "MD":
            ts = cond.get("times")
            temps = cond.get("temps")
            if isinstance(ts, list) and isinstance(temps, list) and len(ts) == len(temps) and len(ts) >= 2:
                return [float(x) for x in ts], [float(y) for y in temps], t("cmp_ax_time"), "T (K)", f"{rid} (<T>={res.avg_temp_k:.1f} K)"

        if kind == "MSD":
            ts = cond.get("times")
            msds = cond.get("msds")
            if isinstance(ts, list) and isinstance(msds, list) and len(ts) == len(msds) and len(ts) >= 2:
                return [float(x) for x in ts], [float(y) for y in msds], t("cmp_ax_time"), "MSD (Å²)", f"{rid} (D={res.diffusion_coeff_cm2_s:.2e})"

        return self._no_curve(rid)

    @staticmethod
    def _no_curve(rid: str) -> tuple[list[float], list[float], str, str, str]:
        """Only calculated points are ever drawn: a result without them gets an empty plot that says so."""
        return [], [], "", "", rid

    def redraw(self) -> None:
        if not HAS_MPL:
            return
        from ui import theme as _th
        p, left, right = _th.palette(), _th.palette()["accent"], "#D9730D"
        self.fig.clear()
        self.fig.set_facecolor(p["surface"])
        self.summary_lbl.configure(foreground=p["accent"])
        self.mpl_canvas.get_tk_widget().configure(bg=p["surface"])
        if self._last_left is None and self._last_right is None:            # nothing compared yet: one line, no empty axes
            self.fig.text(0.5, 0.5, t("cmp_empty"), ha="center", va="center", color=p["muted"], fontsize=10)
            self.mpl_canvas.draw_idle()
            return
        self.delta_banner.configure(text=self._banner())
        lx, ly, xl, yl, l_title = self._extract_curve(self._last_left)
        rx, ry, xr, yr, r_title = self._extract_curve(self._last_right)

        def _curve(ax, xs, ys, *style, **kw) -> None:
            if xs:
                ax.plot(xs, ys, *style, **kw)
            else:                                                          # no empty axes from 0 to 1 around the sentence
                ax.set_axis_off()
                ax.text(0.5, 0.5, t("cmp_no_curve"), transform=ax.transAxes, ha="center", va="center", color=p["muted"], fontsize=9)

        def _style_ax(ax, xlabel: str, ylabel: str, title: str) -> None:
            ax.set_facecolor(p["surface"])
            ax.tick_params(colors=p["muted"], labelsize=8)
            for sp in ax.spines.values():
                sp.set_color(p["muted"])
            ax.set_xlabel(xlabel, color=p["ink"], fontsize=9)
            ax.set_ylabel(ylabel, color=p["ink"], fontsize=9)
            ax.set_title(title, color=p["ink"], fontsize=10, fontweight="bold", pad=8)
            ax.grid(True, color=p["line"], linewidth=0.6)

        if self.overlay_var.get() and lx and rx and (xl, yl) == (xr, yr):   # one pair of axes needs one quantity
            ax = self.fig.add_subplot(111)
            ax.plot(lx, ly, "-o", ms=3, lw=2.0, color=left, label=l_title)
            ax.plot(rx, ry, "--s", ms=3, lw=2.0, color=right, label=r_title)
            _style_ax(ax, xl, yl, f"{l_title}  ·  {r_title}")
            leg = ax.legend(facecolor=p["surface"], edgecolor=p["line"], labelcolor=p["ink"], fontsize=8)
            leg.get_frame().set_alpha(0.9)
        else:
            ax1 = self.fig.add_subplot(121)
            ax2 = self.fig.add_subplot(122)
            _curve(ax1, lx, ly, "-o", ms=3, lw=2.0, color=left)
            _style_ax(ax1, xl, yl, l_title)
            _curve(ax2, rx, ry, "-s", ms=3, lw=2.0, color=right)
            _style_ax(ax2, xr, yr, r_title)

        decimals.figure(self.fig)
        self.fig.set_layout_engine("tight", pad=1.6)             # again at every drawing: the pane changes its size
        self.mpl_canvas.draw_idle()
