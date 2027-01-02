"""Analysis > Competing Phases (Materials Project)...: downloads the structures of the stable and nearly stable phases
of a chemical system into a folder that the "Phase stability (E_hull)" step uses as its references
(plan stage 33). Optional; needs the user's own Materials Project API key."""
from __future__ import annotations

import re
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from core.reports import mp_refs
from services.i18n.decimals import shown
from services.i18n.i18n import t
from ui.textsize import fit_table


class MPRefsWindow(tk.Toplevel):
    def __init__(self, master, project_dir, elements=(), app=None, endpoint: str | None = None) -> None:
        super().__init__(master)
        self.app = app
        self.project_dir = Path(project_dir)
        self.endpoint = endpoint or mp_refs.ENDPOINT
        self.title(t("mp_title"))
        self.transient(master.winfo_toplevel())
        self.geometry("900x620")
        self.minsize(640, 460)
        self.key_var = tk.StringVar(value=mp_refs.load_key())
        self.el_var = tk.StringVar(value=" ".join(sorted(set(elements))))
        self.eh_var = tk.StringVar(value="0.05")
        self.status = tk.StringVar(value=t("mp_hint"))
        self.folder: Path | None = None
        self.docs: list[dict] = []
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
        frm.rowconfigure(5, weight=1)
        ttk.Label(frm, text=t("mp_key")).grid(row=0, column=0, sticky="w")
        ttk.Entry(frm, textvariable=self.key_var, show="•").grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(frm, text=t("mp_save_key"), command=self.save_key).grid(row=0, column=2, sticky="e")
        ttk.Label(frm, text=t("mp_elements")).grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(frm, textvariable=self.el_var).grid(row=1, column=1, sticky="ew", padx=6, pady=(6, 0))
        box = ttk.Frame(frm)
        box.grid(row=1, column=2, sticky="e", pady=(6, 0))
        ttk.Label(box, text=t("mp_ehull")).pack(side="left")
        ttk.Entry(box, textvariable=self.eh_var, width=6).pack(side="left", padx=(4, 0))
        btns = FlowFrame(frm, gap=4)
        btns.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        self.b_fetch = btns.add(ttk.Button(btns, text=t("mp_fetch"), command=self.fetch, style="Accent.TButton"))
        self.b_folder = btns.add(ttk.Button(btns, text=t("mp_open_folder"), command=self.open_folder, state="disabled"))
        btns.add(ttk.Button(btns, text=t("po_close"), command=self.destroy), push=True)
        stat = ttk.Label(frm, textvariable=self.status, style="Muted.TLabel", justify="left")
        stat.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(6, 4))
        frm.bind("<Configure>", lambda e: stat.configure(wraplength=max(300, e.width - 30)), add="+")
        cols = ("file", "id", "eh", "ef")
        table = ttk.Frame(frm)
        table.grid(row=5, column=0, columnspan=3, sticky="nsew")
        table.columnconfigure(0, weight=1)
        table.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(table, columns=cols, show="headings", height=12)
        for c, w, anchor in (("file", 300, "w"), ("id", 130, "w"), ("eh", 150, "e"), ("ef", 150, "e")):
            self.tree.heading(c, text=t("mp_col_" + c))
            self.tree.column(c, width=w, minwidth=60, anchor=anchor, stretch=(c == "file"))
        fit_table(self.tree)
        ys = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")

    def save_key(self) -> None:
        mp_refs.save_key(self.key_var.get())
        self.status.set(t("mp_key_saved"))

    def elements(self) -> list[str]:
        from ase.data import chemical_symbols
        els = [e for e in re.split(r"[\s,;\-]+", self.el_var.get().strip()) if e]
        bad = [e for e in els if e not in chemical_symbols[1:]]
        if not els or bad:
            raise ValueError(t("mp_bad_elements", e=", ".join(bad) or "—"))
        return sorted(set(els))

    def fetch(self, wait: bool = False) -> None:
        try:
            els = self.elements()
            eh = float(self.eh_var.get().replace(",", "."))
            key = self.key_var.get().strip()
            if not key:
                raise ValueError(t("mp_no_key"))
        except ValueError as exc:
            messagebox.showerror(t("mp_title"), str(exc), parent=self)
            return
        mp_refs.save_key(key)
        folder = mp_refs.default_folder(self.project_dir, els)
        self.b_fetch.configure(state="disabled")
        self.status.set(t("mp_working"))
        box: dict = {}

        def work():
            try:
                docs = mp_refs.fetch(els, key, eh, endpoint=self.endpoint, progress=lambda cs: box.update(cs=cs))
                files = mp_refs.save(folder, docs, els)
                box.update(docs=docs, files=files)
            except Exception as exc:          # MPError messages never hold the key
                box["error"] = str(exc)

        th = threading.Thread(target=work, daemon=True)
        th.start()
        if wait:
            th.join()
            self._done(box, folder)
        else:
            def poll():
                if th.is_alive():
                    if box.get("cs"):
                        self.status.set(t("mp_working") + f" · {box['cs']}")
                    self.after(200, poll)
                else:
                    self._done(box, folder)
            self.after(200, poll)

    def _done(self, box: dict, folder: Path) -> None:
        self.b_fetch.configure(state="normal")
        if "error" in box:
            self.status.set(t("mp_failed", e=box["error"]))
            return
        self.docs, self.folder = box["docs"], folder
        self.tree.delete(*self.tree.get_children())
        f = lambda v: shown(f"{v:.3f}") if isinstance(v, (int, float)) else "—"
        for d, p in zip(self.docs, box["files"]):
            self.tree.insert("", "end", values=(p.name, d["material_id"], f(d["e_above_hull_mp"]), f(d["formation_mp"])))
        self.b_folder.configure(state="normal")
        self.status.set(t("mp_done", n=len(self.docs), d=folder))

    def open_folder(self) -> None:
        if self.folder:
            try:
                from ui.workbench.results_window import open_folder
                open_folder(str(self.folder))
            except Exception:
                pass
