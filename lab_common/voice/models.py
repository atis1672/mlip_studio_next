"""Voice command settings and models of the laboratories (no tkinter): a copy of core/voice/models.py, so that the
laboratories need nothing from the Workbench. Until the laboratories have their own settings folder they read the
same voice.json and voice_models/ as the Workbench, so a model downloaded once serves both.

The Workbench text follows.

The engine is chosen in Tools > Voice Commands: off (the default), Vosk (small and quick, about 40 MB per
language) or faster-whisper (more accurate, larger: tiny 75 MB, base 145 MB, small 485 MB). Models do not come
with the installer: the one chosen is downloaded once, with progress, into <settings>/voice_models/, and from then
on recognition works without the internet. Settings live in <settings>/voice.json.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

ENGINES = ("off", "vosk", "whisper")
WHISPER_SIZES = ("tiny", "base", "small")
# the hold-to-talk key; Ctrl+Space by default because on many laptops F-keys are media keys (F9 can open the
# Windows Start menu before the program sees it)
PTT_KEYS = ("Ctrl+Space", "F8", "F9", "F10", "F12")
DEFAULTS = {"engine": "off", "whisper_size": "base", "ptt_key": "Ctrl+Space",
            "ai_free": "off"}     # "on": words that are no fixed command go to the AI provider (stage 42a)

VOSK_URL = "https://alphacephei.com/vosk/models/"
VOSK_MODELS = {"tr": ("vosk-model-small-tr-0.3", 35), "en": ("vosk-model-small-en-us-0.15", 40)}      # name, ~MB
WHISPER_URL = "https://huggingface.co/Systran/faster-whisper-{size}/resolve/main/{file}"
WHISPER_FILES = ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt")
WHISPER_OPTIONAL = ("preprocessor_config.json",)
WHISPER_MB = {"tiny": 75, "base": 145, "small": 485}
LIBS = {"vosk": ("vosk", "sounddevice"), "whisper": ("faster_whisper", "sounddevice")}
LICENCES = {"vosk": "Vosk: Apache-2.0 · vosk-model-small-*: Apache-2.0 · sounddevice: MIT",
            "whisper": "faster-whisper, CTranslate2: MIT · Whisper weights (Systran): MIT · sounddevice: MIT"}


class Cancelled(Exception):
    pass


def settings_dir() -> Path:
    root = os.environ.get("MLIP_STUDIO_SETTINGS_DIR")
    return Path(root).expanduser() if root else Path.home() / ".mlip_studio"


def settings_path() -> Path:
    return settings_dir() / "voice.json"


def load_settings() -> dict:
    try:
        data = json.loads(settings_path().read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    out = dict(DEFAULTS)
    out.update({k: v for k, v in data.items() if k in DEFAULTS})
    if out["engine"] not in ENGINES:
        out["engine"] = "off"
    if out["whisper_size"] not in WHISPER_SIZES:
        out["whisper_size"] = DEFAULTS["whisper_size"]
    if out["ptt_key"] not in PTT_KEYS:
        out["ptt_key"] = DEFAULTS["ptt_key"]
    if out["ai_free"] not in ("on", "off"):
        out["ai_free"] = "off"
    return out


def key_sequences(key: str) -> tuple[str, str]:
    """Tk event sequences (press, release) for a hold-to-talk key. For Ctrl+Space the release is that of Space
    alone, so letting go of Ctrl first still ends listening."""
    if key == "Ctrl+Space":
        return "<Control-KeyPress-space>", "<KeyRelease-space>"
    return f"<KeyPress-{key}>", f"<KeyRelease-{key}>"


def save_settings(**changes) -> dict:
    data = load_settings()
    data.update({k: v for k, v in changes.items() if k in DEFAULTS})
    p = settings_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def frozen() -> bool:
    """The packaged program (setup .exe) leaves the voice packages out; they come with Install.bat (MLIP Start)."""
    import sys
    return bool(getattr(sys, "frozen", False))


def libs_missing(engine: str) -> list[str]:
    """The Python packages the engine needs that are not installed (Install.bat puts them in the interface env)."""
    out = []
    for m in LIBS.get(engine, ()):
        try:
            if importlib.util.find_spec(m) is None:
                out.append(m)
        except (ImportError, ValueError):
            out.append(m)
    return out


def model_dir(engine: str, lang: str, size: str = "base") -> Path:
    base = settings_dir() / "voice_models"
    if engine == "vosk":
        return base / VOSK_MODELS.get(lang, VOSK_MODELS["en"])[0]
    return base / f"faster-whisper-{size}"


def model_ready(engine: str, lang: str, size: str = "base") -> bool:
    d = model_dir(engine, lang, size)
    if engine == "vosk":
        return (d / "am").is_dir() and ((d / "conf").is_dir() or (d / "graph").is_dir())
    if engine == "whisper":
        return all((d / f).is_file() and (d / f).stat().st_size > 0 for f in WHISPER_FILES)
    return False


def model_mb(engine: str, lang: str, size: str = "base") -> int:
    return VOSK_MODELS.get(lang, VOSK_MODELS["en"])[1] if engine == "vosk" else WHISPER_MB.get(size, 0)


def sources(engine: str, lang: str, size: str = "base") -> list[tuple[str, str, bool]]:
    """(url, file name, required) to download for the engine's model."""
    if engine == "vosk":
        name = VOSK_MODELS.get(lang, VOSK_MODELS["en"])[0]
        return [(VOSK_URL + name + ".zip", name + ".zip", True)]
    if engine == "whisper":
        return ([(WHISPER_URL.format(size=size, file=f), f, True) for f in WHISPER_FILES]
                + [(WHISPER_URL.format(size=size, file=f), f, False) for f in WHISPER_OPTIONAL])
    return []


