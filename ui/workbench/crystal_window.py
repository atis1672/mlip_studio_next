"""Tools > Crystal Builder...: a new crystal from its space group, cell and the atoms of the asymmetric unit, with a live 3D
preview. The structure is made by core.structure.crystal and saved as a new CIF in the project's Structures folder."""
from __future__ import annotations

import re
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from core.structure import crystal as cr
from services.i18n.i18n import t
from ui import theme
from ui.edit_actions import EditStrip, History, HistoryProvider, provide, touch
from ui.viewer.structure_3d_canvas import Structure3DViewer
from ui.widgets import ScrollFrame, cancel
from ui.textsize import fnt

SIGN = {"a": "a", "b": "b", "c": "c", "alpha": "α", "beta": "β", "gamma": "γ"}
DELAY_MS = 250


def setting_label(s: cr.Setting) -> str:
    """'I4_1/amd · origin choice 2 (at the inversion centre)'"""
    if s.choice[:1] in ("1", "2"):
        note = t("cb_origin_" + s.choice[0]) + (f" ({s.choice[1:]})" if len(s.choice) > 1 else "")
    elif s.choice in ("H", "R"):
        note = t("cb_axes_" + s.choice.lower())
    elif s.system == "monoclinic":
        note = f"{t('cb_unique').format(a=cr.unique_axis(s))} ({s.choice})"
    else:
        note = t("cb_axis_order").format(c=s.choice) if s.choice else t("cb_standard")
    return f"{s.symbol} · {note}"


