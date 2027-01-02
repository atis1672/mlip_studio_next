"""Updates and error reports (plan stage 9). No network: GitHub is replaced by fakes and a local bare git repository.

Checks: the installer is only kept when its SHA-256 matches the published one; the update command and the installer's
restart entry; how a copy knows how it was installed; git copies are updated with a fast-forward only and never over
local changes; reports hide the home folder, user, computer and e-mail and fit into GitHub's "new issue" address; the
release helper writes the version everywhere. With Tk: the start-up question, the update window, the report window.
"""
import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):                            # a Windows console (cp1254) cannot show every letter
    _sys.stdout.reconfigure(errors="replace")
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
from services import updater as up
from services import error_report as er
from core.version import __version__, ISSUES_URL

results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


# ---- fake GitHub ---------------------------------------------------------------------------------------------------------
PAYLOAD = b"MZ fake installer " * 5000
SHA = hashlib.sha256(PAYLOAD).hexdigest()
NAME = "MLIP_Studio_Next_Setup_9.9.9.exe"


class Resp(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def opener_for(files, seen=None):
    def op(url, timeout):
        if seen is not None:
            seen.append(url)
        if url not in files:
            raise OSError(f"404 {url}")
        return Resp(files[url])
    return op


ASSET = "https://github.com/atis1672/mlip_studio_next/releases/download/v9.9.9/" + NAME
SUMURL = ASSET + ".sha256"
rel = {"tag_name": "v9.9.9", "html_url": "https://github.com/x/releases/tag/v9.9.9", "published_at": "2030-01-01T00:00:00Z",
       "body": f"notes\n\nSHA-256 ({NAME}): {SHA}",
       "assets": [{"name": NAME, "browser_download_url": ASSET}, {"name": NAME + ".sha256", "browser_download_url": SUMURL}]}
info = up.check_for_updates("2.1.0", fetch=lambda u, t: (200, json.dumps(rel).encode()), system="windows")
check("release check: installer, its .sha256 asset and the hash in the notes are found",
      info.status == "update_available" and info.asset_name == NAME and info.checksum_url == SUMURL and info.sha256 == SHA, info)
check("hash file parsing: '<hash>  <name>' and a bare hash", up.parse_sha_file(f"{SHA}  {NAME}\n", NAME) == SHA
      and up.parse_sha_file(SHA) == SHA and up.parse_sha_file(f"{SHA}  other.exe", NAME) == "")

tmp = Path(tempfile.mkdtemp())
files = {ASSET: PAYLOAD, SUMURL: f"{SHA}  {NAME}\n".encode()}
prog = []
f = up.download_and_verify(info, tmp / "ok", progress=lambda d, t: prog.append((d, t)), opener=opener_for(files))
check("download: file kept only after its SHA-256 matched; progress reported; no .part left",
      f.exists() and f.read_bytes() == PAYLOAD and prog and prog[-1][0] == len(PAYLOAD) and not list((tmp / "ok").glob("*.part")))


def refused(code, inf, fls, dest):
    try:
        up.download_and_verify(inf, tmp / dest, opener=opener_for(fls))
        return False, "no error"
    except up.UpdateError as exc:
        left = list((tmp / dest).glob("*")) if (tmp / dest).exists() else []
        return exc.code == code and not left, (exc.code, left)


bad = dict(files)
bad[ASSET] = PAYLOAD + b"x"
ok, ex = refused("checksum_mismatch", info, bad, "bad")
check("download: a file whose hash differs is deleted and refused", ok, ex)
import copy
i2 = copy.copy(info); i2.checksum_url, i2.sha256 = "", ""
seen = []
try:
    up.download_and_verify(i2, tmp / "nosum", opener=opener_for(files, seen))
    check("download: refused when no hash is published (nothing downloaded)", False)
except up.UpdateError as exc:
    check("download: refused when no hash is published (nothing downloaded)", exc.code == "no_checksum" and ASSET not in seen, (exc.code, seen))
i3 = copy.copy(info); i3.sha256 = "0" * 64
ok, ex = refused("checksum_conflict", i3, files, "conflict")
check("download: notes and .sha256 file disagree -> refused", ok, ex)
i4 = copy.copy(info); i4.checksum_url = ""
f4 = up.download_and_verify(i4, tmp / "notes", opener=opener_for(files))
check("download: the hash line of the release notes is enough when the .sha256 asset is missing", f4.read_bytes() == PAYLOAD)
for url in ("http://github.com/a.exe", "https://evil.example/a.exe", "https://github.com.evil.example/a.exe"):
    i5 = copy.copy(info); i5.asset_url = url
    ok, ex = refused("bad_host", i5, {url: PAYLOAD, SUMURL: files[SUMURL]}, "host")
    check(f"download: refused from {url}", ok, ex)
try:
    up.download_and_verify(info, tmp / "cancel", cancel=lambda: True, opener=opener_for(files))
    check("download: stop leaves nothing behind", False)
except up.UpdateError as exc:
    check("download: stop leaves nothing behind", exc.code == "cancelled" and not list((tmp / "cancel").glob("*")))

cmd = up.installer_command(tmp / NAME, "al")
check("installer in update mode: silent, same folder, program closed and started again", cmd[0].endswith(NAME)
      and {"/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", "/CLOSEAPPLICATIONS", "/MLIPRESTART=al"} <= set(cmd[1:]))
got = {}
up.run_installer(tmp / NAME, "wb", popen=lambda c, **kw: got.update(cmd=c, kw=kw))
check("installer started on its own (outlives the program)", got["cmd"][-1] == "/MLIPRESTART=wb" and got["kw"].get("close_fds") is True
      and (os.name != "nt" or got["kw"].get("creationflags")))
iss = (ROOT / "packaging" / "windows" / "MLIPStudioNext.iss").read_text(encoding="utf-8-sig")
check("installer script starts the program again after an update from inside it",
      "RestartAfterUpdate('wb')" in iss and "RestartAfterUpdate('al')" in iss and "{param:MLIPRESTART|}" in iss and "[Code]" in iss)
wf = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
check("release workflow publishes the installer's .sha256 file and hash line (what the update checks)",
      "installer_files/*.sha256" in wf and "SHA-256 (%s): %s" in wf)

# ---- how this copy was installed --------------------------------------------------------------------------------------
inst = tmp / "inst"; inst.mkdir()
(inst / "MLIP Workbench.exe").write_bytes(b""); (inst / "unins000.exe").write_bytes(b"")
plain = tmp / "plain"; plain.mkdir(); (plain / "MLIP Workbench.exe").write_bytes(b"")
src = tmp / "src"; (src / ".git").mkdir(parents=True)
check("install kind: Windows setup / other packaged build / git clone / plain source",
      up.install_kind(str(inst / "MLIP Workbench.exe"), frozen=True, system="windows") == "installer"
      and up.install_kind(str(plain / "MLIP Workbench.exe"), frozen=True, system="windows") == "frozen"
      and up.install_kind(root=src, frozen=False) == "git" and up.install_kind(root=plain, frozen=False) == "source")

# ---- settings ---------------------------------------------------------------------------------------------------------
check("start-up question not answered yet, check off", up.auto_check_asked() is False and up.auto_check_enabled() is False)
up.set_auto_check(True); up.set_asked(True); up.skip_version("9.9.9")
check("answer, check and skipped version are kept", up.auto_check_asked() and up.auto_check_enabled() and up.skipped_version() == "9.9.9")
up.set_auto_check(False); up.set_asked(False); up.skip_version("")

# ---- git copies -------------------------------------------------------------------------------------------------------
if shutil.which("git"):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")

    def g(cwd, *a):
        return subprocess.run(["git", *a], cwd=str(cwd), env=env, capture_output=True, text=True, check=True, encoding="utf-8", errors="replace").stdout

    gt = tmp / "git"; gt.mkdir()
    g(gt, "init", "-q", "--bare", "-b", "main", "remote.git")
    g(gt, "clone", "-q", "remote.git", "dev")
    dev, copy_ = gt / "dev", gt / "copy"
    (dev / "app.py").write_text("v1\n", encoding="utf-8"); (dev / "installer").mkdir(); (dev / "installer" / "requirements").mkdir()
    (dev / "installer" / "requirements" / "base.txt").write_text("ase\n", encoding="utf-8")
    g(dev, "add", "-A"); g(dev, "commit", "-qm", "first"); g(dev, "push", "-q", "-u", "origin", "HEAD:main")
    g(gt, "clone", "-q", "-b", "main", "remote.git", "copy")
    st = up.git_status(copy_)
    check("git copy: up to date right after cloning", st.ok and st.behind == 0 and st.branch == "main", st)
    (dev / "app.py").write_text("v2\n", encoding="utf-8"); g(dev, "commit", "-qam", "Fix the energy unit"); g(dev, "push", "-q")
    st = up.git_status(copy_)
    check("git copy: a new commit on GitHub is seen with its subject", st.ok and st.behind == 1 and st.log == ["Fix the energy unit"], st)
    r = up.git_update(copy_)
    check("git copy: updated by fast-forward, no reinstall needed", r["ok"] and r["message"] == "updated" and r["n"] == 1 and not r["reinstall"]
          and (copy_ / "app.py").read_text(encoding="utf-8") == "v2\n", r)
    (dev / "installer" / "requirements" / "base.txt").write_text("ase\nnumpy\n", encoding="utf-8"); g(dev, "commit", "-qam", "new package"); g(dev, "push", "-q")
    r = up.git_update(copy_)
    check("git copy: a change of the package lists asks to run the installer again", r["ok"] and r["reinstall"], r)
    (dev / "app.py").write_text("v3\n", encoding="utf-8"); g(dev, "commit", "-qam", "v3"); g(dev, "push", "-q")
    (copy_ / "app.py").write_text("my local edit\n", encoding="utf-8")
    r = up.git_update(copy_)
    check("git copy: refused over local changes, the edit is kept", not r["ok"] and r["message"] == "dirty" and (copy_ / "app.py").read_text(encoding="utf-8") == "my local edit\n", r)
    g(copy_, "checkout", "--", "app.py")
    (copy_ / "mine.txt").write_text("x", encoding="utf-8"); g(copy_, "add", "mine.txt"); g(copy_, "commit", "-qm", "local commit")
    r = up.git_update(copy_)
    check("git copy: refused while it has commits that are not on GitHub", not r["ok"] and r["message"] == "ahead", r)
    g(copy_, "checkout", "-q", "-b", "side")
    check("git copy: a branch without a GitHub counterpart is not updated", up.git_status(copy_).message == "no_upstream")
else:
    print("SKIP git copies (git not found)")

# ---- error reports ----------------------------------------------------------------------------------------------------
home = r"C:\Users\Serkan"
raw = (r'Traceback: File "C:\Users\Serkan\mlip\app.py", line 3; also C:/Users/Serkan/x and C:\\Users\\Serkan\\y; '
       "user serkan on DESKTOP-AB12 wrote to serkan.k@uni.edu.tr; Serkanx stays")
an = er.anonymize(raw, home=home, user="serkan", host="DESKTOP-AB12")
check("report: home folder (any slash), user, computer and e-mail replaced",
      "Serkan" not in an.replace("Serkanx", "") and "DESKTOP-AB12" not in an and "uni.edu.tr" not in an
      and an.count("~") >= 3 and "<user>" in an and "<host>" in an and "<email>" in an and "Serkanx" in an, an)
rep = er.build_report('Traceback (most recent call last):\n  File "' + str(Path.home() / "x.py") + '"\nValueError: bad', "Workbench", "log line", "en")
check("report: version, error, system and log sections; no home folder", __version__ in rep and "ValueError: bad" in rep
      and "### System" in rep and "log line" in rep and str(Path.home()) not in rep, rep[:300])
t = er.title_for("Traceback...\nValueError: bad value", "GCMC")
check("report title: version, place and last error line", t.startswith(f"[{__version__}] GCMC: ValueError: bad value"), t)
url, cut = er.issue_url(t, "short body")
q = parse_qs(urlparse(url).query)
check("issue address: GitHub's new-issue form with title and text", url.startswith(ISSUES_URL + "/new?") and not cut
      and q["title"] == [t] and q["body"] == ["short body"])
url, cut = er.issue_url(t, "HEAD " + "ş" * 20000 + " TAIL", limit=7000)
body = parse_qs(urlparse(url).query)["body"][0]
check("issue address: a long report is shortened to fit, start and end kept, and it says so",
      cut and len(url) <= 7000 and body.startswith("HEAD") and "TAIL" in body and "panoda" in body)

# ---- release helper ---------------------------------------------------------------------------------------------------
sys.path.insert(0, str(ROOT / "packaging"))
import bump_version as bv
rr = tmp / "rel"
for rel_path in ("core/version.py", "CITATION.cff", "CHANGELOG.md", "packaging/windows/MLIPStudioNext.iss", "RELEASE_NOTES.md", "README.md"):
    (rr / rel_path).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / rel_path, rr / rel_path)
