"""Voice command check from a console (plan stage 40b): what is installed, which microphone is used, how loud it
is, and what every downloaded model hears in the same recording.

    <interface env>\\Scripts\\python.exe -m core.voice.check          (run in the program folder)

Speak one command (for example "fit" / "sığdır") when it says so. Nothing is sent anywhere; the recording is kept
only in memory.
"""
from __future__ import annotations

import sys
import time

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")      # a cp1254 console cannot show every letter: "?" instead of a crash


def _version(mod: str) -> str:
    try:
        from importlib.metadata import version
        return version(mod)
    except Exception:
        return "-"


def main(seconds: float = 3.0, stream_factory=None, out=print) -> dict:
    from core.voice import commands as C
    from core.voice import listen as Lst
    from core.voice import models as M

    report: dict = {"models": {}}
    out(f"Python {sys.version.split()[0]}")
    for pkg in ("vosk", "sounddevice", "faster-whisper", "ctranslate2", "numpy"):
        out(f"  {pkg:15s} {_version(pkg)}")
    s = M.load_settings()
    out(f"Settings: engine={s['engine']}  whisper size={s['whisper_size']}  folder={M.settings_dir()}")
    ready = []
    for eng, lang, size in (("vosk", "tr", ""), ("vosk", "en", ""), *(("whisper", "", z) for z in M.WHISPER_SIZES)):
        lg = lang or "tr"
        ok = M.model_ready(eng, lg, size or "base")
        d = M.model_dir(eng, lg, size or "base")
        out(f"  model {eng:7s} {lang or size:5s} {'ready' if ok else 'not downloaded'}  {d}")
        if ok:
            ready.append((eng, lang, size))
    name, rate = Lst.default_input() if stream_factory is None else ("(test)", 16000.0)
    out(f"Microphone: {name or 'none found'}  (default rate {rate:.0f} Hz)")
    rec = Lst.Recorder(max_s=seconds, auto_stop=False, stream_factory=stream_factory)
    try:
        rec.start()
    except Exception as exc:
        out(f"!! the microphone could not be opened: {exc}")
        report["mic_error"] = str(exc)
        return report
    out(f">>> Speak one command now ({seconds:.0f} s)...")
    t0 = time.time()
    while not rec.finished.is_set() and time.time() - t0 < seconds + 2:
        time.sleep(0.05)
    pcm = rec.stop()
    report.update(peak=rec.peak, threshold=round(rec.threshold), heard=rec.heard_speech, silent=rec.silent,
                  rate=rec.rate)
    out(f"Recorded at {rec.rate} Hz: loudest sample {rec.peak} / 32767, speech level {rec.threshold:.0f}, "
        f"speech heard: {'yes' if rec.heard_speech else 'no'}")
    if rec.silent:
        out("!! no sound at all: check Windows privacy (let desktop apps use the microphone), mute, and the input device")
    for eng, lang, size in ready:
        langs = (lang,) if lang else ("tr", "en")
        for lg in langs:
            key = f"{eng}-{lang or size}" + ("" if lang else f"-{lg}")
            try:
                t1 = time.time()
                r = Lst.make_recognizer(eng, M.model_dir(eng, lg, size or "base"), lg, C.vocabulary(lg))
                txt = r.transcribe(pcm)
                cmd, _sc = C.match(txt, lg)
                out(f"  {key:22s} heard: {txt!r:30s} -> {cmd.id if cmd else 'no command'}  ({time.time() - t1:.1f} s)")
                report["models"][key] = {"text": txt, "command": cmd.id if cmd else None}
            except Exception as exc:
                out(f"  {key:22s} ERROR: {type(exc).__name__}: {exc}")
                report["models"][key] = {"error": f"{type(exc).__name__}: {exc}"}
    return report


if __name__ == "__main__":
    main()
