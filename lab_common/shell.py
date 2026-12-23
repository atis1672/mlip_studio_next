"""The window that every laboratory of the family uses (see LabApp)."""
from __future__ import annotations

import csv
import os
import queue
import sys
import tempfile
import threading
import time
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import numpy as np

from lab_common import theme
from lab_common.settings import save_language, shared_language
from lab_common.view3d import Plot, View3D


class LabApp:
    """The window of a laboratory: tabs, a form and results on the left, the picture, three graphs and a command line.
    A laboratory gives the names below, its texts and its command words."""
    NAME = "Laboratory"                       # in the title of saved files and of error messages
    FILES = "lab_"                            # start of the names of saved files
    PAGES: dict = {}                          # key -> class of the page, in the order of the tabs
    HELP = ("", "")                           # Turkish, English
    commands = None                           # module with parse(sentence) and vocabulary(language)

    def text(self, key, **kw) -> str:         # texts of the laboratory
        raise NotImplementedError

    def route(self, d: dict) -> str | None:   # the page that a command without a page name belongs to
        return None

    def also(self, act, val) -> None: ...     # actions of a command that only this laboratory knows

    def describe(self, act, val) -> str:
        return f"{act}={val:g}" if isinstance(val, float) else f"{act}={val}" if val is not None else act

    def __init__(self, root, page: str | None = None):
        self.root = root
        self.q: queue.Queue = queue.Queue()
        self.job, self.stop_flag = 0, threading.Event()
        self.worker = None
        self.speed, self._clicked, self.recorder, self._rec = 1.0, 0.0, None, None
        self.failed = None                    # the last unexpected error, for the self-test
        self.lang = shared_language()
        self.page = None
        self._after = None
        try:
            from lab_common.icon import apply_app_icon
            apply_app_icon(root)
        except Exception:
            pass
        root.minsize(900, 600)
        w, h = min(1320, root.winfo_screenwidth() - 40), min(840, root.winfo_screenheight() - 90)
        root.geometry(f"{w}x{h}+15+10")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-space>", lambda _e: (self.listen(), "break")[1])
        self.build(page if page in self.PAGES else next(iter(self.PAGES)))
        self._last = time.time()
        self.loop()

    def t(self, key, **kw):
        return self.text(key, **kw)

    # ------------------------------------------------------------------ layout
    def build(self, page):
        root = self.root
        for w in root.winfo_children():
            w.destroy()
        self.pal = p = theme.palette()
        theme.apply_ttk(root, p)
        root.configure(bg=p["bg"])
        root.title(self.t("title") + " · MLIP Active Learning Studio")
        top = tk.Frame(root, bg=p["surface"], highlightbackground=p["line"], highlightthickness=1, padx=10, pady=6)
        top.pack(fill="x", padx=8, pady=(8, 4))
        self.tabs = {}
        for k in self.PAGES:
            b = tk.Button(top, text=self.t(k), relief="flat", bd=0, padx=14, pady=6, cursor="hand2", font=(theme.FONT, 10, "bold"), command=lambda k=k: self.show_page(k))
            b.pack(side="left", padx=(0, 4))
            self.tabs[k] = b
        self.lang_box = ttk.Combobox(top, values=["TR", "EN"], width=4, state="readonly")
        self.lang_box.set(self.lang.upper())
        self.lang_box.bind("<<ComboboxSelected>>", lambda _e: self.set_language(self.lang_box.get().lower()))
        self.lang_box.pack(side="right")
        ttk.Button(top, text=self.t("help"), command=self.help).pack(side="right", padx=6)

        cmd = tk.Frame(root, bg=p["surface"], highlightbackground=p["line"], highlightthickness=1, padx=10, pady=6)
        cmd.pack(side="bottom", fill="x", padx=8, pady=(4, 8))
        tk.Label(cmd, text=self.t("cmd"), bg=p["surface"], fg=p["ink"]).pack(side="left")
        self.cmd_var = tk.StringVar(master=root)
        self.cmd_entry = ttk.Entry(cmd, textvariable=self.cmd_var, width=44)
        self.cmd_entry.pack(side="left", padx=6)
        self.cmd_entry.bind("<Return>", lambda _e: self.command(self.cmd_var.get()))
        ttk.Button(cmd, text=self.t("cmd_go"), command=lambda: self.command(self.cmd_var.get())).pack(side="left")
        self.mic = ttk.Button(cmd, text=self.t("mic"), command=self.listen)
        self.mic.pack(side="left", padx=6)
        self.status = tk.Label(cmd, text=self.t("cmd_hint"), bg=p["surface"], fg=p["muted"], anchor="w")
        self.status.pack(side="left", fill="x", expand=True, padx=6)

        body = tk.Frame(root, bg=p["bg"])
        body.pack(fill="both", expand=True, padx=8)
        self.side = tk.Frame(body, bg=p["bg"], width=290)
        self.side.pack(side="left", fill="y", padx=(0, 8))
        self.side.pack_propagate(False)
        buttons = tk.Frame(self.side, bg=p["bg"])
        buttons.pack(fill="x", pady=(2, 6))
        self.btn_run = tk.Button(buttons, text=self.t("run"), bg=p["run_bg"], fg="#ffffff", activebackground=p["run_dk"], activeforeground="#ffffff", relief="flat", bd=0, pady=7,
                                 font=(theme.FONT, 10, "bold"), cursor="hand2", command=self.start)
        self.btn_run.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.btn_stop = ttk.Button(buttons, text=self.t("stop"), command=self.stop)
        self.btn_stop.pack(side="left", fill="y")
        self.left = tk.Frame(self.side, bg=p["bg"])
        self.left.pack(fill="x")
        # a text box, so that long results can be scrolled with the wheel and copied
        self.info_box = tk.Text(self.side, bg=p["surface"], fg=p["ink"], wrap="word", width=1, height=1, padx=8, pady=6, bd=0, relief="flat", font="TkDefaultFont", cursor="arrow",
                                state="disabled", highlightbackground=p["line"], highlightcolor=p["line"], highlightthickness=1)
        self.info_box.pack(fill="both", expand=True, pady=(8, 0))

        right = tk.Frame(body, bg=p["bg"])
        right.pack(side="left", fill="both", expand=True)
        graphs = tk.Frame(right, bg=p["bg"])
        graphs.pack(side="bottom", fill="x", pady=(6, 0))
        self.plots = [Plot(graphs, p) for _ in range(3)]
        for i, g in enumerate(self.plots):
            g.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0))
            graphs.columnconfigure(i, weight=1, uniform="g")
        bar = tk.Frame(right, bg=p["bg"])
        bar.pack(side="bottom", fill="x", pady=(4, 0))
        ttk.Button(bar, text=self.t("replay"), command=self.replay).pack(side="left")
        self.slider = tk.Scale(bar, from_=0, to=1000, orient="horizontal", showvalue=0, bg=p["accent"], troughcolor=p["line"], activebackground=p["accent"], highlightthickness=0, bd=0,
                               sliderrelief="flat", sliderlength=16, width=11)
        self.slider.pack(side="left", fill="x", expand=True, padx=8)
        for ev in ("<ButtonPress-1>", "<B1-Motion>"):
            self.slider.bind(ev, self._slide)
        tk.Label(bar, text=self.t("speed"), bg=p["bg"], fg=p["muted"]).pack(side="left")
        self.speed_box = ttk.Combobox(bar, values=["¼×", "½×", "1×", "2×", "4×", "10×", "50×"], width=4, state="readonly")
        self.speed_box.pack(side="left", padx=4)
        self.speed_box.bind("<<ComboboxSelected>>", lambda _e: self.set_speed([0.25, 0.5, 1, 2, 4, 10, 50][self.speed_box.current()]))
        self.glow_var, self.spin_var, self.sound_var = (tk.BooleanVar(master=root, value=v) for v in (True, False, False))
        ttk.Checkbutton(bar, text=self.t("glow"), variable=self.glow_var, command=self._glow).pack(side="left", padx=3)
        ttk.Checkbutton(bar, text=self.t("spin"), variable=self.spin_var).pack(side="left", padx=3)
        snd = ttk.Checkbutton(bar, text=self.t("sound"), variable=self.sound_var)
        if sys.platform.startswith("win"):
            snd.pack(side="left", padx=3)
        for k, f in (("fit", lambda: self.view.fit()), ("save_picture", self.save_picture), ("save_animation", self.save_animation), ("save_data", self.save_data)):
            ttk.Button(bar, text=self.t(k), command=f).pack(side="left", padx=(4, 0))
        self.view = View3D(right)
        self.view.on_pick = lambda x, y: self.page.pick(x, y)
        self.view.pack(fill="both", expand=True)
        self.set_speed(self.speed)
        self.pages = {k: c(self) for k, c in self.PAGES.items()}
        self.page = None
        self.show_page(page)

    def show_page(self, key):
        self.stop(quiet=True)
        if self.page is not None:
            self.page.frame.pack_forget()
        self.page = self.pages[key]
        self.page.frame.pack(fill="x")
        p = self.pal
        for k, b in self.tabs.items():
            on = k == key
            b.configure(bg=p["accent"] if on else p["surface"], fg="#ffffff" if on else p["ink"], activebackground=p["accent_dk"] if on else p["hover"], activeforeground="#ffffff" if on else p["ink"])
        for g in self.plots:
            g.spec = None
            g.delete("all")
        self.set_info(self.t(key + "_d") + "\n\n" + self.t("ready"))
        self.page.reset()
        self.page.scene()
        self.page.opened()
        self.view.draw()

    def set_language(self, lang):
        save_language(lang)
        self.stop(quiet=True)
        self.lang = lang
        self.build(self.page.key if self.page else None)

    def set_info(self, s):
        box = self.info_box
        if box.get("1.0", "end-1c") == s:
            return
        top, sel = box.yview()[0], box.tag_ranges("sel")
        if sel:                                                            # somebody is copying from it
            return
        same = box.get("1.0", "1.4") == s[:4]
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("1.0", s)
        box.configure(state="disabled")
        box.yview_moveto(top if same else 0)

    def say(self, s, error=False):
        self.status.configure(text=s, fg=self.pal["err"] if error else self.pal["muted"])

    def _glow(self):
        self.view.glow = self.glow_var.get()
        self.view.draw()

    def set_speed(self, v):
        opts = [0.25, 0.5, 1, 2, 4, 10, 50]
        self.speed = min(opts, key=lambda q: abs(np.log(q / max(v, 1e-3))))
        self.speed_box.current(opts.index(self.speed))

    def _slide(self, e):
        w = max(self.slider.winfo_width() - 16, 1)
        u = min(max((e.x - 8) / w, 0.0), 1.0)
        self.page.seek(u)
        return "break"

    # -------------------------------------------------------------- run / stop
    def guard(self, fn, *a):
        try:
            return fn(*a)
        except ValueError as exc:
            self.say(str(exc), error=True)
        except Exception as exc:
            traceback.print_exc()
            self.failed = f"{type(exc).__name__}: {exc}"
            self.say(self.t("error", e=exc), error=True)

    def start(self):
        self.stop(quiet=True)
        self.guard(self.page.start)

    def stop(self, quiet=False):
        self.stop_flag.set()
        self.stop_flag = threading.Event()
        self.job += 1
        self.worker = None
        if self.page is not None:
            self.page.halt()
        if not quiet:
            self.say(self.t("stopped"))

    def replay(self):
        self.page.replay()

    def work(self, page, fn):
        """Run fn(put, stopped) in a thread; what it puts arrives in page.message in the Tk thread."""
        job, flag = self.job, self.stop_flag

        def run():
            try:
                fn(lambda k, d: self.q.put((job, page, k, d)), flag.is_set)
                self.q.put((job, page, "finished", None))
            except Exception as exc:
                self.q.put((job, page, "error", f"{type(exc).__name__}: {exc}"))
        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()

    def loop(self):
        t0 = time.time()
        dt, self._last = min(t0 - self._last, 0.25), t0
        try:
            while True:
                job, page, kind, data = self.q.get_nowait()
                if job != self.job:
                    continue
                if kind == "error":
                    self.failed = data
                    self.say(self.t("error", e=data), error=True)
                elif kind == "finished":
                    self.worker = None
                    self.say(self.t("done"))
                else:
                    self.guard(page.message, kind, data)
                if time.time() - t0 > 0.05:
                    break
        except queue.Empty:
            pass
        if self.spin_var.get():
            self.view.yaw += 0.35 * dt
        self.guard(self.page.tick, dt)
        if self.spin_var.get():
            self.view.draw()
        self.slider.set(int(1000 * (self.page.progress() or 0)))
        self._poll_voice()
        self._after = self.root.after(max(12, int(1000 * (time.time() - t0) * 0.6)), self.loop)

    def close(self):
        self.stop(quiet=True)
        if self._after is not None:
            self.root.after_cancel(self._after)
        if self.recorder is not None:
            self.recorder.stop()
        self.root.destroy()

    # ---------------------------------------------------------------- commands
    def command(self, sentence: str) -> list:
        """Do what a typed or spoken sentence asks; returns the understood actions."""
        acts = self.commands.parse(sentence)
        if not acts:
            if sentence.strip():
                self.say(self.t("bad_cmd", t=sentence.strip()), error=True)
            return []
        d = dict(acts)
        want = d.get("page")
        if want is None:
            want = self.route(d)
        if want and want != self.page.key:
            self.show_page(want)
        self.say(self.t("did", t=", ".join(self.describe(k, v) for k, v in acts)))
        changed = False
        for act, val in acts:
            changed |= bool(self.page.apply(act, val))
        if changed and "run" not in d:
            self.stop(quiet=True)
            self.page.changed()
            self.view.draw()
        do = {"run": self.start, "stop": self.stop, "replay": self.replay, "fit": self.view.fit, "help": self.help, "save_picture": self.save_picture, "save_data": self.save_data,
              "save_animation": self.save_animation, "spin": lambda: self.spin_var.set(not self.spin_var.get())}
        for act, val in acts:
            if act in do:
                do[act]()
            elif act == "zoom":
                self.view.zoom_by(val)
            elif act == "turn":
                self.view.turn_by(val)
            elif act == "speed":
                self.set_speed(self.speed * val)
            elif act == "sound":
                self.sound_var.set(val)
            else:
                self.also(act, val)
        self.cmd_var.set("")
        return acts

    # ------------------------------------------------------------------- voice
    def listen(self):
        from lab_common.voice import models as VM
        if self.recorder is not None:
            self.recorder.finished.set()
            return
        s = VM.load_settings()
        if s["engine"] == "off" or not VM.model_ready(s["engine"], self.lang, s["whisper_size"]):
            self.say(self.t("voice_off"), error=True)
            return
        miss = VM.libs_missing(s["engine"])
        if miss:
            self.say(self.t("voice_missing", p=", ".join(miss)), error=True)
            return
        try:
            from lab_common.voice.listen import Recorder
            self.recorder = Recorder(auto_stop=True)
            self.recorder.start()
        except Exception as exc:
            self.recorder = None
            self.say(self.t("error", e=exc), error=True)
            return
        self.mic.configure(text=self.t("mic_on"))

    def _poll_voice(self):
        if self.recorder is not None and self.recorder.finished.is_set():
            pcm, self.recorder = self.recorder.stop(), None
            self.mic.configure(text=self.t("mic"))
            threading.Thread(target=self._recognise, args=(pcm, self.lang), daemon=True).start()
        if self._rec is not None:
            (kind, s), self._rec = self._rec, None
            if kind == "error":
                self.say(self.t("error", e=s), error=True)
            else:
                self.heard(s)

    def heard(self, s: str):
        if not s.strip():
            self.say(self.t("voice_none"), error=True)
            return []
        self.cmd_var.set(s)
        return self.command(s)

    def _recognise(self, pcm, lang):
        try:
            from lab_common.voice import models as VM
            from lab_common.voice.listen import make_recognizer
            st = VM.load_settings()
            key = (st["engine"], lang, st["whisper_size"])
            if getattr(self, "_recogniser", (None,))[0] != key:
                self._recogniser = (key, make_recognizer(st["engine"], VM.model_dir(*key), lang, self.commands.vocabulary(lang)))
            self._rec = ("text", self._recogniser[1].transcribe(pcm) if pcm else "")
        except Exception as exc:
            self._rec = ("error", str(exc))

    # ------------------------------------------------------------------- sound
    def click(self):
        """A short tick, like a counter (Windows only, off until switched on)."""
        if not self.sound_var.get() or time.time() - self._clicked < 0.07:
            return
        self._clicked = time.time()
        try:
            import winsound
            winsound.PlaySound(_click_file(), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except Exception:
            self.sound_var.set(False)

    # -------------------------------------------------------------------- save
    def _ask(self, ext, name):
        return filedialog.asksaveasfilename(parent=self.root, defaultextension=ext, initialfile=name + ext, filetypes=[(ext[1:].upper(), "*" + ext)])

    def save_picture(self, path=None):
        path = path or self._ask(".png", self.FILES + self.page.key)
        if path:
            w, h = self.view.winfo_width(), self.view.winfo_height()
            self.view.render(2 * w, 2 * h, 2.0).save(path)
            self.say(self.t("saved", f=path))

    def save_animation(self, path=None, frames=60):
        if self.page.progress() is None:
            self.say(self.t("nothing"), error=True)
            return
        path = path or self._ask(".gif", self.FILES + self.page.key)
        if not path:
            return
        v, was = self.view, self.page.progress()
        w = min(v.winfo_width(), 800)
        h = int(v.winfo_height() * w / v.winfo_width())
        out = []
        for i in range(frames):
            self.page.seek(i / (frames - 1))
            self.page.tick(0)
            out.append(v.render(w, h).quantize(96))
            self.root.update_idletasks()
        out[0].save(path, save_all=True, append_images=out[1:] + [out[-1]] * 12, duration=70, loop=0)
        self.page.seek(was)
        self.say(self.t("saved", f=path))

    def save_data(self, path=None):
        tab = self.page.table()
        if tab is None:
            self.say(self.t("nothing"), error=True)
            return
        path = path or self._ask(".csv", self.FILES + self.page.key)
        if path:
            with open(path, "w", newline="", encoding="utf-8") as fh:
                fh.write(f"# {self.NAME}: {tab[2]}\n")
                w = csv.writer(fh)
                w.writerow(tab[0])
                w.writerows([[f"{v:.8g}" if isinstance(v, float) else v for v in r] for r in tab[1]])
            self.say(self.t("saved", f=path))

    def help(self):
        p = self.pal
        win = tk.Toplevel(self.root, bg=p["bg"])
        win.title(self.t("help"))
        win.transient(self.root)
        box = tk.Text(win, width=112, height=33, bg=p["surface"], fg=p["ink"], relief="flat", padx=12, pady=10, font=("TkFixedFont", 9), wrap="word")
        box.insert("1.0", self.HELP[0 if self.lang == "tr" else 1])
        box.configure(state="disabled")
        box.pack(fill="both", expand=True, padx=8, pady=8)
        win.bind("<Escape>", lambda _e: win.destroy())
        return win


_CLICK = None


def _click_file() -> str:
    global _CLICK
    if _CLICK is None:
        import wave
        t = np.arange(260) / 22050
        s = (9000 * np.sin(2 * np.pi * 2200 * t) * np.exp(-t * 500)).astype("<i2")
        fd, _CLICK = tempfile.mkstemp(suffix=".wav", prefix="lab_")
        os.close(fd)
        with wave.open(_CLICK, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(s.tobytes())
        import atexit
        atexit.register(lambda: Path(_CLICK).unlink(missing_ok=True))
    return _CLICK


def run(lab, page: str | None = None) -> None:
    """Open the window of a laboratory (a LabApp class) as a program of its own."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    try:
        lab(root, page)
    except Exception as exc:
        traceback.print_exc()
        messagebox.showerror(lab.NAME, str(exc))
        raise
    root.mainloop()
