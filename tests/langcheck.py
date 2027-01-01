"""Spelling and simple grammar of the texts the program shows, in Turkish and English (and Russian, once there are Russian texts).

Every string in the program's own .py files is read (no window is opened). A string counts as Turkish, English or Russian by
its letters and words, so new texts are checked without any registration.

  spelling   each word is looked up with hunspell in the dictionary of its language; words of physics, names and program
             terms that no dictionary knows are in tests/language/*.txt (one word a line)
  rules      patterns that are wrong in every text: words written together or apart wrongly, a doubled word, a space before a
             comma, "sen" where the program says "siz", two spellings of one term ... They need no dictionary and run everywhere.

What it cannot see: a correctly spelled word in the wrong place, a wrong case ending that is a word by itself, word order.

hunspell and its dictionaries are installed only on the machine that runs the tests (Linux: apt install hunspell hunspell-tr
hunspell-en-gb hunspell-ru); nothing of them is in this repository or in the installer.
"""
import ast
import os
import re
import shutil
import subprocess
from collections import OrderedDict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LISTS = HERE / "language"
SKIP_DIRS = {"tests", "tools", "packaging", "docs", ".git", ".github", "__pycache__", "build", "dist", ".venv", ".buildenv"}
DICTS = {"tr": "tr_TR", "en": "en_GB", "ru": "ru_RU"}
HOLE = "\x00"                                         # stands for a value put into the text, {like this}

TR_ONLY = re.compile("[ğışĞİŞ]")
TR_WORDS = set("ve ile bir bu için olarak değil yok var veya ya da her daha çok en gibi kadar sonra önce olan olur oldu göre "
               "ne mi mı mu mü hesap yapı dosya sayfa ayar deney yeni kaydet ekle sil seç aç kapat enerji dalga kuvvet model hata".split())
EN_WORDS = set("the of and to in is are for with by from it or be this that has have was were when its which every".split())
LETTERS = "A-Za-zÀ-ÖØ-öø-ÿĀ-žǍ-ǜ"


# ------------------------------------------------------------------------------------------------------------- reading strings
def _text(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else HOLE for v in node.values)
    return None


def strings_of(source):
    """(line, text) of every string of a Python file that can be shown; no docstrings, dictionary keys, comparisons, patterns."""
    tree = ast.parse(source)
    skip = set()

    def drop(node):
        skip.update(id(x) for x in ast.walk(node))
    for n in ast.walk(tree):
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
            skip.add(id(n.value))
        elif isinstance(n, ast.JoinedStr):
            for v in n.values:
                skip.add(id(v))
                if isinstance(v, ast.FormattedValue) and v.format_spec:
                    drop(v.format_spec)
        elif isinstance(n, ast.Subscript):
            drop(n.slice)
        elif isinstance(n, ast.Compare):
            drop(n)
        elif isinstance(n, ast.Dict):
            for k in n.keys:
                if k is not None:
                    drop(k)
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) \
                and n.func.value.id in ("re", "_re"):
            for a in n.args:
                drop(a)
    for n in ast.walk(tree):
        if id(n) in skip:
            continue
        t = _text(n)
        if t and re.search(r"[^\W\d_]{3}", t):
            yield n.lineno, t


def pairs_of(source):
    """(line, Turkish, English) of two strings that stand side by side: ("Kaydet", "Save") or _s("Kaydet", "Save")."""
    for n in ast.walk(ast.parse(source)):
        els = n.elts if isinstance(n, (ast.Tuple, ast.List)) else n.args if isinstance(n, ast.Call) else ()
        for a, b in zip(els, els[1:]):
            x, y = _text(a), _text(b)
            if x and y:
                yield a.lineno, x, y


def files(root=ROOT):
    for p in sorted(root.rglob("*.py")):
        parts = p.relative_to(root).parts
        if not SKIP_DIRS & set(parts) and not any(x.startswith(".") for x in parts):
            yield p


def is_prose(t):
    """A text for people, not a key, path, pattern or a piece of code."""
    s = t.strip()
    if s.startswith(("#!", "<svg", "@echo", "<?xml", "%")) or "<html" in s[:200].lower() or re.fullmatch("(?:upper|lower|center) (?:left|right|center)", s):
        return False
    if not re.search(r"\s", s):                       # one word: a label such as Kaydet or Save, not an identifier
        return bool(re.fullmatch(r"[A-ZÇĞİÖŞÜ][a-zçğıöşüâîû]{2,}[.…!?:]*|[А-ЯЁ][а-яё]{2,}[.…!?:]*", s)) or \
            bool(TR_ONLY.search(s) and re.fullmatch(r"[^\W\d_]+[.…!?:]*", s))
    if re.search(r"[{}();]\s*\n|\bimport \w+\n|=\s*['\"]|\bdef \w+\(|\$\(|&&|\|\||==", s) and not TR_ONLY.search(s):
        return False
    return True


