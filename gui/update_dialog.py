"""Update window, the one-time start-up question and the error-report window (plan stage 9).

The windows are not modal: a test or the user can go on in the main window. Nothing is downloaded, installed or sent
without a button press; an error report is only shown, copied, saved or put into GitHub's "new issue" form, which the
user submits there.
"""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Callable

from core import platform_utils as pu
from core.version import RELEASES_URL, __version__
from services import error_report as er
from services import updater as up
from ui.textsize import fnt


def _L(lang: str) -> Callable[[str, str], str]:
    return lambda tr, en: tr if lang == "tr" else en


def _bg(widget, work: Callable, done: Callable) -> None:
    """Run ``work`` in a thread and ``done(result_or_exception)`` on the Tk thread."""
    q: "queue.Queue" = queue.Queue()

    def run():
        try:
            q.put(work())
        except BaseException as exc:  # noqa: BLE001 - handed to the Tk thread
            q.put(exc)

    threading.Thread(target=run, daemon=True).start()

    def poll():
        try:
            res = q.get_nowait()
        except queue.Empty:
            try:
                widget.after(120, poll)
            except Exception:
                pass
            return
        try:
            if widget.winfo_exists():
                done(res)
        except Exception:
            pass

    widget.after(120, poll)


ERRORS = {
    "no_asset": ("Bu sürümde bu işletim sistemi için kurulum dosyası yok; sürüm sayfasını açın.",
                 "This release has no installer for this system; open the releases page."),
    "no_checksum": ("Kurulum dosyasının SHA-256 değeri yayımlanmamış; güvenlik için indirilmedi.",
                    "No SHA-256 is published for the installer; it was not downloaded, for safety."),
    "checksum_mismatch": ("İndirilen dosyanın SHA-256 değeri yayımlanan değerle aynı değil; dosya silindi, kurulmadı.",
                          "The downloaded file's SHA-256 differs from the published one; the file was deleted and not installed."),
    "checksum_conflict": ("Sürüm notlarındaki ve .sha256 dosyasındaki değerler farklı; kurulmadı.",
                          "The release notes and the .sha256 file give different hashes; nothing was installed."),
    "bad_host": ("İndirme adresi GitHub'a ait değil; indirilmedi.", "The download address is not GitHub's; nothing was downloaded."),
    "bad_name": ("Dosya adı geçersiz.", "The file name is not valid."),
    "cancelled": ("İndirme durduruldu.", "Download stopped."),
    "git_missing": ("git bulunamadı. Git for Windows kurun ya da sürüm sayfasından indirin.",
                    "git was not found. Install Git for Windows or download from the releases page."),
    "detached": ("Kopya bir dala bağlı değil (detached HEAD); elle güncelleyin.", "The copy is not on a branch (detached HEAD); update by hand."),
    "no_upstream": ("Bu dalın GitHub'da karşılığı yok; elle güncelleyin.", "This branch has no GitHub counterpart; update by hand."),
    "dirty": ("Projede kaydedilmemiş değişiklikler var; üzerine yazılmasın diye güncellenmedi. Önce `git stash` ya da `git commit` yapın.",
              "The project has uncommitted changes; it was not updated so nothing is overwritten. Run `git stash` or `git commit` first."),
    "ahead": ("Bu kopyada GitHub'a gönderilmemiş commit'ler var; güncelleme durdu. Önce `git push` ya da `git pull --rebase`.",
              "This copy has commits that are not on GitHub; the update stopped. Run `git push` or `git pull --rebase` first."),
}


def error_text(code: str, lang: str) -> str:
    base = code.split(":", 1)[0]
    pair = ERRORS.get(base)
    if pair:
        return pair[0] if lang == "tr" else pair[1]
    return code


