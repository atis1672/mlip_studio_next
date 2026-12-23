"""Reading typed and spoken sentences: letters without accents, numbers in words (Turkish and English)."""
from __future__ import annotations

import re
import unicodedata

NUMBERS = {
    "sifir": 0, "bir": 1, "iki": 2, "uc": 3, "dort": 4, "bes": 5, "alti": 6, "yedi": 7, "sekiz": 8, "dokuz": 9, "on": 10, "yirmi": 20,
    "otuz": 30, "kirk": 40, "elli": 50, "altmis": 60, "yetmis": 70, "seksen": 80, "doksan": 90,
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
SCALES = {"yuz": 100, "hundred": 100, "bin": 1000, "thousand": 1000, "milyon": 10 ** 6, "million": 10 ** 6}
POINT = {"nokta", "virgul", "point"}


def fold(text: str) -> str:
    s = text.replace("İ", "i").replace("I", "ı").lower().replace("ı", "i")
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    s = re.sub(r"(?<=\d),(?=\d)", ".", s)
    s = re.sub(r"(\d)([a-z])", r"\1 \2", s)
    s = re.sub(r"[^a-z0-9.+\- ]", " ", s)
    return re.sub(r"\s+", " ", re.sub(r"\.(?!\d)", " ", s)).strip()


def _numeric(w, units):
    return w in NUMBERS or w in SCALES or w in ("bucuk",) or w[:1].isdigit() or any(w.startswith(u) and len(u) > 1 for u in units)


def numbers(words: list[str], units=()) -> list:
    """Joins number words and digits: ['yuz','elli','mev'] -> [150.0, 'mev']; 'iki bucuk' -> 2.5; 'on bin' -> 10000. units: the names of units
    that may follow a number (they tell the Turkish 'on' from the English one)."""
    out, i = [], 0
    while i < len(words):
        total, cur, seen, frac = 0.0, 0.0, False, None
        while i < len(words):
            w = words[i]
            if frac is not None and w in NUMBERS and NUMBERS[w] < 10:
                frac += str(NUMBERS[w])
            elif re.fullmatch(r"[+-]?\d+(\.\d+)?", w):
                if seen and frac is None:
                    break
                cur += float(w)
            elif w in NUMBERS and frac is None:
                if w == "on" and not seen and (i + 1 >= len(words) or not _numeric(words[i + 1], units)) and i > 0:       # English "on"
                    break
                cur += NUMBERS[w]
            elif w in SCALES and frac is None:
                if SCALES[w] == 100:
                    cur = max(cur, 1) * 100
                else:
                    total, cur = total + max(cur, 1) * SCALES[w], 0.0
            elif w in ("bucuk", "yarim"):
                cur += 0.5
            elif w in POINT and frac is None and i + 1 < len(words) and words[i + 1] in NUMBERS:
                frac = ""
            else:
                break
            seen, i = True, i + 1
        if seen:
            out.append(total + cur + (float("0." + frac) if frac else 0.0))
        else:
            out.append(words[i])
            i += 1
    return out


# (first letters of a word or phrase, action, value) of what every laboratory window can do
ACTIONS = [
    ("baslat", "run", None), ("calistir", "run", None), ("gonder", "run", None), ("atesle", "run", None), ("firlat", "run", None), ("start", "run", None), ("run", "run", None), ("fire", "run", None), ("shoot", "run", None), ("send", "run", None),
    ("durdur", "stop", None), ("dur", "stop", None), ("stop", "stop", None), ("tekrar", "replay", None), ("yeniden", "replay", None), ("replay", "replay", None), ("again", "replay", None),
    ("yakinlas", "zoom", 1.25), ("yaklas", "zoom", 1.25), ("zoom in", "zoom", 1.25), ("closer", "zoom", 1.25), ("uzaklas", "zoom", 0.8), ("zoom out", "zoom", 0.8), ("farther", "zoom", 0.8),
    ("sola don", "turn", -30), ("turn left", "turn", -30), ("saga don", "turn", 30), ("turn right", "turn", 30), ("sola cevir", "turn", -30), ("saga cevir", "turn", 30), ("surekli don", "spin", None), ("spin", "spin", None),
    ("yavas", "speed", 0.5), ("slower", "speed", 0.5), ("hizlan", "speed", 2.0), ("daha hizli", "speed", 2.0), ("faster", "speed", 2.0), ("sigdir", "fit", None), ("fit", "fit", None), ("reset view", "fit", None),
    ("resim kaydet", "save_picture", None), ("goruntuyu kaydet", "save_picture", None), ("save picture", "save_picture", None),
    ("animasyon kaydet", "save_animation", None), ("save animation", "save_animation", None), ("veri kaydet", "save_data", None), ("verileri kaydet", "save_data", None), ("save data", "save_data", None),
    ("ses ac", "sound", True), ("sound on", "sound", True), ("ses kapat", "sound", False), ("sesi kapat", "sound", False), ("sound off", "sound", False), ("yardim", "help", None), ("komut", "help", None), ("help", "help", None), ("commands", "help", None),
]
ENDINGS = ("", "a", "e", "u", "i", "da", "de", "ya", "ye", "un", "in", "s", "dan", "den", "in icinde")


def match(rest: list, words: list, exact: dict, short: set, settings: tuple, found: dict, actions: list) -> None:
    """Puts the settings (into found) and actions named by the words that are left; words: (beginning, action, value), longest first;
    short: beginnings that must be whole words, or have one of the endings."""
    i = 0
    while i < len(rest):
        w = rest[i]
        if isinstance(w, float):
            i += 1
            continue
        if w in exact:
            k, v = exact[w]
            found[k] = v
            i += 1
            continue
        step = 1
        for start, act, val in words:
            parts = start.split()
            here = rest[i:i + len(parts)]
            if len(here) < len(parts) or any(isinstance(h, float) for h in here) or here[:-1] != parts[:-1] or not here[-1].startswith(parts[-1]):
                continue
            if parts[-1] in short and here[-1][len(parts[-1]):] not in ENDINGS:
                continue
            if act in settings:
                found.setdefault(act, val)
            elif act and (act, val) not in actions:
                actions.append((act, val))
            step = len(parts)
            break
        i += step
