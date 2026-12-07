"""Update check against the project's GitHub releases.

Nothing is downloaded or installed automatically. The check only asks GitHub for
the newest published release and compares its tag with the running version; the
user then opens the release page (installer download, or ``git pull`` for a source
checkout). The check runs only when the user presses the button, or at start-up if
the user switched "Check at start-up" on (off by default).
"""
from __future__ import annotations

import json
import queue
import re
import ssl
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

from core.platform_utils import os_label
from core.version import LATEST_RELEASE_API, RELEASES_URL, __version__

SETTING_KEY = "auto_update_check"


# ── version helpers ─────────────────────────────────────────────────────────
def parse_version(text: str) -> tuple[int, ...]:
    """'v1.4.0' / '1.5' / '1.4.0-rc1' -> (1, 4, 0).  Unparseable -> ()."""
    m = re.match(r"^\s*[vV]?(\d+(?:\.\d+)*)", str(text or ""))
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def is_newer(latest: str, current: str) -> bool:
    a, b = parse_version(latest), parse_version(current)
    if not a or not b:
        return False
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


# ── result type ─────────────────────────────────────────────────────────────
@dataclass
class UpdateInfo:
    status: str                     # update_available | up_to_date | no_release | error
    current: str = __version__
    latest: str = ""
    page_url: str = RELEASES_URL
    asset_url: str = ""
    asset_name: str = ""
    notes: str = ""
    message: str = ""
    published: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


def pick_asset(assets: list[dict], system: str | None = None) -> tuple[str, str]:
    """Choose the installer that fits this OS from a release's asset list."""
    system = system or os_label()
    prefs = {
        "windows": ("setup", ".exe"),
        "macos": (".dmg", "macos", "darwin", ".zip"),
        "linux": (".appimage", "linux", ".tar.gz"),
    }[system]
    for token in prefs:
        for a in assets or []:
            name = str(a.get("name", "")).lower()
            if token in name and not name.endswith((".sha256", ".sig", ".asc")):
                if system == "windows" and not name.endswith(".exe"):
                    continue
                return str(a.get("browser_download_url", "")), str(a.get("name", ""))
    return "", ""


# ── network ─────────────────────────────────────────────────────────────────
def _default_fetch(url: str, timeout: float) -> tuple[int, bytes]:
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": f"MLIPStudioNext/{__version__}"},
    )
    try:
        ctx = ssl.create_default_context()
        try:  # python.org builds on macOS ship without system CAs; certifi fixes that
            import certifi

            ctx = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            pass
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, b""


def check_for_updates(
    current: str = __version__,
    timeout: float = 8.0,
    fetch: Callable[[str, float], tuple[int, bytes]] | None = None,
    system: str | None = None,
) -> UpdateInfo:
    """Blocking check; never raises."""
    fetch = fetch or _default_fetch
    try:
        code, body = fetch(LATEST_RELEASE_API, timeout)
    except Exception as exc:
        return UpdateInfo("error", current=current, message=f"{type(exc).__name__}: {exc}")
    if code == 404:
        return UpdateInfo("no_release", current=current, message="No release has been published yet.")
    if code == 403:
        return UpdateInfo("error", current=current, message="GitHub refused the request (rate limit). Try again later.")
    if code != 200:
        return UpdateInfo("error", current=current, message=f"GitHub answered HTTP {code}.")
    try:
        data = json.loads(body.decode("utf-8"))
        tag = str(data.get("tag_name") or data.get("name") or "")
    except Exception as exc:
        return UpdateInfo("error", current=current, message=f"Unreadable answer: {exc}")
    if not parse_version(tag):
        return UpdateInfo("error", current=current, message=f"Release tag '{tag}' is not a version number.")
    url, name = pick_asset(data.get("assets") or [], system)
    info = UpdateInfo(
        "update_available" if is_newer(tag, current) else "up_to_date",
        current=current,
        latest=tag.lstrip("vV"),
        page_url=str(data.get("html_url") or RELEASES_URL),
        asset_url=url,
        asset_name=name,
        notes=str(data.get("body") or "").strip(),
        published=str(data.get("published_at") or "")[:10],
    )
    return info


def check_in_background(widget, callback: Callable[[UpdateInfo], None], **kw) -> None:
    """Run :func:`check_for_updates` in a thread and call *callback* on the Tk thread."""
    q: "queue.Queue[UpdateInfo]" = queue.Queue()
    threading.Thread(target=lambda: q.put(check_for_updates(**kw)), daemon=True).start()

    def poll() -> None:
        try:
            info = q.get_nowait()
        except queue.Empty:
            try:
                widget.after(150, poll)
            except Exception:
                pass
            return
        try:
            callback(info)
        except Exception:
            pass

    widget.after(150, poll)


# ── setting: check at start-up (default off) ────────────────────────────────
def auto_check_enabled() -> bool:
    from services.i18n import i18n

    return bool(i18n._read_settings().get(SETTING_KEY, False))


def set_auto_check(value: bool) -> None:
    from services.i18n import i18n

    try:
        data = i18n._read_settings()
        data[SETTING_KEY] = bool(value)
        p = i18n.settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
