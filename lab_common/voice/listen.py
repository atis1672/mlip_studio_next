"""The microphone and the two recognisers of the laboratories (no tkinter): a copy of core/voice/listen.py. Everything heavy is imported only when used, so the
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
SPEECH_RMS = 500            # int16 level that always counts as speech
SPEECH_MIN = 120            # the speech level never goes below this (quiet laptop microphones speak at ~150-400)
SILENT_PEAK = 40            # a recording whose loudest sample stays below this is silence: a muted or blocked mic
SILENCE_S = 0.7
FLOOR_S = 0.3               # the first 0.3 s give the room's noise level


def default_input() -> tuple[str, float]:
    """(name, default sample rate) of the default input device, or ("", 0) when there is none / it cannot be read."""
    try:
        import sounddevice as sd
        d = sd.query_devices(kind="input")
        return str(d.get("name", "")), float(d.get("default_samplerate") or 0)
    except Exception:
        return "", 0.0


def resample(pcm: bytes, rate_in: float, rate_out: int = RATE) -> bytes:
    """16-bit mono audio from rate_in to rate_out (linear interpolation; enough for speech commands)."""
    if not pcm or not rate_in or int(rate_in) == rate_out:
        return pcm
    x = np.frombuffer(pcm, dtype=np.int16).astype(np.float64)
    n_out = int(round(len(x) * rate_out / float(rate_in)))
    if n_out < 2:
        return b""
    t_in = np.arange(len(x)) / float(rate_in)
    t_out = np.arange(n_out) / float(rate_out)
    return np.clip(np.interp(t_out, t_in, x), -32768, 32767).astype(np.int16).tobytes()


class Recorder:
    """Records 16-bit mono audio. It asks the sound card for 16 kHz; when the device refuses that rate (some Windows
    drivers do) it records at the device's own rate and converts. The speech level adapts to the room: 4 x the noise
    of the first 0.3 s, between SPEECH_MIN and SPEECH_RMS."""

    def __init__(self, max_s: float = 6.0, auto_stop: bool = False, stream_factory=None) -> None:
        self.max_s, self.auto_stop = max_s, auto_stop
        self._chunks: list[bytes] = []
        self._lock = threading.Lock()
        self._heard = False
        self._quiet_s = 0.0
        self._total_s = 0.0
        self._floor: list[float] = []
        self.peak = 0
        self.rate = RATE
        self.device = ""
        self.finished = threading.Event()
        self._stream = None
        self._factory = stream_factory

    def start(self) -> None:
        if self._factory is None:
            import sounddevice as sd       # MIT; ships PortAudio on Windows and macOS
            self.device, dev_rate = default_input()

            def open_at(rate):
                return lambda cb: sd.RawInputStream(samplerate=rate, channels=1, dtype="int16",
                                                    blocksize=int(rate // 10), callback=cb)
            try:
                self._stream = open_at(RATE)(self._callback)
            except Exception:
                if not dev_rate or int(dev_rate) == RATE:
                    raise
                self.rate = int(dev_rate)  # the device refuses 16 kHz: record at its own rate, convert on stop()
                self._stream = open_at(self.rate)(self._callback)
        else:
            self._stream = self._factory(self._callback)
        self._stream.start()

    @property
    def threshold(self) -> float:
        if not self._floor:
            return SPEECH_RMS
        return min(SPEECH_RMS, max(SPEECH_MIN, 4.0 * float(np.median(self._floor))))

    def _callback(self, indata, frames, _time, _status) -> None:
        data = bytes(indata)
        with self._lock:
            self._chunks.append(data)
        dt = frames / float(self.rate)
        samples = np.frombuffer(data, dtype=np.int16).astype(np.float64) if data else np.zeros(1)
        level = float(np.sqrt(np.mean(samples ** 2)))
        self.peak = max(self.peak, int(np.max(np.abs(samples))))
        if self._total_s < FLOOR_S:
            self._floor.append(level)
        self._total_s += dt
        if level >= self.threshold:
            self._heard, self._quiet_s = True, 0.0
        else:
            self._quiet_s += dt
        if self._total_s >= self.max_s or (self.auto_stop and self._heard and self._quiet_s >= SILENCE_S):
            self.finished.set()

    def stop(self) -> bytes:
        """Stops recording; returns the audio as 16 kHz 16-bit mono."""
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        self.finished.set()
        with self._lock:
            pcm = b"".join(self._chunks)
        return resample(pcm, self.rate) if self.rate != RATE else pcm

    @property
    def heard_speech(self) -> bool:
        return self._heard

    @property
    def silent(self) -> bool:
        """Nothing came from the microphone at all (muted, blocked by Windows privacy settings, or the wrong device)."""
        return self._total_s > 0 and self.peak < SILENT_PEAK


def KaldiRecognizerFree(model):
    from vosk import KaldiRecognizer
    return KaldiRecognizer(model, RATE)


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
        text = "" if text.strip() == "[unk]" else text.replace("[unk]", "").strip()
        if not text:
            # a phrase with a word the small model does not know cannot be heard through the grammar: listen once
            # more without it and let the command matcher (which forgives small differences) decide
            free = KaldiRecognizerFree(self._model)
            free.AcceptWaveform(pcm)
            text = json.loads(free.FinalResult()).get("text", "").strip()
        return text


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
