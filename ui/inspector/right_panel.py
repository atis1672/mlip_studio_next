from __future__ import annotations

def _redact_secrets(text: str, secret: str = "") -> str:
    import re
    out = str(text or "")
    if secret:
        out = out.replace(secret, "***REDACTED***")
    out = re.sub(r"([?&]key=)[^&\s]+", r"\1***REDACTED***", out, flags=re.IGNORECASE)
    out = re.sub(r"(Bearer\s+)[^\s]+", r"\1***REDACTED***", out, flags=re.IGNORECASE)
    return out


import json
import os
import queue
import threading
import tkinter as tk
from tkinter import scrolledtext, ttk
import urllib.request
from typing import Any, Callable


AI_PROVIDERS = {
    # Ollama models run locally, EXCEPT names ending in ":cloud" / "-cloud",
    # which Ollama runs on its own servers (data leaves the computer).
    "Ollama": {
        "default_model": "qwen2.5:14b",
        "models": ["qwen2.5:14b", "llama3.2", "mistral", "gemma4:cloud"],
        "needs_key": False,
        "default_url": "http://localhost:11434",
    },
    "Gemini (Google AI)": {
        "default_model": "gemini-2.5-flash",
        "models": ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"],
        "needs_key": True,
        "default_url": "",
    },
    "OpenAI / Compatible": {
        "default_model": "gpt-4o-mini",
        "models": ["gpt-4o-mini", "gpt-4o", "deepseek-chat"],
        "needs_key": True,
        "default_url": "https://api.openai.com/v1",
    },
    "Anthropic (Claude)": {
        "default_model": "claude-sonnet-4-5",
        "models": ["claude-sonnet-4-5", "claude-haiku-4-5"],
        "needs_key": True,
        "default_url": "https://api.anthropic.com",
    },
}


def _is_ollama_cloud_model(model: str) -> bool:
    m = (model or "").strip().lower()
    return m.endswith(":cloud") or m.endswith("-cloud")


