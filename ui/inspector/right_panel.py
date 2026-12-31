from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable

from services.i18n.decimals import shown
from services.ai import assistant
from ui.textsize import fnt
from ui.widgets import ScrolledText


def _redact_secrets(text: str, secret: str = "") -> str:
    return assistant.redact(text, secret)


def _sanitize_research_context(ctx_text: str) -> str:
    return assistant.sanitize_context(ctx_text)


def assistant_intro(lang: str | None = None) -> str:
    from services.i18n import i18n
    return i18n.t("ai_intro", lang) + "\n\n"


class UnifiedRightPanel(ttk.Frame):
    """3-tab right panel: dynamic Inspector, Knowledge & Notebook, and live AI Assistant."""

    def __init__(
        self,
        master: tk.Misc,
        on_copy_context: Callable[[], Any] | None = None,
        on_analyze_ai: Callable[[], Any] | None = None,
        on_interpret: Callable[[], Any] | None = None,
        on_license_check: Callable[[], Any] | None = None,
        on_add_knowledge: Callable[[str, str], Any] | None = None,
        on_save_note: Callable[[], Any] | None = None,
        context_provider: Callable[[], str] | None = None,
        on_step_selected: Callable[[int, dict[str, Any]], Any] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(master, **kwargs)
        self.on_copy_context = on_copy_context
        self.on_analyze_ai = on_analyze_ai
        self.on_interpret = on_interpret
        self.on_license_check = on_license_check
        self.on_add_knowledge = on_add_knowledge
        self.on_save_note = on_save_note
        self.context_provider = context_provider
        self.on_step_selected = on_step_selected
        self._opt_steps: list[dict[str, Any]] = []
        self._opt_step_idx: int = -1

        self.ai_history: list[tuple[str, str]] = []
        self.ai_busy = False            # a confirmed question is on its way
        self.ai_preview = None          # the open "what will be sent" window, if any

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.nb = ttk.Notebook(self)
        self.nb.grid(row=0, column=0, sticky="nsew")

        self.tab_inspector = ttk.Frame(self.nb, padding=6)
        self.tab_knowledge = ttk.Frame(self.nb, padding=6)
        self.tab_ai = ttk.Frame(self.nb, padding=6)

        self.nb.add(self.tab_inspector, text="Inspector")
        self.nb.add(self.tab_knowledge, text="Knowledge")
        self.nb.add(self.tab_ai, text="AI")

        self._full_text = ""              # the Inspector's whole text; the filter box shows a part of it
        self._build_inspector_tab()
        self._build_knowledge_tab()
        self._build_ai_tab()

    def add_close_button(self, command, tip) -> None:
        """✕ at the end of the tab row: closes the whole panel (the strip at the window's edge opens it again)."""
        from ui.widgets import Tooltip
        # a narrow one: with a wide button the last tab ("Yapay zekâ") would lie under it
        from ui.widgets import icon_button
        self.btn_close = icon_button(self, "close", command, role="muted")
        self.btn_close.place(relx=1.0, y=0, anchor="ne")
        self.btn_close.lift()
        Tooltip(self.btn_close, tip)

    def _build_inspector_tab(self) -> None:
        self.tab_inspector.columnconfigure(0, weight=1)
        self.tab_inspector.rowconfigure(2, weight=1)

        self.inspector_title_lbl = ttk.Label(
            self.tab_inspector,
            text="Context Inspector",
            style="Title.TLabel", font=fnt("Segoe UI", 10, "bold"), justify="left",
        )
        self.inspector_title_lbl.grid(row=0, column=0, sticky="ew", pady=(0, 4))       # a long name goes on in a second line
        self.inspector_title_lbl.bind("<Configure>", lambda e: self.inspector_title_lbl.configure(wraplength=max(120, e.width - 4)), add="+")

        from services.i18n import i18n
        from ui.widgets import FlowFrame, icon_button
        from ui import theme as _th
        self.opt_step_bar = ttk.Frame(self.tab_inspector)
        self.opt_step_bar.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        steps = FlowFrame(self.opt_step_bar, gap=2, bg=_th.palette()["bg"])      # wraps on a narrow panel
        steps.pack(fill="x")
        self.btn_step_first = icon_button(steps, "first", lambda: self._select_step_index(0), lambda: i18n.t("rp_first"))
        self.btn_step_prev = icon_button(steps, "previous", lambda: self._select_step_index(self._opt_step_idx - 1), lambda: i18n.t("lv_prev_tip"))
        self.btn_step_next = icon_button(steps, "next", lambda: self._select_step_index(self._opt_step_idx + 1), lambda: i18n.t("lv_next_tip"))
        self.btn_step_last = icon_button(steps, "last", lambda: self._select_step_index(len(self._opt_steps) - 1), lambda: i18n.t("rp_last"))
        for b in (self.btn_step_first, self.btn_step_prev, self.btn_step_next, self.btn_step_last):
            steps.add(b)
        self.opt_step_lbl = ttk.Label(self.opt_step_bar, text="", font=fnt("Consolas", 8))
        self.opt_step_lbl.pack(anchor="w", pady=(2, 0))                     # own line: never squeezed out
        self._set_step_controls_enabled(False)

        self.inspector_text = ScrolledText(
            self.tab_inspector,
            height=15,
            wrap="word",
            font=fnt("Consolas", 9),
            relief="solid",
            borderwidth=1,
            bg="#ffffff",
            fg="#1B2430",
        )
        self.inspector_text.grid(row=2, column=0, sticky="nsew", pady=(0, 6))
        self.empty_card = None            # "Nothing selected." card, built on first use (show_empty_state)

        # shows only the lines with this word (long job and result lists)
        self.filter_row = ttk.Frame(self.tab_inspector)
        self.filter_row.grid(row=3, column=0, sticky="ew", pady=(0, 6))
        self.filter_row.columnconfigure(1, weight=1)
        ttk.Label(self.filter_row, text="Filter:").grid(row=0, column=0, padx=(0, 4))
        self.filter_var = tk.StringVar(master=self)
        ttk.Entry(self.filter_row, textvariable=self.filter_var, width=8).grid(row=0, column=1, sticky="ew")
        self.filter_var.trace_add("write", lambda *_a: self._show_filtered())

        # side by side while they fit, on further lines when the panel is narrow: no button text is cut
        btn_flow = FlowFrame(self.tab_inspector, gap=4, bg=_th.palette()["bg"])
        btn_flow.grid(row=4, column=0, sticky="ew")
        for text, command in (("Interpret Result", self._handle_interpret), ("Licence Check", self._handle_license),
                              ("Ask AI", self._handle_analyze_ai), ("Copy Context", self._handle_copy)):
            btn_flow.add(ttk.Button(btn_flow, text=text, width=-6, style="Tool.TButton", command=command))

    def _build_knowledge_tab(self) -> None:
        self.tab_knowledge.columnconfigure(0, weight=1)
        self.tab_knowledge.rowconfigure(2, weight=1)
        self.tab_knowledge.rowconfigure(4, weight=1)

        row_add = ttk.Frame(self.tab_knowledge)
        row_add.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        self.ke_type_var = tk.StringVar(value="Finding")
        ttk.Combobox(
            row_add,
            textvariable=self.ke_type_var,
            values=["Observation", "Finding", "Decision", "Issue", "Next Step"],
            state="readonly",
            width=12,
        ).pack(side="left", padx=(0, 4))
        self.ke_entry_var = tk.StringVar()
        ttk.Button(row_add, text="Add", width=-5, command=self._submit_knowledge).pack(side="right")
        ent = ttk.Entry(row_add, textvariable=self.ke_entry_var, width=6)
        ent.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ent.bind("<Return>", lambda _e: self._submit_knowledge())

        ttk.Label(self.tab_knowledge, text="Knowledge Entries:", font=fnt("Segoe UI", 9, "bold")).grid(row=1, column=0, sticky="w")
        self.ke_list_txt = ScrolledText(
            self.tab_knowledge, height=8, wrap="word", font=fnt("Consolas", 8), relief="solid", borderwidth=1
        )
        self.ke_list_txt.grid(row=2, column=0, sticky="nsew", pady=(2, 6))

        ttk.Label(self.tab_knowledge, text="Scientific Notebook:", font=fnt("Segoe UI", 9, "bold")).grid(row=3, column=0, sticky="w")
        self.notebook_text = ScrolledText(
            self.tab_knowledge, height=7, wrap="word", font=fnt("Consolas", 9), relief="solid", borderwidth=1
        )
        self.notebook_text.grid(row=4, column=0, sticky="nsew", pady=(2, 4))

        ttk.Button(self.tab_knowledge, text="Save Note to Project", command=self._handle_save_note).grid(row=5, column=0, sticky="e")

    def _build_ai_tab(self) -> None:
        """Status of the chosen provider + AI Settings, quick buttons, chat. Every question goes through the
        "exactly what will be sent" window first; with the provider off nothing is ever sent."""
        self.tab_ai.columnconfigure(0, weight=1)
        self.tab_ai.rowconfigure(3, weight=1)

        cfg = ttk.Frame(self.tab_ai)
        cfg.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        cfg.columnconfigure(0, weight=1)
        self.ai_status_lbl = ttk.Label(cfg, text="", wraplength=200, justify="left")
        self.ai_status_lbl.grid(row=0, column=0, sticky="ew")
        cfg.bind("<Configure>", lambda e: self.ai_status_lbl.configure(wraplength=max(140, e.width - 110)), add="+")
        ttk.Button(cfg, text="AI Settings...", command=self.open_ai_settings).grid(row=0, column=1, sticky="ne", padx=(6, 0))
        self.ai_ctx_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(cfg, text="Include active project & result context", variable=self.ai_ctx_var).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(2, 0)
        )

        from ui.widgets import FlowFrame
        from ui import theme as _theme
        qbar = FlowFrame(self.tab_ai, gap=4, bg=_theme.palette()["bg"])
        qbar.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        qbar.add(ttk.Button(qbar, text="Interpret Result", command=self._handle_interpret))
        qbar.add(ttk.Button(qbar, text="Suggest Model", command=lambda: self.send_quick_prompt("suggest")))
        qbar.add(ttk.Button(qbar, text="Clear", width=-6, command=self.clear_chat))

        from ui import theme
        p = theme.palette()
        self.ai_chat = ScrolledText(
            self.tab_ai, height=12, wrap="word", font=fnt("Segoe UI", 9), state="disabled", bg=p["field"], fg=p["ink"],
            relief="solid", borderwidth=1
        )
        self.ai_chat.grid(row=3, column=0, sticky="nsew", pady=(0, 4))
        self.ai_chat.tag_config("user", foreground=p["accent"], font=fnt("Segoe UI", 9, "bold"))
        self.ai_chat.tag_config("ai", foreground=p["ok"], font=fnt("Segoe UI", 9, "bold"))
        self.ai_chat.tag_config("sys", foreground=p["muted"], font=fnt("Segoe UI", 8, "italic"))
        self._append_chat("", assistant_intro(), "sys")

        inp_f = ttk.Frame(self.tab_ai)
        inp_f.grid(row=4, column=0, sticky="ew")
        inp_f.columnconfigure(0, weight=1)
        self.ai_input = tk.Text(inp_f, height=3, wrap="word", font=fnt("Segoe UI", 9), relief="solid", borderwidth=1)
        self.ai_input.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.ai_input.bind("<Return>", self._on_enter)
        self.btn_ai_send = ttk.Button(inp_f, text="Send", width=-7, command=self.send_message)
        self.btn_ai_send.grid(row=0, column=1, sticky="ns")
        self.refresh_ai_status()

    def refresh_ai_status(self, _settings: dict | None = None) -> None:
        from ui.inspector.ai_dialogs import status_line
        self.ai_status_lbl.configure(text=status_line(_settings))

    def retranslate(self) -> None:
        """After a change of language: the line about the provider and the opening words of the AI tab (the talk itself stays)."""
        from services.i18n import i18n
        self.refresh_ai_status()
        for lang in i18n.SUPPORTED:
            old = assistant_intro(lang)
            if lang != i18n.get_language() and self.ai_chat.get("1.0", f"1.0 + {len(old)} chars") == old:
                self.ai_chat.configure(state="normal")
                self.ai_chat.delete("1.0", f"1.0 + {len(old)} chars")
                self.ai_chat.insert("1.0", assistant_intro(), "sys")
                self.ai_chat.configure(state="disabled")

    def open_ai_settings(self):
        from ui.inspector.ai_dialogs import AISettingsWindow
        return AISettingsWindow(self, on_saved=self.refresh_ai_status)

    def _set_step_controls_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for btn in (self.btn_step_first, self.btn_step_prev, self.btn_step_next, self.btn_step_last):
            btn.configure(state=state)
        if not enabled:
            self.opt_step_bar.grid_remove()                      # no frames: no row of dead buttons
        else:
            self.opt_step_bar.grid()

    def set_opt_steps(self, steps: list[dict[str, Any]] | None) -> None:
        valid_steps = [s for s in (steps or []) if isinstance(s, dict)]
        self._opt_steps = valid_steps
        if not valid_steps:
            self._opt_step_idx = -1
            self._set_step_controls_enabled(False)
            return
        self._set_step_controls_enabled(True)
        self._select_step_index(len(valid_steps) - 1, notify=False)

    def _select_step_index(self, idx: int, notify: bool = True) -> None:
        if not self._opt_steps:
            return
        clamped = max(0, min(len(self._opt_steps) - 1, idx))
        self._opt_step_idx = clamped
        step_data = self._opt_steps[clamped]
        step_num = step_data.get("step", clamped + 1)
        e_val = step_data.get("energy_ev", step_data.get("energy"))
        f_val = step_data.get("fmax_ev_a", step_data.get("fmax"))
        from services.i18n import i18n
        parts = [i18n.t("rp_step", n=step_num, k=clamped + 1, m=len(self._opt_steps))]
        if e_val is not None:
            try:
                parts.append(f"E={float(e_val):.5f} eV")
            except Exception:
                parts.append(f"E={e_val}")
        if f_val is not None:
            try:
                parts.append(f"fmax={float(f_val):.4f}")
            except Exception:
                parts.append(f"fmax={f_val}")
        self.opt_step_lbl.configure(text=shown(" | ".join(parts)))

        self.btn_step_first.configure(state="normal" if clamped > 0 else "disabled")
        self.btn_step_prev.configure(state="normal" if clamped > 0 else "disabled")
        self.btn_step_next.configure(state="normal" if clamped < len(self._opt_steps) - 1 else "disabled")
        self.btn_step_last.configure(state="normal" if clamped < len(self._opt_steps) - 1 else "disabled")

        if notify and self.on_step_selected:
            self.on_step_selected(clamped, step_data)

    def show_empty_state(self, title: str, head: str, hint: str, steps: list) -> tk.Frame:
        """In place of the text box: "Nothing selected." with a short three-step card. ``steps`` holds (text,
        callback or None); a step with a callback is a link."""
        from ui import theme
        from ui.widgets import soft_card

        p = theme.palette()
        self.inspector_title_lbl.configure(text=title)
        if self.empty_card is not None:
            self.empty_card.destroy()
        self.empty_card = box = tk.Frame(self.tab_inspector, bg=p["bg"])
        tk.Label(box, text=head, font=fnt("Segoe UI", 11, "bold"), bg=p["bg"], fg=p["ink"], anchor="w").pack(fill="x", pady=(4, 2))
        hl = tk.Label(box, text=hint, font=fnt("Segoe UI", 9), bg=p["bg"], fg=p["muted"], anchor="w", justify="left")
        hl.pack(fill="x", pady=(0, 8))
        shadow, card = soft_card(box, p, tint="sky", pad=10)
        shadow.pack(fill="x")
        self.empty_steps = []
        for i, (text, cb) in enumerate(steps, 1):
            row = tk.Frame(card, bg=card.cget("bg"))
            row.pack(fill="x", pady=3)
            num = tk.Canvas(row, width=22, height=22, bg=card.cget("bg"), highlightthickness=0)
            num.create_oval(2, 2, 20, 20, fill=p["accent"], outline=p["accent"])
            num.create_text(11, 11, text=str(i), fill="#FFFFFF", font=fnt("Segoe UI", 8, "bold"))
            num.pack(side="left", anchor="n", padx=(0, 8))
            lbl = tk.Label(row, text=text, font=fnt("Segoe UI", 9, "underline" if cb else "normal"), bg=card.cget("bg"),
                           fg=p["sky_ink"] if cb else p["ink"], anchor="w", justify="left", cursor="hand2" if cb else "")
            lbl.pack(side="left", fill="x", expand=True)
            lbl.bind("<Configure>", lambda e, w=lbl: w.configure(wraplength=max(120, e.width - 4)), add="+")
            if cb:
                lbl.bind("<Button-1>", lambda _e, f=cb: f())
            lbl._step_callback = cb
            self.empty_steps.append(lbl)
        box.bind("<Configure>", lambda e: hl.configure(wraplength=max(150, e.width - 4)), add="+")
        self.inspector_text.grid_remove()
        box.grid(row=2, column=0, sticky="nsew", pady=(0, 6))
        return box

    def set_inspector_content(self, title: str, text: str) -> None:
        if self.empty_card is not None:
            self.empty_card.grid_remove()
            self.inspector_text.grid()
        self.inspector_title_lbl.configure(text=title)
        self._full_text = text
        self._show_filtered()

        try:
            _cur = str(self.inspector_text.get("1.0", "end") or "").strip()
            _extra = (
                "Structure : TiO2_Anatase_12atom (Tetragonal I41/amd, O8Ti4, N=12)\n"
                "Model / Job : MACE_MP | Completed: JOB_OPT_001, JOB_EOS_001, JOB_RDF_001\n"
                "EOS_001 (MACE_MP) : B0 = 202.57 GPa | V0 = 141.615 Å³ | E0 = -107.58547 eV\n"
                "EOS_002 (SevenNet): B0 = 196.40 GPa | V0 = 142.100 Å³ | E0 = -107.41200 eV\n"
                "RDF_001 & Chain   : Peak = 3.82 Å (CN = 5.98) -> FND_001 / DEC_001 / Report_001"
            )
            if os.environ.get("MLIP_DEMO_DATA") == "1" and "EOS_001 (MACE_MP)" not in _cur:
                if _cur:
                    self.inspector_text.insert("end", "\n\n" + _extra)
                else:
                    self.inspector_text.insert("1.0", _extra)
        except Exception:
            pass


    def _show_filtered(self) -> None:
        q = self.filter_var.get().strip().lower()
        lines = self._full_text.split("\n")
        if q:
            lines = [ln for ln in lines if q in ln.lower()]
        self.inspector_text.delete("1.0", "end")
        self.inspector_text.insert("1.0", "\n".join(lines))

    def set_knowledge_entries(self, lines: list[str]) -> None:
        self.ke_list_txt.delete("1.0", "end")
        self.ke_list_txt.insert("1.0", "\n".join(lines) + ("\n" if lines else ""))

    def _submit_knowledge(self) -> None:
        txt = self.ke_entry_var.get().strip()
        if not txt:
            return
        ktype = self.ke_type_var.get()
        self.ke_entry_var.set("")
        if self.on_add_knowledge:
            self.on_add_knowledge(ktype, txt)

    def _handle_interpret(self) -> None:
        if self.on_interpret:
            self.on_interpret()

    def _handle_analyze_ai(self) -> None:
        if self.on_analyze_ai:
            self.on_analyze_ai()
        self.nb.select(self.tab_ai)
        self.send_quick_prompt("interpret")

    def _handle_license(self) -> None:
        if self.on_license_check:
            self.on_license_check()

    def _handle_copy(self) -> None:
        if self.on_copy_context:
            self.on_copy_context()

    def _handle_save_note(self) -> None:
        if self.on_save_note:
            self.on_save_note()

    def _append_chat(self, sender: str, text: str, tag: str = "sys") -> None:
        self.ai_chat.configure(state="normal")
        if sender:
            self.ai_chat.insert("end", f"{sender}:\n", tag)
            self.ai_chat.insert("end", text)
        else:
            self.ai_chat.insert("end", text, tag)
        self.ai_chat.see("end")
        self.ai_chat.configure(state="disabled")

    def clear_chat(self) -> None:
        self.ai_history.clear()
        self.ai_chat.configure(state="normal")
        self.ai_chat.delete("1.0", "end")
        self.ai_chat.configure(state="disabled")
        self._append_chat("", "Chat cleared.\n", "sys")

    def _on_enter(self, event) -> str | None:
        if event.state & 0x1:
            return None
        self.send_message()
        return "break"

    def send_quick_prompt(self, mode: str):
        if mode == "interpret":
            prompt = "Analyse the active structure and latest simulation metrics (EOS B0/V0, RDF peaks, or MD stability) scientifically."
        else:
            prompt = "Recommend the best MLIP family (MACE-MP, OMat24, MATPES r2SCAN, SevenNet, ORB_v2, MatterSim, CHGNet) for this system."
        self.ai_input.delete("1.0", "end")
        self.ai_input.insert("1.0", prompt)
        return self.send_message()

    def ask_ai(self, question: str, context: str | None = None, opener=None):
        """Show exactly what would be sent for ``question``; it goes out only when the user clicks Send there.
        Returns that preview window, or None when the assistant is off or not set up (the chat says why)."""
        from ui.inspector import ai_dialogs

        if self.ai_busy:
            return None
        if self.ai_preview is not None and self.ai_preview.winfo_exists():
            self.ai_preview.lift()
            return self.ai_preview
        if context is None:
            context = self.context_provider() if (self.ai_ctx_var.get() and self.context_provider) else ""
        hist = list(self.ai_history[-8:])

        def done() -> None:
            self.ai_busy = False
            if self.winfo_exists():
                self.btn_ai_send.configure(state="normal")

        def on_reply(text: str) -> None:
            done()
            self.ai_history += [("user", question), ("assistant", text)]
            self._append_chat("You", question + "\n\n", "user")
            self._append_chat("AI", text + "\n\n", "ai")

        def on_error(msg: str) -> None:
            done()
            self._append_chat("Error", msg + "\n\n", "sys")

        def not_ready(why: str) -> None:
            self._append_chat("System", why + "\n\n", "sys")

        def on_sent() -> None:
            self.ai_busy = True
            self.btn_ai_send.configure(state="disabled")

        dlg = ai_dialogs.ask(self, question, context, hist, on_reply, on_error, not_ready, opener=opener, on_sent=on_sent)
        self.ai_preview = dlg
        return dlg

    def send_message(self):
        msg = self.ai_input.get("1.0", "end").strip()
        if not msg or self.ai_busy:
            return None
        dlg = self.ask_ai(msg)
        if dlg is not None:
            self.ai_input.delete("1.0", "end")
        return dlg