class CrystalWindow(tk.Toplevel):
    def __init__(self, master, project_dir, app=None) -> None:
        super().__init__(master)
        self.app = app
        self.project_dir = Path(project_dir)
        self.title(t("cb_title"))
        self.transient(master.winfo_toplevel())
        p = theme.palette()
        self.configure(bg=p["bg"])
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(1080, sw - 60)}x{min(680, sh - 120)}")
        self.crystal: cr.Crystal | None = None
        self.settings: list[cr.Setting] = []
        self.rows: list[dict] = []
        self.saved: Path | None = None
        self._job = None
        self._mute = False
        self.history: History | None = None
        self._auto_name = ""
        self.sg_var, self.set_var = tk.StringVar(master=self), tk.StringVar(master=self)
        self.ex_var, self.src_var = tk.StringVar(master=self, value=t("cb_example_none")), tk.StringVar(master=self)
        self.sg_info = tk.StringVar(master=self)
        self.cell_vars = {n: tk.StringVar(master=self) for n in cr.NAMES}
        self.kind_var = tk.StringVar(master=self, value="conventional")
        self.rep_vars = [tk.StringVar(master=self, value="1") for _ in range(3)]
        self.name_var = tk.StringVar(master=self)
        self._build(p)
        self.sg_var.trace_add("write", lambda *_a: self._changed(group=True, edited=True))
        for v in self.cell_vars.values():
            v.trace_add("write", lambda *_a: self._changed(edited=True))
        for v in (*self.rep_vars, self.kind_var):
            v.trace_add("write", lambda *_a: self._changed())
        self.add_row()
        self._message(t("cb_start"))
        self.history = History(self._typed_in, self._restore, typed=lambda n: n not in ("setting", "kind"), quiet=("example", "source"),
                               on_change=lambda: touch(self))
        provide(self, HistoryProvider(self.history, lambda _w: t("ea_s_crystal"), owns=lambda w: w is not self.name_entry))
        self.bind("<Escape>", lambda _e: self.close())
        self.bind("<<ThemeChanged>>", self._styles, add="+")
        self.protocol("WM_DELETE_WINDOW", self.close)
        try:
            theme.follow(self)
        except Exception:
            pass

    def close(self) -> None:
        cancel(self, self._job)
        if self.app is not None:
            getattr(self.app, "_popup_windows", {}).pop("crystal", None)
        self.destroy()

    # ------------------------------------------------------------------------------------------------ layout
    def _build(self, p) -> None:
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self._styles()
        px = max(1.0, float(self.tk.call("tk", "scaling")) / 1.3333)
        self.minsize(int(780 * px), int(400 * px))
        left = ScrollFrame(self, padding=(10, 8))
        left.canvas.configure(width=int(400 * px))
        left.grid(row=0, column=0, sticky="nsew")
        self.left, f = left, left.body
        f.columnconfigure(0, weight=1)

        top = ttk.Frame(f)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text=t("cb_example")).grid(row=0, column=0, sticky="w")
        self.ex_cb = ttk.Combobox(top, textvariable=self.ex_var, state="readonly", values=[t("cb_example_none")] + [t("cb_ex_" + e.key) for e in cr.EXAMPLES])
        self.ex_cb.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.ex_cb.bind("<<ComboboxSelected>>", lambda _e: self.load_example(self.ex_cb.current() - 1))
        self.edit_strip = EditStrip(top, ("undo", "redo"))
        self.edit_strip.grid(row=0, column=2, padx=(6, 0))
        self.src_lab = ttk.Label(top, textvariable=self.src_var, style="Muted.TLabel", justify="left")
        self.src_lab.grid(row=1, column=0, columnspan=3, sticky="ew")

        b = self._box(f, 1, "cb_box_sg")
        b.columnconfigure(1, weight=1)
        ttk.Label(b, text=t("cb_sg")).grid(row=0, column=0, sticky="w")
        line = ttk.Frame(b)
        line.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.sg_entry = ttk.Entry(line, textvariable=self.sg_var, width=12)
        self.sg_entry.pack(side="left")
        ttk.Label(line, textvariable=self.sg_info, style="Muted.TLabel").pack(side="left", padx=(8, 0))
        ttk.Label(b, text=t("cb_setting")).grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.set_cb = ttk.Combobox(b, textvariable=self.set_var, state="readonly", width=20)
        self.set_cb.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=(4, 0))
        self.set_cb.bind("<<ComboboxSelected>>", lambda _e: (self._sync_cell(), self._changed()))

        b = self._box(f, 2, "cb_box_cell")
        self.cell_entries = {}
        for k, n in enumerate(cr.NAMES):
            r, c = divmod(k, 3)
            ttk.Label(b, text=SIGN[n]).grid(row=r, column=2 * c, sticky="e", padx=(0 if c == 0 else 10, 4), pady=2)
            e = self.cell_entries[n] = ttk.Entry(b, textvariable=self.cell_vars[n], width=9, style="Crystal.TEntry")
            e.grid(row=r, column=2 * c + 1, sticky="ew", pady=2)
            b.columnconfigure(2 * c + 1, weight=1)

        b = self._box(f, 3, "cb_box_atoms")
        b.columnconfigure(0, weight=1)
        self.table = ttk.Frame(b)
        self.table.grid(row=0, column=0, sticky="ew")
        for c, (text, w) in enumerate((("#", 0), (t("cb_el"), 1), ("x", 2), ("y", 2), ("z", 2), (t("cb_mult"), 0))):
            ttk.Label(self.table, text=text, style="Muted.TLabel").grid(row=0, column=c, sticky="w", padx=(0, 4))
            self.table.columnconfigure(c, weight=w)
        bar = ttk.Frame(b)
        bar.grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Button(bar, text=t("cb_add"), command=lambda: self.add_row(focus=True)).pack(side="left")
        ttk.Button(bar, text=t("cb_paste"), command=self.paste).pack(side="left", padx=(6, 0))
        self.note = ttk.Label(b, text=t("cb_atoms_note"), style="Muted.TLabel", justify="left")
        self.note.grid(row=2, column=0, sticky="ew", pady=(4, 0))

        b = self._box(f, 4, "cb_box_out")
        line = ttk.Frame(b)
        line.grid(row=0, column=0, sticky="w")
        for key, kind in (("cb_conv", "conventional"), ("cb_prim", "primitive")):
            ttk.Radiobutton(line, text=t(key), value=kind, variable=self.kind_var).pack(side="left", padx=(0, 10))
        line = ttk.Frame(b)
        line.grid(row=1, column=0, sticky="w", pady=(4, 0))
        ttk.Label(line, text=t("cb_super")).pack(side="left")
        for k, v in enumerate(self.rep_vars):
            if k:
                ttk.Label(line, text="×").pack(side="left", padx=3)
            ttk.Spinbox(line, textvariable=v, from_=1, to=20, width=4).pack(side="left", padx=(6 if k == 0 else 0, 0))

        right = ttk.Frame(self, padding=(0, 8, 10, 8))
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)
        hold = tk.Frame(right, bg=p["surface"], highlightbackground=p["line"], highlightthickness=1)
        hold.grid(row=0, column=0, sticky="nsew")
        self.viewer = Structure3DViewer(hold)
        self.viewer.pack(fill="both", expand=True)
        self.viewer.quiet = True
        self.viewer.cell_mode_user = "cell"          # the user's own choice for the main view is not changed
        self.viewer.show_tools(False)
        self.viewer.canvas.configure(highlightthickness=0)       # the frame around it has the theme's line
        self._clear_view()
        self.info = tk.Label(right, bg=p["bg"], fg=p["ink"], justify="left", anchor="w", font=fnt(theme.FONT, 10, "bold"))
        self.info.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self.msg = tk.Label(right, bg=p["bg"], fg=p["ink"], justify="left", anchor="w")
        self.msg.grid(row=2, column=0, sticky="ew")
        self.warn = tk.Label(right, bg=p["bg"], fg=p["warn"], justify="left", anchor="w")
        self.warn.grid(row=3, column=0, sticky="ew")
        bar = ttk.Frame(right)
        bar.grid(row=4, column=0, sticky="ew", pady=(6, 0))
        bar.columnconfigure(1, weight=1)
        ttk.Label(bar, text=t("cb_name")).grid(row=0, column=0, sticky="w")
        self.name_entry = ttk.Entry(bar, textvariable=self.name_var)
        self.name_entry.grid(row=0, column=1, sticky="ew", padx=6)
        self.b_save = ttk.Button(bar, text=t("cb_save"), style="Accent.TButton", command=self.save, state="disabled")
        self.b_save.grid(row=0, column=2, sticky="e")
        ttk.Button(bar, text=t("bd_close"), command=self.close).grid(row=0, column=3, sticky="e", padx=(6, 0))

        def wrap(ev):
            for w in (self.info, self.msg, self.warn):
                w.configure(wraplength=max(200, ev.width - 20))
        right.bind("<Configure>", wrap, add="+")
        f.bind("<Configure>", lambda ev: [w.configure(wraplength=max(160, ev.width - 50)) for w in (self.note, self.src_lab)], add="+")

    def _box(self, parent, row: int, key: str) -> ttk.LabelFrame:
        b = ttk.LabelFrame(parent, text=t(key), padding=(8, 4, 8, 6), style="Crystal.TLabelframe")
        b.grid(row=row, column=0, sticky="ew", pady=(8, 0))
        return b

    def _styles(self, _e=None) -> None:
        """Boxes without clam's white bevel in the dark theme, low buttons in the atom rows."""
        p, st = theme.palette(), ttk.Style(self)
        st.configure("Crystal.TLabelframe", bordercolor=p["line"], lightcolor=p["line"], darkcolor=p["line"])
        st.configure("Row.TButton", padding=(2, 1))
        st.map("Crystal.TEntry", lightcolor=[("readonly", p["line"])], darkcolor=[("readonly", p["line"])], bordercolor=[("readonly", p["line"])],
               fieldbackground=[("readonly", p["bg"])], foreground=[("readonly", p["muted"])])

    # ------------------------------------------------------------------------------------------------ atom rows
    def add_row(self, el: str = "", x: str = "", y: str = "", z: str = "", focus: bool = False) -> dict:
        row = {k: tk.StringVar(master=self, value=v) for k, v in (("el", el), ("x", x), ("y", y), ("z", z), ("mult", ""))}
        w = [ttk.Label(self.table, style="Muted.TLabel", width=2), ttk.Entry(self.table, textvariable=row["el"], width=7)]
        w += [ttk.Entry(self.table, textvariable=row[k], width=8) for k in "xyz"]
        w += [ttk.Label(self.table, textvariable=row["mult"], style="Muted.TLabel", width=4),
              ttk.Button(self.table, text="✕", width=2, style="Row.TButton", command=lambda: self.remove_row(row))]
        row["widgets"] = w
        for k in ("el", "x", "y", "z"):
            row[k].trace_add("write", lambda *_a: self._changed(edited=True))
        self.rows.append(row)
        self._grid_rows()
        if focus:
            w[1].focus_set()
            self.left.see(w[1])
        return row

    def remove_row(self, row: dict) -> None:
        for w in row["widgets"]:
            w.destroy()
        self.rows.remove(row)
        if not self.rows:
            self.add_row()
        self._grid_rows()
        self._changed(edited=True)

    def _grid_rows(self) -> None:
        for k, row in enumerate(self.rows, 1):
            for c, w in enumerate(row["widgets"]):
                w.grid(row=k, column=c, sticky="ew" if 1 <= c <= 4 else "w", padx=(0, 4), pady=1)
            row["widgets"][0].configure(text=str(k))

    def set_rows(self, sites) -> None:
        for row in self.rows:
            for w in row["widgets"]:
                w.destroy()
        self.rows = []
        for s in sites:
            self.add_row(*s)
        if not self.rows:
            self.add_row()

    def paste(self) -> None:
        """Atom lines from the clipboard (a table, a CIF loop): added below, or in place of a still empty table."""
        try:
            sites = cr.parse_sites(self.clipboard_get())
        except tk.TclError:
            sites = []
        if not sites:
            self._fail(t("cb_paste_none"))
            return
        old = [tuple(r[k].get() for k in ("el", "x", "y", "z")) for r in self.rows if any(r[k].get().strip() for k in ("el", "x", "y", "z"))]
        self.set_rows(old + sites)
        self._changed(edited=True)

    # ------------------------------------------------------------------------------------------------ undo and redo
    def _typed_in(self) -> dict:
        s = self.setting()
        out = {"example": self.ex_cb.current(), "source": self.src_var.get(), "group": self.sg_var.get(), "setting": self.set_cb.current(),
               "kind": self.kind_var.get()}
        free = cr.free_parameters(s) if s else cr.NAMES
        out.update({n: self.cell_vars[n].get() if n in free else "" for n in cr.NAMES})
        out.update({f"rep{k}": v.get() for k, v in enumerate(self.rep_vars)})
        out.update({f"{q}{k}": r[q].get() for k, r in enumerate(self.rows) for q in ("el", "x", "y", "z")})
        return out

    def _restore(self, state: dict) -> None:
        """Only what differs is written, so the box being typed in stays where it is."""
        self._mute = True
        try:
            if self.sg_var.get() != state["group"]:
                self.sg_var.set(state["group"])
                self._groups()
            self._group_dirty = False
            if state["setting"] >= 0 and self.set_cb.current() != state["setting"]:
                self.set_cb.current(state["setting"])
            self._sync_cell()
            for k, v in [(n, self.cell_vars[n]) for n in cr.NAMES] + [("kind", self.kind_var), ("source", self.src_var)] + \
                    [(f"rep{k}", v) for k, v in enumerate(self.rep_vars)]:
                if v.get() != state[k]:
                    v.set(state[k])
            sites = [tuple(state[f"{q}{k}"] for q in ("el", "x", "y", "z")) for k in range(sum(1 for q in state if q.startswith("el")))]
            if len(sites) != len(self.rows):
                self.set_rows(sites)
            for r, s in zip(self.rows, sites):
                for q, v in zip(("el", "x", "y", "z"), s):
                    if r[q].get() != v:
                        r[q].set(v)
            self.ex_cb.current(state["example"])
        finally:
            self._mute = False
        self.refresh()

    # ------------------------------------------------------------------------------------------------ input
    def load_example(self, k: int) -> None:
        self._mute = True
        try:
            if k < 0:
                self.src_var.set("")
                self.sg_var.set("")
                for v in self.cell_vars.values():
                    v.set("")
                self.set_rows([])
                self._groups()
            else:
                e = cr.EXAMPLES[k]
                s = cr.example_setting(e)
                self.src_var.set(t("cb_source").format(s=e.source))
                self.sg_var.set(s.symbol)
                self._groups()
                self.set_cb.current(self.settings.index(s))
                for n in cr.NAMES:
                    self.cell_vars[n].set(f"{e.cell[n]:g}" if n in e.cell else "")
                self._sync_cell()
                self.set_rows(e.sites)
            self.kind_var.set("conventional")
            for v in self.rep_vars:
                v.set("1")
            self.name_var.set("")
        except cr.CrystalError as exc:                       # spglib is missing
            self._fail(t(exc.key).format(**exc.kw))
            return
        finally:
            self._mute = False
        self.history.note()
        self.refresh()

    def setting(self) -> cr.Setting | None:
        k = self.set_cb.current()
        return self.settings[k] if self.settings and 0 <= k < len(self.settings) else None

    def _groups(self) -> None:
        """The settings of the typed group; the chosen one stays when it is still among them."""
        old = self.setting()
        try:
            self.settings = cr.find_settings(self.sg_var.get())
        except cr.CrystalError as exc:
            self.settings = []
            self.set_cb.configure(values=[])
            self.set_var.set("")
            self.sg_info.set("")
            self._sync_cell()
            self._group_error = t(exc.key).format(**exc.kw)
            return
        self._group_error = ""
        self.set_cb.configure(values=[setting_label(s) for s in self.settings])
        typed_same = old in self.settings and self.sg_var.get().strip().isdigit()
        self.set_cb.current(self.settings.index(old) if typed_same else 0)
        s = self.settings[0]
        self.sg_info.set(t("cb_sg_info").format(sys=t("cb_sys_" + s.system), n=s.number))
        self._sync_cell()

    def _sync_cell(self) -> None:
        """Only the free lattice parameters can be typed; the others show what the crystal system gives."""
        s = self.setting()
        free = cr.free_parameters(s) if s else cr.NAMES
        for n, e in self.cell_entries.items():
            e.configure(state="normal" if n in free else "readonly")

    def _show_bound(self, par) -> None:
        s = self.setting()
        free = cr.free_parameters(s)
        self._mute, old = True, self._mute
        for n, v in zip(cr.NAMES, par):
            if n not in free:
                self.cell_vars[n].set(f"{v:g}")
        self._mute = old

    def sites(self) -> list[cr.Site]:
        out = []
        self._site_rows = []
        for k, r in enumerate(self.rows, 1):
            v = [r[q].get().strip() for q in ("el", "x", "y", "z")]
            if not any(v):
                continue
            el = v[0][:1].upper() + v[0][1:].lower()
            xyz = []
            for q in v[1:]:
                try:
                    xyz.append(cr.number(q))
                except cr.CrystalError as exc:
                    raise cr.CrystalError("cb_e_coord", n=k, s=exc.kw.get("s", q)) from None
            out.append(cr.Site(el, *xyz))
            self._site_rows.append(k)
        return out

    # ------------------------------------------------------------------------------------------------ live build
    def _changed(self, group: bool = False, edited: bool = False) -> None:
        if self._mute:
            return
        if edited and self.src_var.get():                    # no longer the published structure
            self.src_var.set("")
            self.ex_cb.current(0)
        self._group_dirty = getattr(self, "_group_dirty", False) or group
        if self.history is not None:
            self.history.note()
        cancel(self, self._job)
        self._job = self.after(DELAY_MS, self.refresh)

    def refresh(self) -> None:
        """Build the crystal from what is typed and show it, or say what is missing."""
        self._refresh()
        if self.history is not None:
            self.history.absorb()                            # the setting and the angles that follow from the group

    def _refresh(self) -> None:
        cancel(self, self._job)
        self._job = None
        if getattr(self, "_group_dirty", False):
            self._group_dirty = False
            self._mute = True
            self._groups()
            self._mute = False
        for r in self.rows:
            r["mult"].set("")
        s = self.setting()
        if s is None:
            empty = not self.sg_var.get().strip()
            (self._message if empty else self._fail)(t("cb_start") if empty else self._group_error)
            return
        try:
            values = {n: self.cell_vars[n].get() for n in cr.free_parameters(s)}
            self._show_bound(cr.cell_parameters(s, values))
            sites = self.sites()
            try:
                rep = [int(v.get()) for v in self.rep_vars]
            except ValueError:
                raise cr.CrystalError("cb_e_repeat") from None
            c = cr.build(s, values, sites, self.kind_var.get(), rep)
        except cr.CrystalError as exc:
            kw = dict(exc.kw)
            if "p" in kw:
                kw["p"] = SIGN.get(kw["p"], kw["p"])
            for k in ("n", "i", "j"):                         # site number -> row of the table (empty rows are skipped)
                if exc.key in ("cb_e_element", "cb_e_same") and k in kw:
                    kw[k] = self._site_rows[kw[k] - 1]
            self._fail(t(exc.key).format(**kw))
            return
        self._show(c)

    def _show(self, c: cr.Crystal) -> None:
        self.crystal = c
        a = c.atoms
        for k, m in zip(self._site_rows, c.multiplicity):
            self.rows[k - 1]["mult"].set(str(m))
        f = a.get_chemical_formula(mode="metal")
        self.info.configure(text=t("cb_info").format(n=len(a), f=f, d=cr.density(a), v=a.get_volume()))
        lines, warn = [], []
        # the symmetry is looked up in the unrepeated cell: the supercell has the same one and can be large
        one = c.unit
        sym, no = cr.found_group(one)
        if no:                                                # 0: spglib gives up on overlapping atoms; the warning below says why
            lines.append(t("cb_found" if no == c.setting.number else "cb_found_other").format(s=sym, n=no))
        for k, d in c.moved:
            row = self.rows[self._site_rows[k] - 1]
            lines.append(t("cb_w_moved").format(s=f"{row['el'].get().strip()} ({self._site_rows[k]})", d=d))
        if c.contacts:
            warn.append(t("cb_w_close").format(p=", ".join(f"{x}–{y} {d:.2f} Å" for x, y, d in c.contacts)))
        if c.other_origin:
            warn.append(t("cb_w_origin").format(c=c.other_origin[0], m=c.other_origin[1], n=c.n_conventional))
        p = theme.palette()
        self.msg.configure(text="\n".join(lines), fg=p["ink"])
        self.warn.configure(text="\n".join("⚠ " + x for x in warn), fg=p["warn"])
        name = self._default_name(c)
        if self.name_var.get().strip() in ("", self._auto_name):
            self.name_var.set(name)
            self._auto_name = name
        first = not self.viewer.coords
        self.viewer.flags["Cell"] = True
        self.viewer.atoms, self.viewer.editor = a, None
        self.viewer._show_atoms(name, keep_view=not first)
        self.viewer.fit_view() if first else None
        self.viewer._fit = None
        self.viewer.redraw()
        self.b_save.configure(state="normal")

    def _default_name(self, c: cr.Crystal) -> str:
        k = self.ex_cb.current() - 1
        base = c.unit.symbols.formula.reduce()[0].format("metal")
        if k >= 0:
            base = f"{base}_{cr.EXAMPLES[k].key}" if cr.EXAMPLES[k].key in ("anatase", "rutile") else base
        base += "" if k >= 0 else f"_{re.sub(r'[^A-Za-z0-9-]+', '', c.setting.symbol)}"
        if self.kind_var.get() == "primitive" and c.setting.centring != "P":
            base += "_prim"
        rep = "x".join(v.get() for v in self.rep_vars)
        return base + ("" if rep == "1x1x1" else f"_{rep}")

    def _clear_view(self) -> None:
        from ase import Atoms
        self.crystal = None
        self.viewer.set_atoms(Atoms(), name=" ")
        self.viewer.flags["Cell"] = False

    def _message(self, text: str) -> None:
        self._clear_view()
        self.info.configure(text="")
        self.msg.configure(text=text, fg=theme.palette()["muted"])
        self.warn.configure(text="")
        self.b_save.configure(state="disabled")

    def _fail(self, text: str) -> None:
        self._message("")
        self.msg.configure(text=text, fg=theme.palette()["err"])

    # ------------------------------------------------------------------------------------------------ saving
    def save(self) -> Path | None:
        if self._job is not None:                            # something was typed a moment ago
            self.refresh()
        if self.crystal is None:
            return None
        self.saved = cr.save(self.crystal, self.project_dir / "Structures", self.name_var.get() or self._auto_name)
        if self.app is not None:
            self.app.load_structure(str(self.saved))
        self.msg.configure(text=t("cb_saved").format(f=self.saved.name), fg=theme.palette()["ok"])
        return self.saved
