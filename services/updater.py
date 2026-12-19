"""Updates from the project's GitHub releases (and, for a git checkout, from GitHub's main branch).

How a fix reaches other people's copies (plan stage 9):

* Installed program (Windows installer): the copy asks GitHub for the newest release; when it is newer it offers
  the update. On the user's yes it downloads the installer, checks its SHA-256 against the ``.sha256`` file that the
  release workflow publishes next to it (or the "SHA-256 (name): ..." line of the release notes), and only then runs
  it (``/SILENT``, over the same folder) and closes itself; the installer starts the program again.
* Source copy that is a git clone: the copy runs ``git fetch`` and offers ``git pull --ff-only`` when GitHub has new
  commits on its branch and nothing local is changed.
* Any other copy: the release page is opened.

Nothing is downloaded, installed or sent without the user's yes. The check at start-up is asked for once (off until
then); it only reads the release information from api.github.com and sends nothing about the user.
"""
from __future__ import annotations

import hashlib
import json
import os
import queue
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

from core.platform_utils import is_frozen, os_label, project_root
from core.version import LATEST_RELEASE_API, RELEASES_URL, __version__

SETTING_KEY = "auto_update_check"
ASKED_KEY = "auto_update_asked"          # the start-up question was answered (yes or no)
SKIP_KEY = "update_skip_version"         # "skip this version"
ALLOWED_HOSTS = ("github.com", "api.github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com",
                 "githubusercontent.com")


