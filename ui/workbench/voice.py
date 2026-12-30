"""Voice commands in the Workbench (plan stage 40): the Listen button and F9 (hold to talk), the recogniser
running in the background, and Tools > Voice Commands (engine, model download, the list of commands).

What is heard goes through core.voice.commands.match; a command that stops work or closes windows asks first.
Recognition runs on this computer; no audio leaves it.
"""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from core.voice import commands as C
from core.voice import models as M
from services.i18n import i18n
from services.i18n.i18n import t
from ui import icons
from ui.textsize import fit_table

PTT_KEY = "Ctrl+Space"         # the default; the key is chosen in Tools > Voice Commands (models.PTT_KEYS)


class VoiceController:
    def __init__(self, app) -> None:
        self.app = app
        self.root = app.root
        self.recorder = None
        self.listening = False
        self._try_only = False
        self._q: queue.Queue = queue.Queue()
        self._recognizers: dict[tuple, object] = {}
        self._release_job = None
        self._bound: tuple[str, str] | None = None
        self.last_heard = ""
        self.last_command: str | None = None
        self.on_heard = None          # the settings window's "Try" shows the words here
        self.on_status = None         # ... and every message about listening (nothing heard, mic blocked, errors)
        self.make_recorder = lambda auto: __import__("core.voice.listen", fromlist=["Recorder"]).Recorder(auto_stop=auto)

    # ------------------------------------------------------------------------------------------------ setup
    def install(self) -> "VoiceController":
        self.bind_key(self.settings()["ptt_key"])
        return self

    def bind_key(self, key: str) -> tuple[str, str]:
        """Binds the hold-to-talk key for the whole program (any window in front), replacing the earlier one."""
        if self._bound:
            for seq in self._bound:
                try:
                    self.root.unbind_all(seq)
                except tk.TclError:
                    pass
        press, release = M.key_sequences(key)
        self.root.bind_all(press, self._ptt_press)
        self.root.bind_all(release, self._ptt_release)
        self._bound = (press, release)
        return self._bound

    def key_name(self) -> str:
        return self.settings()["ptt_key"]

    def settings(self) -> dict:
        return M.load_settings()

    def lang(self) -> str:
        return "tr" if i18n.get_language() == "tr" else "en"

    def say(self, msg: str) -> None:
        """A message about listening: the status line, and the Voice Commands window while it is trying."""
        self.app.status_var.set(msg)
        if self.on_status:
            try:
                self.on_status(msg)
            except Exception:
                pass

    def ready(self) -> tuple[bool, str]:
        """(True, "") when listening can start; else (False, the reason to show)."""
        s = self.settings()
        if s["engine"] == "off":
            return False, t("vc_is_off")
        miss = M.libs_missing(s["engine"])
        if miss:
            return False, t("vc_frozen" if M.frozen() else "vc_libs_missing", p=", ".join(miss))
        if not M.model_ready(s["engine"], self.lang(), s["whisper_size"]):
            return False, t("vc_need_model")
        return True, ""

    # ------------------------------------------------------------------------------------------------ listening
    def listen(self, auto_stop: bool = True, try_only: bool = False) -> bool:
        if self.listening:
            return False
        ok, why = self.ready()
        if not ok:
            self.say(why)
            return False
        try:
            self.recorder = self.make_recorder(auto_stop)
            self.recorder.start()
        except Exception as exc:
            self.recorder = None
            self.say(t("vc_mic_error", e=exc))
            return False
        self.listening, self._try_only = True, try_only
        self._sync_button()
        dev = str(getattr(self.recorder, "device", "") or "")
        self.say(t("vc_listening") + (f"  ({dev})" if dev else ""))
        self.root.after(100, self._poll_recorder)
        return True

    def stop_listening(self) -> None:
        if not self.listening or self.recorder is None:
            return
        rec, self.recorder = self.recorder, None
        self.listening = False
        self._sync_button()
        pcm = rec.stop()
        if getattr(rec, "silent", False):
            # not one sample above the floor: Windows blocks the microphone, it is muted, or another device is default
            self.say(t("vc_mic_silent", d=str(getattr(rec, "device", "") or "?")))
            return
        threading.Thread(target=self._recognise, args=(pcm, True), daemon=True).start()
        self.root.after(100, self._poll_results)

    def _poll_recorder(self) -> None:
        if not self.listening or self.recorder is None:
            return
        if self.recorder.finished.is_set():
            self.stop_listening()
        else:
            self.root.after(100, self._poll_recorder)

    def _ptt_press(self, _e=None):
        if self._release_job is not None:            # a held key repeats press/release on some systems
            self.root.after_cancel(self._release_job)
            self._release_job = None
            return "break"
        if not self.listening:
            self.listen(auto_stop=False)
        return "break"

    def _ptt_release(self, _e=None):
        if self.listening:
            self._release_job = self.root.after(150, self._ptt_end)
        return "break"

    def _ptt_end(self) -> None:
        self._release_job = None
        self.stop_listening()

    # ------------------------------------------------------------------------------------------------ recognition
    def recognizer(self):
        s = self.settings()
        key = (s["engine"], self.lang(), s["whisper_size"])
        if key not in self._recognizers:
            from core.voice.listen import make_recognizer
            self._recognizers.clear()
            self._recognizers[key] = make_recognizer(s["engine"], M.model_dir(*key), self.lang(), C.vocabulary(self.lang()))
        return self._recognizers[key]

    def _recognise(self, pcm: bytes, heard: bool) -> None:
        if not pcm or not heard:
            self._q.put(("none", ""))
            return
        try:
            self._q.put(("text", self.recognizer().transcribe(pcm)))
        except Exception as exc:
            self._q.put(("error", str(exc)))

    def _poll_results(self) -> None:
        try:
            kind, payload = self._q.get_nowait()
        except queue.Empty:
            self.root.after(100, self._poll_results)
            return
        if kind == "ai":
            self.run_plan(*payload)
        elif kind == "none":
            self.say(t("vc_nothing_heard"))
        elif kind == "error":
            self.say(t("vc_recog_error", e=payload))
        else:
            self.handle_text(payload, run=not self._try_only)

    def handle_text(self, text: str, run: bool = True) -> str | None:
        """Matches what was heard and (with ``run``) does it; returns the command's id or None."""
        self.last_heard, self.last_command = text, None
        if self.on_heard:
            try:
                self.on_heard(text)
            except Exception:
                pass
        if not text.strip():
            self.say(t("vc_nothing_heard"))
            return None
        cmd, _score = C.match(text, self.lang())
        if cmd is None:
            if run and self.settings().get("ai_free") == "on":
                self.ask_ai(text)                            # free-form: the AI provider plans the steps (stage 42a)
                return None
            self.say(t("vc_not_understood", t=text))     # says what was heard and to say "command list"
            return None
        what = t(f"vc_do_{cmd.id}")
        self.say(t("vc_heard", t=text, c=what))
        if not run:
            return cmd.id
        if cmd.confirm and not self.ask(text, what):
            return None
        self.last_command = cmd.id
        try:
            self.actions()[cmd.id]()
        except Exception as exc:
            self.app.status_var.set(t("vc_recog_error", e=exc))
        return cmd.id

    # ------------------------------------------------------------------------------------------------ free-form (42a)
    def ai_lists(self):
        from core.models.model_registry import MODELS
        from core.workflow.calc_catalog import CALCS
        models = [(m.key, m.name) for m in MODELS if not m.custom]
        calcs = [c.id for c in CALCS if c.implemented]
        return models, calcs

    def ask_ai(self, text: str, sender=None) -> bool:
        """Sends the sentence and the list of actions to the AI provider in the background; the answer comes back
        as a plan that runs only after the user's yes. ``sender`` replaces the network in tests."""
        from core.voice import ai_commands as AC
        from services.ai import assistant as A
        s = A.load_settings()
        ok, why = A.ready(s)
        if not ok:
            self.say(t("vc_ai_not_ready", t=text))
            return False
        models, calcs = self.ai_lists()
        try:
            req = A.build_request(s, text, system=AC.system_prompt(models, calcs, self.lang()), max_tokens=4000)
        except A.AIError as exc:
            self.say(t("vc_recog_error", e=exc))
            return False
        self.say(t("vc_ai_asking", t=text))
        send = sender or A.send

        def work():
            try:
                self._q.put(("ai", (text, send(req))))
            except Exception as exc:            # AIError carries no key
                self._q.put(("error", str(exc)))
        threading.Thread(target=work, daemon=True).start()
        self.root.after(100, self._poll_results)
        return True

    def describe(self, step: dict) -> str:
        from core.models.model_registry import get_model
        if step["do"] == "select_model":
            m = get_model(step["model"])
            return t("vc_ai_model", m=m.name if m else step["model"])
        if step["do"] == "select_calcs":
            return t("vc_ai_calcs", c=", ".join(t(f"calc_{c}") for c in step["calcs"]))
        return t(f"vc_do_{step['do']}")

    def run_plan(self, text: str, reply: str) -> list[str]:
        """Checks the AI's answer, shows the plan, and on Yes carries it out; returns the steps done."""
        from core.voice import ai_commands as AC
        models, calcs = self.ai_lists()
        steps, said = AC.parse_reply(reply, {k for k, _n in models}, set(calcs))
        if not steps:
            self.say(t("vc_ai_nothing", t=text, s=said or "-"))
            return []
        lines = "\n".join(f"{i}. {self.describe(st)}" for i, st in enumerate(steps, 1))
        if not self.confirm_plan(text, lines, said, AC.needs_care(steps)):
            self.say(t("vc_ai_declined"))
            return []
        done = []
        panel = self.app.compute_panel
        acts = self.actions()
        for st in steps:
            try:
                if st["do"] == "select_model":
                    panel.select_model(st["model"])
                elif st["do"] == "select_calcs":
                    panel.set_selection(st["calcs"])
                else:
                    acts[st["do"]]()
                done.append(st["do"])
            except Exception as exc:
                self.say(t("vc_recog_error", e=exc))
                break
        self.last_command = done[-1] if done else None
        self.say(t("vc_ai_done", t=text, n=len(done)))
        return done

    def confirm_plan(self, text: str, lines: str, said: str, care: bool) -> bool:
        msg = t("vc_ai_confirm", t=text, s=said, p=lines) + ("\n\n" + t("vc_ai_care") if care else "")
        return messagebox.askyesno(t("vc_confirm_title"), msg, parent=self.root, icon="warning" if care else "question",
                                   default="no" if care else "yes")

    def ask(self, text: str, what: str) -> bool:
        return messagebox.askyesno(t("vc_confirm_title"), t("vc_confirm", t=text, c=what), parent=self.root,
                                   icon="warning", default="no")

    # ------------------------------------------------------------------------------------------------ actions
    def actions(self) -> dict:
        a = self.app
        vw = lambda: a.viewer_3d
        sc = a.shortcuts

        def stop():
            return sc.do_stop(ask=False)       # the voice command already asked

        def theme(mode):
            return a.set_theme(mode)

        def tab_3d(fn):
            a.center_tabs.select(a.viewer_3d)
            return fn()

        return {
            "run": sc.do_run, "stop": stop, "queue": a.run_queued_jobs,
            "setup": lambda: a.compute_panel.open_setup_window(), "load": sc.do_open,
            "results": a.open_last_workflow_results, "cascade": a.child_windows.cascade,
            "tile": lambda: a.child_windows.tile("vertical"), "close_all": a.child_windows.close_all,
            "fit": lambda: tab_3d(vw().fit_view), "rotate": lambda: tab_3d(vw().rotate_step),
            "cell_only": lambda: tab_3d(lambda: vw().set_cell_mode("cell")),
            "image_atoms": lambda: tab_3d(lambda: vw().set_cell_mode("images")),
            "file_atoms": lambda: tab_3d(lambda: vw().set_cell_mode("file")),
            "labels_on": lambda: tab_3d(lambda: vw().set_labels("element")),
            "labels_off": lambda: tab_3d(lambda: vw().set_labels("off")),
            "save": sc.do_save, "report": a.generate_project_report_pdf, "help": sc.do_help, "shortcuts": sc.do_list,
            "close": self._close_active, "commands": a.open_voice_window,
            "dark": lambda: theme("dark"), "light": lambda: theme("light"), "al": a.open_al_workspace,
            "jobs": a.toggle_jobs_panel, "xrd": a.open_xrd, "pores": a.open_pores, "analysis": a.open_analysis,
            "screening": a.open_screening,
            "builder": a.open_builder,
            "crystal": a.open_crystal,
            "molecule": a.open_molecule,
        }

    def _close_active(self):
        title = self.app.child_windows.close_active()
        if title is None:
            self.say(t("vc_no_window"))
        return title

    # ------------------------------------------------------------------------------------------------ the button
    def _sync_button(self) -> None:
        btn = getattr(self.app, "btn_voice", None)
        if btn is not None and btn.winfo_exists():
            btn.configure(text=t("vc_listening") if self.listening else t("vc_listen"))
            icons.put(btn, "mic", "err" if self.listening else "ink")

    def on_button(self) -> None:
        if self.listening:
            self.stop_listening()
        else:
            self.listen(auto_stop=True)


