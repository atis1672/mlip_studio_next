"""Voice commands (plan stage 40): matching spoken words to commands in Turkish and English, settings, the model
download (with a stand-in for the internet: nothing is fetched), the microphone recorder (with a stand-in stream)
and, with a display, the Workbench side: the ◉ Listen button, F9, asking before stopping, Tools > Voice Commands.
Real recognition needs the Vosk / Whisper packages and a downloaded model; it is not run here.
"""
import io, json, os, sys, tempfile, time, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    # a Windows console (cp1254) cannot show some marks in the check names (◉ …): print them as "?" instead of stopping
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


tmp = Path(tempfile.mkdtemp(prefix="voice40_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
os.environ["HOME"] = str(tmp / "home")

import numpy as np
from core.voice import commands as C
from core.voice import models as M
from core.voice.listen import Recorder, RATE
from services.i18n.strings import STRINGS

# ---- matching -----------------------------------------------------------------------------------------------------
m = lambda txt, lang="tr": (C.match(txt, lang)[0].id if C.match(txt, lang)[0] else None)
check("fold: Turkish capitals and letters", C.fold("İŞLERİ Göster!") == "isleri goster" and C.fold("ÇALIŞTIR") == "calistir")
check("Turkish: 'Çalıştır' runs, 'işi durdur lütfen' stops, 'pencereleri basamakla' cascades",
      m("Çalıştır") == "run" and m("işi durdur lütfen") == "stop" and m("pencereleri basamakla") == "cascade")
check("Turkish: the longest phrase wins ('sonuçları aç' is results, 'kuyruğu çalıştır' is queue, not run)",
      m("sonuçları aç") == "results" and m("kuyruğu çalıştır") == "queue")
check("Turkish without its letters (a recogniser may drop them) still matches", m("pencereleri kapat") == "close_all"
      and m("goruntu atomlari") == "image_atoms")
check("a letter or two wrong still matches (close spelling)", m("çalıştırr") == "run" and m("basamakl") == "cascade")
check("English: 'stop job', 'fit view', 'dark theme'", m("stop job", "en") == "stop" and m("fit view", "en") == "fit"
      and m("dark theme", "en") == "dark")
check("words that are no command match nothing", m("bugün hava güzel") is None and m("", "tr") is None and m("hello", "en") is None)
check("every phrase of every command finds that same command (no two commands share words)",
      all(C.match(p, lg)[0] is c for c in C.COMMANDS for lg in ("tr", "en") for p in C.phrases(c, lg)),
      str([(c.id, p) for c in C.COMMANDS for lg in ("tr", "en") for p in C.phrases(c, lg) if C.match(p, lg)[0] is not c]))
check("stopping a job and closing the windows ask first; running does not",
      C.BY_ID["stop"].confirm and C.BY_ID["close_all"].confirm and not C.BY_ID["run"].confirm)
check("every command says what it does in Turkish and English",
      all(STRINGS.get(f"vc_do_{c.id}", {}).get("tr") and STRINGS.get(f"vc_do_{c.id}", {}).get("en") for c in C.COMMANDS))
voc = C.vocabulary("tr")
check("the Vosk grammar holds every Turkish phrase once", len(voc) == len(set(voc)) == sum(len(c.tr) for c in C.COMMANDS))

# ---- settings and models -----------------------------------------------------------------------------------------
check("off by default", M.load_settings()["engine"] == "off")
M.save_settings(engine="vosk", whisper_size="small", junk=1)
check("settings are kept in voice.json (unknown keys ignored)", M.load_settings() == {"engine": "vosk", "whisper_size": "small", "ptt_key": "Ctrl+Space", "ai_free": "off"}
      and (tmp / "settings" / "voice.json").exists())
(tmp / "settings" / "voice.json").write_text('{"engine": "nonsense"}', encoding="utf-8")
check("an unknown engine in the file counts as off", M.load_settings()["engine"] == "off")
check("models do not come with the program", not M.model_ready("vosk", "tr") and not M.model_ready("whisper", "tr", "base"))
src = M.sources("vosk", "tr")
check("Vosk: the Turkish small model from the Vosk site", src[0][0] == "https://alphacephei.com/vosk/models/vosk-model-small-tr-0.3.zip")
wsrc = M.sources("whisper", "en", "base")
check("Whisper: the model files from Systran's faster-whisper repository",
      [s[1] for s in wsrc if s[2]] == list(M.WHISPER_FILES) and all("Systran/faster-whisper-base/resolve/main/" in s[0] for s in wsrc))


class FakeResp:
    def __init__(self, data): self.data, self.pos, self.headers = data, 0, {"Content-Length": str(len(data))}
    def read(self, n): out = self.data[self.pos:self.pos + n]; self.pos += n; return out
    def __enter__(self): return self
    def __exit__(self, *a): return False


def vosk_zip(name, bad=False):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"{name}/am/final.mdl", b"x" * 200_000)
        z.writestr(f"{name}/conf/model.conf", b"--sample-frequency=16000")
        if bad:
            z.writestr("../evil.txt", b"no")
    return buf.getvalue()


seen, fetched = [], []


def opener_for(files):
    def op(req, timeout=60):
        url = req.full_url
        fetched.append(url)
        name = url.rsplit("/", 1)[-1]
        if name not in files:
            import urllib.error
            raise urllib.error.HTTPError(url, 404, "not found", {}, None)
        return FakeResp(files[name])
    return op


d = M.download("vosk", "tr", progress=lambda a, b: seen.append((a, b)),
               opener=opener_for({"vosk-model-small-tr-0.3.zip": vosk_zip("vosk-model-small-tr-0.3")}))
check("Vosk download: unpacked into voice_models, ready, progress reported", M.model_ready("vosk", "tr") and d.name == "vosk-model-small-tr-0.3"
      and seen and seen[-1][0] > 0 and not list(d.glob("*.zip")))
check("… and nothing else left in voice_models", sorted(p.name for p in d.parent.iterdir()) == ["vosk-model-small-tr-0.3"])
try:
    M.download("vosk", "en", opener=opener_for({"vosk-model-small-en-us-0.15.zip": vosk_zip("vosk-model-small-en-us-0.15", bad=True)}))
    unsafe_ok = False
except ValueError:
    unsafe_ok = True
check("an archive with a path outside the model folder is refused, nothing installed", unsafe_ok and not M.model_ready("vosk", "en")
      and sorted(p.name for p in d.parent.iterdir()) == ["vosk-model-small-tr-0.3"])
wfiles = {f: (b"m" * 300_000 if f == "model.bin" else b"{}") for f in M.WHISPER_FILES}
d2 = M.download("whisper", "en", "base", opener=opener_for(wfiles))
check("Whisper download: the four files, an optional file missing (404) is fine", M.model_ready("whisper", "en", "base")
      and d2.name == "faster-whisper-base")
try:
    M.download("whisper", "en", "tiny", cancel=lambda: True, opener=opener_for(wfiles))
    cancelled = False
except M.Cancelled:
    cancelled = True
check("a cancelled download leaves no folder behind", cancelled and not M.model_dir("whisper", "en", "tiny").exists()
      and not any(p.name.startswith("voice_") for p in d.parent.iterdir()))
try:
    M.download("whisper", "en", "small", opener=opener_for({k: v for k, v in wfiles.items() if k != "model.bin"}))
    missing_raised = False
except Exception:
    missing_raised = True
check("a missing required file fails the download (no half model)", missing_raised and not M.model_ready("whisper", "en", "small"))
check("licences shown for each engine (MIT / Apache)", "Apache-2.0" in M.LICENCES["vosk"] and "MIT" in M.LICENCES["whisper"])


# ---- recorder -----------------------------------------------------------------------------------------------------
class FakeStream:
    def __init__(self, cb): self.cb, self.started, self.closed = cb, False, False
    def start(self): self.started = True
    def stop(self): pass
    def close(self): self.closed = True
    def feed(self, level, seconds):
        n = int(RATE * 0.1)
        for _ in range(int(round(seconds / 0.1))):
            block = (np.ones(n) * level).astype(np.int16).tobytes()
            self.cb(block, n, None, None)


holder = {}
rec = Recorder(auto_stop=True, stream_factory=lambda cb: holder.setdefault("s", FakeStream(cb)))
rec.start()
s = holder["s"]
s.feed(10, 0.5)
check("recorder: silence before speech does not stop it", not rec.finished.is_set() and not rec.heard_speech)
s.feed(3000, 0.6)
s.feed(10, 0.8)
check("recorder: speech, then 0.7 s of silence, stops it", rec.finished.is_set() and rec.heard_speech)
pcm = rec.stop()
check("recorder: 16 kHz 16-bit audio of what was recorded", len(pcm) == 2 * int(RATE * 0.1) * 19 and s.closed)
rec2 = Recorder(max_s=1.0, auto_stop=False, stream_factory=lambda cb: holder.__setitem__("s2", FakeStream(cb)) or holder["s2"])
rec2.start()
holder["s2"].feed(3000, 1.2)
check("recorder: stops at the longest time even while speaking", rec2.finished.is_set())
rec2.stop()

# ---- stage 40b: quiet microphones, a refused 16 kHz, a silent (blocked) microphone, Vosk words outside its grammar ----
import types
from core.voice import listen as L
h40 = {}
rq = Recorder(auto_stop=True, stream_factory=lambda cb: h40.setdefault("q", FakeStream(cb)))
rq.start()
h40["q"].feed(30, 0.4)                 # a quiet room
h40["q"].feed(220, 0.5)                # a laptop microphone at normal distance: far below the old fixed 500
h40["q"].feed(30, 0.8)
check("40b recorder: quiet speech is heard (the speech level follows the room's noise, never below 120)",
      rq.heard_speech and rq.finished.is_set() and 120 <= rq.threshold < 500, f"{rq.threshold}")
rq.stop()
rz = Recorder(max_s=0.5, stream_factory=lambda cb: h40.setdefault("z", FakeStream(cb)))
rz.start(); h40["z"].feed(0, 0.6); rz.stop()
check("40b recorder: all-zero audio counts as a silent (muted / blocked) microphone", rz.silent and not rz.heard_speech)
one_s = (np.sin(np.arange(48000) / 48000 * 2 * np.pi * 440) * 8000).astype(np.int16).tobytes()
out16 = L.resample(one_s, 48000)
check("40b: 48 kHz audio converted to 16 kHz (same length in time, same loudness)",
      len(out16) == 2 * 16000 and abs(np.abs(np.frombuffer(out16, np.int16)).max() - 8000) < 50)

opened = []


class FakeRaw:
    def __init__(self, samplerate, channels, dtype, blocksize, callback):
        if samplerate == 16000:
            raise RuntimeError("Error opening RawInputStream: Invalid sample rate [PaErrorCode -9997]")
        opened.append((samplerate, blocksize)); self.cb = callback
    def start(self): pass
    def stop(self): pass
    def close(self): pass


fake_sd = types.SimpleNamespace(RawInputStream=FakeRaw,
                                query_devices=lambda kind=None: {"name": "Mikrofon (Realtek)", "default_samplerate": 48000.0})
sys.modules["sounddevice"] = fake_sd
rr = Recorder(max_s=2)
rr.start()
rr._callback(one_s[:9600], 4800, None, None)
pcm16 = rr.stop()
check("40b: a device that refuses 16 kHz records at its own rate and the audio comes back as 16 kHz",
      opened == [(48000, 4800)] and rr.rate == 48000 and rr.device == "Mikrofon (Realtek)" and len(pcm16) == 2 * 1600,
      f"{opened} {rr.rate} {len(pcm16)}")
del sys.modules["sounddevice"]


class FakeKaldi:
    def __init__(self, model, rate, grammar=None): self.grammar = grammar
    def AcceptWaveform(self, pcm): pass
    def FinalResult(self): return json.dumps({"text": "[unk]" if self.grammar else "basamak la"})


sys.modules["vosk"] = types.SimpleNamespace(KaldiRecognizer=FakeKaldi, Model=lambda path: object(), SetLogLevel=lambda n: None)
vr = L.VoskRecognizer("x", C.vocabulary("tr"))
said = vr.transcribe(b"\0\0" * 1600)
check("40b Vosk: when the grammar hears only [unk], it listens again without it and the matcher decides",
      said == "basamak la" and m(said) == "cascade", f"{said!r} {m(said)}")

from core.voice import check as VC
lines = []
M.save_settings(engine="vosk")
rep = VC.main(seconds=0.3, stream_factory=lambda cb: h40.setdefault("c", FakeStream(cb)), out=lines.append)
check("40b check: the console check lists packages, models, the microphone and the loudness of a recording",
      any("vosk" in x for x in lines) and any("Microphone" in x for x in lines) and "peak" in rep and "silent" in rep,
      str(lines[:6]))
del sys.modules["vosk"]
M.save_settings(engine="off")

# ---- the Workbench -------------------------------------------------------------------------------------------------
import tkinter as tk

try:
    root = tk.Tk()
except tk.TclError as exc:
    print("SKIP windows: no display", exc)
    root = None

if root is not None:
    (tmp / "settings" / "voice.json").write_text('{"engine": "off"}', encoding="utf-8")
    from services.i18n import i18n
    i18n.set_language("tr", persist=False)
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    from ui.workbench import voice as V

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)

    root.geometry("1326x718+0+0")
    app = MaterialsWorkbenchApp(root)
    app.lang_var.set("tr"); app._on_lang_change()
    settle(800)
    on_bar = lambda: any(w is app.btn_voice for w, _g in app.top_flow.items)
    check("voice off: no ◉ Listen on the top bar", not on_bar())
    menubar = app._menubar
    tools = None
    for i in range(menubar.index("end") + 1):
        if menubar.type(i) == "cascade" and menubar.entrycget(i, "label") in ("Tools", "Araçlar"):
            tools = root.nametowidget(menubar.entrycget(i, "menu"))
    labels = [tools.entrycget(i, "label") for i in range(tools.index("end") + 1) if tools.type(i) == "command"] if tools else []
    check("Tools > Voice Commands in the menu", "Sesli komut..." in labels or "Voice Commands..." in labels, str(labels[-6:]))
    app.status_var.set("")
    app.voice.listen()
    check("listening while off says how to turn it on", app.status_var.get() == STRINGS["vc_is_off"]["tr"], app.status_var.get())

    win = app.open_voice_window()
    settle(400)
    check("Voice Commands window: one row per command", len(win.table.get_children()) == len(C.COMMANDS))
    win.engine.set("vosk"); win._on_change()
    settle(300)
    check("choosing Vosk puts ◉ Listen on the top bar, which stays one row on a 1366 screen",
          on_bar() and app.btn_voice.winfo_ismapped() and len({w.winfo_y() for w in app.top_flow.winfo_children() if w.winfo_ismapped()}) == 1)
    check("the window says what is missing (packages or model) and shows the licences",
          win.model_lbl.cget("text") and "Apache-2.0" in win.lic_lbl.cget("text"))
    win.engine.set("whisper"); win.size.set("base"); win._on_change()
    win.download(opener=opener_for(wfiles))
    for _ in range(60):
        settle(100)
        if not win.downloading:
            break
    check("download from the window: progress, then 'İndirildi'", win.status_var.get().startswith("İndirildi") and
          float(win.progress.cget("value")) == 100.0, win.status_var.get())

    # listening, recognising and running, with stand-ins for the microphone and the recogniser
    orig_missing, orig_ready = M.libs_missing, M.model_ready
    V.M.libs_missing = lambda e: []
    V.M.model_ready = lambda *a: True

    class FakeRec:
        def __init__(self, text): self.text = text
        def transcribe(self, pcm): return self.text

    heard = {"text": "çalıştır"}
    app.voice.recognizer = lambda: FakeRec(heard["text"])

    class FakeRecorder:
        def __init__(self, auto): import threading; self.finished = threading.Event(); self.heard_speech = True
        def start(self): self.finished.set()
        def stop(self): return b"\x00\x10" * 1600

    app.voice.make_recorder = lambda auto: FakeRecorder(auto)
    calls = []
    app.shortcuts.do_run = lambda: calls.append("run")
    app.shortcuts.do_stop = lambda ask=True: calls.append(("stop", ask))
    app.voice.listen()
    for _ in range(30):
        settle(100)
        if calls:
            break
    check("◉ Listen → 'çalıştır' heard → the job runs, the status line says what was heard",
          calls == ["run"] and "çalıştır" in app.status_var.get(), f"{calls} {app.status_var.get()}")
    asked = []
    app.voice.ask = lambda text, what: asked.append(text) or False
    calls.clear()
    app.voice.handle_text("işi durdur")
    check("'işi durdur' asks first; on No nothing is stopped", asked == ["işi durdur"] and calls == [])
    app.voice.ask = lambda text, what: True
    app.voice.handle_text("işi durdur")
    check("… on Yes the job is stopped without a second question", calls == [("stop", False)])
    app.voice.handle_text("bugün hava güzel")
    check("words that are no command: the status line says so", app.status_var.get().startswith("Komut anlaşılmadı"))
    app.center_tabs.select(app.compute_panel)
    app.voice.handle_text("görüntü atomları")
    check("3D commands go to the 3D view", app.viewer_3d.cell_mode() == "images" and app.center_tabs.select() == str(app.viewer_3d))

    # F9 held: listens while held (a repeated press from key repeat does not start twice)
    starts = []
    app.voice.make_recorder = lambda auto: (starts.append(auto), FakeRecorder(auto))[1]
    FakeRecorder.start = lambda self: None
    heard["text"] = "sığdır"
    app.voice._ptt_press()
    app.voice._ptt_release()
    app.voice._ptt_press()
    check("F9: held = listening, a key-repeat press does not start again", app.voice.listening and starts == [False])
    app.voice._ptt_release()
    settle(600)
    check("F9 released: listening stops and the command runs", not app.voice.listening and app.voice.last_command == "fit",
          str(app.voice.last_command))
    V.M.libs_missing, V.M.model_ready = orig_missing, orig_ready

    # a microphone that gives nothing: the message says why (Windows privacy, mute, device) and the Try line shows it
    class SilentRecorder(FakeRecorder):
        silent, device = True, "Mikrofon (Realtek)"
    app.voice.make_recorder = lambda auto: SilentRecorder(auto)
    V.M.libs_missing = lambda e: []
    V.M.model_ready = lambda *a: True
    shown = []
    app.voice.on_status = shown.append
    app.voice.listen(); app.voice.stop_listening(); settle(200)
    check("40b: a silent microphone says to check Windows privacy, mute and the input device (also in the Try line)",
          "Gizlilik" in app.status_var.get() and "Realtek" in app.status_var.get() and shown and "Gizlilik" in shown[-1],
          app.status_var.get())
    app.voice.on_status = None
    V.M.libs_missing, V.M.model_ready = orig_missing, orig_ready
    check("40b: the hold-to-talk key is Ctrl+Space by default, bound for every window of the program",
          bool(root.bind_all("<Control-KeyPress-space>")) and bool(root.bind_all("<KeyRelease-space>"))
          and app.voice.key_name() == "Ctrl+Space")
    vwin = app.open_voice_window(); settle(200)
    vwin.key.set("F8"); vwin._on_key(); settle(100)
    check("40b: choosing F8 in the window rebinds at once (Ctrl+Space no longer), saves it and names it in the text",
          bool(root.bind_all("<KeyPress-F8>")) and not root.bind_all("<Control-KeyPress-space>")
          and M.load_settings()["ptt_key"] == "F8" and "F8" in vwin.intro.cget("text"))
    sw = app.shortcuts.do_list(); settle(100)
    check("40b: the shortcut list shows the hold-to-talk key", any(r[0] == "F8" for r in sw.rows))
    sw.destroy()
    vwin.key.set("Ctrl+Space"); vwin._on_key()
    # "kapat" closes the window in front; nothing open: it says so; unknown words: what was heard + "komut listesi"
    check("40b: 'kapat' / 'pencereyi kapat' close one window, 'pencereleri kapat' still means all",
          m("kapat") == "close" and m("pencereyi kapat") == "close" and m("pencereleri kapat") == "close_all"
          and m("etiketleri kapat") == "labels_off" and m("komut listesi") == "commands")
    app.voice.ask = lambda text, what: True
    n_before = len(app.child_windows.windows())
    app.voice.handle_text("kapat"); settle(200)
    check("40b: 'kapat' closes the child window in front (the Voice Commands window here) without asking",
          len(app.child_windows.windows()) == n_before - 1 and app.voice.last_command == "close")
    app.child_windows.close_all(); settle(100)
    app.voice.handle_text("kapat"); settle(100)
    check("40b: 'kapat' with no window open says there is none", "Kapatılacak" in app.status_var.get(), app.status_var.get())
    app.voice.handle_text("bugün hava güzel")
    check("40b: an unknown phrase shows what was heard and tells to say 'komut listesi'",
          "bugün hava güzel" in app.status_var.get() and "komut listesi" in app.status_var.get())
    win = app.open_voice_window(); settle(300)

    app.set_theme("dark")
    settle(300)
    from tests.ui_audit import light_patches
    check("dark theme: the Voice Commands window has no light patches", not light_patches(win), str(light_patches(win)[:4]))
    app.set_theme("light")
    win.engine.set("off"); win._on_change()
    settle(200)
    check("turning it off takes ◉ Listen off the bar again", not on_bar() and not app.btn_voice.winfo_ismapped())
    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
