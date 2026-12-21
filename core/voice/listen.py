"""The microphone and the two recognisers (no tkinter). Everything heavy is imported only when used, so the
Workbench starts as before when voice commands are off or the packages are not installed.

Audio is 16 kHz mono 16-bit, as both recognisers want it. ``Recorder`` collects it between start() and stop();
with ``auto_stop`` it also stops by itself after the speaker falls silent (0.7 s below the level of speech, once
speech was heard) or after ``max_s`` seconds.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

import numpy as np

RATE = 16000
SPEECH_RMS = 500            # int16 level above which a block counts as speech
SILENCE_S = 0.7


class Recorder:
    def __init__(self, max_s: float = 6.0, auto_stop: bool = False, stream_factory=None) -> None:
        self.max_s, self.auto_stop = max_s, auto_stop
        self._chunks: list[bytes] = []
        self._lock = threading.Lock()
        self._heard = False
        self._quiet_s = 0.0
        self._total_s = 0.0
        self.finished = threading.Event()
        self._stream = None
        self._factory = stream_factory

    def start(self) -> None:
        if self._factory is None:
            import sounddevice as sd       # MIT; ships PortAudio on Windows and macOS
            self._factory = lambda cb: sd.RawInputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=1600,
                                                         callback=cb)
        self._stream = self._factory(self._callback)
        self._stream.start()

    def _callback(self, indata, frames, _time, _status) -> None:
        data = bytes(indata)
        with self._lock:
            self._chunks.append(data)
        dt = frames / RATE
        self._total_s += dt
        level = float(np.sqrt(np.mean(np.frombuffer(data, dtype=np.int16).astype(np.float64) ** 2))) if data else 0.0
        if level >= SPEECH_RMS:
            self._heard, self._quiet_s = True, 0.0
        else:
            self._quiet_s += dt
        if self._total_s >= self.max_s or (self.auto_stop and self._heard and self._quiet_s >= SILENCE_S):
            self.finished.set()

    def stop(self) -> bytes:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        self.finished.set()
        with self._lock:
            return b"".join(self._chunks)

    @property
    def heard_speech(self) -> bool:
        return self._heard


class VoskRecognizer:
    """Vosk with a grammar of the command phrases: it can only hear one of them (or [unk]), which makes a small
    model reliable for commands."""

    def __init__(self, model_dir: str | Path, phrases: list[str]) -> None:
        from vosk import KaldiRecognizer, Model, SetLogLevel
        SetLogLevel(-1)
        self._model = Model(str(model_dir))
        self._grammar = json.dumps(list(phrases) + ["[unk]"], ensure_ascii=False)
        self._new = lambda: KaldiRecognizer(self._model, RATE, self._grammar)

    def transcribe(self, pcm: bytes) -> str:
        rec = self._new()
        rec.AcceptWaveform(pcm)
        text = json.loads(rec.FinalResult()).get("text", "")
        return "" if text.strip() == "[unk]" else text.replace("[unk]", "").strip()


class WhisperRecognizer:
    """faster-whisper on the CPU (int8); the command phrases go in as the prompt, so it leans towards them."""

    def __init__(self, model_dir: str | Path, lang: str, phrases: list[str]) -> None:
        from faster_whisper import WhisperModel
        self._model = WhisperModel(str(model_dir), device="cpu", compute_type="int8")
        self._lang = lang if lang in ("tr", "en") else None
        self._prompt = ", ".join(phrases[:60])

    def transcribe(self, pcm: bytes) -> str:
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        segments, _info = self._model.transcribe(audio, language=self._lang, beam_size=1, vad_filter=False,
                                                 condition_on_previous_text=False, initial_prompt=self._prompt)
        return " ".join(s.text.strip() for s in segments).strip()


def make_recognizer(engine: str, model_dir: str | Path, lang: str, phrases: list[str]):
    if engine == "vosk":
        return VoskRecognizer(model_dir, phrases)
    if engine == "whisper":
        return WhisperRecognizer(model_dir, lang, phrases)
    raise ValueError(f"no recogniser for {engine!r}")
