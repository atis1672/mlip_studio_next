"""Tools > Molecule Sketcher...: draw a molecule (or type its SMILES), see it in 3D with its hydrogens while drawing, and put it into an
empty box, onto a loaded surface or into the void of a loaded crystal. The chemistry and the geometry are made by
core.structure.molecule (RDKit); the result is saved as a new CIF in the project's Structures folder and loaded."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from core.structure import molecule as mo
from core.structure.crystal import CrystalError, number
from core.structure.editor import is_element
from services.i18n.i18n import t
from ui import theme
from ui.edit_actions import NOTHING, provide
from ui.viewer.sketch_canvas import SUB, SketchCanvas
from ui.viewer.structure_3d_canvas import Structure3DViewer
from ui.widgets import ScrollFrame, Tooltip, cancel
from ui.textsize import fnt

DELAY_MS = 300
ELEMENTS = ("C", "H", "N", "O", "F", "S", "P", "Cl", "Br", "I", "Si", "B")
BONDS = ((1, "–", "mb_single"), (2, "=", "mb_double"), (3, "≡", "mb_triple"), (1.5, "┅", "mb_aromatic"))
GROUP_TEXT = {"cooh": "COOH", "coo": "COO⁻", "nh2": "NH₂", "oh": "OH", "sh": "SH", "ch3": "CH₃", "cho": "CHO", "no2": "NO₂", "cn": "CN", "och3": "OCH₃", "cf3": "CF₃",
              "vinyl": "CH=CH₂", "ethynyl": "C≡CH", "so3h": "SO₃H", "po3h2": "PO₃H₂"}
MOL_NAMES = {"bdc": "H2BDC", "nh2bdc": "NH2-H2BDC", "dobdc": "H4DOBDC", "btc": "H3BTC", "bpdc": "H2BPDC", "mim": "2-MeIm", "water": "H2O", "co2": "CO2", "co": "CO", "n2": "N2",
             "h2": "H2", "ch4": "CH4", "nh3": "NH3", "ch3oh": "CH3OH", "c2h5oh": "C2H5OH", "hcooh": "HCOOH", "acetone": "acetone", "catechol": "catechol"}
PLACES = ("box", "surface", "void")


class SketchEdit:
    """Ctrl+Z / Ctrl+Y anywhere in this window outside a text box: the drawing."""

    def __init__(self, win) -> None:
        self.win = win

    def owns_text(self, _w) -> bool:
        return False

    def action(self, name: str) -> tuple:
        c = self.win.sketch
        steps = {"undo": c.sketch._undo, "redo": c.sketch._redo}.get(name)
        return ((c.undo if name == "undo" else c.redo), t("ea_s_drawing"), "") if steps else NOTHING


class MoleculeWindow(tk.Toplevel):
    def __init__(self, master, project_dir, app=None) -> None:
        super().__init__(master)
        self.app = app
        self.project_dir = Path(project_dir)
        self.title(t("mb_title"))
        self.transient(master.winfo_toplevel())
        p = theme.palette()
        self.configure(bg=p["bg"])
        self.px = max(1.0, float(self.tk.call("tk", "scaling")) / 1.3333)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(int(1240 * min(self.px, 1.15)), sw - 60)}x{min(int(680 * min(self.px, 1.1)), sh - 120)}")
        self.minsize(int(940 * self.px), int(430 * self.px))
        self.ready = mo.available()
        self.checked: mo.Checked | None = None
        self.molecule: mo.Molecule | None = None
        self.placed: mo.Placed | None = None
        self.saved: Path | None = None
        self.site: list[int] = []
        self._job = None
        self._auto_name = ""
        self._known: tuple[str, str] = ("", "")               # (SMILES, name) of the ready molecule last loaded
        self._view_kind = ""
        self.tool_var = tk.StringVar(master=self, value="el:C")
        self.order_var = tk.StringVar(master=self, value="1")
        self.other_var = tk.StringVar(master=self)
        self.mol_var, self.smiles_var = tk.StringVar(master=self, value=t("mb_choose")), tk.StringVar(master=self)
        self.place_var = tk.StringVar(master=self, value="box")
        self.host_var = tk.StringVar(master=self)
        self.vac_var, self.height_var = tk.StringVar(master=self, value="15"), tk.StringVar(master=self, value="2.5")
        self.spin_var = tk.StringVar(master=self, value="0")
        self.rep_vars = [tk.StringVar(master=self, value="1") for _ in range(3)]
        self.name_var = tk.StringVar(master=self)
        self._build(p)
        self.tool_var.trace_add("write", lambda *_a: self._tool())
        self.order_var.trace_add("write", lambda *_a: setattr(self.sketch, "order", float(self.order_var.get()) if self.order_var.get() == "1.5" else int(self.order_var.get())))
        for v in (self.vac_var, self.height_var, self.spin_var):
            v.trace_add("write", lambda *_a: self._later())
        for v in (self.host_var, *self.rep_vars):
            v.trace_add("write", lambda *_a: self._host_changed())
        self.place_var.trace_add("write", lambda *_a: self._place_changed())
        self.other_var.trace_add("write", lambda *_a: self._other())
        self._hosts()
        self._place_changed()
        kept = getattr(app, "_last_sketch", None) if app is not None else None
        if kept is not None and self.ready:                   # the drawing from before the window was closed
            self.sketch.sketch, self.sketch.anchor = kept
        provide(self, SketchEdit(self))
        self.bind("<<ThemeChanged>>", self._styles, add="+")
        self.protocol("WM_DELETE_WINDOW", self.close)
        try:
            theme.follow(self)
        except Exception:
            pass
        if not self.ready:
            self._no_rdkit()
            return
        self.after_idle(self._first)

    def _first(self) -> None:
        try:
            self.sketch.fit()
            self.refresh()
        except tk.TclError:                                   # closed at once
            pass

    def close(self) -> None:
        cancel(self, self._job)
        if self.app is not None:
            getattr(self.app, "_popup_windows", {}).pop("molecule", None)
            self.app._last_sketch = (self.sketch.sketch, self.sketch.anchor)
        self.destroy()

    # ------------------------------------------------------------------------------------------------ layout
    def _build(self, p) -> None:
        px = self.px
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self._styles()
        left = self.left = ScrollFrame(self, padding=(10, 8))
        left.canvas.configure(width=int(330 * px))
        left.grid(row=0, column=0, sticky="nsew")
        f = left.body
        f.columnconfigure(0, weight=1)

        b = self._box(f, 0, "mb_box_ready")
        b.columnconfigure(1, weight=1)
        ttk.Label(b, text=t("mb_molecule")).grid(row=0, column=0, sticky="w")
        self.mol_cb = ttk.Combobox(b, textvariable=self.mol_var, state="readonly", values=[t("mb_choose")] + [t("mb_m_" + k) for k in mo.MOLECULES], width=18, height=20)
        self.mol_cb.grid(row=0, column=1, columnspan=2, sticky="ew", padx=(6, 0))
        self.mol_cb.bind("<<ComboboxSelected>>", lambda _e: self.load_molecule(self.mol_cb.current() - 1))
        ttk.Label(b, text="SMILES:").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.smiles_entry = ttk.Entry(b, textvariable=self.smiles_var, width=14)
        self.smiles_entry.grid(row=1, column=1, sticky="ew", padx=6, pady=(4, 0))
        self.smiles_entry.bind("<Return>", lambda _e: self.load_smiles(self.smiles_var.get()))
        self.b_smiles = ttk.Button(b, text=t("mb_draw"), style="Row.TButton", command=lambda: self.load_smiles(self.smiles_var.get()))
        self.b_smiles.grid(row=1, column=2, sticky="e", pady=(4, 0))

        b = self._box(f, 1, "mb_box_atom")
        g = self._grid(b, 6)
        for k, el in enumerate(ELEMENTS):
            self._toggle(g, el, self.tool_var, "el:" + el, k // 6, k % 6)
        line = ttk.Frame(b)
        line.pack(fill="x", pady=(4, 0))
        ttk.Label(line, text=t("mb_other")).pack(side="left")
        ttk.Entry(line, textvariable=self.other_var, width=5).pack(side="left", padx=(6, 12))
        for o, sign, key in BONDS:
            w = ttk.Radiobutton(line, text=sign, value=f"{o:g}", variable=self.order_var, style="Sketch.Toolbutton", width=3)
            w.pack(side="left", padx=1)
            Tooltip(w, t(key))

        b = self._box(f, 2, "mb_box_groups")
        g = self._grid(b, 5)
        for k, key in enumerate(mo.GROUPS):
            self._toggle(g, GROUP_TEXT[key], self.tool_var, "piece:" + key, k // 5, k % 5)
        g = self._grid(b, 2)
        g.pack_configure(pady=(4, 0))
        for k, key in enumerate(mo.RINGS):
            self._toggle(g, t("mb_r_" + key), self.tool_var, "piece:" + key, k // 2, k % 2)

        b = self._box(f, 3, "mb_box_place")
        for k in PLACES:
            ttk.Radiobutton(b, text=t("mb_p_" + k), value=k, variable=self.place_var).pack(anchor="w")
        g = self.fields = ttk.Frame(b)
        g.pack(fill="x", pady=(4, 0))
        g.columnconfigure(1, weight=1)
        self.rows: dict[str, list] = {}
        self._field("vac", 0, t("mb_vacuum"), ttk.Entry(g, textvariable=self.vac_var, width=7), False)
        self.host_cb = ttk.Combobox(g, textvariable=self.host_var, state="readonly", width=16, postcommand=self._hosts)
        self._field("host", 1, t("mb_host"), self.host_cb, True)
        rep = ttk.Frame(g)
        self.rep_w = []
        for k, v in enumerate(self.rep_vars):
            sign = ttk.Label(rep, text="×")
            box = ttk.Spinbox(rep, textvariable=v, from_=1, to=20, width=4)
            sign.pack(side="left", padx=3) if k else None
            box.pack(side="left")
            self.rep_w.append((sign, box))
        self._field("rep", 2, t("cb_super"), rep, False)
        self._field("height", 3, t("mb_height"), ttk.Entry(g, textvariable=self.height_var, width=7), False)
        self._field("spin", 4, t("mb_spin"), ttk.Spinbox(g, textvariable=self.spin_var, from_=0, to=345, increment=15, wrap=True, width=6), False)
        s = ttk.Frame(g)
        self.b_site = ttk.Button(s, text=t("mb_site_use"), style="Row.TButton", command=self.use_site)
        self.b_site.pack(side="left")
        self.b_centre = ttk.Button(s, text=t("mb_site_centre"), style="Row.TButton", command=lambda: self._set_site([]))
        self.b_centre.pack(side="left", padx=(4, 0))
        self._field("site", 5, "", s, True)
        self.note = ttk.Label(g, style="Muted.TLabel", justify="left")
        self.note.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(4, 0))

        right = ttk.Frame(self, padding=(0, 8, 10, 8))
        right.grid(row=0, column=1, sticky="nsew")
        for c in (0, 1):
            right.columnconfigure(c, weight=1, uniform="half")
        right.rowconfigure(1, weight=1)
        bar = ttk.Frame(right)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        for text, value in (("mb_move", "move"), ("mb_erase", "erase")):
            ttk.Radiobutton(bar, text=t(text), value=value, variable=self.tool_var, style="Sketch.Toolbutton").pack(side="left", padx=(0, 4))
        self.tools = {}
        for key, cmd in (("undo", self._undo), ("redo", self._redo), ("tidy", self.tidy), ("fit", lambda: self.sketch.fit()), ("clear", self.clear)):
            w = self.tools[key] = ttk.Button(bar, text=t("mb_" + key), style="Row.TButton", command=cmd)
            w.pack(side="left", padx=(8 if key == "undo" else 0, 4))
        self.holds = []
        for c in (0, 1):
            hold = tk.Frame(right, bg=p["surface"], highlightbackground=p["line"], highlightthickness=1)
            hold.grid(row=1, column=c, sticky="nsew", padx=(0, 6) if c == 0 else 0)
            self.holds.append(hold)
        self.sketch = SketchCanvas(self.holds[0], px)
        self.sketch.pack(fill="both", expand=True)
        self.sketch.on_change = self._changed
        self.sketch.on_error = self._sketch_error
        self.sketch.on_key = lambda what, v: self.tool_var.set("el:" + v) if what == "el" else self.order_var.set(f"{v:g}")
        self.viewer = Structure3DViewer(self.holds[1])
        self.viewer.pack(fill="both", expand=True)
        self.viewer.quiet = True
        self.viewer.cell_mode_user = "cell"                   # the user's own choice for the main view is not changed
        self.viewer.show_tools(False)
        self.viewer.canvas.configure(highlightthickness=0)
        self._clear_view()
        self.info = tk.Label(right, bg=p["bg"], fg=p["ink"], justify="left", anchor="w", font=fnt(theme.FONT, 10, "bold"))
        self.msg = tk.Label(right, bg=p["bg"], fg=p["ink"], justify="left", anchor="w")
        self.warn = tk.Label(right, bg=p["bg"], fg=p["warn"], justify="left", anchor="w")
        for r, w in enumerate((self.info, self.msg, self.warn), 2):
            w.grid(row=r, column=0, columnspan=2, sticky="ew", pady=(6 if r == 2 else 0, 0))
        bar = ttk.Frame(right)
        bar.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        bar.columnconfigure(1, weight=1)
        ttk.Label(bar, text=t("cb_name")).grid(row=0, column=0, sticky="w")
        ttk.Entry(bar, textvariable=self.name_var).grid(row=0, column=1, sticky="ew", padx=6)
        self.b_save = ttk.Button(bar, text=t("cb_save"), style="Accent.TButton", command=self.save, state="disabled")
        self.b_save.grid(row=0, column=2, sticky="e")
        ttk.Button(bar, text=t("bd_close"), command=self.close).grid(row=0, column=3, sticky="e", padx=(6, 0))
        right.bind("<Configure>", lambda ev: [w.configure(wraplength=max(200, ev.width - 20)) for w in (self.info, self.msg, self.warn)], add="+")
        f.bind("<Configure>", lambda ev: self.note.configure(wraplength=max(160, ev.width - 50)), add="+")

    def _box(self, parent, row: int, key: str) -> ttk.LabelFrame:
        b = ttk.LabelFrame(parent, text=t(key), padding=(8, 4, 8, 6), style="Crystal.TLabelframe")
        b.grid(row=row, column=0, sticky="ew", pady=(8 if row else 0, 0))
        return b

    def _grid(self, parent, n: int) -> ttk.Frame:
        g = ttk.Frame(parent)
        g.pack(fill="x")
        for c in range(n):
            g.columnconfigure(c, weight=1)
        return g

    def _toggle(self, parent, text: str, var, value: str, r: int, c: int) -> None:
        ttk.Radiobutton(parent, text=text, value=value, variable=var, style="Sketch.Toolbutton").grid(row=r, column=c, sticky="ew", padx=1, pady=1)

    def _field(self, key: str, row: int, text: str, w, wide: bool) -> None:
        lab = ttk.Label(self.fields, text=text)
        lab.grid(row=row, column=0, sticky="w", pady=2)
        w.grid(row=row, column=1, sticky="ew" if wide else "w", padx=(6, 0), pady=2)
        self.rows[key] = [lab, w]

    def _styles(self, _e=None) -> None:
        p, st = theme.palette(), ttk.Style(self)
        st.configure("Crystal.TLabelframe", bordercolor=p["line"], lightcolor=p["line"], darkcolor=p["line"])
        st.configure("Row.TButton", padding=(4, 2))
        st.configure("Sketch.Toolbutton", padding=(2, 3), anchor="center", background=p["surface"], foreground=p["ink"], bordercolor=p["line"], lightcolor=p["line"],
                     darkcolor=p["line"], relief="solid", borderwidth=1)
        st.map("Sketch.Toolbutton", background=[("selected", p["sel"]), ("active", p["hover"])], foreground=[("selected", p["ink"])],
               bordercolor=[("selected", p["accent"])], lightcolor=[("selected", p["sel"])], darkcolor=[("selected", p["sel"])], relief=[("selected", "solid")])
        if hasattr(self, "sketch"):
            self.after_idle(self.sketch.draw)

    # ------------------------------------------------------------------------------------------------ drawing
    def _tool(self) -> None:
        self.sketch.tool = self.tool_var.get()
        self.sketch.configure(cursor={"move": "fleur", "erase": "X_cursor"}.get(self.sketch.tool, "crosshair"))
        if self.tool_var.get()[3:] in ELEMENTS and self.other_var.get():
            self.other_var.set("")

    def _other(self) -> None:
        """An element typed by hand becomes the tool as soon as it is one."""
        e = self.other_var.get().strip()
        e = e[:1].upper() + e[1:].lower()
        if e and is_element(e) and self.tool_var.get() != "el:" + e:
            self.tool_var.set("el:" + e)

    def _need(self) -> bool:
        if not self.ready:
            self._no_rdkit()
        return self.ready

    def load_molecule(self, k: int) -> None:
        if k < 0 or not self._need():
            return
        key = list(mo.MOLECULES)[k]
        self.load_smiles(mo.MOLECULES[key], MOL_NAMES[key])
        self.mol_cb.current(k + 1)

    def load_smiles(self, text: str, name: str = "") -> None:
        """Replaces the drawing (Undo brings the old one back)."""
        if not self._need():
            return
        try:
            s = mo.from_smiles(text)
            if any(a.el == "*" for a in s.atoms):
                raise mo.MoleculeError("mb_e_smiles", s=text.strip()[:60])
            smiles = mo.check(s, whole=False).smiles
        except mo.MoleculeError as exc:
            self._fail(exc)
            return
        self.sketch.sketch.mark()
        self.sketch.sketch.atoms, self.sketch.sketch.bonds = s.atoms, s.bonds
        self.sketch.anchor = None
        self._known = (smiles, name)
        self.mol_cb.current(0)
        self.sketch.fit()
        self._changed(now=True)

    def _undo(self) -> None:
        self.sketch.undo()

    def _redo(self) -> None:
        self.sketch.redo()

    def tidy(self) -> None:
        if not self._need() or not self.sketch.sketch.atoms:
            return
        try:
            self.sketch.sketch.tidy()
        except mo.MoleculeError as exc:
            self._fail(exc)
            return
        self.sketch.fit()
        self._changed()

    def clear(self) -> None:
        if self.sketch.sketch.atoms:
            self.sketch.sketch.clear()
            self.sketch.anchor = None
            self.sketch.fit()
            self._changed(now=True)

    def _sketch_error(self, exc: mo.MoleculeError) -> None:
        """A click that could not be carried out: the drawing is as before."""
        self.msg.configure(text=t(exc.key).format(**exc.kw), fg=theme.palette()["err"])

    # ------------------------------------------------------------------------------------------------ the place
    def _hosts(self) -> None:
        names = list(getattr(self.app, "loaded_atoms", {}) or {}) if self.app is not None else []
        self.host_cb.configure(values=names)
        if self.host_var.get() not in names:
            active = getattr(self.app, "active_structure_id", "")
            self.host_var.set(active if active in names else (names[-1] if names else ""))

    def host(self):
        return (getattr(self.app, "loaded_atoms", {}) or {}).get(self.host_var.get()) if self.app is not None else None

    def _host_changed(self) -> None:
        self.site = []
        self._site_text()
        self._later()

    def _place_changed(self) -> None:
        kind = self.place_var.get()
        show = {"box": ("vac",), "surface": ("host", "rep", "height", "spin", "site"), "void": ("host", "rep")}[kind]
        for key, ws in self.rows.items():
            for w in ws:
                w.grid() if key in show else w.grid_remove()
        for w in self.rep_w[2]:
            w.pack_forget()
        if kind == "void":
            self.rep_w[2][0].pack(side="left", padx=3)
            self.rep_w[2][1].pack(side="left")
        self._hosts()
        self._site_text()
        self._later()

    def _site_text(self) -> None:
        kind = self.place_var.get()
        text = t("mb_note_" + kind)
        if kind == "surface":
            h = self.host()
            where = t("mb_at_centre")
            if self.site and h is not None:
                sy = h.get_chemical_symbols()
                where = t("mb_at_atoms").format(a=", ".join(f"{sy[i % len(sy)]}{i + 1}" for i in self.site))
            text = where + "\n" + text
        self.note.configure(text=text)

    def use_site(self) -> None:
        """The atoms selected in the 3D view (one, two or three) become the place under the molecule."""
        n = self.placed.n_host if self.placed else 0
        sel = [i for i in self.viewer._selected_atoms() if i < n] if self._view_kind == "surface" else []
        if not sel:
            self.msg.configure(text=t("mb_site_none"), fg=theme.palette()["err"])
            return
        self._set_site(sel)

    def _set_site(self, sel: list[int]) -> None:
        self.site = list(sel)
        self._site_text()
        self.refresh()

    # ------------------------------------------------------------------------------------------------ live result
    def _changed(self, now: bool = False) -> None:
        """The drawing changed: check it at once (hydrogens, red marks), the 3D geometry a moment later."""
        self.checked = self.molecule = None
        try:
            if self.ready and self.sketch.sketch.atoms:
                c = mo.check(self.sketch.sketch, whole=False)
                self.sketch.hydrogens, self.sketch.bad = c.hydrogens, ()
            else:
                self.sketch.hydrogens, self.sketch.bad = [], ()
        except mo.MoleculeError as exc:
            self.sketch.hydrogens, self.sketch.bad = [], exc.atoms
        self.sketch.draw()
        if now:
            self.refresh()
        else:
            self._later()

    def _later(self) -> None:
        cancel(self, self._job)
        self._job = self.after(DELAY_MS, self.refresh)

    def _float(self, var, key: str) -> float:
        try:
            return number(var.get())
        except CrystalError:
            raise mo.MoleculeError(key) from None

    def refresh(self) -> None:
        cancel(self, self._job)
        self._job = None
        if not self.ready:
            self._no_rdkit()
            return
        s = self.sketch.sketch
        self.tools["undo"].configure(state="normal" if s._undo else "disabled")
        self.tools["redo"].configure(state="normal" if s._redo else "disabled")
        if not s.atoms:
            self.sketch.bad = ()
            self._message(t("mb_start"))
            return
        try:
            if self.molecule is None:
                self.checked = mo.check(s)
                self.sketch.hydrogens = self.checked.hydrogens
                self.sketch.bad = ()
                self.sketch.draw()
                self.molecule = mo.to_3d(self.checked)
        except mo.MoleculeError as exc:
            self._fail(exc)
            return
        self._head()
        try:
            self.placed = self._place()
        except (mo.MoleculeError, CrystalError) as exc:       # the molecule is fine: show it, say what is wrong with the place
            self.placed = None
            self._show_atoms(self.molecule.atoms, "molecule")
            self.msg.configure(text=t(exc.key).format(**exc.kw), fg=theme.palette()["err"])
            self.warn.configure(text="")
            self.b_save.configure(state="disabled")
            return
        self._show()

    def _place(self) -> mo.Placed:
        kind, a = self.place_var.get(), self.molecule.atoms
        if kind == "box":
            return mo.in_box(a, self._float(self.vac_var, "mb_e_vacuum"))
        try:
            rep = [int(v.get()) for v in self.rep_vars]
        except ValueError:
            raise mo.MoleculeError("cb_e_repeat") from None
        if kind == "surface":
            return mo.on_surface(self.host(), a, self._float(self.height_var, "mb_e_height"), self.site, self.sketch.anchor, self._float(self.spin_var, "mb_e_spin"), rep[:2])
        return mo.in_void(self.host(), a, rep)

    def _head(self) -> None:
        c = self.checked
        self.info.configure(text=t("mb_info").format(f=c.formula.translate(SUB) if not c.charge else c.formula, m=c.mass, n=len(self.molecule.atoms)))

    def _show(self) -> None:
        c, m, q, kind = self.checked, self.molecule, self.placed, self.place_var.get()
        p = theme.palette()
        lines, warn = [f"SMILES: {c.smiles}"], []
        if m.field == "G2":
            lines.append(t("mb_field_g2"))
        elif m.field:
            lines.append(t("mb_field" if m.conformers == 1 else "mb_field_many").format(f=m.field, n=m.conformers))
        elif len(m.atoms) > 1:
            warn.append(t("mb_w_nofield"))
        if m.field == "UFF":
            warn.append(t("mb_w_uff"))
        if not m.converged:
            warn.append(t("mb_w_converge"))
        if kind == "box":
            lines.append(t("mb_box_size").format(s=" × ".join(f"{x:.1f}" for x in q.atoms.cell.lengths())))
        else:
            lines.append(t("mb_total").format(n=len(q.atoms), a=q.contact[0], b=q.contact[1], d=q.contact[2]) + (" · " + t("mb_void").format(d=2 * q.void) if q.void else ""))
            if mo.touching(q.contact):
                warn.append(t("mb_w_touch"))
            elif kind == "void" and mo.tight(q.contact):
                warn.append(t("mb_w_tight"))
            if q.image < 4.0:
                warn.append(t("mb_w_image").format(d=q.image))
            if q.gap is not None and q.gap < 8.0:
                warn.append(t("mb_w_gap").format(d=max(0.0, q.gap)))
        if c.charge:
            warn.append(t("mb_w_charge").format(q=f"{c.charge:+d}"))
        if c.unpaired:
            warn.append(t("mb_w_radical").format(n=c.unpaired))
        if c.open_centres:
            warn.append(t("mb_w_centres").format(n=len(c.open_centres)))
        self.msg.configure(text="\n".join(lines), fg=p["ink"])
        self.warn.configure(text="\n".join("⚠ " + x for x in warn), fg=p["warn"])
        name = self._default_name()
        if self.name_var.get().strip() in ("", self._auto_name):
            self.name_var.set(name)
            self._auto_name = name
        self._show_atoms(m.atoms if kind == "box" else q.atoms, kind)
        self.b_save.configure(state="normal")

    def _default_name(self) -> str:
        c = self.checked
        base = self._known[1] if self._known[1] and self._known[0] == c.smiles else "".join(ch for ch in c.formula if ch.isalnum())
        return base if self.place_var.get() == "box" else f"{self.host_var.get()}+{base}"

    def _show_atoms(self, atoms, kind: str) -> None:
        """In a box only the molecule is drawn (the box would make it tiny); otherwise the whole structure."""
        v = self.viewer
        first = kind != self._view_kind or not v.coords
        self._view_kind = kind
        v.flags["Cell"] = kind in ("surface", "void")
        v.cell_mode_user = "images" if kind == "void" else "cell"          # a molecule across the cell's face is drawn whole
        v.atoms, v.editor = atoms, None
        sel = list(v.selected_indices) if not first else []
        v._show_atoms(self._auto_name or "molecule", keep_view=not first)
        v.selected_indices = [i for i in sel if i < len(v.disp_symbols)]
        if first:
            if kind == "surface":
                v.set_view(0, -80)
            v.fit_view()
        v._fit = None
        v.redraw()

    def _clear_view(self) -> None:
        from ase import Atoms
        self.placed = None
        self.viewer.set_atoms(Atoms(), name=" ")
        self.viewer.flags["Cell"] = False
        self._view_kind = ""

    def _message(self, text: str, error: bool = False) -> None:
        self._clear_view()
        self.info.configure(text="")
        self.msg.configure(text=text, fg=theme.palette()["err" if error else "muted"])
        self.warn.configure(text="")
        self.b_save.configure(state="disabled")

    def _fail(self, exc: mo.MoleculeError) -> None:
        self.molecule = None
        self._message(t(exc.key).format(**exc.kw), error=True)
        self.sketch.bad = exc.atoms
        self.sketch.draw()

    def _no_rdkit(self) -> None:
        self._message(t("mb_e_rdkit"), error=True)
        self.b_smiles.configure(state="disabled")

    # ------------------------------------------------------------------------------------------------ saving
    def save(self) -> Path | None:
        if self._job is not None:                             # something was changed a moment ago
            self.refresh()
        if self.placed is None:
            return None
        self.saved = mo.save(self.placed, self.project_dir / "Structures", self.name_var.get() or self._auto_name)
        if self.app is not None:
            self.app.load_structure(str(self.saved))
        self.msg.configure(text=t("cb_saved").format(f=self.saved.name), fg=theme.palette()["ok"])
        return self.saved