rep = bv.bump(rr, "9.8.0", "2030-02-03")
check("release helper: stops until RELEASE_NOTES.md names the new version", any(x.startswith("RELEASE_NOTES.md") for x in rep)
      and '__version__ = "9.8.0"' not in (rr / "core/version.py").read_text(encoding="utf-8"))
(rr / "RELEASE_NOTES.md").write_text("## MLIP Active Learning Studio v9.8.0\n\nnotes\n", encoding="utf-8")
bv.bump(rr, "9.8.0", "2030-02-03")
vtxt = (rr / "core/version.py").read_text(encoding="utf-8")
cff = (rr / "CITATION.cff").read_text(encoding="utf-8")
chg = (rr / "CHANGELOG.md").read_text(encoding="utf-8")
iss2 = (rr / "packaging/windows/MLIPStudioNext.iss").read_text(encoding="utf-8-sig")
check("release helper: version and date in version.py, CITATION.cff, CHANGELOG (Unreleased kept on top) and the installer script",
      '__version__ = "9.8.0"' in vtxt and 'RELEASE_DATE = "2030-02-03"' in vtxt and 'version: "9.8.0"' in cff
      and 'date-released: "2030-02-03"' in cff and chg.index("Unreleased") < chg.index("## 9.8.0 (2030-02-03)") < chg.index("## 2.1.0")
      and '#define MyAppVersion "9.8.0"' in iss2)
