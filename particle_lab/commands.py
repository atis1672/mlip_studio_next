"""Commands of the Particle Lab, typed or spoken, in Turkish or English: "kurşuna 5 GeV elektron gönder", "150 MeV proton in water".

parse() turns a sentence into a list of (action, value); it needs no window. Several settings may stand in one sentence; an
action such as run always comes after them. Words are matched by their beginning, so Turkish endings do not matter."""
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
UNITS = {"kev": ("energy", 1e-3), "mev": ("energy", 1.0), "gev": ("energy", 1e3), "tev": ("energy", 1e6), "ev": ("energy", 1e-6),
         "elektronvolt": ("energy", 1e-6), "electronvolt": ("energy", 1e-6), "mega": ("energy", 1.0), "giga": ("energy", 1e3),
         "tesla": ("field", 1.0), "t": ("field", 1.0), "cm": ("thickness", 1.0), "santim": ("thickness", 1.0), "santimetre": ("thickness", 1.0),
         "centimeter": ("thickness", 1.0), "centimeters": ("thickness", 1.0), "centimetre": ("thickness", 1.0), "mm": ("thickness", 0.1),
         "metre": ("thickness", 100.0), "m": ("thickness", 100.0), "meter": ("thickness", 100.0)}
COUNT = ("parcacik", "particle", "tane", "adet", "olay", "event")