def language_of(t):
    if re.search("[А-Яа-яЁё]{2}", t):
        return "ru"
    words = [w.lower() for w in re.findall(r"(?<!['’\w])[^\W\d_]+", t.replace("İ", "i"))]
    plain = _no_names(t)
    tr = sum(w in TR_WORDS for w in words) + 3 * len(TR_ONLY.findall(plain)) + len(re.findall("[çöüÇÖÜ]", plain))
    en = sum(w in EN_WORDS for w in words)
    if tr > en:
        return "tr"
    if en:
        return "en"
    return "?"                                        # too short to tell: the words may be of either language


_NAMES = []


def _no_names(t):
    for n in _names_with_turkish_letters():
        t = t.replace(n, "")
    return t


def _names_with_turkish_letters():
    if not _NAMES:
        _NAMES.extend(w for w in allowed("common") if re.search("[ğışĞİŞçöüÇÖÜ]", w))
    return _NAMES


# ------------------------------------------------------------------------------------------------------------------- words
def allowed(name):
    p = LISTS / f"words_{name}.txt"
    if not p.is_file():
        return set()
    out = set()
    for ln in p.read_text(encoding="utf-8").splitlines():
        w = ln.split("#")[0].strip()
        if w:
            out.add(w)
    return out


CITATION = re.compile(r"\((?:[^()]*, )?(?:19|20)\d\d\)|\b[A-Z]\. ?(?:[A-Z]\. ?)*(?:de |van |von )?[A-Z][\w’'-]+,? (?:et al|[A-Z]\. |\d)|\b(?:Phys|Proc|Rev|Lett|Appl)\. ")
CODE_WORD = re.compile(r"[_\\@#$~^=<>|{}\[\]]|\d|\w[.:/]\w|" + HOLE)


def words_of(t, lang):
    """The plain words of a text: no file names, formulas, units with digits or words glued to a value."""
    t = re.sub(r"https?://\S+|www\.\S+|\S+@\S+\.\S+", " ", t)
    t = re.sub(r"\{\w*\}|%[-+0-9.]*[sdfgi]\b|\{\w+:[^{}]*\}|\\[a-z]+", HOLE, t)
    t = re.sub(r"`[^`]*`|\"[A-Za-z_]+ [a-z_.-]+\"", " ", t)
    letters = "А-Яа-яЁё" if lang == "ru" else LETTERS
    for m in re.finditer(r"[^\s()«»\"“”„,;!?…*•·→←×−+—–]+", t):
        raw = m.group().strip(".:'’‘-/")
        if not raw or CODE_WORD.search(raw):
            continue
        for part in raw.split("/"):
            for w in part.split("-"):
                w = w.strip(".:'’‘-").replace("’", "'")
                if len(w) >= 3 and re.fullmatch(f"[{letters}]+(?:['-][{letters}]+)*\\.?", w):
                    yield w, m.start()


SUFFIX = ("lar|ler|ların|lerin|ları|leri|larını|lerini|larına|lerine|"
          "ın|in|un|ün|nın|nin|nun|nün|ı|i|u|ü|yı|yi|yu|yü|sı|si|su|sü|nı|ni|nu|nü|a|e|ya|ye|na|ne|"
          "da|de|ta|te|dan|den|tan|ten|nda|nde|ndan|nden|la|le|yla|yle|ca|ce|ça|çe|"
          "lı|li|lu|lü|lık|lik|luk|lük|lığı|liği|luğu|lüğü|sız|siz|suz|süz|ki|"
          "dır|dir|dur|dür|tır|tir|tur|tür|ım|im|um|üm|ımız|imiz|umuz|ümüz|nız|niz|nuz|nüz|ınız|iniz|unuz|ünüz|msı|msi")
SUFFIXES = re.compile(f"(?:{SUFFIX}){{1,5}}", re.I)
BACK, FRONT = set("aıouAIOU"), set("eiöüEİÖÜ")


