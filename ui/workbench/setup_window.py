"""Compute setup window (option 1A): model family and models · calculations · selected
model, workflow and Start, in three columns."""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core.models.model_registry import CUSTOM_TYPES, GROUP_LABELS, GROUP_PACKAGES, GROUPS, MH_HEADS, models_in_group
from core.workflow.calc_catalog import CALC_BY_ID, CALCS, CATEGORIES, PRESETS
from services.i18n import i18n
from services.i18n.i18n import t
from ui.edit_actions import EditStrip, HistoryProvider, provide
from ui.workbench.ui_kit import (C, FONT, Flow, Scroll, apply_style, autowrap, badge, bind_click, button, calc_tile, card,
                                 label, window_header, entry, tick)
from ui import icons, tips
from ui.textsize import fnt, px


def force_text(m) -> str:
    return "—" if m.custom else (t("force_direct") if m.direct else t("force_conservative"))


def outputs_text(m) -> str:
    out = []
    if m.energy:
        out += ["E", "F"] + (["σ"] if m.stress else [])
    if m.magmom:
        out.append(t("calc_mag").lower())
    if m.dipole:
        out.append(t("out_dipole"))
    if m.fukui:
        out.append("Fukui")
    if m.polarizability:
        out.append(t("out_polarizability"))
    if m.confidence:
        out.append(t("calc_unc").lower())
    if m.committee:
        out.append(t("out_committee"))
    return ", ".join(out)


def model_name(m) -> str:
    return t("grp_custom") if m.custom else m.name