# (first letters of a word or phrase, action, value); longer phrases are tried first
WORDS = [
    ("parcacik demeti", "page", "ring"), ("hizlandirici", "page", "ring"), ("accelerator", "page", "ring"), ("ring", "page", "ring"), ("halka", "page", "ring"),
    ("carpisma", "page", "events"), ("carpistir", "page", "events"), ("collision", "page", "events"), ("collide", "page", "events"), ("bozunum", "page", "events"), ("decay", "page", "events"),
    ("cekirdek", "page", "nuclear"), ("nucle", "page", "nuclear"), ("nukle", "page", "nuclear"),
    ("nuklid", "topic", "chart"), ("izotop", "topic", "chart"), ("isotope", "topic", "chart"), ("nuclide", "topic", "chart"), ("kararlilik", "topic", "chart"), ("valley", "topic", "chart"),
    ("zincir", "topic", "chain"), ("chain", "topic", "chain"), ("fizyon", "topic", "fission"), ("fisyon", "topic", "fission"), ("fission", "topic", "fission"), ("fuzyon", "topic", "reaction"), ("fusion", "topic", "reaction"),
    ("reaksiyon", "topic", "reaction"), ("reaction", "topic", "reaction"), ("tepkime", "topic", "reaction"), ("rutherford", "topic", "rutherford"), ("kabuk", "topic", "shell"), ("shell", "topic", "shell"), ("sihirli", "topic", "shell"),
    ("magic", "topic", "shell"), ("son gelisme", "news", None), ("gelismeler", "news", None), ("news", "news", None), ("latest", "news", None),
    ("madde", "page", "matter"), ("matter", "page", "matter"), ("kristal", "page", "crystal"), ("crystal", "page", "crystal"), ("atom", "page", "crystal"),
    ("anti elektron", "beam", "e+"), ("elektronvolt", "", None), ("electronvolt", "", None), ("elektron", "beam", "e-"), ("electron", "beam", "e-"), ("pozitron", "beam", "e+"), ("positron", "beam", "e+"),
    ("proton", "beam", "p"), ("gama", "beam", "gamma"), ("gamma", "beam", "gamma"), ("foton", "beam", "gamma"), ("photon", "beam", "gamma"),
    ("eksi muon", "beam", "mu-"), ("negative muon", "beam", "mu-"), ("muon", "beam", "mu+"), ("myon", "beam", "mu+"), ("eksi pion", "beam", "pi-"), ("negative pion", "beam", "pi-"), ("pion", "beam", "pi+"),
    ("alfa", "beam", "alpha"), ("alpha", "beam", "alpha"), ("karbon", "beam", "C12"), ("carbon", "beam", "C12"),
    ("kursun", "material", "pb"), ("lead", "material", "pb"), ("demir", "material", "fe"), ("iron", "material", "fe"), ("aluminyum", "material", "al"), ("aluminum", "material", "al"), ("aluminium", "material", "al"),
    ("silisyum", "material", "si"), ("silicon", "material", "si"), ("plastik", "material", "plastic"), ("plastic", "material", "plastic"), ("hava", "material", "air"), ("water", "material", "water"),
    ("bosluk", "material", "vacuum"), ("vakum", "material", "vacuum"), ("vacuum", "material", "vacuum"),
    ("bakir", "metal", "Cu"), ("copper", "metal", "Cu"), ("nikel", "metal", "Ni"), ("nickel", "metal", "Ni"), ("altin", "metal", "Au"), ("gold", "metal", "Au"), ("gumus", "metal", "Ag"), ("silver", "metal", "Ag"),
    ("platin", "metal", "Pt"), ("platinum", "metal", "Pt"), ("paladyum", "metal", "Pd"), ("palladium", "metal", "Pd"),
    ("higgs dort", "process", "h_4mu"), ("higgs four", "process", "h_4mu"), ("higgs", "process", "h_gg"), ("z bozon", "process", "z_mumu"), ("z boson", "process", "z_mumu"), ("jpsi", "process", "jpsi"), ("j psi", "process", "jpsi"),
    ("upsilon", "process", "upsilon"), ("ipsilon", "process", "upsilon"), ("lambda", "process", "lambda"), ("lamda", "process", "lambda"), ("kaon", "process", "kshort"),
    ("bragg", "preset", "bragg"), ("dus", "preset", "shower"), ("shower", "preset", "shower"), ("kalorimetre", "preset", "calorimeter"), ("calorimeter", "preset", "calorimeter"), ("sis odasi", "preset", "cloud"),
    ("cloud chamber", "preset", "cloud"),
    ("baslat", "run", None), ("calistir", "run", None), ("gonder", "run", None), ("atesle", "run", None), ("firlat", "run", None), ("start", "run", None), ("run", "run", None), ("fire", "run", None), ("shoot", "run", None), ("send", "run", None),
    ("durdur", "stop", None), ("dur", "stop", None), ("stop", "stop", None), ("tekrar", "replay", None), ("yeniden", "replay", None), ("replay", "replay", None), ("again", "replay", None),
    ("yakinlas", "zoom", 1.25), ("yaklas", "zoom", 1.25), ("zoom in", "zoom", 1.25), ("closer", "zoom", 1.25), ("uzaklas", "zoom", 0.8), ("zoom out", "zoom", 0.8), ("farther", "zoom", 0.8),
    ("sola don", "turn", -30), ("turn left", "turn", -30), ("saga don", "turn", 30), ("turn right", "turn", 30), ("sola cevir", "turn", -30), ("saga cevir", "turn", 30), ("surekli don", "spin", None), ("spin", "spin", None),
    ("yavas", "speed", 0.5), ("slower", "speed", 0.5), ("hizlan", "speed", 2.0), ("daha hizli", "speed", 2.0), ("faster", "speed", 2.0), ("sigdir", "fit", None), ("fit", "fit", None), ("reset view", "fit", None),
    ("esik", "threshold", None), ("threshold", "threshold", None), ("resim kaydet", "save_picture", None), ("goruntuyu kaydet", "save_picture", None), ("save picture", "save_picture", None),
    ("animasyon kaydet", "save_animation", None), ("save animation", "save_animation", None), ("veri kaydet", "save_data", None), ("verileri kaydet", "save_data", None), ("save data", "save_data", None),
    ("ses ac", "sound", True), ("sound on", "sound", True), ("ses kapat", "sound", False), ("sesi kapat", "sound", False), ("sound off", "sound", False), ("yardim", "help", None), ("komut", "help", None), ("help", "help", None), ("commands", "help", None),
]
WORDS.sort(key=lambda w: -len(w[0]))
EXACT = {"air": ("material", "air"), "havaya": ("material", "air"), "su": ("material", "water"), "suya": ("material", "water"), "suda": ("material", "water"), "suyun": ("material", "water"), "z": ("process", "z_mumu")}
SHORT = {"dur", "run", "fit", "fire", "ring", "atom", "lead", "hava", "dus", "send"}       # must be a whole word (or an ending listed in ENDINGS)
# element names people say; any symbol works too ("Th 232", "U-238")
ELEMENTS = {"hidrojen": "H", "hydrogen": "H", "doteryum": "d", "deuterium": "d", "trityum": "t", "tritium": "t", "helyum": "He", "helium": "He", "lityum": "Li", "lithium": "Li", "berilyum": "Be", "beryllium": "Be",
            "karbon": "C", "carbon": "C", "azot": "N", "nitrogen": "N", "oksijen": "O", "oxygen": "O", "kalsiyum": "Ca", "calcium": "Ca", "demir": "Fe", "iron": "Fe", "kobalt": "Co", "cobalt": "Co", "nikel": "Ni",
            "nickel": "Ni", "stronsiyum": "Sr", "strontium": "Sr", "molibden": "Mo", "molybdenum": "Mo", "teknesyum": "Tc", "technetium": "Tc", "kalay": "Sn", "tin": "Sn", "iyot": "I", "iodine": "I", "ksenon": "Xe",
            "xenon": "Xe", "sezyum": "Cs", "cesium": "Cs", "caesium": "Cs", "kursun": "Pb", "lead": "Pb", "bizmut": "Bi", "bismuth": "Bi", "polonyum": "Po", "polonium": "Po", "radon": "Rn", "radyum": "Ra", "radium": "Ra",
            "toryum": "Th", "thorium": "Th", "uranyum": "U", "uranium": "U", "plutonyum": "Pu", "plutonium": "Pu", "amerikyum": "Am", "americium": "Am", "kaliforniyum": "Cf", "californium": "Cf", "potasyum": "K", "potassium": "K",
            "tellur": "Te", "tellurium": "Te", "altin": "Au", "gold": "Au", "bakir": "Cu", "copper": "Cu"}