def harmony(stem, tail):
    """The vowels of the endings are all back or all front, and fit the last vowel of the stem (kı-lar, pi-ler)."""
    v = [c for c in tail if c in BACK | FRONT and not tail.endswith("ki")]
    if not v:
        return True
    if any((c in BACK) != (v[0] in BACK) for c in v):
        return False
    s = [c for c in stem if c in BACK | FRONT]
    return not s or stem.isupper() or (s[-1] in BACK) == (v[0] in BACK)


def in_list(w, words, turkish):
    low = w.replace("İ", "i").replace("I", "ı").lower() if turkish else w.lower()
    if w in words or low in words or w.lower() in words or turkish and low + "~" in words:
        return True
    if not turkish:
        return False
    for cand in (w, low, w.lower()):
        if "'" in cand:                               # Boltzmann'ın, ENSDF'den
            stem, tail = cand.split("'", 1)
            any_vowel = stem.lower() + "~" in words
            return (any_vowel or stem in words or stem.lower() in words) and bool(SUFFIXES.fullmatch(tail)) and (any_vowel or harmony(stem, tail))
        for i in range(len(cand) - 1, 1, -1):
            stem, tail = cand[:i], cand[i:]
            if (stem in words or stem + "~" in words) and SUFFIXES.fullmatch(tail) and (stem + "~" in words or harmony(stem, tail)):
                return True
    return False


def shorthand(w):
    """DFT, MeV, GaAs, kPa: two capitals, or a capital after a small letter; DFT'ye with a proper ending."""
    stem, _, tail = w.partition("'")
    if len(re.findall("[A-ZÇĞİÖŞÜ]", stem)) >= 2 or re.search("[a-zç-ü][A-Z]", stem):
        return not tail or bool(SUFFIXES.fullmatch(tail)) or tail == "s"
    return False


def hunspell(words, lang):
    """The words of the set that the dictionary does not know; None without hunspell or the dictionary."""
    exe = shutil.which("hunspell")
    if not exe:
        return None
    r = subprocess.run([exe, "-i", "utf-8", "-d", DICTS[lang], "-l"], input="\n".join(sorted(words)) + "\n", capture_output=True,
                       text=True, encoding="utf-8", env={**os.environ, "LC_ALL": "C.UTF-8"})
    if r.returncode or "Can't open" in r.stderr:
        return None
    return set(r.stdout.split("\n")) - {""}


COPULA = re.compile("(.{4,}?)([dt][ıiuü]r(?:lar|ler)?)", re.I)


def without_copula(w):
    """yaklaşıktır -> yaklaşık, göredir -> göre: the dictionary misses many such forms; None when the ending does not fit."""
    m = COPULA.fullmatch(w)
    if not m or not harmony(m.group(1), m.group(2)):
        return None
    hard = m.group(1)[-1].lower() in "fstkçşhp"
    return m.group(1) if hard == (m.group(2)[0].lower() == "t") else None


def unknown_words(texts):
    """texts: (place, text, lang) -> {(word, lang): [places]} of words that neither the dictionary nor the lists know."""
    lists = {k: allowed(k) for k in ("tr", "en", "ru", "common")}
    where = OrderedDict()
    for place, t, lang in texts:
        cited = bool(CITATION.search(t))
        for w, pos in words_of(t, lang):
            if shorthand(w) or (cited and w[:1].isupper()):
                continue
            where.setdefault((w, lang), []).append(place)
    known = {}
    for lang in DICTS:
        ask = {w for (w, l) in where if l == lang or l == "?" and lang != "ru" or l == "tr" and lang == "en"}
        pieces = {p for w in ask for p in ([w] if "'" not in w else w.split("'")[:1]) if p}
        if lang == "tr":
            pieces |= {without_copula(w) for w in ask} - {None}
        bad = hunspell(pieces, lang) if pieces else set()
        if bad is None:
            return None
        known[lang] = pieces - bad

    def ok(w, lang):
        if lang == "ru":
            return w in known["ru"] or in_list(w, lists["ru"], False)
        stem, _, tail = w.partition("'")
        if lang in ("tr", "?"):
            if w in known["tr"] or in_list(w, lists["tr"] | lists["common"], True):
                return True
            base = without_copula(w)
            if base and (base in known["tr"] or in_list(base, lists["tr"] | lists["common"], True)):
                return True
            if tail and (stem in known["tr"] or stem in known["en"]) and SUFFIXES.fullmatch(tail):
                return True
            if w in known["en"] and lang == "?":
                return True
            if w in known["en"] and w.isascii():      # an English term or menu name inside a Turkish sentence
                return True
        if lang in ("en", "?"):
            en = lists["en"] | lists["common"]
            return stem in known["en"] and tail in ("", "s", "t", "ll", "re") or in_list(stem, en, False) and tail in ("", "s")
        return False
    return OrderedDict((k, v) for k, v in where.items() if not ok(*k))