def _fetch(url: str, dest: Path, progress: Callable[[int, int], None] | None, cancel: Callable[[], bool] | None,
           done_before: int, total_hint: int, opener=urllib.request.urlopen) -> int:
    req = urllib.request.Request(url, headers={"User-Agent": "MLIP-Studio"})
    with opener(req, timeout=60) as r:
        size = int(r.headers.get("Content-Length") or 0)
        got = 0
        with open(dest, "wb") as fh:
            while True:
                if cancel and cancel():
                    raise Cancelled()
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                fh.write(chunk)
                got += len(chunk)
                if progress:
                    progress(done_before + got, max(total_hint, done_before + size))
    return got


def download(engine: str, lang: str, size: str = "base", progress: Callable[[int, int], None] | None = None,
             cancel: Callable[[], bool] | None = None, opener=urllib.request.urlopen) -> Path:
    """Downloads the model into a temporary folder and moves it into place only when every required file has come
    (a cut download leaves nothing half-made behind). Returns the model folder."""
    target = model_dir(engine, lang, size)
    target.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="voice_", dir=str(target.parent)))
    total = model_mb(engine, lang, size) * 1_000_000
    done = 0
    try:
        for url, name, required in sources(engine, lang, size):
            try:
                done += _fetch(url, work / name, progress, cancel, done, total, opener)
            except urllib.error.HTTPError as exc:
                if required or exc.code != 404:
                    raise
        if engine == "vosk":
            name = VOSK_MODELS.get(lang, VOSK_MODELS["en"])[0]
            with zipfile.ZipFile(work / (name + ".zip")) as z:
                for m in z.namelist():                       # nothing outside the model folder
                    if m.startswith("/") or ".." in Path(m).parts:
                        raise ValueError(f"unsafe path in the model archive: {m}")
                z.extractall(work / "x")
            inner = work / "x" / name
            src = inner if inner.is_dir() else work / "x"
        else:
            src = work
        if target.exists():
            shutil.rmtree(target)
        shutil.move(str(src), str(target))
        for leftover in target.glob("*.zip"):
            leftover.unlink()
        if not model_ready(engine, lang, size):
            raise RuntimeError(f"the model folder is incomplete: {target}")
        return target
    finally:
        shutil.rmtree(work, ignore_errors=True)
