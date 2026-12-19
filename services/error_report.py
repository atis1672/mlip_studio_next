"""Error reports the user can send by hand (plan stage 9).

Nothing is sent by the program. A report is text that the user reads (and may edit) first; then they copy it, save it,
or open a GitHub issue page whose form is already filled, and press "Submit" there themselves. Before the text is shown,
the home folder, the user name, the computer name and e-mail addresses are replaced by placeholders.
"""
from __future__ import annotations

import getpass
import os
import platform
import re
import sys
from pathlib import Path
from urllib.parse import quote

from core.version import ISSUES_URL, __version__

PACKAGES = ("ase", "numpy", "scipy", "matplotlib", "torch", "mace", "sevenn", "orb_models", "mattersim", "chgnet")
URL_LIMIT = 7000          # browsers and GitHub accept longer, but a long query string is cut by some of them


def _variants(path: str) -> list[str]:
    out = {path, path.replace("\\", "/"), path.replace("/", "\\"), path.replace("\\", "\\\\")}
    return sorted((v for v in out if v), key=len, reverse=True)


def anonymize(text: str, home: str | None = None, user: str | None = None, host: str | None = None) -> str:
    """Replace the home folder, the user name, the computer name and e-mail addresses."""
    s = str(text or "")
    home = home if home is not None else str(Path.home())
    if home and len(home) > 3:
        for v in _variants(home):
            s = re.sub(re.escape(v), "~", s, flags=re.IGNORECASE)
    names = set()
    if user is None:
        for cand in (os.environ.get("USERNAME"), os.environ.get("USER")):
            if cand:
                names.add(cand)
        try:
            names.add(getpass.getuser())
        except Exception:
            pass
    elif user:
        names.add(user)
    for n in sorted(names, key=len, reverse=True):
        if len(n) >= 3:
            s = re.sub(r"(?<![A-Za-z0-9])" + re.escape(n) + r"(?![A-Za-z0-9])", "<user>", s, flags=re.IGNORECASE)
    host = host if host is not None else platform.node()
    if host and len(host) >= 3:
        s = re.sub(r"(?<![A-Za-z0-9])" + re.escape(host) + r"(?![A-Za-z0-9])", "<host>", s, flags=re.IGNORECASE)
    s = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "<email>", s)
    return s


def package_versions() -> list[str]:
    """Versions of the packages already loaded in this process (nothing is imported for the report)."""
    out = []
    for name in PACKAGES:
        mod = sys.modules.get(name)
        if mod is not None:
            out.append(f"{name} {getattr(mod, '__version__', '?')}")
    return out


def git_commit(root: Path | None = None) -> str:
    """Short commit of a source checkout, read from .git without running git ('' if not a checkout)."""
    from core.platform_utils import project_root

    git = Path(root or project_root()) / ".git"
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if head.startswith("ref:"):
            ref = head.split(" ", 1)[1].strip()
            f = git / ref
            if f.exists():
                return f.read_text(encoding="utf-8").strip()[:9]
            packed = (git / "packed-refs").read_text(encoding="utf-8") if (git / "packed-refs").exists() else ""
            for line in packed.splitlines():
                if line.endswith(" " + ref):
                    return line.split()[0][:9]
            return ""
        return head[:9]
    except Exception:
        return ""


def tail(path: str | os.PathLike, lines: int = 60) -> str:
    try:
        return "\n".join(Path(path).read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
    except Exception:
        return ""


def build_report(error_text: str = "", where: str = "", log_text: str = "", lang: str = "tr") -> str:
    """The report as Markdown (GitHub issue body). ``where`` names the window or the step."""
    from core.platform_utils import system_info
    from services.updater import install_kind

    tr = lang == "tr"
    parts = ["### " + ("Ne yapıyordunuz, ne oldu?" if tr else "What were you doing, what happened?"),
             "<!-- " + ("Buraya kısaca yazın." if tr else "Write it here in a few lines.") + " -->", ""]
    if where:
        parts += [("**Yer:** " if tr else "**Where:** ") + where, ""]
    if error_text:
        parts += ["### " + ("Hata" if tr else "Error"), "```", error_text.strip(), "```", ""]
    info = [system_info(), f"install: {install_kind()}"]
    commit = git_commit()
    if commit:
        info.append(f"commit: {commit}")
    pk = package_versions()
    if pk:
        info.append("packages: " + ", ".join(pk))
    parts += ["### " + ("Sistem" if tr else "System"), "```", "\n".join(info), "```", ""]
    if log_text.strip():
        parts += ["### " + ("Son günlük satırları" if tr else "Last log lines"), "```", log_text.strip(), "```", ""]
    return anonymize("\n".join(parts))


def title_for(error_text: str = "", where: str = "") -> str:
    last = [ln for ln in (error_text or "").strip().splitlines() if ln.strip()]
    head = last[-1].strip() if last else "Problem report"
    t = f"[{__version__}] " + (f"{where}: " if where else "") + head
    return anonymize(t[:120])


def issue_url(title: str, body: str, limit: int = URL_LIMIT, lang: str = "tr") -> tuple[str, bool]:
    """GitHub's "new issue" page with the title and the text already filled in. A body that would make the address
    too long is cut (the start and the end are kept) and says so; returns (url, cut)."""
    note = ("\n\n_(Rapor kısaltıldı; tamamı panoda: buraya yapıştırın.)_" if lang == "tr"
            else "\n\n_(The report was shortened; the whole text is on the clipboard: paste it here.)_")
    base = f"{ISSUES_URL}/new?title={quote(title)}&body="
    full = base + quote(body)
    if len(full) <= limit:
        return full, False
    room = limit - len(base) - len(quote(note))
    n = len(body)
    while n > 200:
        n = int(n * 0.85)
        head, tail_ = body[: int(n * 0.6)], body[-int(n * 0.4):]
        keep = head + "\n…\n" + tail_
        if len(quote(keep)) <= room:
            return base + quote(keep + note), True
    return base + quote(body[:200] + note), True
