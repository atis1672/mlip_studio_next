"""Model catalogue and compatibility table (option 2A: two separate windows)."""
from __future__ import annotations

import os
import tkinter as tk
import webbrowser
from tkinter import filedialog, ttk

from core.models.model_catalog import LICENSES, ModelLicenseHub
from core.models.model_registry import CUSTOM_TYPES, GROUP_LABELS, GROUP_PACKAGES, GROUPS, MODELS, get_model, models_in_group
from core.workflow.calc_catalog import CALCS, CATEGORIES
from core.workflow.capability import capability
from services.i18n import i18n
from services.i18n.i18n import t
from ui.workbench.setup_window import force_text, model_name, outputs_text
from ui.workbench.ui_kit import C, FONT, apply_style, badge, button, card, label, status_colors, status_text, window_header
from ui.textsize import fit_table, fnt

MATRIX_GROUPS = [
    ("mx_mace_mp", lambda m: m.family == "MACE_MP"),
    ("mx_mace_off", lambda m: m.family == "MACE_OFF23"),
    ("mx_mace_polar", lambda m: m.family == "MACE_POLAR"),
    ("mx_mace_omol", lambda m: m.family in ("MACE_OMOL", "MACE_ANICC")),
    ("mx_mace_mdp", lambda m: m.family == "MACE_MDP"),
    ("mx_sevenn", lambda m: m.group == "sevenn"),
    ("mx_orb_cons", lambda m: m.group == "orb" and not m.direct),
    ("mx_orb_direct", lambda m: m.group == "orb" and m.direct),
    ("mx_mattersim", lambda m: m.group == "mattersim"),
    ("mx_chgnet", lambda m: m.group == "chgnet"),
]


class _Base(tk.Toplevel):
    def __init__(self, panel, geometry: str) -> None:
        super().__init__(panel.winfo_toplevel())
        self.panel = panel
        apply_style(self)
        self.configure(bg=C["bg"])
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = (int(x) for x in geometry.split("x"))
        self.geometry(f"{min(w, sw - 60)}x{min(h, sh - 100)}+40+40")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.close())
        i18n.add_listener(self._on_language)

    def close(self) -> None:
        i18n.remove_listener(self._on_language)
        self.destroy()

    def _on_language(self, _lang: str) -> None:
        try:
            for ch in self.winfo_children():
                ch.destroy()
            self._build()
        except tk.TclError:
            pass

    def _build(self) -> None:  # pragma: no cover - overridden
        raise NotImplementedError


