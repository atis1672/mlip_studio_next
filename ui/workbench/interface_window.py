"""Structure > Interface Builder...: two surfaces joined on a common cell, a film on a substrate or a periodic stack (stage 71). The search and the
structure are made by core.structure.interface; the result goes into the project's Structures folder."""
from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from core.structure import interface as it
from services.i18n import i18n
from services.i18n.i18n import t

FILE_TYPES = [("Crystal", "*.cif *.vasp *POSCAR* *CONTCAR* *.xyz *.extxyz *.xsd *.cell *.json"), ("All files", "*.*")]
COLUMNS = (("if_col_atoms", 58), ("if_col_area", 72), ("if_col_strain", 110), ("if_col_twist", 62), ("if_col_cells", 72), ("if_col_rel", 170))


def _num(text: str) -> float:
    return float(str(text).strip().replace(",", "."))


def _hkl(text: str) -> tuple:
    parts = text.replace(",", " ").replace("(", " ").replace(")", " ").split()
    if len(parts) == 1 and len(parts[0]) == 3 and parts[0].isdigit():
        parts = list(parts[0])
    v = tuple(int(x) for x in parts)
    if len(v) != 3 or v == (0, 0, 0):
        raise ValueError("hkl")
    return v


def _loc(s: str) -> str:
    """Decimal comma in Turkish."""
    import re
    return re.sub(r"(?<=\d)\.(?=\d)", ",", s) if i18n.get_language() == "tr" else s