# ── one-time question at start-up ────────────────────────────────────────────
class ConsentDialog(tk.Toplevel):
    """Asked once: may the program look for updates at start-up? The answer is kept; Help > About can change it."""

    def __init__(self, master, lang: str, on_answer: Callable[[bool], None]):
        super().__init__(master)
        L = _L(lang)
        self.on_answer = on_answer
        self.answered = None
        self.title(L("Güncellemeler", "Updates"))
        self.resizable(False, False)
        f = ttk.Frame(self, padding=14)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=L("Program açılışta yeni sürüm olup olmadığını denetlesin mi?", "Should the program look for a new version at start-up?"),
                  font=fnt("TkDefaultFont", 11, "bold"), wraplength=440).pack(anchor="w")
        ttk.Label(f, wraplength=440, justify="left", text=L(
            "Açılışta GitHub'a yalnız en yeni sürümün numarası sorulur; sizden ya da hesaplarınızdan bilgi gönderilmez. "
            "Yeni sürüm varsa ne değiştiği gösterilir; indirme ve kurma yalnız siz onaylarsanız olur. Bu ayar Yardım → Hakkında'dan değiştirilebilir.",
            "At start-up only the newest version number is read from GitHub; nothing about you or your work is sent. If there is a "
            "new version you see what changed; it is downloaded and installed only if you agree. Help > About changes this setting.")).pack(anchor="w", pady=(6, 10))
        row = ttk.Frame(f)
        row.pack(fill="x")
        self.b_yes = ttk.Button(row, text=L("Evet, denetle", "Yes, check"), command=lambda: self._answer(True))
        self.b_yes.pack(side="right")
        self.b_no = ttk.Button(row, text=L("Hayır", "No"), command=lambda: self._answer(False))
        self.b_no.pack(side="right", padx=6)
        self.protocol("WM_DELETE_WINDOW", self.destroy)        # closing without an answer asks again next time

    def _answer(self, yes: bool) -> None:
        self.answered = yes
        up.set_auto_check(yes)
        up.set_asked(True)
        try:
            self.destroy()
        finally:
            self.on_answer(yes)