class CatalogWindow(_Base):
    def __init__(self, panel) -> None:
        super().__init__(panel, "1360x860")
        self.hub = ModelLicenseHub()
        self._build()

    def _build(self) -> None:
        self.title(t("cat_title"))
        window_header(self, t("cat_title"), t("cat_sub", n=len(MODELS))).pack(fill="x")
        flt = tk.Frame(self, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
        flt.pack(fill="x", padx=10, pady=(10, 6))
        inner = tk.Frame(flt, bg=C["card"])
        inner.pack(fill="x", padx=10, pady=8)
        self.q = tk.StringVar()
        label(inner, t("cat_search"), 8, color=C["muted"]).grid(row=0, column=0, sticky="w")
        tk.Entry(inner, textvariable=self.q, width=18, font=fnt(FONT, 9), relief="solid", bd=1).grid(row=1, column=0, padx=(0, 12), sticky="w")
        self.q.trace_add("write", lambda *_a: self._fill())
        self.filters = {}
        specs = (
            ("family", t("cat_f_family"), [("all", t("cat_all"))] + [(g, t("grp_custom") if g == "custom" else GROUP_LABELS[g]) for g in GROUPS]),
            ("license", t("cat_f_license"), [("all", t("cat_all")), ("free", t("cat_lic_free")), ("asl", t("cat_lic_asl"))]),
            ("force", t("cat_f_force"), [("all", t("cat_all")), ("cons", t("force_conservative")), ("direct", t("force_direct"))]),
            ("kind", t("cat_f_kind"), [("all", t("cat_all")), ("materials", t("cat_kind_materials")), ("molecules", t("cat_kind_molecules"))]),
        )
        for i, (key, title, opts) in enumerate(specs):
            label(inner, title, 8, color=C["muted"]).grid(row=0, column=i + 1, sticky="w")
            var = tk.StringVar(value=opts[0][1])
            cb = ttk.Combobox(inner, textvariable=var, values=[o[1] for o in opts], state="readonly", width=14)
            cb.grid(row=1, column=i + 1, padx=(0, 12), sticky="w")
            cb.bind("<<ComboboxSelected>>", lambda _e: self._fill())
            self.filters[key] = (var, opts)
        self.count = label(inner, "", 9, color=C["muted"])
        self.count.grid(row=2, column=0, columnspan=6, sticky="w", pady=(4, 0))     # own line: never pushed out

        bottom = tk.Frame(self, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
        bottom.pack(side="bottom", fill="x", padx=10, pady=8)
        label(bottom, t("cat_add_custom"), 9, bg=C["card"]).pack(side="left", padx=(10, 6), pady=8)
        labels = {k: v[0] for k, v in CUSTOM_TYPES.items()}
        self.ctype = tk.StringVar(value=labels["mace"])
        ttk.Combobox(bottom, textvariable=self.ctype, values=list(labels.values()), state="readonly", width=16).pack(side="left")
        self.cpath = tk.StringVar()
        from ui.widgets import PathEntry
        PathEntry(bottom, textvariable=self.cpath, width=26).pack(side="left", padx=6)     # middle "…" + full path in a tooltip

        def _browse() -> None:
            path = filedialog.askopenfilename(parent=self, filetypes=[("Model", "*.model *.pth *.pt *.ckpt"), ("All", "*.*")])
            if path:
                self.cpath.set(path)

        button(bottom, t("ui_browse"), _browse, small=True).pack(side="left")

        def _add() -> None:
            key = next((k for k, v in labels.items() if v == self.ctype.get()), "mace")
            self.panel.model_opts["custom_type"] = key
            self.panel.model_opts["custom_path"] = self.cpath.get().strip()
            self.panel.select_model("Custom:file")
            self.feedback.configure(text=t("cat_custom_added"))

        button(bottom, t("cat_add"), _add, small=True).pack(side="left", padx=6)
        self.feedback = label(bottom, "", 9, color=C["good_fg"], bg=C["card"])
        self.feedback.pack(side="left", padx=6)

        mid = tk.Frame(self, bg=C["bg"])
        mid.pack(fill="both", expand=True, padx=10)
        mid.columnconfigure(0, weight=1)
        mid.rowconfigure(0, weight=1)
        cols = ("data", "level", "force", "out", "lic", "pkg")
        self.tree = ttk.Treeview(mid, columns=cols, show="tree headings", style="Kit.Treeview", selectmode="browse")
        heads = {"data": t("ui_col_data").split(" ·")[0], "level": t("cat_col_level"), "force": t("ui_col_force"),
                 "out": t("cat_col_outputs"), "lic": t("ui_col_license"), "pkg": t("cat_col_package")}
        self.tree.heading("#0", text=t("ui_col_model"))
        self.tree.column("#0", width=250)
        for c, w in zip(cols, (140, 105, 85, 200, 80, 125)):
            self.tree.heading(c, text=heads[c])
            self.tree.column(c, width=w)
        fit_table(self.tree)
        self.tree.tag_configure("asl", foreground=C["warn_fg"])
        self.tree.tag_configure("grp", font=fnt(FONT, 9, "bold"))
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._detail())
        self.tree.bind("<Double-1>", lambda _e: self._choose())
        self.det = tk.Frame(mid, bg=C["bg"], width=340)
        self.det.grid(row=0, column=2, sticky="nsew", padx=(10, 0))
        self._fill()
        if self.tree.exists(self.panel.model_key):
            self.tree.selection_set(self.panel.model_key)
            self.tree.see(self.panel.model_key)

    def _value(self, key: str) -> str:
        var, opts = self.filters[key]
        return next((k for k, v in opts if v == var.get()), "all")

    def _match(self, m) -> bool:
        q = self.q.get().strip().lower()
        if q and q not in " ".join((m.name, m.variant, m.dataset, m.level, m.scope_tr, m.scope_en)).lower():
            return False
        fam, lic, force, kind = self._value("family"), self._value("license"), self._value("force"), self._value("kind")
        if fam != "all" and m.group != fam:
            return False
        if lic == "asl" and m.license != "ASL":
            return False
        if lic == "free" and m.license in ("ASL", "Custom"):
            return False
        if force == "cons" and (m.direct or m.custom):
            return False
        if force == "direct" and not m.direct:
            return False
        molecular_capable = m.molecular or "omni" in m.variant
        if kind == "molecules" and not molecular_capable:
            return False
        if kind == "materials" and m.molecular:
            return False
        return True

    def _fill(self) -> None:
        self.tree.delete(*self.tree.get_children())
        n = 0
        for g in GROUPS:
            ms = [m for m in models_in_group(g) if self._match(m)]
            if not ms:
                continue
            gid = self.tree.insert("", "end", iid=f"grp:{g}", text=f"{t('grp_custom') if g == 'custom' else GROUP_LABELS[g]}  ({len(ms)})",
                                   open=True, tags=("grp",))
            for m in ms:
                self.tree.insert(gid, "end", iid=m.key, text=model_name(m),
                                 values=(m.dataset, m.level, force_text(m), outputs_text(m),
                                         {"ASL": "ASL", "Custom": "—"}.get(m.license, m.license), GROUP_PACKAGES[g]),
                                 tags=("asl",) if m.license == "ASL" else ())
                n += 1
        self.count.configure(text=t("cat_count", n=n))

    def _selected(self):
        sel = self.tree.selection()
        return get_model(sel[0]) if sel else None

    def _detail(self) -> None:
        for ch in self.det.winfo_children():
            ch.destroy()
        m = self._selected()
        if m is None:
            return
        lang = i18n.get_language()
        o, b = card(self.det, t("cat_detail"))
        o.pack(fill="both", expand=True)
        label(b, model_name(m), 12, True, wrap=300).pack(fill="x")
        lic = LICENSES.get(m.license)
        if m.license == "ASL":
            txt, bg, fg = t("lic_asl_short"), C["warn_bg"], C["warn_fg"]
        elif m.license == "Custom":
            txt, bg, fg = t("lic_custom_short"), C["no_bg"], C["no_fg"]
        else:
            txt, bg, fg = f"{m.license} · {t('lic_free_short')}", C["good_bg"], C["good_fg"]
        tk.Label(b, text=txt, bg=bg, fg=fg, font=fnt(FONT, 8, "bold"), padx=6, pady=2, wraplength=300).pack(anchor="w", pady=(4, 8))
        state = "—"
        if lic is not None and lic.requires_acceptance:
            state = t("cat_lic_accepted") if self.hub.is_accepted(lic.key) else t("cat_lic_not_accepted")
        elif lic is not None:
            state = t("cat_lic_no_need")
        rows = ((t("ui_col_data").split(" ·")[0], m.dataset), (t("cat_col_level"), m.level), (t("sw_scope"), m.scope(lang)),
                (t("ui_col_force"), force_text(m)), (t("cat_col_outputs"), outputs_text(m)), (t("cat_col_package"), GROUP_PACKAGES[m.group]),
                (t("cat_lic_state"), state))
        for k, v in rows:
            r = tk.Frame(b, bg=C["card"])
            r.pack(fill="x", pady=1)
            tk.Label(r, text=k, width=14, anchor="w", font=fnt(FONT, 8), fg=C["muted"], bg=C["card"]).pack(side="left")
            tk.Label(r, text=v, anchor="w", font=fnt(FONT, 8), fg=C["text"], bg=C["card"], wraplength=190, justify="left").pack(side="left")
        note = m.notes_tr if lang == "tr" else m.notes_en
        if note:
            label(b, note, 8, color=C["muted"], wrap=300).pack(fill="x", pady=(6, 0))
        counts = {"ok": 0, "warn": 0, "no": 0}
        for c in CALCS:
            counts[capability(c.id, m, self.panel.kind).status] += 1
        label(b, t("cat_counts", ok=counts["ok"], warn=counts["warn"], no=counts["no"], kind=t(f"kind_{self.panel.kind}")), 8,
              color=C["muted"], wrap=300).pack(fill="x", pady=(8, 4))
        button(b, t("cat_choose"), self._choose, primary=True, small=True).pack(fill="x", pady=(6, 4))
        if lic is not None and lic.url:
            button(b, t("cat_open_license"), lambda: webbrowser.open(lic.url), small=True).pack(fill="x")
        self.det_msg = label(b, "", 9, color=C["good_fg"])
        self.det_msg.pack(fill="x", pady=(6, 0))

    def _choose(self) -> None:
        m = self._selected()
        if m is None:
            return
        self.panel.select_model(m.key)
        try:
            self.det_msg.configure(text=t("cat_chosen", name=model_name(m)))
        except (tk.TclError, AttributeError):
            pass


class MatrixWindow(_Base):
    def __init__(self, panel) -> None:
        super().__init__(panel, "1400x880")
        self.kind = panel.kind
        self.expanded: set[str] = set()
        self._build()

    def _columns(self) -> list[tuple[str, list, str, str]]:
        """(full name, models, group key, header text) for every column."""
        cols = []
        for key, pred in MATRIX_GROUPS:
            members = [m for m in MODELS if pred(m)]
            if key in self.expanded and len(members) > 1:
                names = [m.name for m in members]
                pre = os.path.commonprefix(names)
                cut = max(pre.rfind("-"), pre.rfind(" "))
                pre = pre[:cut + 1] if cut >= 0 else ""
                for i, m in enumerate(members):
                    short = m.name[len(pre):] or m.name
                    head = (t(key) + " ▾\n" if i == 0 else "\n") + short
                    cols.append((m.name, [m], key, head))
            else:
                txt = t(key)
                cols.append((txt, members, key, (txt.replace(" (", "\n(") if len(txt) > 14 else txt) + (" ▸" if len(members) > 1 else "")))
        return cols

    def _build(self) -> None:
        self.title(t("mx_title"))
        window_header(self, t("mx_title"), t("mx_sub")).pack(fill="x")
        top = tk.Frame(self, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
        top.pack(fill="x", padx=10, pady=(10, 6))
        inner = tk.Frame(top, bg=C["card"])
        inner.pack(fill="x", padx=10, pady=8)
        label(inner, t("ui_structure_kind") + ":", 9).pack(side="left")
        for k in ("bulk", "slab", "molecule"):
            on = k == self.kind
            b = tk.Label(inner, text=t(f"kind_{k}"), bg=C["sel"] if on else C["card"], fg=C["text"], font=fnt(FONT, 9, "bold" if on else "normal"),
                         highlightbackground=C["sel_line"] if on else C["line"], highlightthickness=1, padx=10, pady=2, cursor="hand2")
            b.pack(side="left", padx=3)
            b.bind("<Button-1>", lambda _e, kk=k: self._set_kind(kk))
        for s in ("ok", "warn", "no", "part"):
            badge(inner, s).pack(side="left", padx=(10 if s == "ok" else 2, 0))
        label(inner, t("mx_hint"), 8, color=C["muted"]).pack(side="right")
        self.status = label(self, "", 9, color=C["text"], bg=C["bg"])
        self.status.pack(side="bottom", fill="x", padx=12, pady=(0, 8))
        holder = tk.Frame(self, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
        holder.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        cv = tk.Canvas(holder, bg=C["card"], highlightthickness=0)
        vs = ttk.Scrollbar(holder, orient="vertical", command=cv.yview)
        hs = ttk.Scrollbar(holder, orient="horizontal", command=cv.xview)
        cv.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        cv.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        g = tk.Frame(cv, bg=C["card"])
        cv.create_window((10, 8), window=g, anchor="nw")
        g.bind("<Configure>", lambda _e: cv.configure(scrollregion=cv.bbox("all")))
        cols = self._columns()
        tk.Label(g, text=t("ui_wf_col_calc"), font=fnt(FONT, 9, "bold"), fg=C["text"], bg=C["card"], anchor="w").grid(row=0, column=0, sticky="w")
        for j, (name, members, key, head) in enumerate(cols):
            h = tk.Label(g, text=head, font=fnt(FONT, 8, "bold"), bg=C["card"], fg=C["blue"], justify="center", cursor="hand2")
            h.grid(row=0, column=j + 1, padx=2, pady=(0, 4), sticky="s")
            h.bind("<Button-1>", lambda _e, kk=key: self._toggle(kk))
        r = 1
        for cat in CATEGORIES:
            tk.Label(g, text=t(f"cat_{cat}"), font=fnt(FONT, 8, "bold"), bg=C["bg"], fg=C["muted"], anchor="w").grid(
                row=r, column=0, columnspan=len(cols) + 1, sticky="ew", pady=(3, 1))
            r += 1
            for calc in [c for c in CALCS if c.category == cat]:
                tk.Label(g, text=t(f"calc_{calc.id}"), font=fnt(FONT, 9), fg=C["text"], bg=C["card"], anchor="w").grid(row=r, column=0, sticky="w", padx=(4, 10))
                for j, (name, members, key, _head) in enumerate(cols):
                    caps = [capability(calc.id, m, self.kind) for m in members]
                    sts = {c.status for c in caps}
                    st = sts.pop() if len(sts) == 1 else "part"
                    bg, fg = status_colors(st)
                    cell = tk.Label(g, text=status_text(st), bg=bg, fg=fg, font=fnt(FONT, 8, "bold"), width=9, cursor="hand2")
                    cell.grid(row=r, column=j + 1, padx=2, pady=1)
                    reason = t(caps[0].key, **caps[0].kw) if len({c.key for c in caps}) == 1 else t("mx_mixed")
                    cell.bind("<Enter>", lambda _e, n=name, c=calc.id, rs=reason: self.status.configure(text=f"{n} · {t('calc_' + c)}: {rs}"))
                    cell.bind("<Button-1>", lambda _e, ms=members, c=calc.id: self._pick(ms, c))
                r += 1

    def _set_kind(self, kind: str) -> None:
        self.kind = kind
        for ch in self.winfo_children():
            ch.destroy()
        self._build()

    def _toggle(self, key: str) -> None:
        if key in self.expanded:
            self.expanded.remove(key)
        else:
            self.expanded.add(key)
        for ch in self.winfo_children():
            ch.destroy()
        self._build()

    def _pick(self, members, cid: str) -> None:
        best = next((m for m in members if capability(cid, m, self.kind).status == "ok"), members[0])
        self.panel.select_model(best.key)
        if capability(cid, best, self.panel.kind).status != "no" and cid not in self.panel.selected:
            self.panel.selected.append(cid)
        self.panel.set_focus(cid)
        self.status.configure(text=t("mx_picked", model=best.name, calc=t(f"calc_{cid}")))