class InterfaceWindow(tk.Toplevel):
    def __init__(self, master, project_dir, structure: str = "", app=None) -> None:
        super().__init__(master)
        self.app, self.project_dir = app, Path(project_dir)
        self.title(t("if_title"))
        self.transient(master.winfo_toplevel())
        h = min(700, self.winfo_screenheight() - 90)
        self.geometry(f"{min(960, self.winfo_screenwidth() - 40)}x{h}")
        self.minsize(720, 480)
        self.crystals: dict = {"sub": None, "film": None}
        self.paths = {"sub": "", "film": ""}
        self.surfaces: dict = {}
        self.cuts: dict = {"sub": [], "film": []}
        self.matches: list = []
        self.result = None
        self.hkl_vars = {"sub": tk.StringVar(value="0 0 1"), "film": tk.StringVar(value="0 0 1")}
        self.thick_vars = {"sub": tk.StringVar(value="10"), "film": tk.StringVar(value="10")}
        self.term_vars = {"sub": tk.StringVar(), "film": tk.StringVar()}
        self.name_vars = {"sub": tk.StringVar(), "film": tk.StringVar()}
        self.strain_var, self.area_var = tk.StringVar(value="5"), tk.StringVar(value="200")
        self.share_var = tk.StringVar(value=t("if_share_film"))
        self.gap_var, self.vac_var, self.shift_var = tk.StringVar(value=""), tk.StringVar(value="15"), tk.StringVar(value="0 0")
        self.parts_var = tk.BooleanVar(value=False)
        self.info = tk.StringVar()
        self.term_boxes: dict = {}
        self._build()
        self.load("sub", structure)
        try:
            from ui import theme
            theme.follow(self)
        except Exception:
            pass

    # ------------------------------------------------------------------------------------------------ layout
    def _build(self) -> None:
        f = ttk.Frame(self, padding=10)
        f.pack(fill="both", expand=True)
        f.columnconfigure((0, 1), weight=1, uniform="half")
        f.rowconfigure(2, weight=1)
        for col, side in enumerate(("sub", "film")):
            self._side_box(f, side).grid(row=0, column=col, sticky="nsew", padx=(0, 6) if col == 0 else (6, 0))
        mid = ttk.Frame(f)
        mid.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 4))
        ttk.Label(mid, text=t("if_max_strain")).pack(side="left")
        ttk.Entry(mid, textvariable=self.strain_var, width=5).pack(side="left", padx=(4, 14))
        ttk.Label(mid, text=t("if_max_area")).pack(side="left")
        ttk.Entry(mid, textvariable=self.area_var, width=6).pack(side="left", padx=(4, 14))
        self.b_find = ttk.Button(mid, text=t("if_find"), style="Accent.TButton", command=self.find)
        self.b_find.pack(side="left")
        table = ttk.Frame(f)
        table.grid(row=2, column=0, columnspan=2, sticky="nsew")
        table.columnconfigure(0, weight=1)
        table.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(table, columns=[k for k, _w in COLUMNS], show="headings", height=6, selectmode="browse")
        from tkinter import font as tkfont
        try:
            head = tkfont.Font(font=ttk.Style(self).lookup("Treeview.Heading", "font") or "TkHeadingFont")
        except tk.TclError:
            head = tkfont.nametofont("TkHeadingFont")
        for k, w in COLUMNS:
            w = max(w, head.measure(t(k)) + 18)
            self.tree.heading(k, text=t(k))
            self.tree.column(k, width=w, minwidth=w, anchor="w" if k == "if_col_rel" else "center", stretch=k == "if_col_rel")
        bar = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        bar.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._sync())
        self.tree.bind("<Double-1>", lambda _e: self.build())
        opt = ttk.Frame(f)
        opt.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        cells = ((t("if_share"), ttk.Combobox(opt, textvariable=self.share_var, state="readonly", width=18, values=[t("if_share_film"), t("if_share_both")])),
                 (t("if_gap"), ttk.Entry(opt, textvariable=self.gap_var, width=7)), (t("if_vacuum"), ttk.Entry(opt, textvariable=self.vac_var, width=7)),
                 (t("if_shift"), ttk.Entry(opt, textvariable=self.shift_var, width=9)))
        for k, (lab, w) in enumerate(cells):
            ttk.Label(opt, text=lab).grid(row=k // 2, column=2 * (k % 2), sticky="w", pady=2, padx=(0 if k % 2 == 0 else 18, 4))
            w.grid(row=k // 2, column=2 * (k % 2) + 1, sticky="w", pady=2)
        btns = ttk.Frame(f)
        btns.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(6, 2))
        self.b_build = ttk.Button(btns, text=t("if_build"), style="Accent.TButton", command=self.build, state="disabled")
        self.b_build.pack(side="left")
        self.b_save = ttk.Button(btns, text=t("bd_save"), command=self.save, state="disabled")
        self.b_save.pack(side="left", padx=(6, 0))
        ttk.Checkbutton(btns, text=t("if_parts"), variable=self.parts_var).pack(side="left", padx=(12, 0))
        ttk.Button(btns, text=t("bd_close"), command=self.destroy).pack(side="right")
        out = ttk.Label(f, textvariable=self.info, justify="left")
        out.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        note = ttk.Label(f, text=t("if_note"), style="Muted.TLabel", justify="left")
        note.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        f.bind("<Configure>", lambda e: [w.configure(wraplength=max(300, e.width - 30)) for w in (out, note)], add="+")

    def _side_box(self, parent, side: str):
        b = ttk.LabelFrame(parent, text=t("if_" + side), padding=8)
        b.columnconfigure(1, weight=1)
        ttk.Label(b, text=t("if_file")).grid(row=0, column=0, sticky="w")
        lab = ttk.Label(b, textvariable=self.name_vars[side], style="Muted.TLabel")
        lab.grid(row=0, column=1, sticky="ew", padx=6)
        pick = ttk.Button(b, text=t("if_pick"), command=lambda: self.pick(side))
        pick.grid(row=0, column=2, sticky="e")
        thick = ttk.Label(b, text=t("if_thick"))                                        # the widest text of the first column
        b.bind("<Configure>", lambda e: lab.configure(wraplength=max(120, e.width - pick.winfo_reqwidth() - thick.winfo_reqwidth() - 50)), add="+")
        ttk.Label(b, text=t("if_hkl")).grid(row=1, column=0, sticky="w", pady=(6, 2))
        ttk.Entry(b, textvariable=self.hkl_vars[side], width=10).grid(row=1, column=1, sticky="w", padx=6, pady=(6, 2))
        ttk.Label(b, text=t("if_term_" + side)).grid(row=2, column=0, sticky="w", pady=2)
        cb = ttk.Combobox(b, textvariable=self.term_vars[side], state="readonly", width=16)
        cb.grid(row=2, column=1, sticky="w", padx=6, pady=2)
        cb.bind("<<ComboboxSelected>>", lambda _e: self._stale())
        self.term_boxes[side] = cb
        thick.grid(row=3, column=0, sticky="w", pady=2)
        ttk.Entry(b, textvariable=self.thick_vars[side], width=7).grid(row=3, column=1, sticky="w", padx=6, pady=2)
        self.hkl_vars[side].trace_add("write", lambda *_a: self._new_surface(side))
        self.thick_vars[side].trace_add("write", lambda *_a: self._fill_rows())
        return b

    # ------------------------------------------------------------------------------------------------ the two crystals
    def pick(self, side: str) -> None:
        start = self.project_dir / "Structures"
        p = filedialog.askopenfilename(parent=self, filetypes=FILE_TYPES, initialdir=str(start) if start.exists() else None)
        if p:
            self.load(side, p)

    def load(self, side: str, path: str) -> None:
        if not path or not Path(path).exists():
            self.name_vars[side].set("–")
            self.info.set(t("bd_no_structure") if side == "sub" else t("if_no_film"))
            return
        try:
            from ase.io import read
            a = read(path)
            a = a[-1] if isinstance(a, list) else a
            from core.workflow.structure_kind import detect_structure_kind
            if detect_structure_kind(a)[0] != "bulk":
                raise ValueError(t("if_not_crystal", f=Path(path).name))
        except Exception as exc:
            messagebox.showerror(t("if_title"), str(exc), parent=self)
            return
        self.crystals[side], self.paths[side] = a, str(path)
        self.name_vars[side].set(f"{Path(path).name} · {a.get_chemical_formula()} · {len(a)} {t('ui_atoms')}")
        self._new_surface(side)
        if self.crystals["film"] is None:
            self.info.set(t("if_no_film"))

    def _new_surface(self, side: str) -> None:
        """The crystal or its plane changed: new cuts, and the list of matches no longer holds."""
        self.surfaces.pop(side, None)
        self.cuts[side] = []
        self.matches = []
        self.tree.delete(*self.tree.get_children())
        self._stale()
        a = self.crystals[side]
        if a is not None:
            try:
                s = it.surface(a, _hkl(self.hkl_vars[side].get()))
                self.surfaces[side] = s
                self.cuts[side] = it.terminations(s, "top" if side == "sub" else "bottom")
                self.info.set(t("if_conv") if s.converted else "")
            except Exception:
                pass
        box = self.term_boxes[side]
        box.configure(values=[f"{c['index'] + 1}: {c['label']}" for c in self.cuts[side]])
        self.term_vars[side].set("")
        if self.cuts[side]:                                          # start from a cut that is not polar, when there is one
            s = self.surfaces[side]
            box.current(next((c["index"] for c in self.cuts[side] if it.polar_cut(s, c["shift"]) is False), 0))

    def _stale(self) -> None:
        self.result = None
        if hasattr(self, "b_save"):
            self.b_save.configure(state="disabled")
            self._sync()

    def _sync(self) -> None:
        self.b_build.configure(state="normal" if self.tree.selection() else "disabled")

    def _units(self) -> tuple[int, int]:
        return tuple(it.units_for(self.surfaces[k], max(0.1, _num(self.thick_vars[k].get()))) for k in ("sub", "film"))

    # ------------------------------------------------------------------------------------------------ the search
    def find(self, wait: bool = False) -> None:
        if self.crystals["sub"] is None or self.crystals["film"] is None:
            messagebox.showerror(t("if_title"), t("bd_no_structure") if self.crystals["sub"] is None else t("if_no_film"), parent=self)
            return
        try:
            for k in ("sub", "film"):
                self.surfaces.setdefault(k, None)
                if self.surfaces[k] is None:
                    self.surfaces[k] = it.surface(self.crystals[k], _hkl(self.hkl_vars[k].get()))
            self._units()
            strain, area = _num(self.strain_var.get()) / 100.0, _num(self.area_var.get())
            if not 0 <= strain <= 0.2 or not 0 < area <= 800:
                raise ValueError(f"{t('if_max_strain')} 0-20 · {t('if_max_area')} 1-800")
        except Exception as exc:
            messagebox.showerror(t("if_title"), t("if_bad", e=exc), parent=self)
            return
        self.b_find.configure(state="disabled")
        self.info.set(t("if_working"))
        box: dict = {}

        def work() -> None:
            try:
                box["m"] = it.search(self.surfaces["sub"], self.surfaces["film"], max(strain, 1e-6), area)
            except Exception as exc:
                box["error"] = exc

        th = threading.Thread(target=work, daemon=True)
        th.start()

        def poll() -> None:
            if not self.winfo_exists():
                return
            if th.is_alive():
                self.after(60, poll)
                return
            self.b_find.configure(state="normal")
            if "error" in box:
                messagebox.showerror(t("if_title"), str(box["error"]), parent=self)
                return
            self.matches = box["m"]
            self._fill_rows()
            self.info.set(t("if_found", n=len(self.matches)) if self.matches else t("if_none"))
            if self.matches:
                self.tree.selection_set("0")

        if wait:
            th.join()
        poll()

    def _fill_rows(self) -> None:
        """The table (the number of atoms follows the thickness)."""
        if not hasattr(self, "tree"):
            return
        chosen = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        self._stale()
        if not self.matches:
            return
        try:
            k1, k2 = self._units()
        except Exception:
            return
        A, B = self.surfaces["sub"], self.surfaces["film"]
        for i, m in enumerate(self.matches):
            m.relation = m.relation or it.relation(A, B, m.twist)[0]
            e = sorted(m.strain)
            text = f"{100 * e[1]:+.2f}" if abs(e[1] - e[0]) < 5e-5 else f"{100 * m.strain[0]:+.2f} / {100 * m.strain[1]:+.2f}"
            self.tree.insert("", "end", iid=str(i), values=(it.count_atoms(m, A, B, k1, k2), _loc(f"{m.area:.1f}"), _loc(text).replace("-", "−"), _loc(f"{m.twist:.2f}"), f"{m.n_sub} : {m.n_film}", m.relation))
        if chosen and self.tree.exists(chosen[0]):
            self.tree.selection_set(chosen[0])

    # ------------------------------------------------------------------------------------------------ the structure
    def build(self) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        try:
            m = self.matches[int(sel[0])]
            k1, k2 = self._units()
            cut = {k: self.cuts[k][max(0, self.term_boxes[k].current())]["shift"] for k in ("sub", "film")}
            gap = _num(self.gap_var.get()) if self.gap_var.get().strip() else None
            vac = _num(self.vac_var.get() or "0")
            sh = [_num(x) for x in self.shift_var.get().split()] or [0.0, 0.0]
            if (gap is not None and not 0 < gap < 20) or not 0 <= vac <= 200 or len(sh) != 2:
                raise ValueError(f"{t('if_gap')} 0-20 · {t('if_vacuum')} 0-200 · {t('if_shift')} 0.5 0.5")
            share = "both" if self.share_var.get() == t("if_share_both") else "film"
            both, a, b, r = it.build(self.surfaces["sub"], self.surfaces["film"], m, k1, k2, cut["sub"], cut["film"], gap, vac, sh, share)
        except Exception as exc:
            messagebox.showerror(t("if_title"), t("if_bad", e=exc), parent=self)
            return
        self.result = (both, a, b, r)
        pc = lambda x: tuple(100 * (0.0 if abs(q) < 5e-7 else q) for q in x)  # noqa: E731
        fs, ss = pc(r["strain_film"]), pc(r["strain_sub"])
        lines = [t("if_r_atoms", n=r["natoms"], a=r["n_sub"], b=r["n_film"], f=r["formula"]),
                 t("if_r_cell", a=r["a"], b=r["b"], c=r["c"], g=r["gamma"], s=r["area"]), t("if_r_strain", f1=fs[0], f2=fs[1], s1=ss[0], s2=ss[1]),
                 t("if_r_dir", rel=r["relation"], off=r["relation_off"]),
                 t("if_r_thick", a=r["thick_sub"], b=r["thick_film"], g=r["gap"], p="–".join(r["closest_pair"]), d=r["closest"]),
                 t("if_r_vac", v=r["vacuum"]) if r["gap2"] is None else t("if_r_stack", g=r["gap2"])]
        warn = []
        if max(abs(x) for x in fs + ss) > 5:
            warn.append(t("if_w_strain"))
        for k in ("sub", "film"):
            if it.polar_cut(self.surfaces[k], cut[k]):
                warn.append(t("if_w_polar", side=t("if_side_" + k)))
        from ase.data import atomic_numbers, covalent_radii
        if r["closest"] < 0.8 * sum(covalent_radii[atomic_numbers[x]] for x in r["closest_pair"]):
            warn.append(t("if_w_close", d=r["closest"]))
        if r["natoms"] > 400:
            warn.append(t("if_w_big", n=r["natoms"]))
        if min(r["thick_sub"], r["thick_film"]) < 8:
            warn.append(t("if_w_thin"))
        self.info.set(_loc("\n".join("• " + x for x in lines + warn)))
        self.b_save.configure(state="normal")

    def save(self):
        if self.result is None:
            return None
        from ase.io import write
        both, a, b, r = self.result
        folder = self.project_dir / "Structures"
        folder.mkdir(parents=True, exist_ok=True)
        tag = lambda k: f"{Path(self.paths[k]).stem}{''.join(str(x) for x in _hkl(self.hkl_vars[k].get()))}"  # noqa: E731
        stem = f"{tag('sub')}_{tag('film')}_{r['natoms']}"
        n = 1
        while (folder / f"{stem}{'' if n == 1 else f'_{n}'}.cif").exists():
            n += 1
        stem += "" if n == 1 else f"_{n}"
        p = folder / f"{stem}.cif"
        write(p, both)
        note = folder / f"{stem}_methods.txt"
        note.write_text(it.methods(self.surfaces["sub"], self.surfaces["film"], r, tuple(self.crystals[k].get_chemical_formula(empirical=True) for k in ("sub", "film"))), encoding="utf-8")
        text = self.info.get() + "\n" + t("if_saved", f=p.name) + " " + t("if_saved_methods", f=note.name)
        if self.parts_var.get():
            pa, pb = folder / f"{stem}_substrate.cif", folder / f"{stem}_film.cif"
            write(pa, a)
            write(pb, b)
            text += "\n" + t("if_saved_parts", a=pa.name, b=pb.name)
        self.info.set(text)
        if self.app is not None:
            try:
                self.app.load_structure(str(p))
            except Exception:
                pass
        return p