# ── update window ────────────────────────────────────────────────────────────
class UpdateDialog(tk.Toplevel):
    """Shows what is new and updates on a button press: an installer copy downloads, checks and runs the installer; a git
    copy runs ``git pull --ff-only``; other copies get the releases page. ``can_quit`` says whether the program may close
    now (False while a calculation runs); ``do_quit`` closes it (default: the main window is destroyed)."""

    def __init__(self, master, lang: str = "tr", info: up.UpdateInfo | None = None, git: up.GitStatus | None = None,
                 kind: str | None = None, restart: str = "wb", can_quit: Callable[[], bool] | None = None,
                 do_quit: Callable[[], None] | None = None):
        super().__init__(master)
        self.lang, self.L = lang, _L(lang)
        self.info, self.git, self.kind, self.restart = info, git, kind or up.install_kind(), restart
        self.can_quit, self.do_quit = can_quit, do_quit
        self._cancel = False
        self.result: dict | None = None
        L = self.L
        self.title(L("Güncelleme", "Update"))
        self.geometry("620x460")
        self.minsize(480, 360)
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        self.head = ttk.Label(f, font=fnt("TkDefaultFont", 11, "bold"), wraplength=580, justify="left")
        self.head.pack(anchor="w")
        self.sub = ttk.Label(f, wraplength=580, justify="left")
        self.sub.pack(anchor="w", pady=(4, 6))
        self.notes = scrolledtext.ScrolledText(f, height=12, wrap="word", relief="solid", borderwidth=1)
        self.notes.pack(fill="both", expand=True)
        self.prog = ttk.Progressbar(f, mode="determinate", maximum=100)
        self.prog.pack(fill="x", pady=(8, 2))
        self.status = tk.StringVar(value="")
        ttk.Label(f, textvariable=self.status, wraplength=580, justify="left").pack(anchor="w")
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(8, 0))
        self.b_update = ttk.Button(row, command=self.update_now)
        self.b_update.pack(side="right")
        self.b_later = ttk.Button(row, text=L("Sonra", "Later"), command=self.destroy)
        self.b_later.pack(side="right", padx=6)
        self.b_skip = ttk.Button(row, text=L("Bu sürümü atla", "Skip this version"), command=self._skip)
        self.b_page = ttk.Button(row, text=L("Sürüm sayfası", "Releases page"),
                                 command=lambda: pu.open_url(self.info.page_url if self.info else RELEASES_URL))
        self.b_page.pack(side="left")
        self.protocol("WM_DELETE_WINDOW", self._close)
        if self.kind == "git" and self.git is None:
            self._set_text(L("GitHub'daki değişiklikler denetleniyor…", "Looking for changes on GitHub…"), "", "")
            self.b_update.state(["disabled"])
            _bg(self, lambda: up.git_status(), self._got_git)
        elif self.kind != "git" and self.info is None:
            self._set_text(L("Yeni sürüm denetleniyor…", "Looking for a new version…"), "", "")
            self.b_update.state(["disabled"])
            _bg(self, lambda: up.check_for_updates(), self._got_info)
        else:
            self._show()

    # state -------------------------------------------------------------
    def _set_text(self, head: str, sub: str, notes: str) -> None:
        self.head.configure(text=head)
        self.sub.configure(text=sub)
        self.notes.configure(state="normal")
        self.notes.delete("1.0", "end")
        self.notes.insert("1.0", notes)
        self.notes.configure(state="disabled")

    def _got_git(self, res) -> None:
        self.git = res if isinstance(res, up.GitStatus) else up.GitStatus(False, message=str(res))
        self._show()

    def _got_info(self, res) -> None:
        self.info = res if isinstance(res, up.UpdateInfo) else up.UpdateInfo("error", message=str(res))
        self._show()

    def _show(self) -> None:
        L = self.L
        self.b_skip.pack_forget()
        if self.kind == "git":
            g = self.git
            if not g.ok:
                self._set_text(L("GitHub'daki değişiklikler okunamadı.", "Changes on GitHub could not be read."), error_text(g.message, self.lang), "")
                self.b_update.configure(text=L("Tamam", "OK"), command=self.destroy)
                self.b_update.state(["!disabled"])
                return
            if not g.behind:
                self._set_text(L("Bu kopya güncel.", "This copy is up to date."),
                               L(f"Dal: {g.branch}. GitHub'da yeni değişiklik yok.", f"Branch: {g.branch}. No new changes on GitHub."), "")
                self.b_update.configure(text=L("Tamam", "OK"), command=self.destroy)
                self.b_update.state(["!disabled"])
                return
            sub = L(f"Dal: {g.branch}. GitHub'da {g.behind} yeni değişiklik var. Güncelleme `git pull --ff-only` yapar; "
                    "yerel değişiklik varsa hiçbir şeyin üzerine yazmaz.",
                    f"Branch: {g.branch}. GitHub has {g.behind} new change(s). The update runs `git pull --ff-only`; "
                    "with local changes it overwrites nothing.")
            if g.dirty:
                sub += "\n" + error_text("dirty", self.lang)
            if g.ahead:
                sub += "\n" + error_text("ahead", self.lang)
            self._set_text(L("Bu kaynak kopya için yeni değişiklikler var.", "New changes for this source copy."), sub, "\n".join("• " + x for x in g.log))
            self.b_update.configure(text=L("Güncelle (git pull)", "Update (git pull)"), command=self.update_now)
            self.b_update.state(["!disabled"] if not (g.dirty or g.ahead) else ["disabled"])
            return
        i = self.info
        if i.status != "update_available":
            head = {"up_to_date": L(f"Güncelsiniz (sürüm {i.current}).", f"You are up to date (version {i.current})."),
                    "no_release": L("Henüz yayımlanmış sürüm yok.", "No release has been published yet.")}.get(
                i.status, L("Denetlenemedi.", "Could not check."))
            self._set_text(head, i.message if i.status == "error" else "", "")
            self.b_update.configure(text=L("Tamam", "OK"), command=self.destroy)
            self.b_update.state(["!disabled"])
            return
        when = f" ({i.published})" if i.published else ""
        head = L(f"Yeni sürüm var: {i.latest}{when}. Sizdeki: {i.current}.", f"A new version is available: {i.latest}{when}. Yours: {i.current}.")
        if self.kind == "installer" and i.asset_url:
            sub = L(f"“Güncelle” {i.asset_name} dosyasını GitHub'dan indirir, SHA-256 değerini yayımlananla karşılaştırır, aynıysa "
                    "kurar ve programı yeniden açar. Açık işleriniz varsa önce kaydedin.",
                    f"“Update” downloads {i.asset_name} from GitHub, compares its SHA-256 with the published one and, if they match, "
                    "installs it and opens the program again. Save open work first.")
            self.b_update.configure(text=L("Güncelle", "Update"), command=self.update_now)
        else:
            sub = (L("Bu kopya kurulum paketiyle kurulmamış; yeni sürümü sürüm sayfasından alın.",
                     "This copy was not installed with the setup program; get the new version from the releases page.")
                   if self.kind != "git" else "")
            self.b_update.configure(text=L("Sürüm sayfasını aç", "Open the releases page"), command=lambda: pu.open_url(i.page_url))
        self.b_update.state(["!disabled"])
        self.b_skip.pack(side="right", padx=(0, 6))
        self._set_text(head, sub, i.notes[:6000])

    # actions -----------------------------------------------------------
    def _skip(self) -> None:
        if self.info:
            up.skip_version(self.info.latest)
        self.destroy()

    def _close(self) -> None:
        self._cancel = True
        self.destroy()

    def update_now(self) -> None:
        L = self.L
        self.b_update.state(["disabled"])
        self.b_skip.pack_forget()
        if self.kind == "git":
            self.status.set(L("git pull çalışıyor…", "Running git pull…"))
            self.prog.configure(mode="indeterminate")
            self.prog.start(12)
            _bg(self, lambda: up.git_update(), self._git_done)
            return
        self.status.set(L("İndiriliyor…", "Downloading…"))

        def progress(done, total):
            try:
                self.after(0, lambda: (self.prog.configure(value=100.0 * done / total) if total else None,
                                       self.status.set(L(f"İndiriliyor… {done / 1e6:.1f} MB", f"Downloading… {done / 1e6:.1f} MB"))))
            except Exception:
                pass

        _bg(self, lambda: up.download_and_verify(self.info, progress=progress, cancel=lambda: self._cancel), self._downloaded)

    def _git_done(self, res) -> None:
        L = self.L
        self.prog.stop()
        self.prog.configure(mode="determinate", value=100)
        self.result = res if isinstance(res, dict) else {"ok": False, "message": str(res)}
        if not self.result.get("ok"):
            self.status.set(error_text(str(self.result.get("message")), self.lang))
        elif self.result.get("message") == "up_to_date":
            self.status.set(L("Zaten güncel.", "Already up to date."))
        else:
            msg = L(f"{self.result.get('n', '')} değişiklik alındı. Yeni sürümü kullanmak için programı kapatıp yeniden açın.",
                    f"{self.result.get('n', '')} change(s) received. Close and reopen the program to use them.")
            if self.result.get("reinstall"):
                msg += "\n" + L("Paket listesi ya da kurulum betiği değişti: Install.bat (Linux/macOS: installer/install.sh) yeniden çalıştırılmalı.",
                                "The package lists or the install script changed: run Install.bat (Linux/macOS: installer/install.sh) again.")
            self.status.set(msg)
        self.b_update.configure(text=L("Kapat", "Close"), command=self.destroy)
        self.b_update.state(["!disabled"])

    def _downloaded(self, res) -> None:
        L = self.L
        if not isinstance(res, Path):
            code = res.code if isinstance(res, up.UpdateError) else f"{type(res).__name__}: {res}"
            self.status.set(error_text(code, self.lang))
            self.b_update.configure(text=L("Sürüm sayfasını aç", "Open the releases page"), command=lambda: pu.open_url(self.info.page_url))
            self.b_update.state(["!disabled"])
            return
        self.result = {"ok": True, "file": str(res)}
        self.prog.configure(value=100)
        self.status.set(L("İndirildi, SHA-256 doğrulandı.", "Downloaded, SHA-256 checked."))
        if not messagebox.askokcancel(L("Güncelleme", "Update"),
                                      L("Program kapanacak, güncelleme kurulacak ve program yeniden açılacak. Devam edilsin mi?",
                                        "The program will close, the update will be installed and the program opened again. Go on?"), parent=self):
            self.b_update.configure(text=L("Kur", "Install"), command=lambda: self._downloaded(res))
            self.b_update.state(["!disabled"])
            return
        if self.can_quit is not None and not self.can_quit():
            self.status.set(L("Program şu an kapatılamıyor (çalışan bir hesap var). Hesap bitince yeniden deneyin.",
                              "The program cannot close now (a calculation is running). Try again when it has finished."))
            self.b_update.configure(text=L("Kur", "Install"), command=lambda: self._downloaded(res))
            self.b_update.state(["!disabled"])
            return
        up.run_installer(res, self.restart)
        try:
            (self.do_quit or self.master.winfo_toplevel().destroy)()
        except Exception:
            pass