rdm = (rr / "README.md").read_text(encoding="utf-8")
check("release helper: the citation in README.md carries the new version", "(version 9.8.0)" in rdm and "version = {9.8.0}" in rdm)
check("release helper: and the year of the release, as the program and CITATION.cff do", "Onen, S., Genc, E. (2030)." in rdm and "year    = {2030}" in rdm
      and "@software{onen_genc_mlip_studio_2030," in rdm)
def _ends(b: bytes) -> tuple:
    # (byte-order mark, CRLF count, bare LF count): a Windows checkout has CRLF files, Linux/macOS LF ones
    return b.startswith(b"\xef\xbb\xbf"), b.count(b"\r\n") > 0, b.replace(b"\r\n", b"").count(b"\n") > 0
check("release helper: byte-order marks and line endings kept as the files had them",
      all(_ends((rr / f).read_bytes()) == _ends((ROOT / f).read_bytes())
          for f in ("CITATION.cff", "packaging/windows/MLIPStudioNext.iss", "core/version.py", "README.md", "CHANGELOG.md")))
rc = tmp / "rel_crlf"
for rel_path in ("core/version.py", "CITATION.cff", "CHANGELOG.md", "packaging/windows/MLIPStudioNext.iss", "RELEASE_NOTES.md", "README.md"):
    (rc / rel_path).parent.mkdir(parents=True, exist_ok=True)
    (rc / rel_path).write_bytes((rr / rel_path).read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
(rc / "RELEASE_NOTES.md").write_bytes(b"## MLIP Active Learning Studio v9.9.0\r\n\r\nnotes\r\n")
bv.bump(rc, "9.9.0", "2030-03-04")
crlf_ok = []
for rel_path in ("core/version.py", "CITATION.cff", "CHANGELOG.md", "packaging/windows/MLIPStudioNext.iss", "README.md"):
    b = (rc / rel_path).read_bytes()
    crlf_ok.append(b.count(b"\r\n") > 0 and b.replace(b"\r\n", b"").count(b"\n") == 0 and b"\r\r" not in b)
check("release helper: a CRLF checkout stays CRLF, no mixed line endings",
      all(crlf_ok) and '__version__ = "9.9.0"' in (rc / "core/version.py").read_text(encoding="utf-8"))
try:
    bv.bump(rr, "9.7.0", "2030-02-04")
    check("release helper: an older version is refused", False)
except SystemExit:
    check("release helper: an older version is refused", True)

# ---- windows ----------------------------------------------------------------------------------------------------------
try:
    import tkinter as tk
    root = tk.Tk(); root.withdraw()
except Exception as exc:
    print(f"SKIP windows ({exc})")
    root = None
if root is not None:
    from gui import update_dialog as ud
    from core import platform_utils as pu
    os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
    before = set(root.winfo_children())
    ud.startup_check(root, lambda: "tr"); root.update()
    check("start-up check switched off by MLIP_NO_UPDATE_CHECK=1", set(root.winfo_children()) == before)
    del os.environ["MLIP_NO_UPDATE_CHECK"]
    ud.startup_check(root, lambda: "tr"); root.update()
    dlg = [w for w in root.winfo_children() if isinstance(w, ud.ConsentDialog)]
    check("first start: the question is asked once, in Turkish", len(dlg) == 1 and "Evet" in dlg[0].b_yes.cget("text"))
    dlg[0]._answer(False); root.update()
    check("answer 'No': kept, no check", up.auto_check_asked() and not up.auto_check_enabled())
    n_before = len(root.winfo_children())
    ud.startup_check(root, lambda: "tr"); root.update()
    check("after 'No' nothing more is asked", len(root.winfo_children()) == n_before)

    gs = up.GitStatus(True, branch="main", behind=2, log=["Fix A", "Fix B"])
    w = ud.UpdateDialog(root, "tr", git=gs, kind="git"); root.update()
    check("update window, git copy: the new changes are listed and the update button is active",
          "Fix A" in w.notes.get("1.0", "end") and "git pull" in w.b_update.cget("text") and "disabled" not in w.b_update.state())
    w.destroy()
    w = ud.UpdateDialog(root, "en", git=up.GitStatus(True, branch="main", behind=1, dirty=["app.py"], log=["x"]), kind="git"); root.update()
    check("update window, git copy with local changes: the button is off and the reason shown",
          "disabled" in w.b_update.state() and "stash" in w.sub.cget("text"))
    w.destroy()
    w = ud.UpdateDialog(root, "tr", info=info, kind="installer"); root.update()
    check("update window, installed copy: notes, 'Güncelle' and 'skip this version'", "notes" in w.notes.get("1.0", "end")
          and w.b_update.cget("text") == "Güncelle" and w.b_skip.winfo_ismapped())
    w._skip(); root.update()
    check("'skip this version' is kept", up.skipped_version() == "9.9.9")
    w = ud.UpdateDialog(root, "en", info=info, kind="source"); root.update()
    check("update window, plain source copy: only the releases page", "releases page" in w.b_update.cget("text"))
    w.destroy()
    opened = []
    pu.open_url = lambda u: opened.append(u) or True
    ud.pu.open_url = pu.open_url
    r = ud.ReportDialog(root, "tr", "Traceback\nValueError: x", "GCMC", "son satır"); root.update()
    txt = r.body()
    check("report window: the prepared text, no home folder, editable", "ValueError: x" in txt and str(Path.home()) not in txt
          and str(r.text.cget("state")) == "normal")
    r.text.insert("1.0", "Su ekleme sırasında oldu.\n"); r.open_issue(); root.update()
    q = parse_qs(urlparse(opened[-1]).query)
    check("report window: 'open a GitHub issue' opens the filled form with the edited text (the user submits it)",
          opened and opened[-1].startswith(ISSUES_URL + "/new?") and q["body"][0].startswith("Su ekleme") and "GCMC" in q["title"][0])
    r.destroy()
    e = ud.ErrorDialog(root, "en", "Something failed", "Traceback\nKeyError: 'x'", "Workbench"); root.update()
    e.b_report.invoke(); root.update()
    reps = [w for w in root.winfo_children() if isinstance(w, ud.ReportDialog)]
    check("error box: 'prepare a report' opens the report window", reps and "KeyError" in reps[-1].body())
    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
