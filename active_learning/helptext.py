"""Turns the user guide (a small Markdown subset) into text segments with style names.

No tkinter here, so the same code is tested where there is no display. The window applies the styles:
h1, h2, h3 (headings), warn (a "> " callout), li and li2 (list items), b (bold), i (italic), code.
"""
from __future__ import annotations

import re

_INLINE = re.compile(r"(\*\*.+?\*\*|`[^`]+`|(?<![\w*])\*[^*\s][^*]*?\*(?![\w*]))")
_LIST = re.compile(r"^(\s*)(- |\d+\. )(.*)$")


def _inline(text: str, base: tuple) -> list:
    out = []
    for part in _INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            out.append((part[2:-2], base + ("b",)))
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            out.append((part[1:-1], base + ("code",)))
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            out.append((part[1:-1], base + ("i",)))
        else:
            out.append((part, base))
    return out


def parse(md: str) -> list:
    """Return [(text, (style, ...)), ...]; concatenating the texts gives the text to show."""
    segs: list = []
    for line in md.split("\n"):
        if line.startswith("<!--"):
            continue
        if line.startswith("### "):
            segs.append((line[4:] + "\n", ("h3",)))
        elif line.startswith("## "):
            segs.append((line[3:] + "\n", ("h2",)))
        elif line.startswith("# "):
            segs.append((line[2:] + "\n", ("h1",)))
        elif line.startswith("> "):
            segs += _inline(line[2:], ("warn",)) + [("\n", ("warn",))]
        elif not line.strip():
            segs.append(("\n", ()))
        else:
            m = _LIST.match(line)
            if m:
                level = "li2" if len(m.group(1)) >= 2 else "li"
                marker = "• " if m.group(2) == "- " else m.group(2)
                segs += [(marker, (level,))] + _inline(m.group(3), (level,)) + [("\n", (level,))]
            else:
                segs += _inline(line, ()) + [("\n", ())]
    return segs


def plain(md: str) -> str:
    return "".join(t for t, _ in parse(md))