# ── start-up check ───────────────────────────────────────────────────────────
def startup_check(root, lang_getter: Callable[[], str], restart: str = "wb", can_quit: Callable[[], bool] | None = None,
                  do_quit: Callable[[], None] | None = None, status: Callable[[str], None] | None = None) -> None:
    """Once: ask whether to check at start-up. Afterwards, when allowed: look in the background and open the update
    window only when there is something new (a git copy: new commits; otherwise a newer release that was not skipped).
    Switched off by the environment variable MLIP_NO_UPDATE_CHECK=1."""
    if os.environ.get("MLIP_NO_UPDATE_CHECK") == "1":
        return
    if not up.auto_check_asked():
        ConsentDialog(root, lang_getter(), lambda yes: yes and startup_check(root, lang_getter, restart, can_quit, do_quit, status))
        return
    if not up.auto_check_enabled():
        return
    kind = up.install_kind()

    def work():
        if kind == "git":
            return up.git_status()
        return up.check_for_updates()

    def done(res):
        if isinstance(res, up.GitStatus):
            if res.ok and res.behind:
                if status:
                    status(f"{res.behind} new change(s) on GitHub")
                UpdateDialog(root, lang_getter(), git=res, kind=kind, restart=restart, can_quit=can_quit, do_quit=do_quit)
        elif isinstance(res, up.UpdateInfo) and res.status == "update_available" and res.latest != up.skipped_version():
            if status:
                status(f"Update available: {res.latest}")
            UpdateDialog(root, lang_getter(), info=res, kind=kind, restart=restart, can_quit=can_quit, do_quit=do_quit)

    _bg(root, work, done)


