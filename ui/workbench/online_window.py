"""Structure > Find a Structure Online (COD)...: search, look at cell and space group, download the CIF and load it (stage 49)."""
from __future__ import annotations

import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import ttk

from core.structure import online
from services.i18n.i18n import t
from ui.textsize import fit_table

COLS = (("id", 90), ("formula", 150), ("name", 170), ("sg", 100), ("cell", 170), ("ang", 130), ("vol", 80), ("year", 55), ("note", 150))


class OnlineWindow(tk.Toplevel):
    def __init__(self, master, project_dir, app=None, base: str = online.COD, mp_endpoint: str | None = None) -> None:
        super().__init__(master)
        from core.reports import mp_refs
        self.app, self.project_dir, self.base, self.mp_endpoint = app, Path(project_dir), base, mp_endpoint
        self.title(t("on_title"))
        self.transient(master.winfo_toplevel())
        self.geometry(f"{min(1140, self.winfo_screenwidth() - 60)}x{min(640, self.winfo_screenheight() - 110)}")
        self.minsize(700, 420)
        self.entries: list = []
        self.shown: list = []
        self.busy = False
        self.src_var = tk.StringVar(value=t("on_cod"))
        self.q_var, self.sg_var, self.key_var = tk.StringVar(), tk.StringVar(), tk.StringVar(value=mp_refs.load_key())
        self.only_var, self.ord_var = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        self.status, self.ref = tk.StringVar(value=t("on_hint")), tk.StringVar()
        self._build()
        try:
            from ui import theme
            theme.follow(self)
        except Exception:
            pass

    def _build(self) -> None:
        from ui.widgets import FlowFrame
        frm = ttk.Frame(self, padding=10)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        frm.rowconfigure(6, weight=1)
        ttk.Label(frm, text=t("on_source")).grid(row=0, column=0, sticky="w")
        cb = ttk.Combobox(frm, textvariable=self.src_var, values=[t("on_cod"), t("on_mp")], state="readonly")
        cb.grid(row=0, column=1, columnspan=2, sticky="ew", padx=(6, 0))
        cb.bind("<<ComboboxSelected>>", lambda _e: self._source())
        self.key_lab = ttk.Label(frm, text=t("on_key_label"))
        self.key_ent = ttk.Entry(frm, textvariable=self.key_var, show="•")
        ttk.Label(frm, text=t("on_query")).grid(row=2, column=0, sticky="w", pady=(6, 0))
        e = ttk.Entry(frm, textvariable=self.q_var)
        e.grid(row=2, column=1, sticky="ew", padx=6, pady=(6, 0))
        e.bind("<Return>", lambda _e: self.search())
        e.focus_set()
        self.b_search = ttk.Button(frm, text=t("on_search"), command=self.search, style="Accent.TButton")
        self.b_search.grid(row=2, column=2, sticky="e", pady=(6, 0))
        opts = FlowFrame(frm, gap=10)
        opts.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        self.cod_only = [opts.add(ttk.Checkbutton(opts, text=t("on_only"), variable=self.only_var)),
                         opts.add(ttk.Checkbutton(opts, text=t("on_ordered"), variable=self.ord_var, command=self._fill))]
        box = ttk.Frame(opts)
        ttk.Label(box, text=t("on_sg")).pack(side="left")
        ttk.Entry(box, textvariable=self.sg_var, width=12).pack(side="left", padx=(4, 0))
        opts.add(box)
        stat = ttk.Label(frm, textvariable=self.status, style="Muted.TLabel", justify="left")
        stat.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(6, 4))
        hold = ttk.Frame(frm)
        hold.grid(row=6, column=0, columnspan=3, sticky="nsew")
        hold.columnconfigure(0, weight=1)
        hold.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(hold, columns=[c for c, _w in COLS], show="headings", height=12, selectmode="extended")
        for c, w in COLS:
            self.tree.heading(c, text=t("on_col_" + c), anchor="w")
            self.tree.column(c, width=w, minwidth=45, anchor="w", stretch=c in ("name", "note"))
        fit_table(self.tree)
        ys = ttk.Scrollbar(hold, orient="vertical", command=self.tree.yview)
        xs = ttk.Scrollbar(hold, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self.ref.set(self.current().reference if self.current() else ""))
        self.tree.bind("<Double-1>", lambda ev: self.tree.identify_row(ev.y) and self.get(True))
        ref = ttk.Label(frm, textvariable=self.ref, style="Muted.TLabel", justify="left")
        ref.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        btns = FlowFrame(frm, gap=4)
        btns.grid(row=8, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        self.b_load = btns.add(ttk.Button(btns, text=t("on_load"), command=lambda: self.get(True)))
        self.b_save = btns.add(ttk.Button(btns, text=t("on_save"), command=lambda: self.get(False)))
        btns.add(ttk.Button(btns, text=t("on_page"), command=self.page))
        btns.add(ttk.Button(btns, text=t("on_amcsd"), command=lambda: webbrowser.open(online.AMCSD_PAGE)))

        def wrap(ev):
            for w in (stat, ref):
                w.configure(wraplength=max(300, ev.width - 30))
        frm.bind("<Configure>", wrap, add="+")

    def mp(self) -> bool:
        return self.src_var.get() == t("on_mp")

    def _source(self) -> None:
        if self.mp():
            self.key_lab.grid(row=1, column=0, sticky="w", pady=(6, 0))
            self.key_ent.grid(row=1, column=1, columnspan=2, sticky="ew", padx=(6, 0), pady=(6, 0))
        else:
            self.key_lab.grid_remove()
            self.key_ent.grid_remove()

    # ------------------------------------------------------------------------------------------------ work
    def _run(self, work, done, wait: bool) -> None:
        box: dict = {}
        self.busy = True
        for b in (self.b_search, self.b_load, self.b_save):
            b.configure(state="disabled")

        def job():
            try:
                box["out"] = work()
            except online.OnlineError as exc:
                box["error"] = str(exc)
            except Exception as exc:
                box["error"] = f"{type(exc).__name__}: {exc}"

        def finish():
            self.busy = False
            for b in (self.b_search, self.b_load, self.b_save):
                b.configure(state="normal")
            if "error" in box:
                e = box["error"]
                self.status.set(t(e) if e.startswith("on_") else t("on_failed").format(e=e))
            else:
                done(box["out"])
        th = threading.Thread(target=job, daemon=True)
        th.start()
        if wait:
            th.join()
            finish()
            return

        def poll():
            if self.winfo_exists():
                self.after(100, poll) if th.is_alive() else finish()
        self.after(100, poll)

    def search(self, wait: bool = False) -> None:
        if self.busy:
            return
        q, sg, only, key = self.q_var.get(), self.sg_var.get(), self.only_var.get(), self.key_var.get()
        self.status.set(t("on_working"))
        if self.mp():
            if key.strip():
                from core.reports import mp_refs
                mp_refs.save_key(key)
            self._run(lambda: online.search_mp(q, key, self.mp_endpoint), self._found, wait)
        else:
            self._run(lambda: online.search_cod(q, self.base, only, sg), self._found, wait)

    def _found(self, entries) -> None:
        self.entries = entries
        self._fill()

    def _fill(self) -> None:
        self.shown = [e for e in self.entries if not (self.ord_var.get() and e.disordered)]
        self.tree.delete(*self.tree.get_children())
        self.ref.set("")
        num = lambda v, f: "—" if v is None else format(v, f)  # noqa: E731
        for i, e in enumerate(self.shown):
            c = tuple(e.cell) + (None,) * (6 - len(e.cell))
            note = ", ".join(x for x in (e.note, t("on_dis") if e.disordered else "") if x)
            self.tree.insert("", "end", iid=str(i), values=(e.id, e.formula, e.name, e.spacegroup, ", ".join(num(v, ".3f") for v in c[:3]), ", ".join(num(v, ".1f") for v in c[3:]),
                                                            num(e.volume, ".1f"), e.year, note))
        if not self.entries:
            self.status.set(t("on_none"))
        else:
            s = t("on_found").format(n=len(self.shown), h=len(self.entries) - len(self.shown))
            self.status.set(s + (" " + t("on_limit").format(n=online.LIMIT) if len(self.entries) >= online.LIMIT else ""))
        if self.shown:
            self.tree.selection_set("0")

    def current(self):
        s = self.tree.selection()
        return self.shown[int(s[0])] if s else None

    def get(self, load: bool, wait: bool = False) -> None:
        e = self.current()
        if e is None:
            self.status.set(t("on_pick"))
            return
        if self.busy:
            return
        self.status.set(t("on_getting"))

        def done(f):
            self.file = f
            self.status.set(t("on_saved").format(f=f))
            if load and self.app is not None:
                try:
                    info = self.app.load_structure(str(f))
                except Exception as exc:
                    self.status.set(t("on_failed").format(e=exc))
                    return
                if info.get("warning"):
                    self.status.set("⚠ " + str(info["warning"]))
        self._run(lambda: online.download(e, self.project_dir / "Structures", self.base), done, wait)

    def page(self) -> None:
        e = self.current()
        if e is not None:
            webbrowser.open(e.url)