ENDINGS = ("", "a", "e", "u", "i", "da", "de", "ya", "ye", "un", "in", "s", "dan", "den", "in icinde")
SETTINGS = ("page", "topic", "nuclide", "preset", "process", "beam", "material", "metal", "direction", "energy", "field", "thickness", "count")


def fold(text: str) -> str:
    s = text.replace("İ", "i").replace("I", "ı").lower().replace("ı", "i")
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    s = re.sub(r"(?<=\d),(?=\d)", ".", s)
    s = re.sub(r"(\d)([a-z])", r"\1 \2", s)
    s = re.sub(r"[^a-z0-9.+\- ]", " ", s)
    return re.sub(r"\s+", " ", re.sub(r"\.(?!\d)", " ", s)).strip()


def numbers(words: list[str]) -> list:
    """Joins number words and digits: ['yuz','elli','mev'] -> [150.0, 'mev']; 'iki bucuk' -> 2.5; 'on bin' -> 10000."""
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
                if w == "on" and not seen and (i + 1 >= len(words) or not _numeric(words[i + 1])) and i > 0:       # English "on"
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


def _numeric(w):
    return w in NUMBERS or w in SCALES or w in ("bucuk",) or w[:1].isdigit() or any(w.startswith(u) and len(u) > 1 for u in UNITS)


def _nuclide(toks: list) -> str | None:
    """Takes 'u-238', 'uranyum 238', 'th 232', '238 u' out of the words; returns 'U-238' or None."""
    from particle_lab.nuclear import ZOF, get
    for i, w in enumerate(toks):
        if not isinstance(w, str):
            continue
        m = re.fullmatch(r"([a-z]{1,2})-?(\d{1,3})", w)
        if m and m[1].capitalize() in ZOF and get(int(m[2]), ZOF[m[1].capitalize()]):
            del toks[i]
            return f"{m[1].capitalize()}-{m[2]}"
        el = ELEMENTS.get(w) or next((s for k, s in ELEMENTS.items() if len(k) > 5 and w.startswith(k)), None) or (w.capitalize() if w.capitalize() in ZOF else None)
        if el is None or el not in ZOF:
            continue
        nxt, prev = (toks[i + 1] if i + 1 < len(toks) else None), (toks[i - 1] if i else None)
        after = toks[i + 2] if i + 2 < len(toks) else None
        if isinstance(nxt, float) and nxt == abs(int(nxt)) and nxt and get(int(abs(nxt)), ZOF[el]) and not (isinstance(after, str) and (after in UNITS or after.startswith(COUNT) or after.startswith(("elektron", "electron")))):
            del toks[i:i + 2]
            return f"{el}-{int(abs(nxt))}"
        if isinstance(prev, float) and prev == int(prev) and prev > 0 and w not in UNITS and w not in ("in", "at", "as", "no", "he", "be", "i", "es", "se", "on") and get(int(prev), ZOF[el]):
            del toks[i - 1:i + 1]
            return f"{el}-{int(prev)}"
    return None