# ------------------------------------------------------------------------------------------------------------------- rules
def _w(*words):
    return r"(?<!\w)(?:" + "|".join(words) + r")(?!\w)"


_VERB_END = r"(?:abilir|ebilir|malı|meli|acak|ecek|ıyor|iyor|uyor|üyor)sın|(?:abilir|ebilir|ıyor|iyor|uyor|üyor|malı|meli)sin|(?:ıyor|iyor|uyor|üyor)sun"
_BARE = "seç|tıkla|bas|kullan|kontrol et|işaretle|doldur|yükle|çalıştır|dene|bekle|unutma|bak"

RULES = {
    "tr": [
        ("one word written apart or two written together", _w(
            "herşey\\w*", "hiçbirşey\\w*", "birşey\\w*", "hiç bir", "her hangi\\w*", "bir az", "bir kaç\\w*", "bir çok\\w*", "pekçok", "yada", "şuan\\w*",
            "herbir\\w*", "hergün\\w*", "herzaman", "okadar", "bukadar", "nekadar", "ozaman", "enaz", "ençok", "enfazla", "enbüyük", "enküçük",
            "ilkönce", "peşpeşe", "yanyana", "içiçe", "üstüste", "ardarda", "gözönü\\w*", "sözkonusu", "farket\\w*", "farked\\w*", "yoket\\w*",
            "yoked\\w*", "varol\\w*", "ayırdet\\w*", "ayırded\\w*", "tabiki", "içersinde", "öyleki", "nasılki")),
        ("common misspelling", _w(
            "yanlız\\w*", "yalnış\\w*", "herkez\\w*", "orjinal\\w*", "laboratuar\\w*", "labaratuvar\\w*", "klavuz\\w*", "makina\\w*", "döküman\\w*",
            "ünvan\\w*", "direk", "süpriz\\w*", "eksoz\\w*", "deyil\\w*", "(?:ol|yap|al|kal|bul)[ıu]cak\\w*", "(?:ed|gid|gel|ver|gir)icek\\w*")),
        ("one term, one spelling", _w("[Dd]algaboy\\w*", "[Yy]arıiletken\\w*", "[Mm]agneti\\w*", "3D [A-Za-zçğıöşüÇĞİÖŞÜ]\\w+",
                                         "[Öö]z ?ilişki\\w*", "[Öö]z ilinti\\w*", "[Mm]erkezi (?:limit|fark)\\w*",
                                         "[Yy]ayınırlı\\w*", "[Ss]alımlılı\\w*", "[Aa]ltlı[kğ]\\w*", "[Aa]lt taş\\w*", "[Aa]lt tabaka\\w*", "[Aa]ra yer(?!l?e[lş])\\w*", "[Dd]etekt[öo]r\\w*", "[Uu]ydur\\w*", "(?:[Çç]ekirde|[Tt]ane|[Pp]arçacı)\\w* boy(?:u|unu|unun|una|undan|ları)")),
        ("the question word mı/mi stands apart", r"(?<!\w)\w{2,}(?:[dl][ıiuü]|s[ıiuü]n|m[ae]k|ster|yor|r)m[ıiuü](?:s[ıiuü]n[ıiuü]z|y[ıiuü]m|y[ıiuü]z|d[ıiuü]r)?\s*\?"),
        ("the program says siz, not sen", _w(
            "senin", "sana", "istersen", r"\w+(?:%s)" % _VERB_END,
            r"\w+(?:dığın|diğin|duğun|düğün|tığın|tiğin|tuğun|tüğün) (?:her|dosya\w*|model\w*|yapı\w*)")
            + r"|(?<!\w)(?:%s)(?=\.(?:\s|$))" % _BARE),
        ("% stands before the number", r"\d ?%(?!\w)"),
        ("ending of a unit", r"(?<=[\d\x00] K)'(?:d?a|dan|ya|ın|ı)(?!\w)|(?<=[kMGT]eV)'(?:t[ae]\w*|d?a|dan|daki|l[ıu]k|[ıu]n?)(?!\w)|(?<=\.bat)'i\w*"),
        ("ending on a value put in by the program (6'dan, 7'den)", r"\x00'[a-zçğıöşü]+"),
        ("doubled word", r"(?<!\w)(ve|ile|bir|bu|için|olarak|veya|ama|gibi|daha|her|kadar|olan|değil) \1(?!\w)|(?<![\w'])(de|da) \2(?!\w)"),
    ],
    "en": [
        ("doubled word", r"(?<![\w-])(?!that |had )([a-z]{2,}) \1(?![\w-])"),
        ("a before a vowel", r"(?<![\w.])(?:a|(?<![^.!?] )A) (?!one\b|once|eu|and\b|edges\b|its\b|are\b|as\b|at\b)[aeio][a-z]{2,}"),
        ("an before a consonant", r"(?<![\w.])an [bcdfgjklmnpqrstvwyz][aeiourl][a-z]+"),
        ("common mistake", _w("could of", "should of", "outside of its", "seperat\\w*", "less atoms", "lower then", "larger then", "more then",
                              "can(?: not)? to (?!the|a)\\w+", "allows to \\w+", "its not", "their (?:is|are)", "there is (?:two|three|many|several|no \\w+s)",
                              "each \\w+s are", "did not (?:wrote|found|gave|took|made|ran|went|\\w+ed)", "(?:was|were) not find", "has (?:finish|start|fail|stop)",
                              "(?:must|can|should|could) be (?:load|relax|select|save|write|open)", "independant\\w*", "wich", "depends? (?:from|of)")),
    ],
    "ru": [
        ("doubled word", r"(?<!\w)([а-яё]+) \1(?!\w)"),
        ("с/в before a cluster is со/во", r"(?<!\w)с (?:с|з|ш|ж)[бвгджзклмнпрстфхцчшщ]\w+|(?<!\w)в (?:в|ф)[бвгджзклмнпрстфхцчшщ]\w+"),
        ("об before a consonant is о", r"(?<!\w)об (?!о)[бвгджзйклмнпрстфхцчшщеёюя]\w+"),
        ("common misspelling", _w("в следствии", "в течении", "не смотря", "расчитать", "рассчёт\\w*", "програм\\b", "програма\\w*", "как будто бы то")),
        ("comma before потому что / чтобы / который", r"(?<=[а-яё]{3}) (?:потому что|чтобы)(?!\w)|(?<=[а-яё]{4}[аыя]) котор(?:ая|ые|ый)(?!\w)"),
    ],
    "all": [
        ("space before a comma or a question mark", r"(?<=[^\W\d_]{3}) [,;?!](?=\s|$)"),
        ("no space after a full stop", r"(?<=[a-zçğıöşüа-яё]{3})\.(?=[A-ZÇĞİÖŞÜА-ЯЁ][a-zçğıöşüа-яё])"),
    ],
}
AS_WRITTEN = {"a before a vowel", "an before a consonant", "% stands before the number", "ending of a unit", "no space after a full stop",
              "one term, one spelling"}
