"""Workbench window: simple kinetic Monte Carlo from NEB barriers (plan stage 10b).

The numbers come from ``core.reports.kmc``; this window keeps the list of hops (typed in or taken from the NEB steps of
a Workbench run), runs the simulation at the temperatures given and saves a CSV, an Arrhenius plot and the report.
"""
from __future__ import annotations

import json
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from services.i18n import decimals
from services.i18n.decimals import shown
from services.i18n import i18n
from services.i18n.i18n import t
from ui.textsize import fit_table, fnt, px
from ui.widgets import ScrolledText

COLS = ("from", "to", "ea", "nu", "disp", "m", "label")


def _num(s: str, default=None):
    try:
        return float(str(s).strip().replace(",", "."))
    except (TypeError, ValueError):
        return default


def parse_temps(s: str) -> list[float]:
    """'300; 400; 500' or '300 400 500' (';' or spaces; a comma is a decimal point, as everywhere in the program)."""
    out = []
    for tok in str(s).replace(";", " ").split():
        v = _num(tok)
        if v is None or v <= 0:
            raise ValueError(tok)
        out.append(v)
    return out


class KMCDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc, out_dir: Path | None = None) -> None:
        super().__init__(master)
        self.title(t("kmc_title"))
        self.transient(master.winfo_toplevel())
        self.out_dir = Path(out_dir) if out_dir else None
        self.rows: list[dict] = []
        self.result: dict | None = None
        self.report_text = ""
        self._busy = False
        self.v = {k: tk.StringVar(value=d) for k, d in (("from", "A"), ("to", "A"), ("ea", "0.5"), ("nu", "10"), ("disp", "2.0"),
                                                         ("m", "1"), ("label", ""))}
        self.iso_var = tk.BooleanVar(value=True)
        self.temps_var = tk.StringVar(value="300; 400; 500; 600")
        self.walkers_var = tk.StringVar(value="200")
        self.hops_var = tk.StringVar(value="2000")
        self.seed_var = tk.StringVar(value="0")
        self.status_var = tk.StringVar(value="")
        self._build()
        self.geometry(f"{px(900)}x700")

    # ---- layout --------------------------------------------------------------------------------------------------
    def _build(self) -> None:
        frm = ttk.Frame(self, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(0, weight=1)
        ttk.Label(frm, text=t("kmc_intro"), wraplength=860, justify="left").grid(row=0, column=0, sticky="w", pady=(0, 8))
        box = ttk.LabelFrame(frm, text=t("kmc_events"), padding=6)
        box.grid(row=1, column=0, sticky="nsew")
        box.columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(box, columns=COLS, show="headings", height=6)
        for c, w in zip(COLS, (100, 80, 70, 60, 272, 40, 150)):
            self.tree.heading(c, text=t(f"kmc_col_{c}"))
            self.tree.column(c, width=w, anchor="w")
        fit_table(self.tree)
        self.tree.grid(row=0, column=0, columnspan=2, sticky="nsew")
        from ui.widgets import EmptyHint
        self._empty_hint = EmptyHint(self.tree, lambda: t("kmc_empty"))      # what to do when the table is empty
        form = ttk.Frame(box)
        form.grid(row=1, column=0, sticky="w", pady=(6, 0))
        for i, (k, wd) in enumerate((("from", 6), ("to", 6), ("ea", 7), ("nu", 6), ("disp", 18), ("m", 4), ("label", 16))):
            ttk.Label(form, text=t(f"kmc_col_{k}")).grid(row=0, column=i, sticky="w", padx=2)
            ttk.Entry(form, textvariable=self.v[k], width=wd).grid(row=1, column=i, sticky="w", padx=2)
        ttk.Checkbutton(form, text=t("kmc_iso"), variable=self.iso_var).grid(row=2, column=0, columnspan=4, sticky="w", pady=(2, 0))
        from ui.widgets import FlowFrame
        bb = FlowFrame(box)
        bb.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        bb.add(ttk.Button(bb, text=t("kmc_add"), command=self.add_from_form))
        bb.add(ttk.Button(bb, text=t("kmc_import"), command=self.import_results))
        bb.add(ttk.Button(bb, text=t("kmc_remove"), command=self.remove_selected))
        bb.add(ttk.Button(bb, text=t("kmc_cubic"), command=self.add_cubic_example))
        run = ttk.Frame(frm)
        run.grid(row=2, column=0, sticky="w", pady=8)
        for i, (k, var, wd) in enumerate((("kmc_temps", self.temps_var, 22), ("kmc_walkers", self.walkers_var, 6),
                                          ("kmc_hops", self.hops_var, 7), ("kmc_seed", self.seed_var, 5))):
            ttk.Label(run, text=t(k)).grid(row=0, column=2 * i, sticky="w", padx=(0 if i == 0 else 10, 3))
            ttk.Entry(run, textvariable=var, width=wd).grid(row=0, column=2 * i + 1, sticky="w")
        btns = ttk.Frame(frm)
        btns.grid(row=3, column=0, sticky="ew")
        self.btn_run = ttk.Button(btns, text=t("kmc_run"), style="Run.TButton", command=self.run)
        self.btn_run.pack(side="left")
        self.btn_save = ttk.Button(btns, text=t("kmc_save"), command=self.save, state="disabled")
        self.btn_save.pack(side="left", padx=6)
        ttk.Button(btns, text=t("gc_close"), command=self.destroy).pack(side="right")
        ttk.Label(btns, textvariable=self.status_var).pack(side="left", padx=10)
        self.txt = ScrolledText(frm, wrap="word", font=fnt("Consolas", 9), height=14)
        self.txt.grid(row=4, column=0, sticky="nsew", pady=(8, 0))
        frm.rowconfigure(4, weight=1)
        frm.rowconfigure(1, weight=0)

    # ---- events ---------------------------------------------------------------------------------------------------
    def _refresh(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.rows):
            disp = (f"({', '.join(f'{x:g}' for x in r['vector'])}) Å" if r.get("vector") is not None
                    else f"{r.get('length_a', 0):g} Å, {t('kmc_iso_short')}")
            self.tree.insert("", "end", iid=str(i), values=(r["from_site"], r["to_site"], shown(f"{r['barrier_ev']:.3f}"), shown(f"{r['prefactor_thz']:g}"),
                                                            shown(disp), r.get("multiplicity", 1), r.get("label", "")))

    def add_row(self, row: dict) -> None:
        from core.reports.kmc import events_from_dicts

        events_from_dicts([row])[0].validate()
        self.rows.append(row)
        self._refresh()

    def add_from_form(self) -> bool:
        ea, nu, m = _num(self.v["ea"].get()), _num(self.v["nu"].get(), 10.0), _num(self.v["m"].get(), 1)
        disp = [x for x in self.v["disp"].get().replace(";", " ").split() if x]
        vals = [_num(x) for x in disp]
        try:
            if ea is None or not vals or any(x is None for x in vals) or len(vals) not in (1, 3):
                raise ValueError(t("kmc_bad_row"))
            iso = len(vals) == 1 or bool(self.iso_var.get())
            length = vals[0] if len(vals) == 1 else float(sum(x * x for x in vals) ** 0.5)
            row = {"from_site": self.v["from"].get().strip(), "to_site": self.v["to"].get().strip(), "barrier_ev": ea,
                   "prefactor_thz": nu, "vector": None if iso else vals, "length_a": length, "multiplicity": int(m),
                   "label": self.v["label"].get().strip()}
            self.add_row(row)
        except ValueError as exc:
            messagebox.showerror(t("kmc_title"), str(exc), parent=self)
            return False
        return True

    def add_cubic_example(self) -> None:
        """Six hops of one site on a simple cubic lattice: the textbook case D = k a^2 (useful to see the program work)."""
        ea, nu, a = _num(self.v["ea"].get(), 0.5), _num(self.v["nu"].get(), 10.0), 2.0
        for v in ((a, 0, 0), (-a, 0, 0), (0, a, 0), (0, -a, 0), (0, 0, a), (0, 0, -a)):
            self.add_row({"from_site": "S", "to_site": "S", "barrier_ev": ea, "prefactor_thz": nu, "vector": list(v), "length_a": a,
                          "multiplicity": 1, "label": t("kmc_cubic_lbl")})

    def remove_selected(self) -> None:
        for iid in sorted((int(x) for x in self.tree.selection()), reverse=True):
            del self.rows[iid]
        self._refresh()

    def import_results(self, path: str | None = None) -> int:
        from core.reports.kmc import events_from_results

        if path is None:
            path = filedialog.askopenfilename(parent=self, title=t("kmc_import"), filetypes=[("results.json", "results.json"), ("JSON", "*.json")])
            if not path:
                return 0
        a = self.v["from"].get().strip() or "A"
        b = self.v["to"].get().strip() or a
        try:
            rows = events_from_results(path, a, b, _num(self.v["nu"].get(), 10.0), bool(self.iso_var.get()))
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
            messagebox.showerror(t("kmc_title"), str(exc), parent=self)
            return 0
        if not rows:
            messagebox.showinfo(t("kmc_title"), t("kmc_no_neb"), parent=self)
            return 0
        for r in rows:
            self.add_row(r)
        self.status_var.set(t("kmc_imported", n=len(rows)))
        return len(rows)

    # ---- run ------------------------------------------------------------------------------------------------------
    def _settings(self):
        temps = parse_temps(self.temps_var.get())
        nw, nh, seed = int(_num(self.walkers_var.get(), 200)), int(_num(self.hops_var.get(), 2000)), int(_num(self.seed_var.get(), 0))
        if nw < 2 or nh < 1:
            raise ValueError(t("kmc_bad_counts"))
        return temps, nw, nh, seed

    def run(self, wait: bool = False):
        from core.reports import kmc

        if self._busy:
            return None
        if not self.rows:
            messagebox.showinfo(t("kmc_title"), t("kmc_need"), parent=self)
            return None
        try:
            temps, nw, nh, seed = self._settings()
            events = kmc.events_from_dicts(self.rows)
            for e in events:
                e.validate()
        except ValueError as exc:
            messagebox.showerror(t("kmc_title"), t("kmc_bad_settings", e=exc), parent=self)
            return None
        self._busy = True
        self.btn_run.configure(state="disabled")
        self.status_var.set(t("kmc_running"))
        box: dict = {}
        t0 = time.time()

        def work():
            try:
                box["res"] = kmc.run(events, temps, nw, nh, seed)
            except Exception as exc:  # shown in the window
                box["err"] = str(exc)

        th = threading.Thread(target=work, daemon=True)
        th.start()
        if wait:
            th.join()
            self._finish(box, t0)
            return self.result

        def poll():
            if th.is_alive():
                self.after(150, poll)
            else:
                self._finish(box, t0)

        self.after(150, poll)
        return None

    def _finish(self, box: dict, t0: float) -> None:
        from core.reports.kmc import report_lines

        self._busy = False
        try:
            self.btn_run.configure(state="normal")
        except tk.TclError:
            return
        if "err" in box:
            self.status_var.set("")
            messagebox.showerror(t("kmc_title"), box["err"], parent=self)
            return
        self.result = box["res"]
        tr = i18n.get_language() == "tr"
        self.report_text = "\n".join(report_lines(self.result, tr))
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", self.report_text)
        self.btn_save.configure(state="normal")
        self.status_var.set(t("kmc_done", s=time.time() - t0))

    def save(self, folder: str | None = None):
        from core.reports.kmc import write_csv

        if self.result is None:
            return None
        if folder is None:
            init = None
            if self.out_dir is not None:
                try:
                    self.out_dir.mkdir(parents=True, exist_ok=True)
                    init = str(self.out_dir)
                except OSError:
                    init = None
            folder = filedialog.askdirectory(parent=self, initialdir=init, title=t("kmc_save"))
            if not folder:
                return None
        d = Path(folder)
        d.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        csv = write_csv(self.result, d / f"kmc_{stamp}.csv")
        (d / f"kmc_{stamp}.json").write_text(json.dumps(self.result, indent=1), encoding="utf-8")
        (d / f"kmc_{stamp}.txt").write_text(self.report_text + "\n", encoding="utf-8")
        png = self._plot(d / f"kmc_arrhenius_{stamp}.png")
        self.status_var.set(t("kmc_saved", f=str(d)))
        return [csv] + ([png] if png else [])

    def _plot(self, path: Path):
        pts = [p for p in self.result["points"] if p.get("d_m2_s")]
        if len(pts) < 2:
            return None
        try:
            import matplotlib

            matplotlib.use("Agg", force=False)
            from matplotlib.figure import Figure
        except Exception:
            return None
        fig = Figure(figsize=(5.2, 3.8), dpi=150)
        ax = fig.add_subplot(111)
        x = [1000.0 / p["temperature_k"] for p in pts]
        y = [p["d_m2_s"] * 1e4 for p in pts]
        e = [p["d_err_m2_s"] * 1e4 for p in pts]
        ax.errorbar(x, y, yerr=e, marker="o", ms=4, lw=0, elinewidth=1, capsize=3, color="#1f5fa8", label="KMC")
        fit = self.result.get("arrhenius") or {}
        if fit.get("ea_ev") is not None:
            import numpy as np

            xs = np.linspace(min(x), max(x), 50)
            ax.plot(xs, fit["d0_m2_s"] * 1e4 * np.exp(-fit["ea_ev"] * xs * 1000.0 / 8.617333262e-5 / 1e6), color="#c0392b", lw=1,
                    label=f"Ea = {fit['ea_ev']:.3f} eV")
        ax.set_yscale("log")
        ax.set_xlabel("1000 / T (1/K)")
        ax.set_ylabel("D (cm²/s)")
        ax.legend(fontsize=8)
        decimals.figure(fig)
        fig.tight_layout()
        fig.savefig(str(path))
        return path
