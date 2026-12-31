"""Numbers as they are written in the language of the program: a decimal comma in Turkish (and in Russian), a point in English.

Only what is read on the screen or in a report goes through here, at the place where it is written. Data files (CSV, JSON, .inp, structure
files), values that go into commands or code and the program's own calculations keep the point; number fields accept both. The worker, which
runs in the Python of a model, loads this file by its path: standard library only."""
from __future__ import annotations

import re

COMMA = ("tr", "ru")                       # the languages that write 0,5

# not a decimal number: a path or a file name, a web address or DOI, the number after one of these names (a version, a section)
_WHOLE = re.compile(r"""(?:[A-Za-z]:[\\/]|(?<![\w.])~?/)[^\n"'“”»|]*?\.[A-Za-z]\w{1,5}\b     # C:\\data 0.5\\run 2.csv, /home/x/0.5.json
    | (?:[A-Za-z]:[\\/]|\\\\|(?<![\w.)%])~?/(?=\w))[^\s"'“”»|]*                               # a folder
    | \b(?:https?://|www\.|doi\.org/|arXiv:|doi:\s?)\S+                                       # addresses
    | (?<![\d.,])10\.\d{4,}/\S+                                                               # a DOI
    | \b[\w-]*\d\.\d[\w.-]*\.[A-Za-z]\w{1,5}\b                                                # run_0.5.csv
    | \b[A-Za-z]\w*:\d+\.\d+                                                               # scale:1.02, a part of a model's name
    | \b\d{1,2}\.\d{1,2}(?=\s\d{1,2}:\d\d)                                                      # 31.12 03:17
    | (?:§\s?|\b(?:Python|PyTorch|torch|CUDA|NumPy|SciPy|ASE|Phonopy|phonopy|phono3py|spglib|icet|matplotlib|Pillow|Windows|CASTEP|VASP
        |Quantum\sESPRESSO|MLIP\sWorkbench|CC\sBY(?:-SA)?|sürüm|Sürüm|version|Version|bölüm|Bölüm|section|Section|tablo|Tablo|Table
        |eq\.|раздел|таблица|версия)\s)\d+(?:\.\d+)+(?:[–-]\d+(?:\.\d+)+)?""", re.X)
_NUMBER = r"\d+\.\d+"
_DECIMAL = re.compile(rf"(?<![A-Za-z0-9_.,§#])(?<![0-9A-Za-z][−-])({_NUMBER})(?![.\d]*\.\d)(?!\w*\.[A-Za-z]\w)")
_RANGE_END = re.compile(rf"(?<=\d[−–-])({_NUMBER})(?![.\d]*\.\d)")
_ONE = rf"[+−±-]?(?:{_NUMBER}|\d+)(?:e[+-]?\d+)?"
_LIST = re.compile(rf"(?<![\w.,]){_ONE}(?:,\s?{_ONE}(?![\w.]*\.\d))+(?![\d.]*\d)")


def _lang(lang: str | None) -> str:
    if lang is not None:
        return lang
    from services.i18n import i18n
    return i18n.get_language()


def _list(m) -> str:
    """0.5, 1.0, 2 -> 0.5; 1.0; 2 (with commas inside the numbers a comma between them could not be read)."""
    s = m.group()
    return re.sub(r",\s?", "; ", s) if re.search(_NUMBER, s) else s


def shown(text, lang: str | None = None) -> str:
    """text as it is shown in lang (None: the language of the program). Doing it twice changes nothing more."""
    text = str(text)
    if "." not in text or _lang(lang) not in COMMA:
        return text
    kept: list[str] = []

    def keep(m):
        kept.append(m.group())
        return f"\x00{len(kept) - 1}\x00"

    out = _WHOLE.sub(keep, text)
    out = _LIST.sub(_list, out)
    out = _DECIMAL.sub(lambda m: m.group(1).replace(".", ","), out)
    out = _RANGE_END.sub(lambda m: m.group(1).replace(".", ","), out)
    return re.sub("\x00(\\d+)\x00", lambda m: kept[int(m.group(1))], out)


def cell(value, lang: str | None = None):
    """A value for a table on the screen: texts and decimal numbers as shown, whole numbers and everything else as they are."""
    return shown(value, lang) if isinstance(value, (str, float)) and not isinstance(value, bool) else value


def figure(fig, lang: str | None = None):
    """The numbers of a chart (ticks, names, titles, notes) as they are shown. Call it when the chart is finished."""
    if _lang(lang) not in COMMA:
        return fig
    from matplotlib.ticker import Formatter
    from matplotlib.text import Text

    class Shown(Formatter):
        """The ticks of another formatter."""
        shown_already = True

        def __init__(self, inner):
            self.inner = inner

        def set_axis(self, axis):
            super().set_axis(axis)
            self.inner.set_axis(axis)

        def set_locs(self, locs):
            self.locs = locs
            self.inner.set_locs(locs)

        def __call__(self, x, pos=None):
            return shown(self.inner(x, pos), "tr")

        def format_ticks(self, values):
            return [shown(s, "tr") for s in self.inner.format_ticks(values)]

        def get_offset(self):
            return shown(self.inner.get_offset(), "tr")

    for x in fig.findobj(Text):
        text = x.get_text()
        if "." in text and shown(text, "tr") != text:
            x.set_text(shown(text, "tr"))
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            for get, put in ((axis.get_major_formatter, axis.set_major_formatter), (axis.get_minor_formatter, axis.set_minor_formatter)):
                if not getattr(get(), "shown_already", False):
                    put(Shown(get()))
    return fig