def parse(text: str) -> list[tuple]:
    toks = numbers(fold(text).split())
    found: dict[str, object] = {}
    nuc = _nuclide(toks)
    if nuc:
        found["nuclide"] = nuc
    actions: list[tuple] = []
    rest = []
    i = 0
    while i < len(toks):
        w = toks[i]
        if isinstance(w, float):
            u = toks[i + 1] if i + 1 < len(toks) else None
            hit = None
            if isinstance(u, str):
                hit = next((UNITS[k] for k in sorted(UNITS, key=len, reverse=True) if u == k or (len(k) > 1 and u.startswith(k))), None)
                if hit is None and u.startswith(COUNT):
                    hit = ("count", 1.0)
            if hit:
                found[hit[0]] = round(w * hit[1], 12)
                i += 2
                if u in ("mega", "giga") and i < len(toks) and str(toks[i]).startswith(("elektron", "electron")):
                    i += 1
                continue
            if w in (100, 110, 111):
                found["direction"] = str(int(w))
            rest.append(w)
        else:
            rest.append(w)
        i += 1
    i = 0
    while i < len(rest):
        w = rest[i]
        if isinstance(w, float):
            i += 1
            continue
        if w in EXACT:
            k, v = EXACT[w]
            found[k] = v
            i += 1
            continue
        step = 1
        for start, act, val in WORDS:
            parts = start.split()
            here = rest[i:i + len(parts)]
            if len(here) < len(parts) or any(isinstance(h, float) for h in here) or here[:-1] != parts[:-1] or not here[-1].startswith(parts[-1]):
                continue
            if parts[-1] in SHORT and here[-1][len(parts[-1]):] not in ENDINGS:
                continue
            if act in SETTINGS:
                found.setdefault(act, val)
            elif act and (act, val) not in actions:
                actions.append((act, val))
            step = len(parts)
            break
        i += step
    return [(k, found[k]) for k in SETTINGS if k in found] + actions


def vocabulary(lang: str) -> list[str]:
    """Words for the speech recogniser (it hears these best)."""
    tr = ["başlat", "çalıştır", "gönder", "durdur", "tekrar", "yakınlaş", "uzaklaş", "sola dön", "sağa dön", "sığdır", "yavaş", "hızlan", "eşik", "yardım",
          "proton", "elektron", "pozitron", "gama", "foton", "müon", "pion", "alfa", "karbon", "su", "kurşun", "demir", "alüminyum", "silisyum", "plastik", "hava",
          "bakır", "nikel", "altın", "gümüş", "platin", "madde", "çarpışma", "bozunum", "hızlandırıcı", "kristal", "z bozonu", "higgs", "lambda", "kaon",
          "duş", "sis odası", "kalorimetre", "tesla", "mega", "giga", "santim", "parçacık", "resim kaydet", "veri kaydet", "animasyon kaydet", "ses aç", "ses kapat", "çekirdek", "izotop", "zincir", "fisyon", "füzyon", "kabuk", "uranyum", "toryum", "radyum", "radon", "plütonyum",
          "sıfır", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan", "yüz", "bin", "buçuk", "nokta"]
    en = ["start", "run", "send", "stop", "replay", "zoom in", "zoom out", "turn left", "turn right", "fit", "slower", "faster", "threshold", "help",
          "proton", "electron", "positron", "gamma", "photon", "muon", "pion", "alpha", "carbon", "water", "lead", "iron", "aluminum", "silicon", "plastic", "air",
          "copper", "nickel", "gold", "silver", "platinum", "matter", "collision", "decay", "accelerator", "crystal", "z boson", "higgs", "lambda", "kaon", "shower",
          "cloud chamber", "calorimeter", "tesla", "mega", "giga", "centimeters", "particles", "save picture", "save data", "save animation", "sound on", "sound off", "nucleus", "isotope", "chain", "fission", "fusion", "shell", "uranium", "thorium", "radium", "radon", "plutonium",
          "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "point"]
    return tr if lang == "tr" else en