_NUMBER_BACK = {"0": True, "6": True, "9": True, "10": True, "30": True, "40": True, "60": True, "90": True, "00": False, "000": False}


def number_endings(t):
    """6'da, 20'de, 5'ten, 100'e: the ending follows the last word of the number as it is read."""
    for m in re.finditer(r"(?<![\w\x00.,-])\d(?:[\d.,]|[ \u00a0\u202f](?=\d{3}(?!\d)))*'([a-zçğıöşü]+)", t):
        n = m.group().split("'")[0].rstrip(".,")
        n = re.sub(r"[^\d.,]", "", n)
        v = [c for c in m.group(1) if c in BACK | FRONT]
        if not v:
            continue
        z = len(n) - len(n.rstrip("0"))
        frac = re.split("[.,]", n)[-1] if re.search("[.,]", n) else ""
        if frac.strip("0"):                            # 0,80 is read as "sıfır virgül seksen"
            n, z = frac.lstrip("0"), len(frac) - len(frac.rstrip("0"))
        if frac and not frac.strip("0") and len(frac) < 3:
            key = "0"
        elif z == 0:
            key = n[-1]
        elif z == 1:
            key = n[-2:]
        else:
            key = "0" if set(n) <= set("0.,") else "00" if z < 6 else "10"
        hard = key in ("3", "4", "5", "40", "60", "70")          # üç, dört, beş, kırk, altmış, yetmiş: 5'ten, 6'dan
        if (v[0] in BACK) != _NUMBER_BACK.get(key, False) or m.group(1)[0] == ("d" if hard else "t"):
            yield m


