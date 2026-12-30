"""Structure > Fill the Pores with Molecules...: molecules put into the free space of the loaded structure, up to a percentage of what
fits or a number (stage 63). The packing is made by core.structure.fill; the result goes into the project's Structures folder."""
from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from core.structure import fill
from services.i18n import i18n
from services.i18n.i18n import t

FILE_TYPES = [("Molecule", "*.xyz *.extxyz *.mol *.sdf *.pdb *.cif *.xsd *.car"), ("All files", "*.*")]


def _num(text: str) -> float:
    return float(str(text).strip().replace(",", "."))


def _fmt(x: float, digits: int) -> str:
    s = f"{x:.{digits}f}"
    return s.replace(".", ",") if i18n.get_language() == "tr" else s


class FillWindow(tk.Toplevel):
    def __init__(self, master, project_dir, structure: str = "", app=None) -> None:
        super().__init__(master)
        self.app, self.project_dir, self.structure = app, Path(project_dir), structure
        self.title(t("fl_title"))
        self.transient(master.winfo_toplevel())
        self.geometry("720x480")
        self.minsize(560, 420)
        self.host, self.result, self.label = None, None, ""
        self.kind = "bulk"
        self.mol_var = tk.StringVar(value=t("c_molecule_water"))
        self.file_var = tk.StringVar()
        self.mode_var = tk.StringVar(value="percent")
        self.percent_var, self.count_var, self.seed_var = tk.StringVar(value="100"), tk.StringVar(value="10"), tk.StringVar(value="0")
        self.info = tk.StringVar()
        self._stop = False
        self._build()
        self.load(structure)
        try:
            from ui import theme
            theme.follow(self)
        except Exception:
            pass

    def _build(self) -> None:
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        self.src_label = ttk.Label(f, text="", style="Muted.TLabel")
        self.src_label.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        ttk.Label(f, text=t("p_molecule")).grid(row=1, column=0, sticky="w", pady=3)
        names = [t("c_molecule_" + m) for m in fill.MOLECULES]
        self.mol_cb = ttk.Combobox(f, textvariable=self.mol_var, values=names, state="readonly", width=max(len(x) for x in names) + 2)
        self.mol_cb.grid(row=1, column=1, sticky="w", padx=6)
        self.mol_var.trace_add("write", lambda *_a: self._sync())
        self.file_row = ttk.Frame(f)
        ttk.Entry(self.file_row, textvariable=self.file_var, width=44).pack(side="left")
        ttk.Button(self.file_row, text=t("ui_browse"), command=self.pick_file).pack(side="left", padx=(6, 0))
        self.file_row.grid(row=2, column=1, sticky="w", padx=6, pady=3)
        ttk.Label(f, text=t("fl_amount")).grid(row=3, column=0, sticky="w", pady=3)
        row = ttk.Frame(f)
        row.grid(row=3, column=1, sticky="w", padx=6)
        ttk.Radiobutton(row, text=t("fl_percent"), variable=self.mode_var, value="percent", command=self._sync).pack(side="left")
        self.e_percent = ttk.Entry(row, textvariable=self.percent_var, width=6)
        self.e_percent.pack(side="left", padx=(4, 16))
        ttk.Radiobutton(row, text=t("fl_count"), variable=self.mode_var, value="count", command=self._sync).pack(side="left")
        self.e_count = ttk.Entry(row, textvariable=self.count_var, width=6)
        self.e_count.pack(side="left", padx=(4, 0))
        ttk.Label(f, text=t("p_seed")).grid(row=4, column=0, sticky="w", pady=3)
        ttk.Entry(f, textvariable=self.seed_var, width=8).grid(row=4, column=1, sticky="w", padx=6)
        btns = ttk.Frame(f)
        btns.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(10, 4))
        self.b_fill = ttk.Button(btns, text=t("fl_run"), style="Accent.TButton", command=self.run)
        self.b_fill.pack(side="left")
        self.b_save = ttk.Button(btns, text=t("bd_save"), command=self.save, state="disabled")
        self.b_save.pack(side="left", padx=(6, 0))
        ttk.Button(btns, text=t("bd_close"), command=self.destroy).pack(side="right", padx=(6, 0))
        result = ttk.Label(f, textvariable=self.info, justify="left")
        result.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        note = ttk.Label(f, text=t("fl_note"), style="Muted.TLabel", justify="left")
        note.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        f.bind("<Configure>", lambda e: [w.configure(wraplength=max(300, e.width - 30)) for w in (result, note)], add="+")
        self._sync()

    def molecule(self) -> str:
        return next((m for m in fill.MOLECULES if t("c_molecule_" + m) == self.mol_var.get()), "water")

    def _sync(self) -> None:
        self.file_row.grid() if self.molecule() == "file" else self.file_row.grid_remove()
        self.e_percent.configure(state="normal" if self.mode_var.get() == "percent" else "disabled")
        self.e_count.configure(state="normal" if self.mode_var.get() == "count" else "disabled")

    def pick_file(self) -> None:
        p = filedialog.askopenfilename(parent=self, filetypes=FILE_TYPES)
        if p:
            self.file_var.set(p)

    def load(self, structure: str) -> None:
        self.structure = structure
        if not structure or not Path(structure).exists():
            self.src_label.configure(text=t("bd_no_structure"))
            self.b_fill.configure(state="disabled")
            return
        from ase.io import read
        a = read(structure)
        self.host = a[-1] if isinstance(a, list) else a
        from core.workflow.structure_kind import detect_structure_kind
        self.kind = detect_structure_kind(self.host)[0]
        self.src_label.configure(text=f"{t('ss_structure')}: {Path(structure).name} · {self.host.get_chemical_formula()} · {len(self.host)} {t('ui_atoms')}")
        if self.kind == "molecule":
            self.info.set(t("fl_no_cell"))
            self.b_fill.configure(state="disabled")

    def run(self, wait: bool = False) -> None:
        """Pack in the background; the window stays usable."""
        try:
            percent, count = _num(self.percent_var.get()), int(_num(self.count_var.get()))
            seed = int(_num(self.seed_var.get()))
            by_count = self.mode_var.get() == "count"
            if (by_count and count < 1) or (not by_count and not 0 < percent <= 100):
                raise ValueError
        except ValueError:
            messagebox.showerror(t("fl_title"), t("fl_bad_amount"), parent=self)
            return
        try:
            mol, label = fill.template(self.molecule(), self.file_var.get())
        except Exception as exc:
            messagebox.showerror(t("fl_title"), str(exc), parent=self)
            return
        self.b_fill.configure(state="disabled")
        self.b_save.configure(state="disabled")
        self.info.set(t("fl_working"))
        box: dict = {}

        def work() -> None:
            try:
                box["r"] = fill.fill(self.host, mol, percent, count if by_count else None, seed=seed, cancelled=lambda: self._stop,
                                     progress=lambda n: box.update(n=n))
            except Exception as exc:
                box["error"] = exc
        th = threading.Thread(target=work, daemon=True)
        th.start()

        def poll() -> None:
            if not self.winfo_exists():
                self._stop = True
                return
            if th.is_alive():
                if box.get("n"):
                    self.info.set(t("fl_working") + f" {box['n']}")
                self.after(150, poll)
            else:
                self._done(box, label, by_count, count)
        if wait:
            th.join()
            self._done(box, label, by_count, count)
        else:
            self.after(100, poll)

    def _done(self, box: dict, label: str, by_count: bool, count: int) -> None:
        self.b_fill.configure(state="normal")
        if "error" in box:
            self.info.set(t("fl_failed", e=box["error"]))
            return
        r = box["r"]
        self.result, self.label = r, label
        if not r["n"]:
            self.info.set(t("fl_none", m=label))
            return
        lines = [t("fl_result", n=r["n"], m=label, q=_fmt(r["mmol_g"], 2))]
        if r["density_g_cm3"]:
            lines[0] += " " + t("fl_density", d=_fmt(r["density_g_cm3"], 2))
        if r["capacity"] is not None:
            lines.append(t("fl_less", n=count, c=r["capacity"]) if by_count else t("fl_capacity", c=r["capacity"], p=_fmt(100.0 * r["n"] / r["capacity"], 0)))
        if r["closed_pockets"]:
            lines.append(t("fl_pockets"))
        self.info.set("\n".join(lines))
        self.b_save.configure(state="normal")

    def save(self):
        """The filled structure as extended XYZ (molecules stay whole there), loaded into the Workbench."""
        if self.result is None or not self.result["n"]:
            return None
        from ase.io import write
        folder = self.project_dir / "Structures"
        folder.mkdir(parents=True, exist_ok=True)
        stem = f"{Path(self.structure).stem}_{self.result['n']}{self.label}"
        p, k = folder / f"{stem}.extxyz", 2
        while p.exists():
            p, k = folder / f"{stem}_{k}.extxyz", k + 1
        out = self.result["atoms"].copy()
        out.info = {k_: v for k_, v in out.info.items() if isinstance(v, (int, float, str))}
        write(str(p), out, format="extxyz")
        if self.app is not None:
            try:
                self.app.load_structure(str(p))
            except Exception:
                pass
        self.info.set(self.info.get() + "\n" + t("fl_saved", f=p.name))
        return p

    def destroy(self) -> None:
        self._stop = True
        super().destroy()