class SetupWindow(tk.Toplevel):
    def __init__(self, panel) -> None:
        super().__init__(panel.winfo_toplevel())
        self.panel = panel
        apply_style(self)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(1600, sw - 40)}x{min(940, sh - 80)}+20+20")
        self.minsize(860, 560)
        self.configure(bg=C["bg"])
        self._last_group = None
        self._last_model = None
        self._opt_vars = {}
        panel.add_listener(self._on_change)
        i18n.add_listener(self._on_language)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.close())
        self._build()
        provide(self, HistoryProvider(panel.history, panel.choice_name))

    def close(self) -> None:
        self.panel.remove_listener(self._on_change)
        i18n.remove_listener(self._on_language)
        self.destroy()

    def _on_language(self, _lang: str) -> None:
        try:
            self._build()
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ layout
    def _build(self) -> None:
        for ch in self.winfo_children():
            ch.destroy()
        self._last_group = self._last_model = None
        self.title(t("sw_title"))
        self.header = window_header(self, t("sw_title"), "")
        self.header.pack(fill="x")
        self.header_info = tk.Label(self.header, text="", font=fnt(FONT, 9), bg=C["card"], fg=C["muted"])
        self.header_info.pack(side="left", padx=4)
        button(self.header, t("sw_close"), self.close, small=True).pack(side="right", padx=10)
        self.edit_strip = EditStrip(self.header, ground="surface")
        self.edit_strip.pack(side="right", padx=(10, 6))

        wrap = tk.Frame(self, bg=C["bg"])
        wrap.pack(fill="both", expand=True)
        wrap.columnconfigure(0, weight=45, uniform="c")      # the model table needs room for "Training data · level"
        wrap.columnconfigure(1, weight=50, uniform="c")
        wrap.columnconfigure(2, weight=30, uniform="c")
        wrap.rowconfigure(0, weight=1)

        # left: family + model
        left = tk.Frame(wrap, bg=C["bg"])
        left.grid(row=0, column=0, sticky="nsew", padx=(10, 5), pady=10)
        o, b = card(left, t("ui_model_family"))
        o.pack(fill="x")
        self.family_box = tk.Frame(b, bg=C["card"])
        self.family_box.pack(fill="x")
        o, b = card(left, t("ui_model"))
        o.pack(fill="both", expand=True, pady=(8, 0))
        self.models_hint = label(b, "", 8, color=C["muted"])
        self.models_hint.pack(fill="x")
        tf = tk.Frame(b, bg=C["card"])
        tf.pack(fill="both", expand=True, pady=(4, 6))
        tf.columnconfigure(0, weight=1)
        tf.rowconfigure(0, weight=1)
        cols = ("data", "force", "lic")
        self.tree = ttk.Treeview(tf, columns=cols, show="tree headings", selectmode="browse", style="Kit.Treeview", height=6)
        self.tree.heading("#0", text=t("ui_col_model"), anchor="w")
        self.tree.heading("data", text=t("ui_col_data"), anchor="w")
        self.tree.heading("force", text=t("ui_col_force"), anchor="w")
        self.tree.heading("lic", text=t("ui_col_license"), anchor="w")
        self.tree.column("#0", width=150, minwidth=40, stretch=False)
        self.tree.column("data", width=178, minwidth=40, stretch=False)
        self.tree.column("force", width=92, minwidth=60, stretch=False)
        self.tree.column("lic", width=46, minwidth=40, stretch=False)
        self.tree.tag_configure("asl", foreground=C["warn_fg"])
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        vsb.grid(row=0, column=1, sticky="ns")
        self._hsb = ttk.Scrollbar(tf, orient="horizontal", command=self.tree.xview)     # only for a large text
        self._hsb.grid(row=1, column=0, sticky="ew")
        self._hsb.grid_remove()
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=self._hsb.set)
        self.tree.bind("<Configure>", lambda _e: self._fit_models(), add="+")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._on_tree_select())
        opts = tk.Frame(b, bg=C["card"])
        opts.pack(fill="x", side="bottom", before=tf)          # bottom-anchored: a short window shrinks the table, not these
        self.device_var = tk.StringVar(value=self.panel.device)
        self.precision_var = tk.StringVar(value=self.panel.precision)
        self.d3_var = tk.StringVar(value=self.panel.d3)
        for col, (txt, var, vals, w, attr) in enumerate(((t("ui_device"), self.device_var, ["cpu", "cuda"], 6, "device"),
                                                         (t("ui_precision"), self.precision_var, ["float64", "float32"], 8, "precision"),
                                                         (t("ui_d3"), self.d3_var, ["none", "bj", "zero"], 14, "d3"))):
            label(opts, txt, 8, color=C["muted"]).grid(row=0, column=col, sticky="w", padx=(0, 10))
            cb = ttk.Combobox(opts, textvariable=var, values=vals, state="readonly", width=w)
            cb.grid(row=1, column=col, sticky="w", padx=(0, 10))
            var.trace_add("write", lambda *_a, v=var, a=attr: self.panel.change(a, v.get()) if v.get() in ("cpu", "cuda", "float64", "float32", "none", "bj", "zero") else None)
            if attr == "d3":
                self.d3_cb = cb
        self.extra_box = tk.Frame(b, bg=C["card"])
        self.extra_box.pack(fill="x", pady=(6, 0), side="bottom", before=opts)

        # centre: calculations
        center = tk.Frame(wrap, bg=C["bg"])
        center.grid(row=0, column=1, sticky="nsew", padx=5, pady=10)
        center.rowconfigure(0, weight=1)
        center.columnconfigure(0, weight=1)
        sc = Scroll(center)
        sc.grid(row=0, column=0, sticky="nsew")
        o, b = card(sc.inner, t("ui_calcs"))
        o.pack(fill="x")
        line = Flow(b, gap=10, pad=0, bg=C["card"])                # the meaning of the marks goes below the list where there is no room beside it
        line.pack(fill="x")
        top, marks = tk.Frame(line, bg=C["card"]), tk.Frame(line, bg=C["card"])
        label(top, t("ui_structure_kind") + ":", 9).pack(side="left")
        self.kind_var = tk.StringVar()
        self.kind_cb = ttk.Combobox(top, textvariable=self.kind_var, state="readonly", width=21)
        self.kind_cb.pack(side="left", padx=(4, 0))
        self.kind_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_kind())
        for s in ("ok", "warn", "no"):
            badge(marks, s).pack(side="left", padx=2)
        line.add(top)
        line.add(marks)
        autowrap(label(b, t("ui_calcs_hint"), 8, color=C["muted"], wrap=520)).pack(fill="x", pady=(6, 2))
        pr = tk.Frame(b, bg=C["card"])
        pr.pack(fill="x", pady=(2, 6))
        label(pr, t("ui_presets"), 8, color=C["muted"]).grid(row=0, column=0, columnspan=2, sticky="w", pady=(2, 1))
        items = [(t(k), (lambda k=k: self.panel.apply_preset(k))) for k in PRESETS]
        for i, (txt, cmd) in enumerate(items):
            button(pr, txt, cmd, small=True).grid(row=1 + i // 2, column=i % 2, sticky="ew", padx=2, pady=1)
        pr.columnconfigure(0, weight=1, uniform="pr")
        pr.columnconfigure(1, weight=1, uniform="pr")
        # not workflows: what acts on the list below, apart from the ready ones, quiet, at its right
        tk.Frame(b, bg=C["line"], height=1).pack(fill="x", pady=(2, 2))
        act = tk.Frame(b, bg=C["card"])
        act.pack(fill="x")
        for key, icon, cmd in (("ui_open_matrix", "table", self.panel.open_matrix), ("ui_clear", "close", self.panel.clear_selection)):
            icons.put(ttk.Button(act, text=t(key), style="Tool.TButton", cursor="hand2", command=cmd), icon).pack(side="right")
        self.grid_box = tk.Frame(b, bg=C["card"])
        self.grid_box.pack(fill="x")
        o, b = card(sc.inner, t("ui_info_title"))
        o.pack(fill="x", pady=(8, 0))
        top = tk.Frame(b, bg=C["card"])
        top.pack(fill="x")
        self.info_name = label(top, t("ui_info_select"), 10, True, wrap=440)
        self.info_name.pack(side="left")
        self.info_badge_box = tk.Frame(top, bg=C["card"])
        self.info_badge_box.pack(side="right")
        self.info_reason = label(b, "", 9, wrap=520)
        self.info_reason.pack(fill="x", pady=(4, 2))
        self.info_about = autowrap(label(b, "", 9, color=C["muted"], wrap=520))      # what the calculation is, where its name is not enough
        self.info_where = label(b, "", 9, color=C["muted"], wrap=520)
        self.info_where.pack(fill="x")
        self.btn_info_settings = button(b, t("sw_settings"), self._focus_settings, small=True)

        # right: selected model, workflow, start
        right = tk.Frame(wrap, bg=C["bg"])
        right.grid(row=0, column=2, sticky="nsew", padx=(5, 10), pady=10)
        startbar = tk.Frame(right, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
        startbar.pack(side="bottom", fill="x", pady=(8, 0))
        inner = tk.Frame(startbar, bg=C["card"])
        inner.pack(fill="x", padx=10, pady=8)
        self.btn_start = button(inner, "", self._start, primary=True)
        self.btn_start.pack(fill="x")
        button(inner, t("ui_queue"), self._queue, small=True).pack(fill="x", pady=(6, 0))
        button(inner, t("mm_button"), self._queue_many, small=True).pack(fill="x", pady=(6, 0))
        rs = Scroll(right)
        rs.pack(fill="both", expand=True)
        self.model_card_box = tk.Frame(rs.inner, bg=C["bg"])
        self.model_card_box.pack(fill="x")
        # closed at first: the program builds the order itself, one line says what it is; a click opens the details
        o, b = card(rs.inner)
        o.pack(fill="x", pady=(8, 0))
        self.wf_open = False
        self.btn_wf = icons.put(ttk.Button(b, text=t("ui_workflow"), style="Fold.Tool.TButton", cursor="hand2", command=self.toggle_workflow), "next")
        self.btn_wf.pack(fill="x", pady=(0, 4))
        self.wf_summary = autowrap(label(b, "", 8, color=C["muted"], wrap=300), margin=6)
        self.wf_summary.pack(fill="x", pady=(0, 6))
        self.wf_body = tk.Frame(b, bg=C["card"])
        self.steps_box = tk.Frame(self.wf_body, bg=C["card"])
        self.steps_box.pack(fill="x")
        self.wf_notes = autowrap(label(b, "", 8, color=C["warn_fg"], wrap=300), margin=6)
        self.wf_notes.pack(fill="x", pady=(6, 0))
        opts = tk.Frame(self.wf_body, bg=C["card"])
        opts.pack(fill="x", pady=(8, 0))
        self.chain_var = tk.BooleanVar(value=self.panel.chain)
        tick(opts, t("ui_chain"), self.chain_var, lambda: self.panel.set_chain(self.chain_var.get()), wrap=px(230)).pack(fill="x")
        r2 = tk.Frame(opts, bg=C["card"])
        r2.pack(fill="x", pady=(4, 0))
        self._struct_labels = {"current": t("ui_structures_current"), "all": t("ui_structures_all")}
        self._fail_labels = {"stop": t("ui_on_fail_stop"), "skip": t("ui_on_fail_skip")}
        label(r2, t("ui_structures"), 8, color=C["muted"]).grid(row=0, column=0, sticky="w")
        self.struct_var = tk.StringVar(value=self._struct_labels[self.panel.structures_mode])
        cb = ttk.Combobox(r2, textvariable=self.struct_var, values=list(self._struct_labels.values()), state="readonly", width=30)
        cb.grid(row=1, column=0, sticky="w")
        cb.bind("<<ComboboxSelected>>", lambda _e: self.panel.change("structures_mode",
                                                               next(k for k, v in self._struct_labels.items() if v == self.struct_var.get())))
        label(r2, t("ui_on_fail"), 8, color=C["muted"]).grid(row=2, column=0, sticky="w", pady=(4, 0))
        self.fail_var = tk.StringVar(value=self._fail_labels[self.panel.on_fail])
        cb = ttk.Combobox(r2, textvariable=self.fail_var, values=list(self._fail_labels.values()), state="readonly", width=30)
        cb.grid(row=3, column=0, sticky="w")
        cb.bind("<<ComboboxSelected>>", lambda _e: self.panel.change("on_fail",
                                                               next(k for k, v in self._fail_labels.items() if v == self.fail_var.get())))
        self._on_change()

    # ---------------------------------------------------------------- refresh
    def _on_change(self) -> None:
        if not self.winfo_exists():
            return
        p = self.panel
        self.header_info.configure(text=f"{p.structure_label()} · {p.kind_label()}")
        if self._last_group != p.group:
            self._fill_family()
            self._fill_models()
            self._last_group = p.group
        if self._last_model != p.model_key:
            if self.tree.exists(p.model_key) and self.tree.selection() != (p.model_key,):
                self.tree.selection_set(p.model_key)
                self.tree.see(p.model_key)
            self._fill_extra_opts()
            self._update_d3()
            self._fill_model_card()
            self._last_model = p.model_key
        self._show_choices()
        labels = self._kind_labels()
        self.kind_cb.configure(values=list(labels.values()))
        self.kind_var.set(labels.get(p.kind_choice, labels["auto"]))
        self._fill_tiles()
        self._fill_info()
        self._fill_steps()

    def _show_choices(self) -> None:
        """The boxes that keep a value of their own show the panel's (after undo, a voice command, ...)."""
        p = self.panel
        for var, value in ((self.device_var, p.device), (self.precision_var, p.precision), (self.chain_var, p.chain),
                           (self.struct_var, self._struct_labels[p.structures_mode]), (self.fail_var, self._fail_labels[p.on_fail])):
            if var.get() != value:
                var.set(value)
        if p.model.d3 == "optional" and self.d3_var.get() != p.d3:
            self._update_d3()
        for key, var in self._opt_vars.items():
            value = p.model_opts.get(key, "")
            if key == "custom_type":
                value = CUSTOM_TYPES.get(value, CUSTOM_TYPES["mace"])[0]
            if var.get() != value:
                var.set(value)

    def _kind_labels(self) -> dict[str, str]:
        p = self.panel
        return {"auto": t("ui_kind_auto", kind=t(f"kind_{p.detected_kind[0]}")), "bulk": t("kind_bulk"),
                "slab": t("kind_slab"), "molecule": t("kind_molecule")}

    def _on_kind(self) -> None:
        labels = self._kind_labels()
        self.panel.set_kind_choice(next((k for k, v in labels.items() if v == self.kind_var.get()), "auto"))

    def _fill_family(self) -> None:
        for ch in self.family_box.winfo_children():
            ch.destroy()
        for i, g in enumerate(GROUPS):
            n = len(models_in_group(g))
            name = t("grp_custom") if g == "custom" else GROUP_LABELS[g]
            on = g == self.panel.group
            chip = tk.Frame(self.family_box, bg=C["sel"] if on else C["card"], highlightbackground=C["sel_line"] if on else C["line"],
                            highlightthickness=1, cursor="hand2")
            chip.grid(row=i // 3, column=i % 3, sticky="ew", padx=3, pady=3)
            tk.Label(chip, text=name, font=fnt(FONT, 9, "bold" if on else "normal"), bg=chip.cget("bg"), fg=C["text"]).pack(anchor="w", padx=8, pady=(4, 0))
            tk.Label(chip, text=t("ui_n_models", n=n) if n != 1 else t("ui_one_model"), font=fnt(FONT, 8), bg=chip.cget("bg"), fg=C["muted"]).pack(anchor="w", padx=8, pady=(0, 4))
            bind_click(chip, lambda gg=g: self.after_idle(lambda: self.panel.set_group(gg)))
        for c in range(3):
            self.family_box.columnconfigure(c, weight=1, uniform="chip")

    def _fit_models(self) -> None:
        """The name of a model is never cut: the training data column gives the room, the others hold their own texts."""
        import tkinter.font as tkfont
        body, head = (tkfont.Font(root=self, font=fnt(FONT, 9)), tkfont.Font(root=self, font=fnt(FONT, 9, "bold")))
        room = self.tree.master.winfo_width() - 20
        rows = self.tree.get_children()
        if room < 100 or not rows:
            return
        need = {c: max([head.measure(self.tree.heading(c, "text")) + px(18)] + [body.measure(str(self.tree.set(r, c))) + 10 for r in rows])
                for c in ("force", "lic")}
        need["#0"] = max(body.measure(self.tree.item(r, "text")) + 26 for r in rows)
        short = need["#0"] + need["lic"] + need["force"] + px(170) > room         # no room: the forces are on the model's card at the right
        if short:
            need.pop("force")
        show = ("data", "lic") if short else ("data", "force", "lic")
        if tuple(self.tree.cget("displaycolumns")) != show:
            self.tree.configure(displaycolumns=show)
        need["data"] = max(head.measure(self.tree.heading("data", "text")) + px(18), px(170), room - sum(need.values()))
        (self._hsb.grid if sum(need.values()) > room + 2 else self._hsb.grid_remove)()
        for c, w in need.items():
            if abs(int(self.tree.column(c, "width")) - w) > 1:
                self.tree.column(c, width=w, minwidth=40)

    def _fill_models(self) -> None:
        self.tree.delete(*self.tree.get_children())
        models = models_in_group(self.panel.group)
        for m in models:
            self.tree.insert("", "end", iid=m.key, text=model_name(m), values=(f"{m.dataset} · {m.level}", force_text(m),
                                                                               {"ASL": "ASL", "Custom": "—"}.get(m.license, m.license)),
                             tags=("asl",) if m.license == "ASL" else ())
        label_g = t("grp_custom") if self.panel.group == "custom" else GROUP_LABELS[self.panel.group]
        self.models_hint.configure(text=t("ui_models_in_family", family=label_g, n=len(models)) + f"  ·  {GROUP_PACKAGES[self.panel.group]}")
        if self.tree.exists(self.panel.model_key):
            self.tree.selection_set(self.panel.model_key)
            self.tree.see(self.panel.model_key)
        self._fit_models()
        self._last_model = None

    def _on_tree_select(self) -> None:
        sel = self.tree.selection()
        if sel and sel[0] != self.panel.model_key:
            self.panel.select_model(sel[0])

    def _update_d3(self) -> None:
        m = self.panel.model
        if m.d3 == "optional":
            self.d3_cb.configure(values=["none", "bj", "zero"], state="readonly")
            self.d3_var.set(self.panel.d3 if self.panel.d3 in ("none", "bj", "zero") else "none")
        elif m.d3 == "builtin":
            self.d3_cb.configure(values=[t("ui_d3_builtin")], state="disabled")
            self.d3_var.set(t("ui_d3_builtin"))
        else:
            self.d3_cb.configure(values=["none"], state="disabled")
            self.d3_var.set("none")

    def _fill_extra_opts(self) -> None:
        for ch in self.extra_box.winfo_children():
            ch.destroy()
        self._opt_vars: dict[str, tk.StringVar] = {}
        p = self.panel
        m = p.model
        col = 0

        def _var(key: str) -> tk.StringVar:
            v = self._opt_vars[key] = tk.StringVar(value=p.model_opts.get(key, ""))
            v.trace_add("write", lambda *_a: p.set_opt(key, v.get()))
            return v

        if m.modals:
            label(self.extra_box, t("ui_modal") + " *", 8, color=C["muted"]).grid(row=0, column=col, sticky="w", padx=(0, 10))
            ttk.Combobox(self.extra_box, textvariable=_var("modal"), values=list(m.modals), state="readonly", width=16).grid(row=1, column=col, sticky="w", padx=(0, 10))
            col += 1
        if m.head:
            if not p.model_opts.get("head"):
                p.model_opts["head"] = MH_HEADS[0]
            label(self.extra_box, t("ui_head") + " *", 8, color=C["muted"]).grid(row=0, column=col, sticky="w", padx=(0, 10))
            ttk.Combobox(self.extra_box, textvariable=_var("head"), values=list(MH_HEADS), width=16).grid(row=1, column=col, sticky="w", padx=(0, 10))
            col += 1
        if m.charge_spin:
            for key, txt in (("charge", t("ui_charge")), ("spin", t("ui_spin"))):
                label(self.extra_box, txt, 8, color=C["muted"]).grid(row=0, column=col, sticky="w", padx=(0, 10))
                entry(self.extra_box, _var(key), 6).grid(row=1, column=col, sticky="w", padx=(0, 10))
                col += 1
        if m.custom:
            labels = {k: v[0] for k, v in CUSTOM_TYPES.items()}
            label(self.extra_box, t("ui_custom_type"), 8, color=C["muted"]).grid(row=0, column=0, sticky="w")
            tvar = self._opt_vars["custom_type"] = tk.StringVar(value=labels.get(p.model_opts.get("custom_type", "mace"), labels["mace"]))
            ttk.Combobox(self.extra_box, textvariable=tvar, values=list(labels.values()), state="readonly", width=18).grid(row=1, column=0, sticky="w")
            tvar.trace_add("write", lambda *_a: p.set_opt("custom_type", next((k for k, v in labels.items() if v == tvar.get()), "mace")))
            label(self.extra_box, t("ui_custom_file"), 8, color=C["muted"]).grid(row=2, column=0, sticky="w", pady=(4, 0))
            fvar = _var("custom_path")
            row = tk.Frame(self.extra_box, bg=C["card"])
            row.grid(row=3, column=0, columnspan=4, sticky="ew")
            entry(row, fvar, 38).pack(side="left")

            def _browse() -> None:
                path = filedialog.askopenfilename(parent=self, filetypes=[("Model", "*.model *.pth *.pt *.ckpt"), ("All", "*.*")])
                if path:
                    fvar.set(path)

            button(row, t("ui_browse"), _browse, small=True).pack(side="left", padx=(6, 0))

    def _fill_model_card(self) -> None:
        for ch in self.model_card_box.winfo_children():
            ch.destroy()
        m = self.panel.model
        lang = i18n.get_language()
        o, b = card(self.model_card_box, t("sw_selected_model"))
        o.pack(fill="x")
        label(b, model_name(m), 11, True).pack(fill="x")
        if m.license == "ASL":
            txt, bg, fg = t("lic_asl_short"), C["warn_bg"], C["warn_fg"]
        elif m.license == "Custom":
            txt, bg, fg = t("lic_custom_short"), C["no_bg"], C["no_fg"]
        else:
            txt, bg, fg = f"{m.license} · {t('lic_free_short')}", C["good_bg"], C["good_fg"]
        autowrap(tk.Label(b, text=txt, bg=bg, fg=fg, font=fnt(FONT, 8, "bold"), padx=6, pady=2, justify="left", anchor="w"),
                 margin=14, minimum=100).pack(anchor="w", fill="x", pady=(2, 6))
        grid = tk.Frame(b, bg=C["card"])
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)
        rows = ((t("sw_data_level"), f"{m.dataset} · {m.level}"), (t("sw_scope"), m.scope(lang)),
                (t("sw_force_out"), f"{force_text(m)} · {outputs_text(m)}"))
        for r, (k, v) in enumerate(rows):
            tk.Label(grid, text=k, font=fnt(FONT, 8), fg=C["muted"], bg=C["card"], anchor="w").grid(row=r, column=0, sticky="nw", padx=(0, 8))
            autowrap(tk.Label(grid, text=v, font=fnt(FONT, 8), fg=C["text"], bg=C["card"], anchor="w", wraplength=230, justify="left"),
                     margin=4, minimum=80).grid(row=r, column=1, sticky="ew")
        note = m.notes_tr if lang == "tr" else m.notes_en
        if note:
            label(b, note, 8, color=C["muted"], wrap=320).pack(fill="x", pady=(4, 0))
        button(b, t("ui_open_catalog"), self.panel.open_catalog, small=True).pack(anchor="w", pady=(8, 0))

    def _fill_tiles(self) -> None:
        for ch in self.grid_box.winfo_children():
            ch.destroy()
        p = self.panel
        plan = p.plan
        auto = {s.id for s in plan.steps if s.auto}
        for c in range(2):
            self.grid_box.columnconfigure(c, weight=1, uniform="cat")
        for i, cat in enumerate(CATEGORIES):
            box = tk.Frame(self.grid_box, bg=C["card"])
            box.grid(row=i // 2, column=i % 2, sticky="nsew", padx=4, pady=(2, 6))
            autowrap(label(box, t(f"cat_{cat}"), 9, True), margin=4).pack(fill="x", pady=(0, 2))
            for calc in [c for c in CALCS if c.category == cat]:
                st = p.capability_of(calc.id).status
                tile = calc_tile(box, t(f"calc_{calc.id}"), st, checked=calc.id in p.selected, auto=calc.id in auto,
                                 focus=calc.id == p.focus_calc, says="Active Learning" if calc.id == "ft" else None,
                                 on_click=lambda cid=calc.id: self.after_idle(lambda: p.toggle_calc(cid)))
                tile.pack(fill="x", pady=1)
                about = f"about_{calc.id}"
                tips.give_tree(tile, about if t(about) != about else "")

    def _fill_info(self) -> None:
        p = self.panel
        for ch in self.info_badge_box.winfo_children():
            ch.destroy()
        cid = p.focus_calc
        if not cid:
            self.info_name.configure(text=t("ui_info_select"), font=fnt(FONT, 9))
            self.info_reason.configure(text="")
            self.info_where.configure(text="")
            self.info_about.pack_forget()
            self.btn_info_settings.pack_forget()
            return
        cap = p.capability_of(cid)
        about = t(f"about_{cid}")
        if about != f"about_{cid}":
            self.info_about.configure(text=about)
            self.info_about.pack(fill="x", pady=(4, 0), after=self.info_name.master)
        else:
            self.info_about.pack_forget()
        host = self._settings_step(cid)
        if cid == "ft":
            self.btn_info_settings.configure(text=t("ui_open_al_ft"))
            self.btn_info_settings.pack(anchor="w", pady=(6, 0))
        elif host:
            self.btn_info_settings.configure(text=t("sw_settings_of", name=t(f"calc_{host}")))
            self.btn_info_settings.pack(anchor="w", pady=(6, 0))
        else:
            self.btn_info_settings.pack_forget()
        self.info_name.configure(text=t(f"calc_{cid}"), font=fnt(FONT, 10, "bold"))
        badge(self.info_badge_box, cap.status, "Active Learning" if cid == "ft" else None).pack()
        self.info_reason.configure(text=t(cap.key, **cap.kw))
        calc = CALC_BY_ID[cid]
        pos = p.plan.position(cid)
        if cid == "ft":
            where = t("ui_where_al")
        elif cap.status == "no":
            where = t("ui_where_no")
        elif calc.role == "extra":
            where = t("ui_where_extra")
        elif calc.role == "analysis":
            where = t("ui_where_analysis")
        elif pos is not None:
            step = p.plan.steps[pos]
            where = t("ui_where_step_auto" if step.auto and cid not in p.selected else "ui_where_step", n=pos + 1)
        else:
            where = t("ui_where_none")
        self.info_where.configure(text=where)

    def _settings_step(self, cid: str) -> str:
        """The step of the plan that holds the settings of ``cid`` (g(r) and MSD: the MD they belong to), or ''."""
        for s in self.panel.plan.steps:
            if (s.id == cid and (CALC_BY_ID[cid].has_settings or s.analyses)) or cid in s.analyses:
                return s.id
        return ""

    def _focus_settings(self) -> None:
        if self.panel.focus_calc == "ft":
            if self.panel.on_open_finetune is not None:
                self.panel.on_open_finetune()
            return
        host = self._settings_step(self.panel.focus_calc or "")
        if host:
            self.panel.open_step_editor(host, self)

    def toggle_workflow(self) -> None:
        """Open or fold the workflow box: the order of the steps, their own settings, several structures, on error."""
        self.wf_open = not self.wf_open
        icons.put(self.btn_wf, "down" if self.wf_open else "next")
        if self.wf_open:
            self.wf_body.pack(fill="x", pady=(0, 6), after=self.wf_summary)
        else:
            self.wf_body.pack_forget()

    def _fill_steps(self) -> None:
        for ch in self.steps_box.winfo_children():
            ch.destroy()
        plan = self.panel.plan
        if plan.steps:
            self.wf_summary.configure(text=t("ui_wf_summary", n=len(plan.steps), auto=plan.auto_count))
            if self.panel.running:
                self.btn_start.configure(text=t("ui_running"), state="disabled")
            else:
                self.btn_start.configure(text=t("ui_start", n=len(plan.steps)), state="normal")
        else:
            self.wf_summary.configure(text=t("ui_wf_empty"))
            self.btn_start.configure(text=t("ui_start_none"), state="disabled")
        for i, s in enumerate(plan.steps):
            if i:
                tk.Frame(self.steps_box, bg=C["line"], width=1, height=px(8)).pack()              # the line from step to step
            warn = s.capability is not None and s.capability.status == "warn"
            bg = C["hint_bg"] if s.auto else (C["warn_bg"] if warn else C["card"])
            row = tk.Frame(self.steps_box, bg=bg, highlightbackground=(C["sel_line"] if s.auto else (C["warn_fg"] if warn else C["line"])),
                           highlightthickness=1)
            row.pack(fill="x")
            cv = tk.Canvas(row, width=26, height=26, bg=bg, highlightthickness=0)
            cv.create_oval(2, 2, 24, 24, fill=C["blue"] if not s.auto else C["card"], outline=C["blue"])
            cv.create_text(13, 13, text=str(i + 1), fill="#FFFFFF" if not s.auto else C["blue"], font=fnt(FONT, 9, "bold"))
            cv.pack(side="left", padx=(8, 6), pady=4, anchor="n")
            has_settings = CALC_BY_ID[s.id].has_settings or bool(s.analyses)
            button(row, t("sw_settings"), lambda cid=s.id: self.panel.open_step_editor(cid, self), state="normal" if has_settings else "disabled"
                   ).pack(side="right", padx=8, anchor="n", pady=6)
            txt = tk.Frame(row, bg=bg)
            txt.pack(side="left", fill="x", expand=True, pady=3)
            tk.Label(txt, text=t(f"calc_{s.id}"), font=fnt(FONT, 9, "bold"), fg=C["text"], bg=bg, anchor="w", wraplength=200, justify="left").pack(fill="x")
            tk.Label(txt, text=t("sw_input") + ": " + t(s.input_key, **s.input_kw), font=fnt(FONT, 8), bg=bg, fg=C["muted"],
                     anchor="w", wraplength=200, justify="left").pack(fill="x")
            if s.auto:
                tk.Label(txt, text=t("ui_wf_note_auto", why=t(s.why_key)), font=fnt(FONT, 8), bg=bg, fg=C["blue"], anchor="w",
                         wraplength=200, justify="left").pack(fill="x")
            if s.analyses:
                tk.Label(txt, text=t("ui_wf_note_analyses", names=", ".join(t(f"calc_{a}") for a in s.analyses)), font=fnt(FONT, 8),
                         bg=bg, fg=C["blue"], anchor="w", wraplength=200, justify="left").pack(fill="x")
            if warn:
                tk.Label(txt, text="⚠ " + t("st_warn"), font=fnt(FONT, 8, "bold"), bg=bg, fg=C["warn_fg"], anchor="w").pack(fill="x")
        notes = []
        if plan.extras:
            notes.append(t("ui_wf_extras", names=", ".join(t(f"calc_{c}") for c in plan.extras)))
        if plan.dropped:
            notes.append(t("ui_wf_dropped", names=", ".join(t(f"calc_{c}") for c, _ in plan.dropped)))
        if plan.separate:
            notes.append(t("ui_wf_separate", names=", ".join(t(f"calc_{c}") for c in plan.separate)))
        self.wf_notes.configure(text="\n".join(notes), fg=C["warn_fg"] if plan.dropped else C["muted"])

    # ------------------------------------------------------------------- run
    def _start(self) -> None:
        if self.panel.run(self):
            self._focus_main()

    def _queue(self) -> None:
        if self.panel.queue(self):
            self._focus_main()

    def _queue_many(self) -> None:
        done, _skipped = self.panel.queue_many(self)
        if done:
            self._focus_main()

    def _focus_main(self) -> None:
        top = self.panel.winfo_toplevel()
        try:
            nb = self.panel.master
            if isinstance(nb, ttk.Notebook):
                nb.select(self.panel)
        except tk.TclError:
            pass
        self.close()
        top.lift()


class MultiModelDialog(tk.Toplevel):
    """Tick several models; the current calculations and settings are then queued once per ticked model.

    Reads only ``selected``, ``device``, ``precision``, ``d3`` and ``model_key`` from the panel.
    After the window closes, ``result`` is the list of ticked model keys (None when cancelled)."""

    def __init__(self, parent: tk.Misc, panel) -> None:
        super().__init__(parent)
        self.panel = panel
        self.result: list[str] | None = None
        apply_style(self)
        self.title(t("mm_title"))
        self.configure(bg=C["bg"])
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(760, sw - 60)}x{min(720, sh - 120)}")
        self.minsize(520, 420)
        try:
            self.transient(parent)
        except tk.TclError:
            pass
        window_header(self, t("mm_title")).pack(fill="x")

        top = tk.Frame(self, bg=C["bg"])
        top.pack(fill="x", padx=12, pady=(8, 4))
        autowrap(label(top, t("mm_hint"), 9, color=C["muted"], bg=C["bg"], wrap=700)).pack(fill="x")
        calcs = ", ".join(t(f"calc_{c}") for c in panel.selected) or "—"
        autowrap(label(top, t("mm_settings", calcs=calcs, device=panel.device, precision=panel.precision, d3=panel.d3),
                       9, bold=True, bg=C["bg"], wrap=700)).pack(fill="x", pady=(6, 0))
        if panel.d3 != "none":
            autowrap(label(top, t("mm_d3_note"), 8, color=C["warn_fg"], bg=C["bg"], wrap=700)).pack(fill="x", pady=(2, 0))

        bar = tk.Frame(self, bg=C["bg"])
        bar.pack(side="bottom", fill="x", padx=12, pady=10)
        button(bar, t("mm_queue"), self._ok, primary=True).pack(side="right")
        button(bar, t("mm_cancel"), self._cancel, small=True).pack(side="right", padx=(0, 8))

        sc = Scroll(self)
        sc.pack(fill="both", expand=True, padx=12)
        self.vars: dict[str, tk.BooleanVar] = {}
        for g in GROUPS:
            models = [m for m in models_in_group(g) if not m.custom]
            if not models:
                continue
            o, b = card(sc.inner, GROUP_LABELS.get(g, g))
            o.pack(fill="x", pady=(0, 6))
            for m in models:
                var = tk.BooleanVar(value=(m.key == panel.model_key))
                self.vars[m.key] = var
                txt = m.name + (f"  ·  {m.license}" if m.license != "MIT" else "")
                tick(b, txt, var).pack(fill="x")

        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self.bind("<Escape>", lambda _e: self._cancel())
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def ticked(self) -> list[str]:
        return [k for k, v in self.vars.items() if v.get()]

    def _ok(self) -> None:
        keys = self.ticked()
        if not keys:
            messagebox.showinfo(t("mm_title"), t("mm_none"), parent=self)
            return
        self.result = keys
        self.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.destroy()
