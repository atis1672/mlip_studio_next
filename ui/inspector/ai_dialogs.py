"""Windows for the AI assistant: AI settings, "this is exactly what will be sent" and the Interpret Result window.

Nothing leaves the computer without a click on Send in the preview window (``SendPreview``). The settings window
keeps the provider choice (Off / Claude / local server) and the key in the user's own settings folder.
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import scrolledtext, ttk

from services.ai import assistant
from services.i18n import i18n
from ui.textsize import fnt


def _t(key: str) -> str:
    return i18n.t(key)


def _pal() -> dict:
    from ui import theme
    return theme.palette()


def _place_over(win: tk.Toplevel, parent: tk.Misc, w: int, h: int) -> None:
    try:
        top = parent.winfo_toplevel()
        x = top.winfo_rootx() + max(0, (top.winfo_width() - w) // 2)
        y = top.winfo_rooty() + max(0, (top.winfo_height() - h) // 3)
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        x, y = max(0, min(x, sw - w)), max(0, min(y, sh - h - 40))
        win.geometry(f"{w}x{h}+{x}+{y}")
    except tk.TclError:
        win.geometry(f"{w}x{h}")


def _header(win: tk.Toplevel, title: str, sub: str) -> tk.Frame:
    p = _pal()
    head = tk.Frame(win, bg=p["bg"])
    head.pack(fill="x", padx=14, pady=(12, 6))
    tk.Label(head, text=title, font=fnt("Segoe UI", 12, "bold"), bg=p["bg"], fg=p["ink"], anchor="w").pack(fill="x")
    sl = tk.Label(head, text=sub, font=fnt("Segoe UI", 9), bg=p["bg"], fg=p["muted"], anchor="w", justify="left")
    sl.pack(fill="x")
    head.bind("<Configure>", lambda e: sl.configure(wraplength=max(200, e.width - 4)), add="+")
    return head


def status_line(settings: dict | None = None) -> str:
    """One line for the AI tab: which provider is on, and where the data would go."""
    s = settings or assistant.load_settings()
    p = s.get("provider", "off")
    if p == "claude":
        return _t("ai_status_claude").format(model=s.get("claude_model") or assistant.CLAUDE_MODELS[0])
    if p == "local":
        key = "ai_status_local" if assistant.is_local_url(s.get("local_url", "")) else "ai_status_remote"
        return _t(key).format(model=s.get("local_model", ""), url=s.get("local_url", ""))
    return _t("ai_status_off")


# ------------------------------------------------------------------------------------------- settings
class AISettingsWindow(tk.Toplevel):
    def __init__(self, parent: tk.Misc, on_saved=None) -> None:
        super().__init__(parent)
        self.on_saved = on_saved
        p = _pal()
        self.configure(bg=p["bg"])
        self.title(_t("ai_settings_title"))
        self.transient(parent.winfo_toplevel())
        _place_over(self, parent, 560, 520)
        self.minsize(460, 440)
        s = assistant.load_settings()
        self.provider = tk.StringVar(value=s["provider"])
        self.claude_model = tk.StringVar(value=s["claude_model"])
        self.claude_key = tk.StringVar(value=s["claude_key"])
        self.local_url = tk.StringVar(value=s["local_url"])
        self.local_model = tk.StringVar(value=s["local_model"])
        self.local_key = tk.StringVar(value=s["local_key"])

        _header(self, _t("ai_settings_title"), _t("ai_settings_sub"))
        body = ttk.Frame(self, padding=(14, 0, 14, 0))
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)
        r = 0
        for val, key in (("off", "ai_prov_off"), ("claude", "ai_prov_claude"), ("local", "ai_prov_local")):
            ttk.Radiobutton(body, text=_t(key), value=val, variable=self.provider,
                            command=self._sync).grid(row=r, column=0, columnspan=2, sticky="w", pady=2)
            r += 1
        self.claude_box = ttk.LabelFrame(body, text="Claude (Anthropic API)", padding=8)
        self.claude_box.grid(row=r, column=0, columnspan=2, sticky="ew", pady=(8, 4)); r += 1
        self.claude_box.columnconfigure(1, weight=1)
        ttk.Label(self.claude_box, text=_t("ai_model")).grid(row=0, column=0, sticky="w", padx=(0, 6), pady=2)
        ttk.Combobox(self.claude_box, textvariable=self.claude_model, values=list(assistant.CLAUDE_MODELS)).grid(
            row=0, column=1, sticky="ew", pady=2)
        ttk.Label(self.claude_box, text=_t("ai_key")).grid(row=1, column=0, sticky="w", padx=(0, 6), pady=2)
        self.key_entry = ttk.Entry(self.claude_box, textvariable=self.claude_key, show="•")
        self.key_entry.grid(row=1, column=1, sticky="ew", pady=2)
        ttk.Button(self.claude_box, text=_t("ai_remove_key"), command=lambda: self.claude_key.set("")).grid(
            row=1, column=2, padx=(6, 0))
        ttk.Label(self.claude_box, text=_t("ai_key_note"), foreground=p["muted"], wraplength=470,
                  justify="left").grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))

        self.local_box = ttk.LabelFrame(body, text=_t("ai_local_box"), padding=8)
        self.local_box.grid(row=r, column=0, columnspan=2, sticky="ew", pady=4); r += 1
        self.local_box.columnconfigure(1, weight=1)
        for i, (lbl, var, show) in enumerate(((_t("ai_url"), self.local_url, ""), (_t("ai_model"), self.local_model, ""),
                                               (_t("ai_key_opt"), self.local_key, "•"))):
            ttk.Label(self.local_box, text=lbl).grid(row=i, column=0, sticky="w", padx=(0, 6), pady=2)
            ttk.Entry(self.local_box, textvariable=var, show=show).grid(row=i, column=1, sticky="ew", pady=2)
        self.remote_warn = ttk.Label(self.local_box, text=_t("ai_remote_warn"), foreground=p["warn"], wraplength=470,
                                     justify="left")
        self.local_url.trace_add("write", lambda *_a: self._sync())

        bar = ttk.Frame(self, padding=(14, 8, 14, 12))
        bar.pack(fill="x", side="bottom")
        ttk.Button(bar, text=_t("ai_cancel"), command=self.destroy).pack(side="right")
        ttk.Button(bar, text=_t("ai_save"), style="Accent.TButton", command=self.save).pack(side="right", padx=(0, 6))
        self._sync()

    def _sync(self) -> None:
        prov = self.provider.get()
        for box, on in ((self.claude_box, prov == "claude"), (self.local_box, prov == "local")):
            for w in box.winfo_children():
                try:
                    w.configure(state="normal" if on else "disabled")
                except tk.TclError:
                    pass
        if prov == "local" and self.local_url.get().strip() and not assistant.is_local_url(self.local_url.get()):
            self.remote_warn.grid(row=3, column=0, columnspan=2, sticky="w", pady=(4, 0))
        else:
            self.remote_warn.grid_remove()

    def save(self) -> dict:
        data = assistant.save_settings({"provider": self.provider.get(), "claude_model": self.claude_model.get(),
                                        "claude_key": self.claude_key.get(), "local_url": self.local_url.get(),
                                        "local_model": self.local_model.get(), "local_key": self.local_key.get()})
        if self.on_saved:
            self.on_saved(data)
        self.destroy()
        return data


# ------------------------------------------------------------------------------------- send preview
class SendPreview(tk.Toplevel):
    """Shows exactly what will be sent. Only the Send button sends; closing the window sends nothing."""

    def __init__(self, parent: tk.Misc, req: dict, on_reply, on_error=None, opener=None, on_sent=None) -> None:
        super().__init__(parent)
        self.req, self.on_reply, self.on_error, self.opener, self.on_sent = req, on_reply, on_error, opener, on_sent
        self.sent = False
        p = _pal()
        self.configure(bg=p["bg"])
        self.title(_t("ai_preview_title"))
        self.transient(parent.winfo_toplevel())
        _place_over(self, parent, 720, 560)
        self.minsize(520, 380)
        where = req["url"]
        if req["provider"] == "local" and not assistant.is_local_url(where):
            sub = _t("ai_preview_sub_remote").format(url=where)
        elif req["provider"] == "local":
            sub = _t("ai_preview_sub_local").format(url=where)
        else:
            sub = _t("ai_preview_sub_claude")
        _header(self, _t("ai_preview_title"), sub)
        bar = ttk.Frame(self, padding=(14, 8, 14, 12))
        bar.pack(fill="x", side="bottom")
        self.text = scrolledtext.ScrolledText(self, wrap="word", font=fnt("Consolas", 9), relief="solid", borderwidth=1,
                                              bg=p["field"], fg=p["ink"], insertbackground=p["ink"])
        self.text.pack(fill="both", expand=True, padx=14)
        self.text.insert("1.0", assistant.preview_text(req))
        self.text.configure(state="disabled")
        self.status = ttk.Label(bar, text="", foreground=p["muted"])
        self.status.pack(side="left")
        ttk.Button(bar, text=_t("ai_cancel"), command=self.destroy).pack(side="right")
        self.btn_send = ttk.Button(bar, text=_t("ai_send"), style="Accent.TButton", command=self.send)
        self.btn_send.pack(side="right", padx=(0, 6))
        self.bind("<Escape>", lambda _e: self.destroy())
        self.btn_send.focus_set()

    def preview(self) -> str:
        return self.text.get("1.0", "end-1c")

    def send(self) -> None:
        if self.sent:
            return
        self.sent = True
        self.btn_send.configure(state="disabled")
        self.status.configure(text=_t("ai_sending"))
        if self.on_sent:
            self.on_sent()
        req, opener, host = self.req, self.opener, self.master
        result: dict = {}

        def work() -> None:
            try:
                result["reply"] = assistant.send(req, opener)
            except assistant.AIError as exc:
                result["error"] = str(exc)

        th = threading.Thread(target=work, daemon=True)
        th.start()

        def poll() -> None:
            if th.is_alive():
                host.after(100, poll)
                return
            if "reply" in result:
                self.on_reply(result["reply"])
            elif self.on_error:
                self.on_error(result.get("error", ""))
        host.after(100, poll)
        if self.winfo_exists():
            self.destroy()


def ask(parent: tk.Misc, question: str, context: str, history, on_reply, on_error, on_not_ready=None, opener=None,
        on_sent=None):
    """Build the request from the saved settings and show the preview. Returns the preview window, or None when
    the assistant is off or not set up (``on_not_ready`` gets the reason text)."""
    settings = assistant.load_settings()
    ok, why = assistant.ready(settings)
    if not ok:
        if on_not_ready:
            on_not_ready(_t(why))
        return None
    req = assistant.build_request(settings, question, context, history)
    return SendPreview(parent, req, on_reply, on_error, opener, on_sent)


# ----------------------------------------------------------------------------------- interpret result
class InterpretWindow(tk.Toplevel):
    """Offline checks of the finished calculations (always), plus "Ask the AI too..." when a provider is on."""

    def __init__(self, parent: tk.Misc, lines: list[str], on_ask=None, on_note=None) -> None:
        super().__init__(parent)
        p = _pal()
        self.configure(bg=p["bg"])
        self.title(_t("ai_interp_title"))
        self.transient(parent.winfo_toplevel())
        _place_over(self, parent, 680, 460)
        self.minsize(460, 300)
        self.lines = list(lines)
        _header(self, _t("ai_interp_title"), _t("ai_interp_sub"))
        bar = ttk.Frame(self, padding=(14, 8, 14, 12))
        bar.pack(fill="x", side="bottom")
        self.text = scrolledtext.ScrolledText(self, wrap="word", font=fnt("Segoe UI", 9), relief="solid", borderwidth=1,
                                              bg=p["field"], fg=p["ink"])
        self.text.pack(fill="both", expand=True, padx=14)
        for tag, col in (("ok", p["ok"]), ("warn", p["warn"]), ("err", p["err"])):
            self.text.tag_configure(tag, foreground=col)
        for ln in self.lines:
            tag = {"✓": "ok", "⚠": "warn", "✗": "err"}.get(ln[:1], "")
            self.text.insert("end", ln + "\n\n", tag)
        self.text.configure(state="disabled")
        ttk.Button(bar, text=_t("ai_close"), command=self.destroy).pack(side="right")
        if on_note:
            ttk.Button(bar, text=_t("ai_to_notes"), command=lambda: on_note(self.lines)).pack(side="right", padx=(0, 6))
        ok, _why = assistant.ready(assistant.load_settings())
        self.btn_ask = None
        if on_ask and ok:
            self.btn_ask = ttk.Button(bar, text=_t("ai_ask_too"), style="Accent.TButton",
                                      command=lambda: on_ask(self.lines))
            self.btn_ask.pack(side="left")
        elif on_ask:
            ttk.Label(bar, text=_t("ai_offline_only"), foreground=p["muted"]).pack(side="left")