def _sanitize_research_context(ctx_text: str) -> str:
    import re
    txt = str(ctx_text or "")
    txt = re.sub(r"[A-Za-z]:\\(?:[^\\\r\n]+\\)*([^\\\r\n]+)", r"<local>/\1", txt)
    txt = re.sub(r"/(?:home|Users|mnt|media|tmp|var)/[^/\s]+(?:/[^/\s]+)*/([^/\s]+)", r"<local>/\1", txt)
    return _redact_secrets(txt)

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
        self.ai_busy = False
        self._cloud_warned: set[str] = set()
        self._ai_queue: queue.Queue[tuple[str, str]] = queue.Queue()

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        self.nb = ttk.Notebook(self)
        self.nb.grid(row=0, column=0, sticky="nsew")

        self.tab_inspector = ttk.Frame(self.nb, padding=6)
        self.tab_knowledge = ttk.Frame(self.nb, padding=6)
        self.tab_ai = ttk.Frame(self.nb, padding=6)

        self.nb.add(self.tab_inspector, text="Inspector")
        self.nb.add(self.tab_knowledge, text="Knowledge")
        self.nb.add(self.tab_ai, text="AI Assistant")

        self._build_inspector_tab()
        self._build_knowledge_tab()
        self._build_ai_tab()
        self.after(120, self._poll_ai_queue)

    def _build_inspector_tab(self) -> None:
        self.tab_inspector.columnconfigure(0, weight=1)
        self.tab_inspector.rowconfigure(2, weight=1)

        self.inspector_title_lbl = ttk.Label(
            self.tab_inspector,
            text="Context Inspector",
            font=("Segoe UI", 10, "bold"),
            foreground="#2459D6",
        )
        self.inspector_title_lbl.grid(row=0, column=0, sticky="w", pady=(0, 4))

        self.opt_step_bar = ttk.Frame(self.tab_inspector)
        self.opt_step_bar.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        self.opt_step_bar.columnconfigure(2, weight=1)

        self.btn_step_first = ttk.Button(self.opt_step_bar, text="|<", width=3, command=lambda: self._select_step_index(0))
        self.btn_step_prev = ttk.Button(self.opt_step_bar, text="< Prev", width=7, command=lambda: self._select_step_index(self._opt_step_idx - 1))
        self.opt_step_lbl = ttk.Label(self.opt_step_bar, text="Opt Steps: -", font=("Consolas", 8))
        self.btn_step_next = ttk.Button(self.opt_step_bar, text="Next >", width=7, command=lambda: self._select_step_index(self._opt_step_idx + 1))
        self.btn_step_last = ttk.Button(self.opt_step_bar, text=">|", width=3, command=lambda: self._select_step_index(len(self._opt_steps) - 1))

        self.btn_step_first.grid(row=0, column=0, padx=(0, 2))
        self.btn_step_prev.grid(row=0, column=1, padx=(0, 4))
        self.opt_step_lbl.grid(row=0, column=2, sticky="w")
        self.btn_step_next.grid(row=0, column=3, padx=(4, 2))
        self.btn_step_last.grid(row=0, column=4)
        self._set_step_controls_enabled(False)

        self.inspector_text = scrolledtext.ScrolledText(
            self.tab_inspector,
            height=15,
            wrap="word",
            font=("Consolas", 9),
            relief="solid",
            borderwidth=1,
            bg="#ffffff",
            fg="#1B2430",
        )
        self.inspector_text.grid(row=2, column=0, sticky="nsew", pady=(0, 6))
        self.empty_card = None            # "Nothing selected." card, built on first use (show_empty_state)

        btn_grid = ttk.Frame(self.tab_inspector)
        btn_grid.grid(row=3, column=0, sticky="ew")
        btn_grid.columnconfigure(0, weight=1)
        btn_grid.columnconfigure(1, weight=1)

        ttk.Button(btn_grid, text="Interpret Result", command=self._handle_interpret).grid(row=0, column=0, sticky="ew", padx=(0, 3), pady=2)
        ttk.Button(btn_grid, text="Ask AI About This", command=self._handle_analyze_ai).grid(row=0, column=1, sticky="ew", padx=(3, 0), pady=2)
        ttk.Button(btn_grid, text="License Check", command=self._handle_license).grid(row=1, column=0, sticky="ew", padx=(0, 3), pady=2)
        ttk.Button(btn_grid, text="Copy Context", command=self._handle_copy).grid(row=1, column=1, sticky="ew", padx=(3, 0), pady=2)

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
        ent = ttk.Entry(row_add, textvariable=self.ke_entry_var)
        ent.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ent.bind("<Return>", lambda _e: self._submit_knowledge())
        ttk.Button(row_add, text="Add", width=6, command=self._submit_knowledge).pack(side="left")

        ttk.Label(self.tab_knowledge, text="Knowledge Entries:", font=("Segoe UI", 9, "bold")).grid(row=1, column=0, sticky="w")
        self.ke_list_txt = scrolledtext.ScrolledText(
            self.tab_knowledge, height=8, wrap="word", font=("Consolas", 8), relief="solid", borderwidth=1
        )
        self.ke_list_txt.grid(row=2, column=0, sticky="nsew", pady=(2, 6))

        ttk.Label(self.tab_knowledge, text="Scientific Notebook:", font=("Segoe UI", 9, "bold")).grid(row=3, column=0, sticky="w")
        self.notebook_text = scrolledtext.ScrolledText(
            self.tab_knowledge, height=7, wrap="word", font=("Consolas", 9), relief="solid", borderwidth=1
        )
        self.notebook_text.grid(row=4, column=0, sticky="nsew", pady=(2, 4))

        ttk.Button(self.tab_knowledge, text="Save Note to Project", command=self._handle_save_note).grid(row=5, column=0, sticky="e")

    def _build_ai_tab(self) -> None:
        self.tab_ai.columnconfigure(0, weight=1)
        self.tab_ai.rowconfigure(3, weight=1)

        cfg = ttk.Frame(self.tab_ai)
        cfg.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        cfg.columnconfigure(1, weight=1)

        self.ai_provider_var = tk.StringVar(value="Ollama")
        self.ai_model_var = tk.StringVar(value="qwen2.5:14b")
        self.ai_key_var = tk.StringVar(value="")
        self.ai_url_var = tk.StringVar(value="http://localhost:11434")
        self.ai_ctx_var = tk.BooleanVar(value=True)

        ttk.Label(cfg, text="Provider:").grid(row=0, column=0, sticky="w", padx=(0, 4), pady=2)
        cb_p = ttk.Combobox(cfg, textvariable=self.ai_provider_var, values=list(AI_PROVIDERS.keys()), state="readonly")
        cb_p.grid(row=0, column=1, sticky="ew", pady=2)
        cb_p.bind("<<ComboboxSelected>>", lambda _e: self._on_provider_change())

        ttk.Label(cfg, text="Model:").grid(row=1, column=0, sticky="w", padx=(0, 4), pady=2)
        self.ai_model_cb = ttk.Combobox(cfg, textvariable=self.ai_model_var, values=AI_PROVIDERS["Ollama"]["models"])
        self.ai_model_cb.grid(row=1, column=1, sticky="ew", pady=2)

        self.ai_key_lbl = ttk.Label(cfg, text="API Key:")
        self.ai_key_ent = ttk.Entry(cfg, textvariable=self.ai_key_var, show="*")
        self.ai_url_lbl = ttk.Label(cfg, text="URL:")
        self.ai_url_ent = ttk.Entry(cfg, textvariable=self.ai_url_var)

        ttk.Checkbutton(cfg, text="Include active project & result context", variable=self.ai_ctx_var).grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(2, 0)
        )

        qbar = ttk.Frame(self.tab_ai)
        qbar.grid(row=1, column=0, sticky="ew", pady=(0, 4))
        ttk.Button(qbar, text="Interpret Result", command=lambda: self.send_quick_prompt("interpret")).pack(side="left", fill="x", expand=True, padx=(0, 2))
        ttk.Button(qbar, text="Suggest Model", command=lambda: self.send_quick_prompt("suggest")).pack(side="left", fill="x", expand=True, padx=2)
        ttk.Button(qbar, text="Clear", width=6, command=self.clear_chat).pack(side="left", padx=(2, 0))

        self.ai_chat = scrolledtext.ScrolledText(
            self.tab_ai, height=12, wrap="word", font=("Segoe UI", 9), state="disabled", bg="#ffffff", relief="solid", borderwidth=1
        )
        self.ai_chat.grid(row=3, column=0, sticky="nsew", pady=(0, 4))
        self.ai_chat.tag_config("user", foreground="#2459D6", font=("Segoe UI", 9, "bold"))
        self.ai_chat.tag_config("ai", foreground="#1E8E5A", font=("Segoe UI", 9, "bold"))
        self.ai_chat.tag_config("sys", foreground="#5A6575", font=("Segoe UI", 8, "italic"))
        self._append_chat("", "AI Assistant ready. Configure Ollama/Gemini/OpenAI/Claude and ask about your simulation.\n\n--- Privacy & Security Notice (v1.1) ---\n• API Keys: Transmitted via secure headers (e.g. x-goog-api-key, x-api-key, Bearer tokens); never logged in plain URL strings.\n• Secret Masking: Sensitive keys and authorization tokens are automatically redacted (***REDACTED***) in logs and error popups.\n• Research Data Privacy: Active project paths are sanitized to generic (<local>/...) placeholders before being sent to LLM providers.\n• Ollama: models whose name ends in ':cloud' or '-cloud' run on Ollama's servers, so your message and research context leave this computer. Other Ollama models run locally.\n", "sys")

        inp_f = ttk.Frame(self.tab_ai)
        inp_f.grid(row=4, column=0, sticky="ew")
        inp_f.columnconfigure(0, weight=1)
        self.ai_input = tk.Text(inp_f, height=3, wrap="word", font=("Segoe UI", 9), relief="solid", borderwidth=1)
        self.ai_input.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.ai_input.bind("<Return>", self._on_enter)
        self.btn_ai_send = ttk.Button(inp_f, text="Send", width=7, command=self.send_message)
        self.btn_ai_send.grid(row=0, column=1, sticky="ns")

        self._on_provider_change(keep_model=True)

    def _on_provider_change(self, keep_model: bool = False) -> None:
        info = AI_PROVIDERS.get(self.ai_provider_var.get(), AI_PROVIDERS["Ollama"])
        self.ai_model_cb["values"] = info["models"]
        if not keep_model or not self.ai_model_var.get():
            self.ai_model_var.set(info["default_model"])
        if not keep_model or not self.ai_url_var.get():
            self.ai_url_var.set(info["default_url"])

        if info["needs_key"]:
            self.ai_key_lbl.grid(row=2, column=0, sticky="w", padx=(0, 4), pady=2)
            self.ai_key_ent.grid(row=2, column=1, sticky="ew", pady=2)
        else:
            self.ai_key_lbl.grid_forget()
            self.ai_key_ent.grid_forget()

        if info["default_url"]:
            self.ai_url_lbl.grid(row=3, column=0, sticky="w", padx=(0, 4), pady=2)
            self.ai_url_ent.grid(row=3, column=1, sticky="ew", pady=2)
        else:
            self.ai_url_lbl.grid_forget()
            self.ai_url_ent.grid_forget()


    def _set_step_controls_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for btn in (self.btn_step_first, self.btn_step_prev, self.btn_step_next, self.btn_step_last):
            btn.configure(state=state)
        if not enabled:
            self.opt_step_lbl.configure(text="Opt Steps: -")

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
        parts = [f"Step {step_num} ({clamped + 1}/{len(self._opt_steps)})"]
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
        self.opt_step_lbl.configure(text=" | ".join(parts))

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
        tk.Label(box, text=head, font=("Segoe UI", 11, "bold"), bg=p["bg"], fg=p["ink"], anchor="w").pack(fill="x", pady=(4, 2))
        hl = tk.Label(box, text=hint, font=("Segoe UI", 9), bg=p["bg"], fg=p["muted"], anchor="w", justify="left")
        hl.pack(fill="x", pady=(0, 8))
        shadow, card = soft_card(box, p, tint="sky", pad=10)
        shadow.pack(fill="x")
        self.empty_steps = []
        for i, (text, cb) in enumerate(steps, 1):
            row = tk.Frame(card, bg=card.cget("bg"))
            row.pack(fill="x", pady=3)
            num = tk.Canvas(row, width=22, height=22, bg=card.cget("bg"), highlightthickness=0)
            num.create_oval(2, 2, 20, 20, fill=p["accent"], outline=p["accent"])
            num.create_text(11, 11, text=str(i), fill="#FFFFFF", font=("Segoe UI", 8, "bold"))
            num.pack(side="left", anchor="n", padx=(0, 8))
            lbl = tk.Label(row, text=text, font=("Segoe UI", 9, "underline" if cb else "normal"), bg=card.cget("bg"),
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
        self.inspector_text.delete("1.0", "end")
        self.inspector_text.insert("1.0", text)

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

    def send_quick_prompt(self, mode: str) -> None:
        if mode == "interpret":
            prompt = "Analyze the active structure and latest simulation metrics (EOS B0/V0, RDF peaks, or MD stability) scientifically."
        else:
            prompt = "Recommend the best MLIP family (MACE-MP, OMat24, MATPES r2SCAN, SevenNet, ORB_v2, MatterSim, CHGNet) for this system."
        self.ai_input.delete("1.0", "end")
        self.ai_input.insert("1.0", prompt)
        self.send_message()

    def send_message(self) -> None:
        if self.ai_busy:
            return
        msg = self.ai_input.get("1.0", "end").strip()
        if not msg:
            return
        prov = self.ai_provider_var.get()
        info = AI_PROVIDERS.get(prov, AI_PROVIDERS["Ollama"])
        key = self.ai_key_var.get().strip()
        if info["needs_key"] and not key:
            self._append_chat("System", "Please enter an API key or switch to local Ollama.\n\n", "sys")
            return

        self.ai_input.delete("1.0", "end")
        self._append_chat("You", msg + "\n\n", "user")
        self.ai_history.append(("user", msg))
        self.ai_busy = True
        self.btn_ai_send.configure(state="disabled")

        raw_ctx = self.context_provider() if (self.ai_ctx_var.get() and self.context_provider) else ""
        ctx = _sanitize_research_context(raw_ctx) if raw_ctx else ""
        sys_prompt = "You are a computational materials science and MLIP (MACE/ASE/EOS/MD/RDF) assistant. Be concise and accurate.\n\n" + ctx
        model = self.ai_model_var.get().strip() or info["default_model"]
        if prov == "Ollama" and _is_ollama_cloud_model(model) and model not in self._cloud_warned:
            self._cloud_warned.add(model)
            self._append_chat(
                "System",
                f"'{model}' is an Ollama cloud model: it runs on Ollama's servers, so this message and the "
                "research context leave your computer. / Bu bir Ollama bulut modelidir; mesaj ve araştırma "
                "bağlamı bilgisayarınızdan çıkar.\n\n",
                "sys",
            )
        base_url = self.ai_url_var.get().strip() or info["default_url"]
        hist = list(self.ai_history[-8:])

        def _worker() -> None:
            try:
                reply = self._call_backend(prov, model, key, base_url, sys_prompt, hist)
                self._ai_queue.put(("reply", reply))
            except Exception as exc:
                self._ai_queue.put(("error", _redact_secrets(str(exc), key)))

        threading.Thread(target=_worker, daemon=True).start()

    def _call_backend(self, provider: str, model: str, api_key: str, base_url: str, sys_prompt: str, history: list[tuple[str, str]]) -> str:
        if provider == "Gemini (Google AI)":
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            contents = [{"role": ("user" if r == "user" else "model"), "parts": [{"text": t}]} for r, t in history]
            payload = {"systemInstruction": {"parts": [{"text": sys_prompt}]}, "contents": contents}
            g_headers = {"Content-Type": "application/json"}
            if api_key:
                g_headers["x-goog-api-key"] = api_key
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=g_headers, method="POST")
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))["candidates"][0]["content"]["parts"][0]["text"]

        if provider == "Ollama":
            url = base_url.rstrip("/") + "/api/chat"
            msgs = [{"role": "system", "content": sys_prompt}] + [
                {"role": ("user" if r == "user" else "assistant"), "content": t} for r, t in history
            ]
            payload = {"model": model, "messages": msgs, "stream": False}
            o_headers = {"Content-Type": "application/json"}
            if api_key:
                o_headers["Authorization"] = f"Bearer {api_key}"
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=o_headers, method="POST")
            with urllib.request.urlopen(req, timeout=90) as resp:
                return json.loads(resp.read().decode("utf-8"))["message"]["content"]

        if provider == "Anthropic (Claude)":
            clean_base = (base_url or "https://api.anthropic.com").rstrip("/")
            url = clean_base if clean_base.endswith("/v1/messages") else (clean_base + ("/messages" if clean_base.endswith("/v1") else "/v1/messages"))
            c_msgs = [
                {"role": ("user" if r == "user" else "assistant"), "content": t}
                for r, t in history if r in ("user", "assistant")
            ]
            c_payload = {
                "model": model,
                "max_tokens": 2048,
                "system": sys_prompt,
                "messages": c_msgs,
            }
            c_headers = {
                "Content-Type": "application/json",
                "anthropic-version": "2023-06-01",
            }
            if api_key:
                c_headers["x-api-key"] = api_key
            req = urllib.request.Request(url, data=json.dumps(c_payload).encode("utf-8"), headers=c_headers, method="POST")
            with urllib.request.urlopen(req, timeout=75) as resp:
                data_obj = json.loads(resp.read().decode("utf-8"))
                blocks = data_obj.get("content") or []
                return "".join(b.get("text", "") for b in blocks if isinstance(b, dict))

        url = base_url.rstrip("/") + "/chat/completions"
        msgs = [{"role": "system", "content": sys_prompt}] + [
            {"role": ("user" if r == "user" else "assistant"), "content": t} for r, t in history
        ]
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        req = urllib.request.Request(url, data=json.dumps({"model": model, "messages": msgs}).encode("utf-8"), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))["choices"][0]["message"]["content"]

    def _poll_ai_queue(self) -> None:
        try:
            while True:
                kind, data = self._ai_queue.get_nowait()
                self.ai_busy = False
                self.btn_ai_send.configure(state="normal")
                if kind == "reply":
                    self.ai_history.append(("assistant", data))
                    self._append_chat("AI", data + "\n\n", "ai")
                else:
                    self._append_chat("Error", data + "\n\n", "sys")
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(120, self._poll_ai_queue)
