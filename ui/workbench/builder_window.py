"""Structure > Slab and Defect Builder...: surfaces with every termination and point defects in a supercell
(plan stage 34). The structures are made by core.structure.builders and saved into the project's Structures folder."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import numpy as np

from core.structure import builders as bd
from services.i18n.i18n import t

KINDS = ("vacancy", "substitution", "interstitial", "antisite")


class BuilderWindow(tk.Toplevel):
    def __init__(self, master, project_dir, structure: str = "", app=None) -> None:
        super().__init__(master)
        self.app = app
        self.project_dir = Path(project_dir)
        self.structure = structure
        self.title(t("bd_title"))
        self.transient(master.winfo_toplevel())
        self.geometry("880x600")
        self.minsize(640, 480)
        self.bulk = None
        self.slab = self.defect = self.host = None
        self.defect_desc = ""
        self.terms: list[dict] = []
        self.classes: list[dict] = []
        self.hkl_var, self.layers_var, self.thick_var = tk.StringVar(value="1 0 1"), tk.StringVar(value="3"), tk.StringVar(value="10")
        self.vac_var, self.rep_var, self.fix_var = tk.StringVar(value="15"), tk.StringVar(value="1x1"), tk.StringVar(value="0")
        self.term_var = tk.StringVar()
        self.kind_var = tk.StringVar(value=t("bd_kind_vacancy"))
        self.site_var, self.el_var, self.minlen_var = tk.StringVar(), tk.StringVar(value=""), tk.StringVar(value="10")
        self.slab_info, self.defect_info = tk.StringVar(), tk.StringVar()
        self._build()
        self.load(structure)
        try:
            from ui import theme
            theme.follow(self)
        except Exception:
            pass

    # ------------------------------------------------------------------------------------------------ layout
    def _build(self) -> None:
        frm = ttk.Frame(self, padding=10)
        frm.pack(fill="both", expand=True)
        self.src_label = ttk.Label(frm, text="", style="Muted.TLabel")
        self.src_label.pack(anchor="w")
        self.nb = ttk.Notebook(frm)
        self.nb.pack(fill="both", expand=True, pady=(6, 6))
        self._slab_tab(ttk.Frame(self.nb, padding=10))
        self._defect_tab(ttk.Frame(self.nb, padding=10))
        bar = ttk.Frame(frm)
        bar.pack(fill="x")
        ttk.Button(bar, text=t("bd_close"), command=self.destroy).pack(side="right")

    @staticmethod
    def _row(parent, r, label, widget):
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", pady=3)
        widget.grid(row=r, column=1, sticky="w", pady=3, padx=(6, 0))
        return widget

    def _wrap(self, parent, var, r):
        lab = ttk.Label(parent, textvariable=var, justify="left")
        lab.grid(row=r, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        parent.bind("<Configure>", lambda e: lab.configure(wraplength=max(300, e.width - 30)), add="+")
        return lab

    def _slab_tab(self, f) -> None:
        self.nb.add(f, text=t("bd_tab_slab"))
        f.columnconfigure(2, weight=1)
        self._row(f, 0, t("bd_hkl"), ttk.Entry(f, textvariable=self.hkl_var, width=10))
        self._row(f, 1, t("bd_layers"), ttk.Entry(f, textvariable=self.layers_var, width=6))
        self._row(f, 2, t("bd_min_thick"), ttk.Entry(f, textvariable=self.thick_var, width=6))
        self._row(f, 3, t("bd_vacuum"), ttk.Entry(f, textvariable=self.vac_var, width=6))
        self._row(f, 4, t("bd_repeat"), ttk.Entry(f, textvariable=self.rep_var, width=6))
        self._row(f, 5, t("bd_fix"), ttk.Entry(f, textvariable=self.fix_var, width=6))
        self.term_cb = self._row(f, 6, t("bd_termination"), ttk.Combobox(f, textvariable=self.term_var, state="readonly", width=40))
        btns = ttk.Frame(f)
        btns.grid(row=7, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Button(btns, text=t("bd_build"), command=self.build_slab, style="Accent.TButton").pack(side="left")
        self.b_save_slab = ttk.Button(btns, text=t("bd_save"), command=self.save_slab, state="disabled")
        self.b_save_slab.pack(side="left", padx=(6, 0))
        note = ttk.Label(f, text=t("bd_hkl_note"), style="Muted.TLabel", justify="left")
        note.grid(row=8, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        f.bind("<Configure>", lambda e: note.configure(wraplength=max(300, e.width - 30)), add="+")
        self._wrap(f, self.slab_info, 9)
        self.hkl_var.trace_add("write", lambda *_a: self._refresh_terms())

    def _defect_tab(self, f) -> None:
        self.nb.add(f, text=t("bd_tab_defect"))
        f.columnconfigure(2, weight=1)
        self._row(f, 0, t("bd_kind"), ttk.Combobox(f, textvariable=self.kind_var, state="readonly", width=34,
                                                   values=[t("bd_kind_" + k) for k in KINDS]))
        self.site_cb = self._row(f, 1, t("bd_site"), ttk.Combobox(f, textvariable=self.site_var, state="readonly", width=34))
        self._row(f, 2, t("bd_element"), ttk.Entry(f, textvariable=self.el_var, width=6))
        self._row(f, 3, t("bd_min_len"), ttk.Entry(f, textvariable=self.minlen_var, width=6))
        btns = ttk.Frame(f)
        btns.grid(row=4, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Button(btns, text=t("bd_build"), command=self.build_defect, style="Accent.TButton").pack(side="left")
        self.b_save_def = ttk.Button(btns, text=t("bd_save"), command=self.save_defect, state="disabled")
        self.b_save_def.pack(side="left", padx=(6, 0))
        self._wrap(f, self.defect_info, 5)

    # ------------------------------------------------------------------------------------------------ data
    def load(self, structure: str) -> None:
        self.structure = structure
        if not structure or not Path(structure).exists():
            self.src_label.configure(text=t("bd_no_structure"))
            return
        from ase.io import read
        self.bulk = read(structure)
        self.src_label.configure(text=f"{t('bd_source')} {Path(structure).name} · {self.bulk.get_chemical_formula()} · {len(self.bulk)}")
        self.classes = bd.site_classes(self.bulk)
        self.site_cb.configure(values=[f"{c['label']} ({len(c['indices'])})" for c in self.classes])
        if self.classes:
            self.site_cb.current(0)
        self._refresh_terms()

    def hkl(self):
        parts = self.hkl_var.get().replace(",", " ").replace("(", " ").replace(")", " ").split()
        if len(parts) == 1 and len(parts[0]) == 3 and parts[0].isdigit():
            parts = list(parts[0])
        v = tuple(int(x) for x in parts)
        if len(v) != 3 or v == (0, 0, 0):
            raise ValueError("hkl")
        return v

    def _refresh_terms(self) -> None:
        if self.bulk is None:
            return
        try:
            self.terms = bd.terminations(self.bulk, self.hkl())
        except Exception:
            self.terms = []
        self.term_cb.configure(values=[f"{i + 1}: {x['label']}" for i, x in enumerate(self.terms)])
        if self.terms:
            self.term_cb.current(0)

    # ------------------------------------------------------------------------------------------------ slab
    def build_slab(self) -> None:
        if self.bulk is None:
            messagebox.showerror(t("bd_title"), t("bd_no_structure"), parent=self)
            return
        try:
            hkl = self.hkl()
            rep = tuple(int(x) for x in self.rep_var.get().lower().replace("×", "x").split("x"))[:2]
            term = max(0, self.term_cb.current())
            slab = bd.build_slab(self.bulk, hkl, int(self.layers_var.get()), float(self.vac_var.get().replace(",", ".")),
                                 rep if len(rep) == 2 else (1, 1), term, float(self.thick_var.get().replace(",", ".") or 0))
            nfix = int(self.fix_var.get() or 0)
            if nfix:
                bd.bottom_fixed_layers(slab, nfix)
        except Exception as exc:
            messagebox.showerror(t("bd_title"), t("bd_bad_input").format(e=exc), parent=self)
            return
        self.slab = slab
        r = bd.slab_report(slab, self.bulk)
        lines = [t("bd_slab_info").format(n=r["natoms"], formula=r["formula"], thick=r["thickness_a"], vac=r["vacuum_a"],
                                          top=r["top"], bottom=r["bottom"]),
                 t("bd_stoich_yes") if r["stoichiometric"] else t("bd_stoich_no"),
                 t("bd_sym_yes") if r["symmetric"] else t("bd_sym_no"),
                 t("bd_polar") if r["polar"] else t("bd_nonpolar")]
        if r["thickness_a"] < 10:
            lines.append(t("bd_thin"))
        self.slab_info.set("\n".join("• " + x for x in lines))
        self.slab_report = r
        self.b_save_slab.configure(state="normal")

    def save_slab(self):
        if self.slab is None:
            return None
        from ase.io import write
        stem = Path(self.structure).stem
        h = "".join(str(x) for x in self.slab.info["slab"]["hkl"])
        name = f"{stem}_slab_{h}_{self.slab.info['slab']['termination']}.cif"
        p = self.project_dir / "Structures" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        write(p, self.slab)
        self._load_in_app(p)
        self.slab_info.set(self.slab_info.get() + "\n" + t("bd_saved").format(f=p))
        return p

    # ------------------------------------------------------------------------------------------------ defect
    def kind(self) -> str:
        v = self.kind_var.get()
        return next((k for k in KINDS if t("bd_kind_" + k) == v), "vacancy")

    def build_defect(self) -> None:
        if self.bulk is None:
            messagebox.showerror(t("bd_title"), t("bd_no_structure"), parent=self)
            return
        try:
            kind = self.kind()
            el = self.el_var.get().strip()
            from ase.data import chemical_symbols
            if kind in ("substitution", "interstitial") and el not in chemical_symbols[1:]:
                raise ValueError(t("bd_element"))
            sc = bd.auto_supercell(self.bulk, float(self.minlen_var.get().replace(",", ".")))
            host = self.bulk.repeat(sc)
            host.info["supercell"] = "x".join(map(str, sc))
            cls = self.classes[max(0, self.site_cb.current())]
            idx = int(cls["indices"][0])               # first copy of this site in the supercell has the same index
            other = bd.nearest_other(host, idx) if kind == "antisite" else 1
            defect, desc = bd.make_defect(host, kind, idx, el, other)
        except Exception as exc:
            messagebox.showerror(t("bd_title"), t("bd_bad_input").format(e=exc), parent=self)
            return
        self.host, self.defect, self.defect_desc = host, defect, desc
        cell = np.array(host.cell)
        vol = abs(np.linalg.det(cell))
        lmin = min(vol / np.linalg.norm(np.cross(cell[(i + 1) % 3], cell[(i + 2) % 3])) for i in range(3))
        self.defect_info.set("• " + t("bd_defect_info").format(desc=desc, sc=host.info["supercell"], n=len(defect), lmin=lmin))
        self.b_save_def.configure(state="normal")

    def save_defect(self):
        if self.defect is None:
            return None
        files = bd.save_defect(self.project_dir / "Structures", Path(self.structure).stem, self.host, self.defect, self.defect_desc)
        self._load_in_app(files["defect"])
        self.defect_info.set(self.defect_info.get() + "\n" + t("bd_saved_defect").format(f=files["defect"].name, h=files["host"].name))
        return files

    def _load_in_app(self, path) -> None:
        if self.app is not None:
            try:
                self.app.load_structure(str(path))
            except Exception:
                pass
