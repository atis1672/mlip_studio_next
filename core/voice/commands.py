"""Which spoken words run which Workbench command (no tkinter; tested without a display).

A command is matched on the recognised text, in the interface language, after folding (lower case the Turkish way,
ç→c, ğ→g, ı→i, ö→o, ş→s, ü→u, punctuation away), so "Çalıştır", "calistir" and "çalıştır." all match. The longest
phrase found inside the text wins; if none is found, a close spelling (difflib ratio ≥ 0.82) of a whole phrase
still counts, because a recogniser often gets a letter or two wrong. Commands that cannot be taken back, or that
stop running work, ask first (``confirm``).
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

FUZZY_MIN = 0.82


@dataclass(frozen=True)
class Command:
    id: str
    tr: tuple[str, ...]
    en: tuple[str, ...]
    confirm: bool = False      # asks before it runs (stops work or closes windows)


COMMANDS: tuple[Command, ...] = (
    Command("run", ("çalıştır", "hesabı başlat", "işi başlat", "başlat"), ("run", "run job", "start job", "start")),
    Command("stop", ("durdur", "işi durdur", "hesabı durdur"), ("stop", "stop job"), confirm=True),
    Command("queue", ("kuyruğu çalıştır", "kuyruk"), ("run queue", "queue")),
    Command("setup", ("hesap kurulumu", "kurulumu aç", "kurulum"), ("compute setup", "open setup", "setup")),
    Command("load", ("yapı yükle", "yapı aç", "dosya aç"), ("load structure", "open structure", "open file")),
    Command("results", ("sonuçları aç", "sonuçları göster", "sonuçlar"), ("open results", "show results", "results")),
    Command("cascade", ("basamakla", "pencereleri basamakla"), ("cascade", "cascade windows")),
    Command("tile", ("döşe", "pencereleri döşe", "yan yana"), ("tile", "tile windows", "side by side")),
    Command("close_all", ("pencereleri kapat", "hepsini kapat", "tümünü kapat"), ("close windows", "close all"),
            confirm=True),
    Command("close", ("kapat", "pencereyi kapat", "bunu kapat"), ("close", "close window", "close this")),
    Command("fit", ("sığdır", "ortala", "ekrana sığdır"), ("fit", "fit view", "centre", "center")),
    Command("rotate", ("döndür", "otuz derece döndür"), ("rotate", "turn")),
    Command("cell_only", ("yalnız hücre", "sadece hücre"), ("cell only", "only the cell")),
    Command("image_atoms", ("görüntü atomları", "komşuları göster"), ("image atoms", "show neighbours", "show neighbors")),
    Command("file_atoms", ("dosyadaki atomlar", "dosya atomları"), ("file atoms", "atoms of the file")),
    Command("labels_on", ("etiketleri göster", "etiketleri aç"), ("show labels", "labels on")),
    Command("labels_off", ("etiketleri gizle", "etiketleri kapat"), ("hide labels", "labels off")),
    Command("save", ("kaydet",), ("save",)),
    Command("report", ("rapor yazdır", "rapor oluştur"), ("print report", "make report")),
    Command("help", ("yardım", "kılavuz"), ("help", "manual")),
    Command("shortcuts", ("kısayollar", "klavye kısayolları"), ("shortcuts", "keyboard shortcuts")),
    Command("commands", ("komut listesi", "sesli komutlar"), ("command list", "voice commands")),
    Command("dark", ("koyu tema", "karanlık tema"), ("dark theme", "dark mode")),
    Command("light", ("açık tema", "aydınlık tema"), ("light theme", "light mode")),
    Command("al", ("aktif öğrenme",), ("active learning",)),
    Command("jobs", ("işler paneli", "işleri göster"), ("jobs panel", "show jobs")),
    Command("xrd", ("x ışını", "xrd deseni", "toz deseni"), ("x ray", "xrd pattern", "powder pattern")),
    Command("pores", ("gözenek analizi", "gözenekler"), ("pore analysis", "pores")),
    Command("analysis", ("yapı analizi", "yörünge analizi"), ("structure analysis", "trajectory analysis")),
    Command("screening", ("toplu tarama",), ("batch screening", "screening")),
    Command("builder", ("yüzey kurucu", "kusur kurucu"), ("slab builder", "defect builder")),
    Command("crystal", ("kristal kurucu", "kristal kur"), ("crystal builder", "build crystal")),
    Command("molecule", ("molekül çizici", "molekül çiz"), ("molecule sketcher", "draw molecule")),
)
BY_ID = {c.id: c for c in COMMANDS}

_FOLD = str.maketrans({"ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i", "û": "u"})


def fold(text: str) -> str:
    """Lower case the Turkish way (İ → i, I → ı), then ASCII letters, single spaces, no punctuation."""
    t = str(text or "").replace("İ", "i").replace("I", "ı").lower()
    t = t.translate(_FOLD)
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return " ".join(t.split())


def phrases(cmd: Command, lang: str) -> tuple[str, ...]:
    return cmd.tr if lang == "tr" else cmd.en


def vocabulary(lang: str) -> list[str]:
    """Every phrase of every command in that language (a Vosk grammar: the recogniser only picks among these)."""
    out: list[str] = []
    for c in COMMANDS:
        for p in phrases(c, lang):
            if p not in out:
                out.append(p)
    return out


def match(text: str, lang: str) -> tuple[Command | None, float]:
    """The command the words ask for and how sure the match is (1.0: a phrase inside the text), or (None, 0)."""
    said = fold(text)
    if not said:
        return None, 0.0
    padded = f" {said} "
    best: tuple[int, Command] | None = None
    for c in COMMANDS:
        for p in phrases(c, lang):
            fp = fold(p)
            if fp and f" {fp} " in padded and (best is None or len(fp) > best[0]):
                best = (len(fp), c)
    if best is not None:
        return best[1], 1.0
    cand: tuple[float, Command] | None = None
    for c in COMMANDS:
        for p in phrases(c, lang):
            r = difflib.SequenceMatcher(None, said, fold(p)).ratio()
            if r >= FUZZY_MIN and (cand is None or r > cand[0]):
                cand = (r, c)
    return (cand[1], round(cand[0], 3)) if cand else (None, 0.0)
