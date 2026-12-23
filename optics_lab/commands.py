"""Commands of the Optics & Laser Lab, typed or spoken, in Turkish or English: "çift yarık başlat", "532 nm", "Pockels 3 kV"."""
from __future__ import annotations

from lab_common.words import ACTIONS, fold, match, numbers

UNITS = {"nm": ("lam", 1.0), "nanometre": ("lam", 1.0), "nanometer": ("lam", 1.0), "kv": ("volts", 1000.0), "kilovolt": ("volts", 1000.0), "v": ("volts", 1.0), "volt": ("volts", 1.0),
         "w": ("power", 1.0), "watt": ("power", 1.0), "mw": ("power", 1e-3), "kw": ("power", 1e3), "derece": ("angle", 1.0), "degree": ("angle", 1.0), "degrees": ("angle", 1.0), "tesla": ("field", 1.0),
         "m": ("z", 1.0), "metre": ("z", 1.0), "meter": ("z", 1.0), "cm": ("z", 0.01), "santim": ("z", 0.01), "mm": ("size", 1.0), "milimetre": ("size", 1.0), "millimeter": ("size", 1.0)}
SETTINGS = ("page", "kind", "medium", "crystal", "look", "lam", "volts", "power", "angle", "field", "z", "size")
PAGE_OF = {"path": "beam", "cavity": "beam", "plate": "polar", "pockels": "polar", "kerr": "polar", "faraday": "polar", "mzm": "polar", "surface": "polar", "circle": "waves", "slit": "waves", "double": "waves",
           "grating": "waves", "square": "waves", "gauss": "waves", "michelson": "waves", "fabry": "waves", "ar": "film", "ar2": "film", "mirror": "film", "filter": "film", "gold": "film", "own": "film",
           "on": "laser", "active": "laser", "passive": "laser", "locked": "laser", "BBO": "shg", "KTP": "shg", "LiNbO3": "shg", "KDP": "shg", "KD*P": "shg",
           "fiber": "photon", "guide": "photon", "coupler": "photon", "ring": "photon", "source": "photon", "detector": "photon", "crystal": "photon"}
WORDS = [
    ("isin", "page", "beam"), ("beam", "page", "beam"), ("polariz", "page", "polar"), ("polaris", "page", "polar"), ("kirinim ag", "kind", "grating"), ("kirinim", "page", "waves"), ("girisim", "page", "waves"), ("diffraction", "page", "waves"),
    ("interference", "page", "waves"), ("ince film", "page", "film"), ("thin film", "page", "film"), ("kaplama", "page", "film"), ("coating", "page", "film"), ("lazer", "page", "laser"), ("laser", "page", "laser"),
    ("ikinci harmonik", "page", "shg"), ("second harmonic", "page", "shg"), ("harmonik", "page", "shg"), ("frekans katlama", "page", "shg"), ("frequency doubling", "page", "shg"),
    ("mercek", "kind", "path"), ("lens", "kind", "path"), ("rezonator", "kind", "cavity"), ("resonator", "kind", "cavity"), ("kavite", "kind", "cavity"), ("cavity", "kind", "cavity"),
    ("dalga plaka", "kind", "plate"), ("wave plate", "kind", "plate"), ("waveplate", "kind", "plate"), ("pockels", "kind", "pockels"), ("kerr", "kind", "kerr"), ("faraday", "kind", "faraday"), ("mach", "kind", "mzm"), ("modulator", "kind", "mzm"),
    ("brewster", "kind", "surface"), ("yansima onleyici", "kind", "ar"), ("yansima", "kind", "surface"), ("reflection", "kind", "surface"), ("poincare", "look", "sphere"), ("kure", "look", "sphere"), ("sphere", "look", "sphere"),
    ("dairesel delik", "kind", "circle"), ("round hole", "kind", "circle"), ("airy", "kind", "circle"), ("tek yarik", "kind", "slit"), ("single slit", "kind", "slit"), ("cift yarik", "kind", "double"), ("double slit", "kind", "double"),
    ("yarik", "kind", "slit"), ("kirinim agi", "kind", "grating"), ("grating", "kind", "grating"), ("kare delik", "kind", "square"), ("square hole", "kind", "square"), ("gauss", "kind", "gauss"), ("michelson", "kind", "michelson"), ("fabry", "kind", "fabry"),
    ("antireflection", "kind", "ar"), ("cok katli ayna", "kind", "mirror"), ("ayna", "kind", "mirror"), ("mirror", "kind", "mirror"), ("suzgec", "kind", "filter"), ("filtre", "kind", "filter"), ("filter", "kind", "filter"), ("altin film", "kind", "gold"), ("gold film", "kind", "gold"),
    ("edilgen", "kind", "passive"), ("pasif", "kind", "passive"), ("passive", "kind", "passive"), ("q anahtar", "kind", "active"), ("q switch", "kind", "active"), ("mod kilit", "kind", "locked"), ("mode lock", "kind", "locked"), ("surekli cikis", "kind", "on"), ("switching on", "kind", "on"),
    ("fotonik kristal", "kind", "crystal"), ("photonic crystal", "kind", "crystal"), ("fotonik", "page", "photon"), ("photonic", "page", "photon"), ("fiber", "kind", "fiber"), ("fibre", "kind", "fiber"), ("dalga kilavuz", "kind", "guide"),
    ("waveguide", "kind", "guide"), ("baglastirici", "kind", "coupler"), ("coupler", "kind", "coupler"), ("halka rezonator", "kind", "ring"), ("halka", "kind", "ring"), ("ring resonator", "kind", "ring"), ("ring", "kind", "ring"), ("led", "kind", "source"),
    ("lazer diyot", "kind", "source"), ("diyot lazer", "kind", "source"), ("laser diode", "kind", "source"), ("fotodiyot", "kind", "detector"), ("photodiode", "kind", "detector"), ("dedektor", "kind", "detector"), ("detektor", "kind", "detector"), ("detector", "kind", "detector"),
    ("bbo", "kind", "BBO"), ("ktp", "kind", "KTP"), ("lityum niyobat", "kind", "LiNbO3"), ("lithium niobate", "kind", "LiNbO3"), ("linbo", "kind", "LiNbO3"), ("kdp", "kind", "KDP"), ("kd p", "kind", "KD*P"),
    ("yakut", "medium", "Ruby"), ("ruby", "medium", "Ruby"), ("ti safir", "medium", "Ti:Al2O3"), ("ti sapphire", "medium", "Ti:Al2O3"), ("vanadat", "medium", "Nd:YVO4"), ("vanadate", "medium", "Nd:YVO4"), ("nd yag", "medium", "Nd:YAG"),
] + ACTIONS
WORDS.sort(key=lambda w: -len(w[0]))
SHORT = {"dur", "run", "fit", "fire", "ring", "send", "lens", "kure", "led"}