class UpdateError(Exception):
    """A refused or failed update step; ``code`` names the reason for the message text."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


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
    checksum_url: str = ""          # the release's "<installer>.sha256" asset
    sha256: str = ""                # the hash written in the release notes ("SHA-256 (<name>): <hash>"), if any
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


def pick_checksum(assets: list[dict], asset_name: str) -> str:
    """URL of ``<asset_name>.sha256`` among the release assets ('' if there is none)."""
    want = f"{asset_name}.sha256".lower()
    for a in assets or []:
        if str(a.get("name", "")).lower() == want:
            return str(a.get("browser_download_url", ""))
    return ""


def sha_from_notes(notes: str, asset_name: str) -> str:
    """The hash on the "SHA-256 (<name>): <hash>" line that the release workflow adds to the notes."""
    if not asset_name:
        return ""
    m = re.search(r"SHA-256\s*\(" + re.escape(asset_name) + r"\)\s*:\s*([0-9a-fA-F]{64})", notes or "")
    return m.group(1).lower() if m else ""


def parse_sha_file(text: str, asset_name: str = "") -> str:
    """'<hash>  <name>' (sha256sum / the workflow's .sha256 file) -> hash; also a bare hash."""
    for line in (text or "").splitlines():
        m = re.match(r"^\s*([0-9a-fA-F]{64})(?:\s+\*?(.+?))?\s*$", line)
        if m and (not asset_name or not m.group(2) or m.group(2).strip() == asset_name):
            return m.group(1).lower()
    return ""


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
    notes = str(data.get("body") or "").strip()
    info = UpdateInfo(
        "update_available" if is_newer(tag, current) else "up_to_date",
        current=current,
        latest=tag.lstrip("vV"),
        page_url=str(data.get("html_url") or RELEASES_URL),
        asset_url=url,
        asset_name=name,
        notes=notes,
        published=str(data.get("published_at") or "")[:10],
        checksum_url=pick_checksum(data.get("assets") or [], name) if name else "",
        sha256=sha_from_notes(notes, name),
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



def set_asked(value: bool = True) -> None:
    _write_setting(ASKED_KEY, bool(value))


def auto_check_asked() -> bool:
    from services.i18n import i18n

    return bool(i18n._read_settings().get(ASKED_KEY, False))


def skipped_version() -> str:
    from services.i18n import i18n

    return str(i18n._read_settings().get(SKIP_KEY, "") or "")


def skip_version(version: str) -> None:
    _write_setting(SKIP_KEY, str(version or ""))


def _write_setting(key: str, value) -> None:
    from services.i18n import i18n

    try:
        data = i18n._read_settings()
        data[key] = value
        p = i18n.settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


# ── how this copy was installed ─────────────────────────────────────────────
def install_kind(exe: str | None = None, root: Path | None = None, frozen: bool | None = None, system: str | None = None) -> str:
    """'installer' (Windows setup: the folder has Inno Setup's uninstaller), 'git' (a source clone), 'source' (a source
    copy without git, e.g. an unpacked zip) or 'frozen' (another packaged build)."""
    frozen = is_frozen() if frozen is None else frozen
    system = system or os_label()
    if frozen:
        folder = Path(exe or sys.executable).resolve().parent
        if system == "windows" and any(folder.glob("unins*.exe")):
            return "installer"
        return "frozen"
    root = Path(root or project_root())
    return "git" if (root / ".git").exists() else "source"


# ── download, check, install (installer copies) ─────────────────────────────
def _host_ok(url: str) -> bool:
    from urllib.parse import urlparse

    u = urlparse(url)
    host = (u.hostname or "").lower()
    return u.scheme == "https" and any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS)


def _default_open(url: str, timeout: float):
    req = urllib.request.Request(url, headers={"User-Agent": f"MLIPStudioNext/{__version__}", "Accept": "application/octet-stream"})
    ctx = ssl.create_default_context()
    try:
        import certifi

        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    return urllib.request.urlopen(req, timeout=timeout, context=ctx)


def expected_sha256(info: UpdateInfo, opener: Callable | None = None, timeout: float = 20.0) -> str:
    """The published hash of the installer: the ``.sha256`` asset, else the line in the release notes."""
    opener = opener or _default_open
    if info.checksum_url:
        if not _host_ok(info.checksum_url):
            raise UpdateError("bad_host", info.checksum_url)
        try:
            with opener(info.checksum_url, timeout) as resp:
                h = parse_sha_file(resp.read(4096).decode("utf-8", "replace"), info.asset_name)
            if h:
                if info.sha256 and info.sha256 != h:
                    raise UpdateError("checksum_conflict", f"{h} / {info.sha256}")
                return h
        except UpdateError:
            raise
        except Exception as exc:
            if not info.sha256:
                raise UpdateError("no_checksum", str(exc))
    if info.sha256:
        return info.sha256
    raise UpdateError("no_checksum", info.asset_name)


def download_and_verify(info: UpdateInfo, dest_dir: str | os.PathLike | None = None, progress: Callable[[int, int], None] | None = None,
                        cancel: Callable[[], bool] | None = None, opener: Callable | None = None, timeout: float = 60.0) -> Path:
    """Download the release's installer and check its SHA-256 before returning the file. A file whose hash differs, or
    for which no hash is published, is deleted and refused."""
    opener = opener or _default_open
    if not info.asset_url or not info.asset_name:
        raise UpdateError("no_asset")
    if not _host_ok(info.asset_url):
        raise UpdateError("bad_host", info.asset_url)
    if "/" in info.asset_name or "\\" in info.asset_name or info.asset_name.startswith("."):
        raise UpdateError("bad_name", info.asset_name)
    want = expected_sha256(info, opener)
    folder = Path(dest_dir) if dest_dir else Path(tempfile.mkdtemp(prefix="mlip_update_"))
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / info.asset_name
    part = target.with_name(target.name + ".part")
    h = hashlib.sha256()
    done = 0
    try:
        with opener(info.asset_url, timeout) as resp, open(part, "wb") as fh:
            total = int(resp.headers.get("Content-Length") or 0) if getattr(resp, "headers", None) else 0
            while True:
                if cancel is not None and cancel():
                    raise UpdateError("cancelled")
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                fh.write(chunk)
                h.update(chunk)
                done += len(chunk)
                if progress is not None:
                    progress(done, total)
        got = h.hexdigest()
        if got != want:
            raise UpdateError("checksum_mismatch", f"{got} != {want}")
        part.replace(target)
        return target
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def installer_command(setup: str | os.PathLike, restart: str = "wb") -> list[str]:
    """Inno Setup in update mode: progress window only, same folder (Inno remembers it), the running program closed,
    and the program started again afterwards (``/MLIPRESTART``, read by the installer script)."""
    return [str(setup), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", "/CLOSEAPPLICATIONS", f"/MLIPRESTART={restart}"]


def run_installer(setup: str | os.PathLike, restart: str = "wb", popen: Callable | None = None):
    """Start the checked installer on its own (it outlives this program); the caller then closes the program."""
    cmd = installer_command(setup, restart)
    kw = {"close_fds": True}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0x08) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
    return (popen or subprocess.Popen)(cmd, **kw)


# ── git checkouts ───────────────────────────────────────────────────────────
@dataclass
class GitStatus:
    ok: bool
    branch: str = ""
    behind: int = 0
    ahead: int = 0
    dirty: list[str] = field(default_factory=list)
    message: str = ""
    log: list[str] = field(default_factory=list)      # one line per new commit (subject)


def _git(root: Path, *args: str, timeout: float = 60.0) -> subprocess.CompletedProcess:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return subprocess.run(["git", *args], cwd=str(root), capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, env=env, **kw)


def git_status(root: Path | None = None, fetch: bool = True) -> GitStatus:
    """Branch, commits behind/ahead of its upstream after ``git fetch``, and changed tracked files. Never raises."""
    root = Path(root or project_root())
    if not shutil.which("git"):
        return GitStatus(False, message="git_missing")
    try:
        br = _git(root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        if not br or br == "HEAD":
            return GitStatus(False, message="detached")
        up_ = _git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
        if up_.returncode != 0:
            return GitStatus(False, branch=br, message="no_upstream")
        if fetch:
            f = _git(root, "fetch", "--quiet", timeout=120)
            if f.returncode != 0:
                return GitStatus(False, branch=br, message="fetch_failed: " + (f.stderr.strip().splitlines() or [""])[-1])
        counts = _git(root, "rev-list", "--left-right", "--count", "HEAD...@{u}").stdout.split()
        ahead, behind = (int(counts[0]), int(counts[1])) if len(counts) == 2 else (0, 0)
        dirty = [ln[3:] for ln in _git(root, "status", "--porcelain", "--untracked-files=no").stdout.splitlines() if ln.strip()]
        log = _git(root, "log", "--format=%s", "HEAD..@{u}").stdout.splitlines()[:30] if behind else []
        return GitStatus(True, branch=br, behind=behind, ahead=ahead, dirty=dirty, log=log)
    except Exception as exc:
        return GitStatus(False, message=f"{type(exc).__name__}: {exc}")


REQUIREMENT_PATHS = ("installer/requirements", "installer/install.ps1", "installer/install.sh")


def git_update(root: Path | None = None) -> dict:
    """``git pull --ff-only`` of the current branch. Refused when tracked files are changed or local commits are not on
    GitHub (nothing is overwritten). Returns {"ok", "message", "old", "new", "reinstall"}: ``reinstall`` is True when the
    update changed the installer or the package lists, so Install.bat / installer/install.sh should be run again."""
    root = Path(root or project_root())
    st = git_status(root, fetch=True)
    if not st.ok:
        return {"ok": False, "message": st.message}
    if st.dirty:
        return {"ok": False, "message": "dirty", "files": st.dirty}
    if st.ahead:
        return {"ok": False, "message": "ahead", "ahead": st.ahead}
    if not st.behind:
        return {"ok": True, "message": "up_to_date", "reinstall": False}
    old = _git(root, "rev-parse", "HEAD").stdout.strip()
    r = _git(root, "merge", "--ff-only", "@{u}", timeout=120)
    if r.returncode != 0:
        return {"ok": False, "message": "merge_failed: " + (r.stderr.strip().splitlines() or [""])[-1]}
    new = _git(root, "rev-parse", "HEAD").stdout.strip()
    changed = _git(root, "diff", "--name-only", old, new).stdout.splitlines()
    return {"ok": True, "message": "updated", "old": old, "new": new, "n": st.behind,
            "reinstall": any(c.startswith(REQUIREMENT_PATHS) for c in changed)}
