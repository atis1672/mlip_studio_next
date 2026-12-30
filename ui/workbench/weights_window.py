"""Calculation > Model Weights...: which models can run without the internet, and downloading the others ahead of time
(plan stage 29). The work is done by core.models.weights in the models' own environments."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from core.models import weights as W
from core.models.model_registry import MODELS
from services.i18n.i18n import t
from ui.textsize import fit_table

GROUPS = ("all", "mace", "sevenn", "orb", "mattersim", "chgnet")
STATUS_KEY = {W.READY: "wt_st_ready", W.CHANGED: "wt_st_changed", W.UNKNOWN: "wt_st_unknown",
              W.NEEDS_DOWNLOAD: "wt_st_needs", W.NO_ENV: "wt_st_noenv", W.CUSTOM: "wt_st_custom"}


def _mb(n: int) -> str:
    if not n:
        return "—"
    return f"{n / 1e9:.2f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB"


class WeightsWindow(tk.Toplevel):
    def __init__(self, master, app=None, runner: W.WeightsRunner | None = None, env_ok=None) -> None:
        super().__init__(master)
        self.app = app
        self.title(t("wt_title"))
        self.transient(master.winfo_toplevel())
        self.geometry("900x620")
        self.minsize(620, 420)
        self.runner = runner or W.WeightsRunner()
        self._env_ok_fn = env_ok
        self._env_cache: dict[str, bool] = {}
        self.models = [m for m in MODELS if m.family != "Custom"]
        self.group = tk.StringVar(value="all")
        self.status_var = tk.StringVar(value="")
        self.summary_var = tk.StringVar(value="")
        self.detail_var = tk.StringVar(value="")
        self._current: str | None = None
        self._build()
        self.refresh()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(150, self._poll)
        try:
            from ui import theme
            theme.follow(self)
        except Exception:
            pass

    # ------------------------------------------------------------------------------------------------ layout
    def _build(self) -> None:
        from ui.widgets import FlowFrame
        frm = ttk.Frame(self, padding=10)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(2, weight=1)
        intro = ttk.Label(frm, text=t("wt_intro"), justify="left")
        intro.grid(row=0, column=0, sticky="ew")
        frm.bind("<Configure>", lambda e: intro.configure(wraplength=max(300, e.width - 34)), add="+")
        top = ttk.Frame(frm)
        top.grid(row=1, column=0, sticky="ew", pady=(8, 4))
        ttk.Label(top, text=t("wt_group")).pack(side="left")
        cb = ttk.Combobox(top, state="readonly", width=12, values=[t("wt_all") if g == "all" else g for g in GROUPS])
        cb.current(0)
        cb.bind("<<ComboboxSelected>>", lambda _e: (self.group.set(GROUPS[cb.current()]), self.refresh()))
        cb.pack(side="left", padx=6)
        ttk.Label(top, textvariable=self.summary_var, style="Muted.TLabel").pack(side="left", padx=10)

        box = ttk.Frame(frm)
        box.grid(row=2, column=0, sticky="nsew")
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        cols = ("model", "env", "status", "size", "checked")
        self.tree = ttk.Treeview(box, columns=cols, show="headings", selectmode="extended", height=12)
        for c, w, st in (("model", 250, True), ("env", 80, False), ("status", 230, True), ("size", 80, False),
                         ("checked", 120, False)):
            self.tree.heading(c, text=t("wt_col_" + c))
            self.tree.column(c, width=w, minwidth=60, stretch=st, anchor="e" if c == "size" else "w")
        fit_table(self.tree)
        ys = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._show_detail())
        self._color_tags()
        self.detail = ttk.Label(frm, textvariable=self.detail_var, style="Muted.TLabel", justify="left")
        self.detail.grid(row=3, column=0, sticky="ew", pady=(4, 4))
        frm.bind("<Configure>", lambda e: self.detail.configure(wraplength=max(300, e.width - 34)), add="+")

        btns = FlowFrame(frm, gap=4)
        btns.grid(row=4, column=0, sticky="ew")
        self.b_sel = btns.add(ttk.Button(btns, text=t("wt_download_sel"), command=lambda: self.download(self.selected()), style="Accent.TButton"))
        self.b_missing = btns.add(ttk.Button(btns, text=t("wt_download_missing"), command=lambda: self.download(self.missing())))
        self.b_check = btns.add(ttk.Button(btns, text=t("wt_check_sel"), command=lambda: self.check(self.selected())))
        self.b_stop = btns.add(ttk.Button(btns, text=t("wt_stop"), command=self.stop, state="disabled"))
        btns.add(ttk.Button(btns, text=t("wt_close"), command=self.close), push=True)
        self.bar = ttk.Progressbar(frm, mode="determinate", maximum=100)
        self.bar.grid(row=5, column=0, sticky="ew", pady=(8, 2))
        self.status_lbl = ttk.Label(frm, textvariable=self.status_var, justify="left")
        self.status_lbl.grid(row=6, column=0, sticky="ew")
        frm.bind("<Configure>", lambda e: self.status_lbl.configure(wraplength=max(300, e.width - 34)), add="+")

    def _color_tags(self) -> None:
        from ui import theme
        pal = theme.palette()
        for st, key in ((W.READY, "ok"), (W.NEEDS_DOWNLOAD, "err"), (W.CHANGED, "warn"), (W.NO_ENV, "muted")):
            self.tree.tag_configure(st, foreground=pal.get(key, pal["ink"]))

    # ------------------------------------------------------------------------------------------------ data
    def env_ok(self, model) -> bool:
        if self._env_ok_fn is not None:
            return bool(self._env_ok_fn(model))
        if model.env not in self._env_cache:
            try:
                from core.env_registry import resolve_env_python
                self._env_cache[model.env] = resolve_env_python(model.env).exists()
            except Exception:
                self._env_cache[model.env] = False
        return self._env_cache[model.env]

    def shown(self):
        g = self.group.get()
        return [m for m in self.models if g == "all" or m.env == g]

    def refresh(self) -> None:
        self._color_tags()
        ledger = W.load_ledger()
        sel = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        for m in self.shown():
            st = W.status(m, self.env_ok(m), ledger)
            entry = ledger.get(m.key) or {}
            self.rows[m.key] = (m, st, entry)
            self.tree.insert("", "end", iid=m.key, tags=(st,), values=(
                m.name, m.env, t(STATUS_KEY[st]), _mb(W.files_size(entry)), entry.get("checked", "—")))
        for k in sel:
            if self.tree.exists(k):
                self.tree.selection_add(k)
        all_rows = [(m, W.status(m, self.env_ok(m), ledger)) for m in self.models]
        ready = [m for m, st in all_rows if st == W.READY]
        size = sum(W.files_size(ledger.get(m.key) or {}) for m in ready)
        self.summary_var.set(t("wt_summary").format(n=len(ready), total=len(all_rows), size=_mb(size)))
        self._show_detail()

    def _show_detail(self) -> None:
        sel = self.tree.selection()
        if not sel or sel[0] not in self.rows:
            self.detail_var.set(t("wt_hint"))
            return
        m, st, entry = self.rows[sel[0]]
        files = ", ".join(str(f.get("path")) for f in entry.get("files") or []) or "—"
        extra = (" " + t("wt_error").format(e=entry.get("error"))) if entry.get("error") and st != W.READY else ""
        tested = t("wt_offline_tested") if st == W.READY and entry.get("mode") == "check" else ""
        self.detail_var.set(t("wt_detail").format(name=m.name, env=m.env, st=t(STATUS_KEY[st]), files=files) + tested + extra)

    def selected(self):
        return [self.rows[k][0] for k in self.tree.selection() if k in self.rows]

    def missing(self):
        return [m for m, st, _e in self.rows.values() if st in (W.UNKNOWN, W.NEEDS_DOWNLOAD, W.CHANGED)]

    # ------------------------------------------------------------------------------------------------ actions
    def _usable(self, models):
        """Models whose environment is installed and whose licence is accepted (asked here, as before a job)."""
        out = []
        for m in models:
            if not self.env_ok(m):
                continue
            if self.app is not None and hasattr(self.app, "_confirm_license"):
                if not self.app._confirm_license(m.family, m.variant):
                    continue
            out.append(m)
        return out

    def download(self, models) -> bool:
        return self._start(models, "download")

    def check(self, models) -> bool:
        return self._start(models, "check")

    def _start(self, models, mode: str) -> bool:
        if self.runner.running():
            return False
        models = self._usable(models)
        if not models:
            self.status_var.set(t("wt_nothing"))
            return False
        self._mode, self._todo, self._n_done = mode, [m.key for m in models], 0
        self._results: dict[str, dict] = {}
        self.runner.start(models, mode)
        for b in (self.b_sel, self.b_missing, self.b_check):
            b.configure(state="disabled")
        self.b_stop.configure(state="normal")
        self.bar.configure(mode="determinate", value=0)
        return True

    def stop(self) -> None:
        self.runner.cancel()
        self.status_var.set(t("wt_stopping"))

    def close(self) -> None:
        if self.runner.running():
            if not messagebox.askyesno(t("wt_title"), t("wt_close_running"), parent=self, default="no"):
                return
            self.runner.cancel()
        self.destroy()

    def _poll(self) -> None:
        if not self.winfo_exists():
            return
        try:
            while True:
                msg = self.runner.q.get_nowait()
                kind = msg[0]
                if kind == "start":
                    self._current = msg[1]
                    name = self.rows[msg[1]][0].name if msg[1] in self.rows else msg[1]
                    self.status_var.set(t("wt_working_" + self._mode).format(
                        name=name, i=self._n_done + 1, n=len(self._todo)))
                    self.bar.configure(value=100 * self._n_done / max(1, len(self._todo)))
                elif kind == "progress":
                    _k, done, total = msg[1:]
                    name = self.rows[_k][0].name if _k in self.rows else _k
                    part = (done / total) if total else 0.0
                    self.bar.configure(value=100 * (self._n_done + min(1.0, part)) / max(1, len(self._todo)))
                    self.status_var.set(t("wt_downloading").format(
                        name=name, done=f"{done / 1e6:.1f}", total=(f" / {total / 1e6:.1f}" if total else ""),
                        i=self._n_done + 1, n=len(self._todo)))
                elif kind == "done":
                    self._n_done += 1
                    self._results[msg[1]] = msg[2]
                    self.refresh()
                elif kind == "all_done":
                    self._finish()
        except Exception:
            pass
        self.after(200, self._poll)

    def _finish(self) -> None:
        res = self._results
        ok = sum(1 for r in res.values() if r.get("ok"))
        need = sum(1 for r in res.values() if r.get("needs_network"))
        failed = [k for k, r in res.items() if not r.get("ok") and not r.get("needs_network") and not r.get("cancelled")]
        got = sum(int(r.get("downloaded_bytes") or 0) for r in res.values())
        if any(r.get("cancelled") for r in res.values()) or len(res) < len(self._todo):
            text = t("wt_done_stopped").format(ok=ok, n=len(self._todo))
        elif self._mode == "check":
            text = t("wt_done_check").format(ok=ok, need=need, failed=len(failed))
        else:
            text = t("wt_done_download").format(ok=ok, n=len(self._todo), size=_mb(got), failed=len(failed))
        if failed:
            names = ", ".join(self.rows[k][0].name if k in self.rows else k for k in failed[:4])
            text += " " + t("wt_failed_names").format(names=names)
        self.status_var.set(text)
        self.bar.configure(value=100 if ok else 0)
        for b in (self.b_sel, self.b_missing, self.b_check):
            b.configure(state="normal")
        self.b_stop.configure(state="disabled")
        self._current = None
        self.refresh()
