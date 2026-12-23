"""Commands of the Particle Lab, typed or spoken, in Turkish or English: "kurşuna 5 GeV elektron gönder", "150 MeV proton in water".

parse() turns a sentence into a list of (action, value); it needs no window. Several settings may stand in one sentence; an
action such as run always comes after them. Words are matched by their beginning, so Turkish endings do not matter."""
from __future__ import annotations

import re

from lab_common.words import ACTIONS, fold, match, numbers

UNITS = {"kev": ("energy", 1e-3), "mev": ("energy", 1.0), "gev": ("energy", 1e3), "tev": ("energy", 1e6), "ev": ("energy", 1e-6),
         "elektronvolt": ("energy", 1e-6), "electronvolt": ("energy", 1e-6), "mega": ("energy", 1.0), "giga": ("energy", 1e3),
         "tesla": ("field", 1.0), "t": ("field", 1.0), "cm": ("thickness", 1.0), "santim": ("thickness", 1.0), "santimetre": ("thickness", 1.0),
         "centimeter": ("thickness", 1.0), "centimeters": ("thickness", 1.0), "centimetre": ("thickness", 1.0), "mm": ("thickness", 0.1),
         "metre": ("thickness", 100.0), "m": ("thickness", 100.0), "meter": ("thickness", 100.0)}
COUNT = ("parcacik", "particle", "tane", "adet", "olay", "event")

# (first letters of a word or phrase, action, value); longer phrases are tried first
WORDS = [
    ("isik kaynak", "page", "light"), ("light source", "page", "light"), ("sinkrotron isi", "kind", "bend"), ("synchrotron radiation", "kind", "bend"), ("synchrotron light", "kind", "bend"), ("dipol", "kind", "bend"), ("bending magnet", "kind", "bend"),
    ("ondulator", "kind", "undulator"), ("undulator", "kind", "undulator"), ("cok bukumlu", "kind", "mba"), ("multi bend", "kind", "mba"), ("achromat", "kind", "mba"), ("akromat", "kind", "mba"), ("mba", "kind", "mba"), ("depolama halka", "kind", "mba"), ("storage ring", "kind", "mba"),
    ("serbest elektron lazer", "kind", "fel"), ("free electron laser", "kind", "fel"), ("fel", "kind", "fel"), ("plazma", "kind", "plasma"), ("plasma", "kind", "plasma"), ("wakefield", "kind", "plasma"), ("iz alani", "kind", "plasma"),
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
    ("esik", "threshold", None), ("threshold", "threshold", None),
] + ACTIONS
WORDS.sort(key=lambda w: -len(w[0]))
EXACT = {"air": ("material", "air"), "havaya": ("material", "air"), "su": ("material", "water"), "suya": ("material", "water"), "suda": ("material", "water"), "suyun": ("material", "water"), "z": ("process", "z_mumu")}
SHORT = {"dur", "run", "fit", "fire", "ring", "atom", "lead", "hava", "dus", "send", "fel", "mba"}       # must be a whole word (or an ending listed in ENDINGS)
# element names people say; any symbol works too ("Th 232", "U-238")
ELEMENTS = {"hidrojen": "H", "hydrogen": "H", "doteryum": "d", "deuterium": "d", "trityum": "t", "tritium": "t", "helyum": "He", "helium": "He", "lityum": "Li", "lithium": "Li", "berilyum": "Be", "beryllium": "Be",
            "karbon": "C", "carbon": "C", "azot": "N", "nitrogen": "N", "oksijen": "O", "oxygen": "O", "kalsiyum": "Ca", "calcium": "Ca", "demir": "Fe", "iron": "Fe", "kobalt": "Co", "cobalt": "Co", "nikel": "Ni",
            "nickel": "Ni", "stronsiyum": "Sr", "strontium": "Sr", "molibden": "Mo", "molybdenum": "Mo", "teknesyum": "Tc", "technetium": "Tc", "kalay": "Sn", "tin": "Sn", "iyot": "I", "iodine": "I", "ksenon": "Xe",
            "xenon": "Xe", "sezyum": "Cs", "cesium": "Cs", "caesium": "Cs", "kursun": "Pb", "lead": "Pb", "bizmut": "Bi", "bismuth": "Bi", "polonyum": "Po", "polonium": "Po", "radon": "Rn", "radyum": "Ra", "radium": "Ra",
            "toryum": "Th", "thorium": "Th", "uranyum": "U", "uranium": "U", "plutonyum": "Pu", "plutonium": "Pu", "amerikyum": "Am", "americium": "Am", "kaliforniyum": "Cf", "californium": "Cf", "potasyum": "K", "potassium": "K",
            "tellur": "Te", "tellurium": "Te", "altin": "Au", "gold": "Au", "bakir": "Cu", "copper": "Cu"}
SETTINGS = ("page", "kind", "topic", "nuclide", "preset", "process", "beam", "material", "metal", "direction", "energy", "field", "thickness", "count")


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
    toks = numbers(fold(text).split(), UNITS)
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
    match(rest, WORDS, EXACT, SHORT, SETTINGS, found, actions)
    if "kind" in found:                                                # "plasma accelerator", "MBA ring": the light source, not the page of that word
        found.pop("page", None)
    return [(k, found[k]) for k in SETTINGS if k in found] + actions


def vocabulary(lang: str) -> list[str]:
    """Words for the speech recogniser (it hears these best)."""
    tr = ["başlat", "çalıştır", "gönder", "durdur", "tekrar", "yakınlaş", "uzaklaş", "sola dön", "sağa dön", "sığdır", "yavaş", "hızlan", "eşik", "yardım",
          "proton", "elektron", "pozitron", "gama", "foton", "müon", "pion", "alfa", "karbon", "su", "kurşun", "demir", "alüminyum", "silisyum", "plastik", "hava",
          "bakır", "nikel", "altın", "gümüş", "platin", "madde", "çarpışma", "bozunum", "hızlandırıcı", "ondülatör", "dipol", "serbest elektron lazeri", "plazma", "akromat", "kristal", "z bozonu", "higgs", "lambda", "kaon",
          "duş", "sis odası", "kalorimetre", "tesla", "mega", "giga", "santim", "parçacık", "resim kaydet", "veri kaydet", "animasyon kaydet", "ses aç", "ses kapat", "çekirdek", "izotop", "zincir", "fisyon", "füzyon", "kabuk", "uranyum", "toryum", "radyum", "radon", "plütonyum",
          "sıfır", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan", "yüz", "bin", "buçuk", "nokta"]
    en = ["start", "run", "send", "stop", "replay", "zoom in", "zoom out", "turn left", "turn right", "fit", "slower", "faster", "threshold", "help",
          "proton", "electron", "positron", "gamma", "photon", "muon", "pion", "alpha", "carbon", "water", "lead", "iron", "aluminum", "silicon", "plastic", "air",
          "copper", "nickel", "gold", "silver", "platinum", "matter", "collision", "decay", "accelerator", "undulator", "bending magnet", "free electron laser", "plasma", "achromat", "crystal", "z boson", "higgs", "lambda", "kaon", "shower",
          "cloud chamber", "calorimeter", "tesla", "mega", "giga", "centimeters", "particles", "save picture", "save data", "save animation", "sound on", "sound off", "nucleus", "isotope", "chain", "fission", "fusion", "shell", "uranium", "thorium", "radium", "radon", "plutonium",
          "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "point"]
    return tr if lang == "tr" else en