def parse(text: str) -> list[tuple]:
    toks = numbers(fold(text.replace("*", " ").replace(":", " ")).split(), UNITS)
    found: dict[str, object] = {}
    actions: list[tuple] = []
    rest, i = [], 0
    while i < len(toks):
        w, u = toks[i], toks[i + 1] if i + 1 < len(toks) else None
        if isinstance(w, float) and isinstance(u, str):
            hit = UNITS.get(u) or next((UNITS[k] for k in sorted(UNITS, key=len, reverse=True) if len(k) > 3 and u.startswith(k)), None)
            if hit:
                found[hit[0]] = round(w * hit[1], 12)
                i += 2
                continue
        rest.append(w)
        i += 1
    match(rest, WORDS, {}, SHORT, SETTINGS, found, actions)
    return [(k, found[k]) for k in SETTINGS if k in found] + actions


def vocabulary(lang: str) -> list[str]:
    """Words for the speech recogniser."""
    tr = ["başlat", "çalıştır", "durdur", "tekrar", "yakınlaş", "uzaklaş", "sola dön", "sağa dön", "sığdır", "yavaş", "hızlan", "yardım", "ışın", "polarizasyon", "kırınım", "girişim", "ince film", "lazer", "ikinci harmonik", "mercek",
          "rezonatör", "dalga plakası", "pockels", "kerr", "faraday", "brewster", "yansıma", "yansıma önleyici", "küre", "tek yarık", "çift yarık", "dairesel delik", "kırınım ağı", "michelson", "fabry", "ayna", "süzgeç", "altın film", "q anahtar",
          "edilgen", "mod kilitleme", "yakut", "ti safir", "nd yag", "fotonik", "fiber", "dalga kılavuzu", "bağlaştırıcı", "halka rezonatör", "lazer diyot", "fotodiyot", "fotonik kristal", "nanometre", "metre", "santim", "milimetre", "volt", "kilovolt", "watt", "derece", "resim kaydet", "veri kaydet", "animasyon kaydet",
          "sıfır", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan", "yüz", "bin", "buçuk", "nokta"]
    en = ["start", "run", "stop", "replay", "zoom in", "zoom out", "turn left", "turn right", "fit", "slower", "faster", "help", "beam", "polarisation", "diffraction", "interference", "thin film", "laser", "second harmonic", "lens", "resonator",
          "wave plate", "pockels", "kerr", "faraday", "brewster", "reflection", "antireflection", "sphere", "single slit", "double slit", "round hole", "grating", "michelson", "fabry", "mirror", "filter", "gold film", "q switch", "passive", "mode locking",
          "ruby", "ti sapphire", "photonics", "fiber", "waveguide", "coupler", "ring resonator", "laser diode", "photodiode", "photonic crystal", "nanometers", "meters", "millimeters", "volts", "kilovolts", "watts", "degrees", "save picture", "save data", "save animation",
          "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "point"]
    return tr if lang == "tr" else en