# ── error report ─────────────────────────────────────────────────────────────
class ReportDialog(tk.Toplevel):
    """The report text, editable, with: copy, save, open a filled GitHub issue (the user submits it there)."""

    def __init__(self, master, lang: str = "tr", error_text: str = "", where: str = "", log_text: str = ""):
        super().__init__(master)
        L = self.L = _L(lang)
        self.lang = lang
        self.title(L("Hata bildir", "Report a problem"))
        self.geometry("720x560")
        self.minsize(520, 380)
        self._title = er.title_for(error_text, where)
        f = ttk.Frame(self, padding=10)
        f.pack(fill="both", expand=True)
        ttk.Label(f, wraplength=680, justify="left", text=L(
            "Program hiçbir şeyi kendiliğinden göndermez. Aşağıdaki metni okuyun, istemediğiniz satırları silin; ev klasörünüz, "
            "kullanıcı ve bilgisayar adınız ve e-posta adresleri zaten çıkarıldı. “GitHub'da sorun aç” formu bu metinle açar; "
            "göndermek için GitHub hesabıyla oradaki “Submit” düğmesine siz basarsınız.",
            "The program sends nothing by itself. Read the text below and delete lines you do not want to share; your home "
            "folder, user and computer names and e-mail addresses are already removed. “Open a GitHub issue” opens the form "
            "filled with this text; you press “Submit” there with a GitHub account.")).pack(anchor="w", pady=(0, 6))
        self.text = scrolledtext.ScrolledText(f, height=8, wrap="word", relief="solid", borderwidth=1, font=fnt(pu.mono_font(), 9))
        self.text.pack(fill="both", expand=True)
        self.text.insert("1.0", er.build_report(error_text, where, log_text, lang))
        self.status = tk.StringVar(value="")
        ttk.Label(f, textvariable=self.status).pack(anchor="w", pady=(4, 0))
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(6, 0))
        self.b_issue = ttk.Button(row, text=L("GitHub'da sorun aç", "Open a GitHub issue"), command=self.open_issue)
        self.b_issue.pack(side="right")
        ttk.Button(row, text=L("Kapat", "Close"), command=self.destroy).pack(side="right", padx=6)
        ttk.Button(row, text=L("Panoya kopyala", "Copy"), command=self.copy).pack(side="left")
        ttk.Button(row, text=L("Dosyaya kaydet…", "Save…"), command=self.save).pack(side="left", padx=6)
        self.last_url = ""

    def body(self) -> str:
        return self.text.get("1.0", "end").strip()

    def copy(self) -> None:
        try:
            self.clipboard_clear()
            self.clipboard_append(self.body())
            self.status.set(self.L("Panoya kopyalandı.", "Copied to the clipboard."))
        except Exception:
            pass

    def save(self) -> None:
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".md", initialfile="mlip_hata_raporu.md" if self.lang == "tr" else "mlip_problem_report.md",
                                         filetypes=[("Markdown", "*.md"), ("Text", "*.txt")])
        if p:
            Path(p).write_text(self.body() + "\n", encoding="utf-8")
            self.status.set(self.L(f"Kaydedildi: {p}", f"Saved: {p}"))

    def open_issue(self) -> None:
        url, cut = er.issue_url(self._title, self.body(), lang=self.lang)
        self.last_url = url
        self.copy()
        pu.open_url(url)
        self.status.set(self.L("Tarayıcıda form açıldı" + (" (metin kısaltıldı; tamamı panoda)" if cut else "") + ". Göndermek için oradaki Submit'e basın.",
                               "The form opened in the browser" + (" (text shortened; the whole text is on the clipboard)" if cut else "") + ". Press Submit there to send it."))