COMMA = ("tr", "ru")                                   # the languages that write 0,5
# numbers that keep their point: an address, a file or path, code in `backticks`, a typed form (O=-4.9; "0,25 or 0.25"), a version or section
_POINT_KEPT = re.compile(r"""`[^`]*`|\b(?:https?://|www\.|doi\.org/|arXiv:|doi:\s?)\S+|(?:[A-Za-z]:[\\/]|(?<![\w.])~?/)[^\n"'“”»]*?\.[A-Za-z]\w{1,5}\b
    | \b[\w-]*\d\.\d[\w.-]*\.[A-Za-z]\w{1,5}\b | \b[A-Z][a-z]?=[+−-]?\d+\.\d+ | \d,\d+\s·\s\d\.\d+ | [\w-]+@\d[\d.]+
    | (?:§\s?|\b(?:NuFIT|Python|NumPy|SciPy|Pillow|xraylib|FLUKA|EPDL|CASTEP|VASP|ASE|CUDA|PyTorch|Tk|Ubuntu|Zenodo|Apache|CC\sBY(?:-SA)?|Workbench|Campus|Studio
        |[Ss]ürüm|[Vv]ersion|[Bb]ölüm|[Tt]ablo|Table|[Pp]roblem|Krane|[Dd]enklem|ch\.|eq\.|глава|раздел|таблица|версия)\s)\d+(?:\.\d+)+(?:[–-]\d+(?:\.\d+)+)?""", re.X)
_POINT = re.compile(r"(?<![A-Za-z0-9_.,§#])(?<![A-Za-z][−-])\d+\.\d+(?![.\d]*\.\d)(?!\w*\.[A-Za-z]\w)")


def decimal_points(t):
    """0.5 in a Turkish (or Russian) sentence, which is written 0,5."""
    return _POINT.finditer(_POINT_KEPT.sub(lambda m: "x" * len(m.group()), t))


def broken_rules(t, lang):
    """[(rule, found text)] of one text."""
    out = []
    t = re.sub(r"\{[^{}]*\}", HOLE, t)
    # small letters without re.I, which takes ı and i for one letter; every letter keeps its place
    low = "".join({"I": "ı", "İ": "i"}.get(c, c.lower()) if lang == "tr" else c.lower() for c in t)
    names = ["all"] + (["tr"] if lang == "tr" else ["en"] if lang == "en" else ["ru"] if lang == "ru" else [])
    for k in names:
        for rule, pat in RULES[k]:
            for m in re.finditer(pat, t if rule in AS_WRITTEN else low):
                if k == "all" and re.search(r"[\\/=<>]\S*$", t[:m.start()]):         # a path or a formula
                    continue
                out.append((rule, t[max(0, m.start() - 25):m.end() + 25].replace("\n", " ")))
    if lang == "tr":
        out += [("ending of a number", t[max(0, m.start() - 25):m.end() + 15].replace("\n", " ")) for m in number_endings(t)]
    if lang in COMMA:
        out += [("decimal point", t[max(0, m.start() - 25):m.end() + 15].replace("\n", " ")) for m in decimal_points(t)]
    return out


SIZE_TR = re.compile(r"(?<!dalga )(?<!\w)[Bb]oy(?:u|unu|unun|ları|larını)?(?!\w)")
SIZE_EN = re.compile(r"\bsizes?\b", re.I)
LENGTH_EN = re.compile(r"\blengths?\b|\blong\b|\balong\b", re.I)


def size_written_boy(root=ROOT, skip=()):
    """"size" is boyut, never boy (boy is a length); looks at the Turkish and English texts side by side."""
    out = []
    for p in files(root):
        rel = p.relative_to(root).as_posix()
        if p.name not in skip:
            out += [f"{rel}:{ln}: {a[:70]!r} / {b[:70]!r}" for ln, a, b in pairs_of(p.read_text(encoding="utf-8-sig"))
                    if len(a) < 400 and SIZE_TR.search(a) and SIZE_EN.search(b) and not LENGTH_EN.search(b)]
    return out


def program_texts(root=ROOT, skip=()):
    out = []
    for p in files(root):
        rel = p.relative_to(root).as_posix()
        if p.name in skip:
            continue
        for line, t in strings_of(p.read_text(encoding="utf-8-sig")):
            if is_prose(t):
                out.append((f"{rel}:{line}", t, language_of(t)))
    return out