class VoiceWindow(tk.Toplevel):
    """Tools > Voice Commands: the engine, the model (downloaded once, with progress) and the list of commands."""

    def __init__(self, master, app=None) -> None:
        super().__init__(master)
        self.app = app
        self.title(t("vc_title"))
        self.transient(master.winfo_toplevel())
        self.geometry("860x640")
        self.minsize(600, 460)
        s = M.load_settings()
        self.engine = tk.StringVar(master=self, value=s["engine"])
        self.size = tk.StringVar(master=self, value=s["whisper_size"])
        self.status_var = tk.StringVar(master=self, value="")
        self.heard_var = tk.StringVar(master=self, value="")
        self._cancel = threading.Event()
        self._q: queue.Queue = queue.Queue()
        self.downloading = False
        self._build()
        self.refresh()
        self.protocol("WM_DELETE_WINDOW", self.close)
        try:
            from ui import theme
            theme.follow(self)
        except Exception:
            pass

    def lang(self) -> str:
        return "tr" if i18n.get_language() == "tr" else "en"

    def _build(self) -> None:
        frm = ttk.Frame(self, padding=10)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(6, weight=1)
        intro = ttk.Label(frm, text=t("vc_intro", k=M.load_settings()["ptt_key"]), justify="left")
        self.intro = intro
        intro.grid(row=0, column=0, sticky="ew")
        frm.bind("<Configure>", lambda e: intro.configure(wraplength=max(300, e.width - 34)), add="+")
        box = ttk.Labelframe(frm, text=t("vc_engine"), padding=8)
        box.grid(row=1, column=0, sticky="ew", pady=(8, 4))
        self.rb = {}
        for i, (key, txt) in enumerate((("off", t("vc_off")),
                                         ("vosk", t("vc_vosk", mb=M.model_mb("vosk", self.lang()))),
                                         ("whisper", t("vc_whisper")))):
            self.rb[key] = ttk.Radiobutton(box, text=txt, value=key, variable=self.engine, command=self._on_change)
            self.rb[key].grid(row=0, column=i, sticky="w", padx=(0, 18))
        sz = ttk.Frame(box)
        sz.grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(sz, text=t("vc_size") + ":").pack(side="left")
        self.size_cb = ttk.Combobox(sz, state="readonly", width=22, textvariable=self.size,
                                    values=list(M.WHISPER_SIZES))
        self.size_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_change())
        self.size_cb.pack(side="left", padx=6)
        self.size_mb = ttk.Label(sz, text="")
        self.size_mb.pack(side="left")
        ttk.Label(box, text=t("vc_lang", l="Türkçe" if self.lang() == "tr" else "English")).grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ky = ttk.Frame(box)
        ky.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        ttk.Label(ky, text=t("vc_key") + ":").pack(side="left")
        self.key = tk.StringVar(master=self, value=M.load_settings()["ptt_key"])
        self.key_cb = ttk.Combobox(ky, state="readonly", width=12, textvariable=self.key, values=list(M.PTT_KEYS))
        self.key_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_key())
        self.key_cb.pack(side="left", padx=6)
        note = ttk.Label(box, text=t("vc_key_note"), style="Muted.TLabel", justify="left")
        note.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(2, 0))
        # free-form speech through the AI provider (stage 42a): off by default, says what is sent
        self.ai_free = tk.BooleanVar(master=self, value=M.load_settings()["ai_free"] == "on")
        self.chk_ai = ttk.Checkbutton(box, text=t("vc_ai_free"), variable=self.ai_free, command=self._on_ai_free)
        self.chk_ai.grid(row=5, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ai_note = ttk.Label(box, text=t("vc_ai_free_note"), style="Muted.TLabel", justify="left")
        ai_note.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(2, 0))
        box.bind("<Configure>", lambda e: [w.configure(wraplength=max(300, e.width - 20)) for w in (note, ai_note)],
                 add="+")
        mdl = ttk.Frame(frm)
        mdl.grid(row=2, column=0, sticky="ew", pady=4)
        mdl.columnconfigure(0, weight=1)
        self.model_lbl = ttk.Label(mdl, text="", justify="left")
        self.model_lbl.grid(row=0, column=0, sticky="w")
        self.btn_dl = ttk.Button(mdl, text=t("vc_download"), command=self.download)
        self.btn_dl.grid(row=0, column=1, padx=4)
        self.btn_cancel = ttk.Button(mdl, text=t("vc_cancel"), command=self._cancel.set, state="disabled")
        self.btn_cancel.grid(row=0, column=2)
        self.progress = ttk.Progressbar(frm, mode="determinate", maximum=100)
        self.progress.grid(row=3, column=0, sticky="ew", pady=(2, 2))
        ttk.Label(frm, textvariable=self.status_var).grid(row=4, column=0, sticky="w")
        tr = ttk.Frame(frm)
        tr.grid(row=5, column=0, sticky="ew", pady=(6, 4))
        self.btn_try = ttk.Button(tr, text=t("vc_test"), command=self.try_listen)
        self.btn_try.pack(side="left")
        # long messages (a blocked microphone) wrap instead of running off the window
        ttk.Label(tr, textvariable=self.heard_var, wraplength=640, justify="left").pack(side="left", fill="x", expand=True,
                                                                                      padx=10)
        lst = ttk.Frame(frm)
        lst.grid(row=6, column=0, sticky="nsew")
        self.table = ttk.Treeview(lst, columns=("say", "does"), show="headings", height=10)
        self.table.heading("say", text=t("vc_col_say"))
        self.table.heading("does", text=t("vc_col_does"))
        self.table.column("say", width=380)
        self.table.column("does", width=360)
        fit_table(self.table)
        ys = ttk.Scrollbar(lst, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        for c in C.COMMANDS:
            self.table.insert("", "end", values=(" / ".join(C.phrases(c, self.lang())),
                                                 t(f"vc_do_{c.id}") + (t("vc_asks") if c.confirm else "")))
        end = ttk.Frame(frm)
        end.grid(row=7, column=0, sticky="ew", pady=(8, 0))
        ttk.Button(end, text=t("po_close"), command=self.close).pack(side="right")
        self.lic_lbl = ttk.Label(end, text="", foreground="")
        self.lic_lbl.pack(side="left")

    def refresh(self) -> None:
        eng, size, lang = self.engine.get(), self.size.get(), self.lang()
        self.size_cb.configure(state="readonly" if eng == "whisper" else "disabled")
        self.size_mb.configure(text=f"~{M.WHISPER_MB.get(size, 0)} MB")
        if eng == "off":
            self.model_lbl.configure(text="")
            self.btn_dl.configure(state="disabled")
            self.btn_try.configure(state="disabled")
            self.lic_lbl.configure(text="")
            return
        miss = M.libs_missing(eng)
        ready = M.model_ready(eng, lang, size)
        if miss:
            msg = t("vc_frozen" if M.frozen() else "vc_libs_missing", p=", ".join(miss))
        elif ready:
            msg = t("vc_model_ready", d=M.model_dir(eng, lang, size))
        else:
            msg = t("vc_model_missing", mb=M.model_mb(eng, lang, size))
        self.model_lbl.configure(text=msg)
        self.btn_dl.configure(state="disabled" if (self.downloading or ready) else "normal")
        self.btn_try.configure(state="normal" if (ready and not miss) else "disabled")
        self.lic_lbl.configure(text=t("vc_licence", l=M.LICENCES.get(eng, "")))

    def _on_ai_free(self) -> None:
        M.save_settings(ai_free="on" if self.ai_free.get() else "off")

    def _on_key(self) -> None:
        """A new hold-to-talk key: saved, bound at once in every window, and the texts that name it follow."""
        M.save_settings(ptt_key=self.key.get())
        ctl = getattr(self.app, "voice", None)
        if ctl is not None:
            ctl.bind_key(self.key.get())
        self.intro.configure(text=t("vc_intro", k=self.key.get()))

    def _on_change(self) -> None:
        M.save_settings(engine=self.engine.get(), whisper_size=self.size.get())
        if self.app is not None and hasattr(self.app, "_sync_voice_button"):
            self.app._sync_voice_button()
        self.refresh()

    # ------------------------------------------------------------------------------------------------ download
    def download(self, opener=None) -> None:
        if self.downloading:
            return
        eng, size, lang = self.engine.get(), self.size.get(), self.lang()
        self.downloading = True
        self._cancel.clear()
        self.btn_cancel.configure(state="normal")
        self.refresh()
        kw = {"opener": opener} if opener is not None else {}

        def work():
            try:
                d = M.download(eng, lang, size, progress=lambda a, b: self._q.put(("p", a, b)), cancel=self._cancel.is_set, **kw)
                self._q.put(("done", str(d), 0))
            except M.Cancelled:
                self._q.put(("cancelled", "", 0))
            except Exception as exc:
                self._q.put(("error", str(exc), 0))

        threading.Thread(target=work, daemon=True).start()
        self.after(100, self._poll)

    def _poll(self) -> None:
        last = None
        while True:
            try:
                last = self._q.get_nowait()
            except queue.Empty:
                break
            if last[0] == "p":
                a, b = last[1], last[2]
                self.progress.configure(value=100.0 * a / b if b else 0)
                self.status_var.set(t("vc_downloading", a=f"{a / 1e6:.1f}", b=f"{b / 1e6:.0f}"))
                last = None
            else:
                break
        if last is None:
            if self.winfo_exists():
                self.after(150, self._poll)
            return
        kind, payload = last[0], last[1]
        self.downloading = False
        self.btn_cancel.configure(state="disabled")
        if kind == "done":
            self.progress.configure(value=100)
            self.status_var.set(t("vc_downloaded", d=payload))
        elif kind == "cancelled":
            self.progress.configure(value=0)
            self.status_var.set(t("vc_download_cancelled"))
        else:
            self.status_var.set(t("vc_download_failed", e=payload))
        self.refresh()

    # ------------------------------------------------------------------------------------------------ try
    def try_listen(self) -> None:
        ctl = getattr(self.app, "voice", None)
        if ctl is None:
            return
        ctl.on_heard = None
        ctl.on_status = self.heard_var.set       # every message (listening, heard, nothing heard, mic blocked) shows here
        ctl.listen(auto_stop=True, try_only=True)

    def close(self) -> None:
        self._cancel.set()
        ctl = getattr(self.app, "voice", None)
        if ctl is not None:
            ctl.on_heard = None
            ctl.on_status = None
        self.destroy()