class ErrorDialog(tk.Toplevel):
    """An unexpected error: the message and a button that prepares a report (instead of a bare error box)."""

    def __init__(self, master, lang: str, message: str, error_text: str, where: str = "", log_path: str | None = None, hint: str = ""):
        super().__init__(master)
        L = _L(lang)
        self.title(L("Beklenmeyen hata", "Unexpected error"))
        self.resizable(False, False)
        f = ttk.Frame(self, padding=12)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=message[:600], wraplength=460, justify="left", font=fnt("TkDefaultFont", 10, "bold")).pack(anchor="w")
        if hint:
            ttk.Label(f, text=hint, wraplength=460, justify="left").pack(anchor="w", pady=(6, 0))
        ttk.Label(f, wraplength=460, justify="left", text=L(
            "Program açık kaldı. Bu hatayı geliştiriciye bildirmek isterseniz bir rapor hazırlanır; göndermeden önce görürsünüz.",
            "The program is still running. If you want to tell the developer, a report is prepared; you see it before anything is sent.")).pack(anchor="w", pady=(6, 10))
        row = ttk.Frame(f)
        row.pack(fill="x")
        self.b_report = ttk.Button(row, text=L("Hata raporu hazırla…", "Prepare a report…"),
                                   command=lambda: (self.destroy(), ReportDialog(master, lang, error_text, where,
                                                                                 er.tail(log_path, 40) if log_path else "")))
        self.b_report.pack(side="right")
        ttk.Button(row, text=L("Kapat", "Close"), command=self.destroy).pack(side="right", padx=6)
