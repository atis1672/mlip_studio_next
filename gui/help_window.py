# -*- coding: utf-8 -*-
"""Help window: user guide, physics & mathematics, installation, FAQ, licences, about/update.

Opened from the Help menu of the workbench (``MaterialsWorkbenchApp.open_help_window``).
All texts exist in Turkish and English; the window follows the application language
and has its own language switch for reading in the other one.
"""
from __future__ import annotations

import re
import tkinter as tk
from tkinter import ttk

from core import platform_utils as pu
from core import version as ver
from gui import docs_content
from services import updater
from services.i18n import i18n
from ui.textsize import fnt
from ui.widgets import ScrolledText

TABS = ("guide", "physics", "install", "faq", "licenses", "about")
TAB_LABELS = {
    "guide": ("Kılavuz", "User guide"),
    "physics": ("Fizik ve matematik", "Physics & maths"),
    "install": ("Kurulum", "Installation"),
    "faq": ("SSS / Sorun giderme", "FAQ / Troubleshooting"),
    "licenses": ("Lisanslar", "Licences"),
    "about": ("Hakkında ve güncelleme", "About & updates"),
}

_FALLBACK_INSTALL = {
    "tr": "INSTALL.md bulunamadı. Kurulum rehberi için:\n" + ver.REPO_URL + "/blob/main/INSTALL.md",
    "en": "INSTALL.md not found. Installation guide:\n" + ver.REPO_URL + "/blob/main/INSTALL.md",
}
_MIT_FALLBACK = (
    f"MIT License\n\nCopyright (c) 2026 Serdar Önen\n\nPermission is hereby granted, free of charge, to any person "
    f"obtaining a copy of this software ... (full text: {ver.REPO_URL}/blob/main/LICENSE)\n"
)

_LICENSE_SUMMARY = {
    "tr": """=================================================================================
 LİSANSLAR — ÖZET
=================================================================================
* MLIP Active Learning Studio: MIT Lisansı (aşağıda tam metin). Model ağırlıklarını ve
  üçüncü taraf paketleri içermez; kurulum bunları resmî kaynaklarından indirir.
* Model ağırlıklarının lisansı kontrol noktası (checkpoint) başınadır:
    MIT            : MACE-MP-0 / 0b / 0b2 / 0b3 / MPA-0, SevenNet, MatterSim, MACE-ANICC
    Apache-2.0     : ORB (Orb-v2, Orb-v3)
    BSD-3-Clause   : CHGNet
    ASL (yalnızca akademik, ticari olmayan kullanım): MACE-OMAT-0, MACE-MATPES-*,
                     MACE-OFF23, MACE-POLAR-1, MACE-OMOL-0, MACE-MDP, MACE-MH
  ASL lisanslı modeli ilk kullanırken açık onayınız istenir; onay
  ~/.mlip_studio/accepted_licenses.json dosyasında saklanır.
* Kendi model dosyanızın lisansı, temel model ve eğitim verisine bağlıdır.
* ASE (LGPL-2.1+), PyTorch (BSD-3), NumPy / SciPy (BSD-3), Matplotlib (PSF tabanlı),
  pymatgen, e3nn (MIT) vb. kendi lisanslarıyla kullanılır. Ayrıntılar aşağıda.
* İsteğe bağlı yapay zekâ yardımcısı varsayılan olarak kapalıdır. Açılırsa
  Claude'a (Anthropic API, kendi anahtarınızla) ya da seçtiğiniz yerel / kurum
  sunucusuna bağlanır; Claude'da Anthropic'in koşulları geçerlidir.
* Bilimsel kullanımda atıf: Yardım > Hakkında sekmesindeki "Atıf metnini kopyala".
* UYARI: Yazılım "OLDUĞU GİBİ" sunulur, hiçbir garanti verilmez. Sonuçlar DFT
  ya da deneyle doğrulanmalıdır.

""",
    "en": """=================================================================================
 LICENCES — SUMMARY
=================================================================================
* MLIP Active Learning Studio: MIT License (full text below). It does not bundle model weights
  or third-party packages; the installer downloads them from their official sources.
* The licence of model weights is per checkpoint:
    MIT            : MACE-MP-0 / 0b / 0b2 / 0b3 / MPA-0, SevenNet, MatterSim, MACE-ANICC
    Apache-2.0     : ORB (Orb-v2, Orb-v3)
    BSD-3-Clause   : CHGNet
    ASL (academic, non-commercial use only): MACE-OMAT-0, MACE-MATPES-*,
                     MACE-OFF23, MACE-POLAR-1, MACE-OMOL-0, MACE-MDP, MACE-MH
  Before the first use of an ASL-licensed model your explicit acceptance is asked;
  it is stored in ~/.mlip_studio/accepted_licenses.json.
* The licence of your own model file depends on the base model and training data.
* ASE (LGPL-2.1+), PyTorch (BSD-3), NumPy / SciPy (BSD-3), Matplotlib (PSF-based),
  pymatgen, e3nn (MIT) etc. are used under their own licences. Details below.
* The optional AI assistant is off by default. When switched on it connects to
  Claude (Anthropic API, your own key) or to a local or institutional server you
  choose; with Claude, Anthropic's terms apply.
* To cite in scientific work: "Copy citation" on the Help > About tab.
* DISCLAIMER: the software is provided "AS IS" without warranty of any kind. Verify
  results against DFT or experiment.

""",
}


def _lang_idx(lang: str) -> int:
    return 0 if lang == "tr" else 1


def _split_install(md: str, lang: str) -> str:
    """INSTALL.md holds both languages between <!-- TR --> and <!-- EN --> markers."""
    if "<!-- EN -->" not in md:
        return md
    head, en = md.split("<!-- EN -->", 1)
    tr = head.split("<!-- TR -->", 1)[-1]
    return (tr if lang == "tr" else en).strip() + "\n"


_INLINE = re.compile(r"\*\*(?P<bold>.+?)\*\*|`(?P<code>[^`]+)`|\[(?P<name>[^\]]+)\]\((?P<link>[^)\s]+)\)|(?<![\w*])\*(?P<it>[^*\s][^*]*)\*(?![\w*])")


def _plain_markdown(line: str, header: bool = False) -> list[tuple[str, str]] | None:
    """A line of a Markdown file as (text, tag) pieces without the marks; None: a line that is only layout (|---|).

    A table row reads "first: second; third", the row of its headings is bold."""
    tail = ""
    if line.startswith("|") and line.rstrip().endswith("|"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
            return None
        line = " · ".join(cells) if header else f"• {cells[0]}: " + "; ".join(c for c in cells[1:] if c)
        tail = "bold" if header else ""
    out, at = [], 0
    for m in _INLINE.finditer(line):
        out.append((line[at:m.start()], tail))
        if m["bold"] is not None:
            out += [(text, tag if tag == "code" else "bold") for text, tag in _plain_markdown(m["bold"])]
        elif m["code"] is not None:
            out.append((m["code"], "code"))
        elif m["link"] is not None:
            name = m["name"].replace("`", "")
            out.append((name if name == m["link"] else f"{name} ({m['link']})", tail))
        else:
            out.append((m["it"], tail))
        at = m.end()
    out.append((line[at:], tail))
    return [x for x in out if x[0]]


class HelpWindow:
    def __init__(self, win: tk.Toplevel, tab: str | None = None, check_updates: bool = False) -> None:
        self.win = win
        self.lang = i18n.get_language() if i18n.get_language() in ("tr", "en") else "en"
        self.mono = pu.mono_font()
        self.ui = pu.ui_font()
        self._texts: dict[str, ScrolledText] = {}
        self._rendered: dict[str, str] = {}
        self._hits: list[str] = []
        self._hit_i = -1
        self._build()
        self.show(tab or "guide", check_updates)

    # ── helpers ────────────────────────────────────────────────────────────
    def _L(self, tr: str, en: str) -> str:
        return tr if self.lang == "tr" else en

    def _doc_text(self, key: str) -> str:
        lg = self.lang
        if key == "guide":
            from gui.manual import MANUAL

            return MANUAL.get(lg) or MANUAL.get("en", "")
        if key == "physics":
            return docs_content.PHYSICS[lg]
        if key == "faq":
            return docs_content.FAQ[lg]
        if key == "install":
            md = pu.read_resource_text("INSTALL.md", "")
            return _split_install(md, lg) if md else _FALLBACK_INSTALL[lg]
        if key == "licenses":
            lic = pu.read_resource_text("LICENSE", _MIT_FALLBACK)
            third = pu.read_resource_text("THIRD_PARTY_LICENSES.md", "")
            bar = "=" * 81
            return (
                _LICENSE_SUMMARY[lg]
                + f"{bar}\n LICENSE (MLIP Active Learning Studio)\n{bar}\n{lic.strip()}\n\n"
                + (f"{bar}\n THIRD_PARTY_LICENSES.md\n{bar}\n{third.strip()}\n" if third else "")
            )
        return ""

    # ── layout ─────────────────────────────────────────────────────────────
    def _build(self) -> None:
        win = self.win
        bar = ttk.Frame(win, padding=(8, 8, 8, 4))
        bar.pack(fill="x", side="top")
        self.lbl_search = ttk.Label(bar, font=fnt(self.ui, 9, "bold"))
        self.lbl_search.pack(side="left", padx=(0, 6))
        self.q = tk.StringVar()
        self.entry = ttk.Entry(bar, textvariable=self.q, width=18)
        self.entry.pack(side="left", padx=(0, 6))
        self.btn_next = ttk.Button(bar, width=9, command=self._next_hit)
        self.btn_next.pack(side="left", padx=(0, 4))
        try:
            from ui.widgets import Tooltip

            Tooltip(self.btn_next, lambda: self._L("Sonraki eşleşme (F3). Arama kutusu boşken sonraki bölüme geçer.",
                                                   "Next match (F3). With an empty search box it jumps to the next section."))
        except Exception:
            pass
        self.btn_clear = ttk.Button(bar, width=8, command=lambda: self.q.set(""))
        self.btn_clear.pack(side="left", padx=(0, 10))
        # contents: the headings of the open tab; choosing one scrolls it to the top of the page
        self.lbl_sec = ttk.Label(bar)
        self.lbl_sec.pack(side="left", padx=(0, 4))
        self.sec_var = tk.StringVar()
        # the list opens wider than the box, so long headings are read whole
        ttk.Style(win).configure("HelpSection.TCombobox", postoffset=(0, 0, 230, 0))
        self.cb_sec = ttk.Combobox(bar, textvariable=self.sec_var, state="readonly", width=24, height=24,
                                   style="HelpSection.TCombobox")
        self.cb_sec.pack(side="left", padx=(0, 10))
        self.cb_sec.bind("<<ComboboxSelected>>", lambda _e: self.goto_section(self.cb_sec.current()))
        self._sec_pos: list[str] = []
        self.hit_lbl = tk.StringVar()
        ttk.Label(bar, textvariable=self.hit_lbl, width=15).pack(side="left")
        self.lang_var = tk.StringVar(value="Türkçe" if self.lang == "tr" else "English")
        cb = ttk.Combobox(bar, textvariable=self.lang_var, values=["Türkçe", "English"], state="readonly", width=9)
        cb.pack(side="right")
        cb.bind("<<ComboboxSelected>>", self._on_lang)
        ttk.Label(bar, text="Dil / Language:").pack(side="right", padx=(0, 6))

        self.nb = ttk.Notebook(win)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.frames: dict[str, ttk.Frame] = {}
        for key in TABS:
            fr = ttk.Frame(self.nb)
            self.frames[key] = fr
            self.nb.add(fr, text=TAB_LABELS[key][_lang_idx(self.lang)])
            if key != "about":
                st = ScrolledText(fr, wrap="word", font=fnt(self.mono, 10), padx=12, pady=10, relief="flat", borderwidth=0)
                st.pack(fill="both", expand=True)
                self._texts[key] = st
        self.style_texts()
        self._build_about(self.frames["about"])
        self.style_texts()
        self.nb.bind("<<NotebookTabChanged>>", lambda _e: self._on_tab())
        self.q.trace_add("write", lambda *_: self._search())
        self.entry.bind("<Return>", lambda _e: self._next_hit())
        self.win.bind("<F3>", lambda _e: self._next_hit())
        for seq in ("<Control-f>", "<Control-F>"):
            self.win.bind(seq, self._to_search)
        self._apply_labels()
        self.entry.focus_set()

    def style_texts(self) -> None:
        """Text colours from the light / dark theme (the pages, search marks, headings, code lines)."""
        from ui import theme

        p = theme.palette()
        dark = theme.effective() == "dark"
        for st in list(self._texts.values()) + [getattr(self, "notes", None), getattr(self, "sys_txt", None)]:
            if st is None:
                continue
            st.configure(bg=p["surface"], fg=p["ink"], insertbackground=p["ink"], selectbackground=p["sel"],
                         selectforeground=p["ink"])
            st.tag_configure("hit", background=p["amber_bg"] if dark else "#FBEFD2", foreground=p["ink"])
            st.tag_configure("cur", background="#F5C542", foreground="#000000")
            st.tag_configure("h1", font=fnt(self.mono, 11, "bold"), foreground=p["accent"] if dark else p["accent_dk"])
            st.tag_configure("h2", font=fnt(self.mono, 10, "bold"), foreground=p["ink"])
            st.tag_configure("bold", font=fnt(self.mono, 10, "bold"))
            st.tag_configure("code", background=p["hover"])
            st.tag_raise("cur")

    def _build_about(self, fr: ttk.Frame) -> None:
        body = ttk.Frame(fr, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=ver.APP_NAME, font=fnt(self.ui, 18, "bold")).pack(anchor="w")
        ttk.Label(body, text=ver.APP_SUBTITLE, font=fnt(self.ui, 10)).pack(anchor="w", pady=(0, 6))
        self.lbl_ver = ttk.Label(body, font=fnt(self.ui, 10, "bold"))
        self.lbl_ver.pack(anchor="w")
        self.lbl_meta = ttk.Label(body, justify="left")
        self.lbl_meta.pack(anchor="w", pady=(2, 8))

        row = ttk.Frame(body)
        row.pack(fill="x", pady=(0, 6))
        self.btn_check = ttk.Button(row, command=self.check_updates)
        self.btn_check.pack(side="left", padx=(0, 6))
        self.btn_download = ttk.Button(row, command=self._open_download)
        self.btn_release = ttk.Button(row, command=lambda: pu.open_url(ver.RELEASES_URL))
        self.btn_release.pack(side="left", padx=(0, 6))
        self.btn_project = ttk.Button(row, command=lambda: pu.open_url(ver.REPO_URL))
        self.btn_project.pack(side="left", padx=(0, 6))
        self.btn_issue = ttk.Button(row, command=self._open_report)
        self.btn_issue.pack(side="left", padx=(0, 6))

        self.auto_var = tk.BooleanVar(value=updater.auto_check_enabled())
        self.chk_auto = ttk.Checkbutton(body, variable=self.auto_var,
                                        command=lambda: (updater.set_auto_check(self.auto_var.get()), updater.set_asked(True)))
        self.chk_auto.pack(anchor="w", pady=(2, 4))
        self.status = tk.StringVar()
        self.lbl_status = ttk.Label(body, textvariable=self.status, font=fnt(self.ui, 10, "bold"))
        self.lbl_status.pack(anchor="w", pady=(0, 4))
        self.notes = ScrolledText(body, height=8, wrap="word", font=fnt(self.mono, 9), relief="solid", borderwidth=1)
        self.notes.pack(fill="x", pady=(0, 8))
        self.notes.configure(state="disabled")

        self.lbl_sys = ttk.Label(body, font=fnt(self.ui, 9, "bold"))
        self.lbl_sys.pack(anchor="w")
        row2 = ttk.Frame(body)
        row2.pack(side="bottom", fill="x")                     # before the text box: a low window takes the room from the box, not from the buttons
        self.sys_txt = tk.Text(body, height=9, wrap="none", font=fnt(self.mono, 9), relief="solid", borderwidth=1)
        self.sys_txt.pack(fill="both", expand=True, pady=(2, 6))
        self.btn_copy_sys = ttk.Button(row2, command=self._copy_sys)
        self.btn_copy_sys.pack(side="left", padx=(0, 6))
        self.btn_copy_cite = ttk.Button(row2, command=self._copy_cite)
        self.btn_copy_cite.pack(side="left")
        self._update_info: updater.UpdateInfo | None = None

    # ── language / labels ──────────────────────────────────────────────────
    def _apply_labels(self) -> None:
        L = self._L
        self.win.title(L("MLIP Workbench — Yardım", "MLIP Workbench — Help"))
        self.lbl_search.configure(text=L("Ara:", "Search:"))
        self.btn_next.configure(text=L("Sonraki", "Next"))
        self.btn_clear.configure(text=L("Temizle", "Clear"))
        self.lbl_sec.configure(text=L("Bölüm:", "Section:"))
        for key in TABS:
            self.nb.tab(self.frames[key], text=TAB_LABELS[key][_lang_idx(self.lang)])
        # about tab
        built = L("kurulum paketi", "installed build") if pu.is_frozen() else L("kaynak kod", "source")
        self.lbl_ver.configure(text=L(f"Sürüm {ver.__version__}  ({ver.RELEASE_DATE}, {built})", f"Version {ver.__version__}  ({ver.RELEASE_DATE}, {built})"))
        self.lbl_meta.configure(
            text=L(
                f"Yazarlar: {ver.AUTHORS}\nLisans: {ver.LICENSE_NAME} (model ağırlıklarının lisansları ayrıdır; Lisanslar sekmesine bakın)\nProje: {ver.REPO_URL}\nYazar mührü (SHA-256): {ver.AUTHORSHIP_SEAL}",
                f"Authors: {ver.AUTHORS}\nLicence: {ver.LICENSE_NAME} (model weights have their own licences; see the Licences tab)\nProject: {ver.REPO_URL}\nSeal of the authors (SHA-256): {ver.AUTHORSHIP_SEAL}",
            )
        )
        self.btn_check.configure(text=L("Güncellemeleri denetle", "Check for updates"))
        self.btn_download.configure(text=L("İndir", "Download"))
        self.btn_release.configure(text=L("Sürüm sayfası", "Releases page"))
        self.btn_project.configure(text=L("Proje sayfası", "Project page"))
        self.btn_issue.configure(text=L("Sorun bildir", "Report a problem"))
        self.chk_auto.configure(text=L("Açılışta güncelleme denetle (github.com'a yalnız sürüm numarasını sorar)", "Check for updates at start-up (asks github.com only for the version number)"))
        self.lbl_sys.configure(text=L("Sistem bilgisi", "System information"))
        self.btn_copy_sys.configure(text=L("Sistem bilgisini kopyala", "Copy system info"))
        self.btn_copy_cite.configure(text=L("Atıf metnini kopyala", "Copy citation"))
        if self._update_info is None:
            self.status.set(L("Henüz denetlenmedi.", "Not checked yet."))
        else:
            self._show_result(self._update_info)
        self.sys_txt.configure(state="normal")
        self.sys_txt.delete("1.0", "end")
        self.sys_txt.insert("1.0", pu.system_info())
        self.sys_txt.configure(state="disabled")

    def _on_lang(self, _e=None) -> None:
        self.lang = "tr" if self.lang_var.get() == "Türkçe" else "en"
        self._rendered.clear()
        self._apply_labels()
        self._on_tab()

    # ── documents ──────────────────────────────────────────────────────────
    def _current_key(self) -> str:
        try:
            idx = self.nb.index(self.nb.select())
        except Exception:
            idx = 0
        return TABS[idx]

    def _render(self, key: str) -> None:
        st = self._texts.get(key)
        if st is None:
            return
        # characters outside Unicode's basic plane (emoji such as U+1F4BE) crash Tk 8.6's text search: leave them out
        text = "".join(ch for ch in self._doc_text(key) if ord(ch) <= 0xFFFF)
        sig = f"{self.lang}:{len(text)}"
        if self._rendered.get(key) == sig:
            return
        st.configure(state="normal")
        st.delete("1.0", "end")
        in_code = False
        lines = text.splitlines()
        for i, ln in enumerate(lines):
            tag = None
            if ln.startswith("```"):
                in_code = not in_code
                continue
            if in_code:
                tag = "code"
            elif ln.startswith("## "):
                ln, tag = ln[3:], "h1"
            elif ln.startswith("### "):
                ln, tag = ln[4:], "h2"
            elif ln.startswith("# "):
                ln, tag = ln[2:], "h1"
            elif ln.strip() and i + 1 < len(lines) and lines[i + 1].startswith("-----") and not ln.startswith(" "):
                tag = "h2"
            elif ln.startswith("=====") or (ln.startswith(" ") and ln.strip().isupper() and i > 0 and lines[i - 1].startswith("=====")):
                tag = "h1" if not ln.startswith("=====") else None
            if key in ("install", "licenses") and tag != "code":             # these two are Markdown files
                pieces = _plain_markdown(ln, header=i + 1 < len(lines) and lines[i + 1].startswith("|--"))
                if pieces is None:
                    continue
                if tag is None:
                    for text, mark in pieces:
                        st.insert("end", text, mark or ())
                    st.insert("end", "\n")
                    continue
                ln = "".join(text for text, _mark in pieces)
            st.insert("end", ln + "\n", tag) if tag else st.insert("end", ln + "\n")
        st.configure(state="disabled")
        self._rendered[key] = sig

    def _on_tab(self) -> None:
        key = self._current_key()
        self._render(key)
        self._refresh_sections(key)
        self._search()

    def _headings(self, st) -> list[str]:
        """Start index of every heading line of a page (sections and sub-headings), in page order."""
        heads = [str(r) for tag in ("h1", "h2") for r in list(st.tag_ranges(tag))[0::2]]
        heads.sort(key=lambda ix: tuple(int(x) for x in ix.split(".")))
        return heads

    def _refresh_sections(self, key: str) -> None:
        """The "Section" list shows the headings of the open tab (empty and quiet on the About tab)."""
        st = self._texts.get(key)
        self._sec_pos = self._headings(st) if st is not None else []
        names = [st.get(ix, f"{ix} lineend").strip() for ix in self._sec_pos] if st is not None else []
        self.cb_sec.configure(values=names, state="readonly" if names else "disabled")
        self.sec_var.set("")

    def section_names(self) -> list[str]:
        return list(self.cb_sec.cget("values") or ())

    def goto_section(self, index: int) -> None:
        """Scrolls the open page so the chosen heading is at the top."""
        st = self._texts.get(self._current_key())
        if st is None or not (0 <= index < len(self._sec_pos)):
            return
        pos = self._sec_pos[index]
        st.see("end")
        st.see(pos)
        st.yview(pos)
        self.hit_lbl.set("")                # the list itself shows where we are

    def _to_search(self, _event=None) -> str:
        self.entry.focus_set()
        self.entry.selection_range(0, "end")
        return "break"

    def show(self, tab: str, check_updates: bool = False) -> None:
        if tab in TABS:
            self.nb.select(self.frames[tab])
        self._on_tab()
        try:
            self.win.deiconify()
            self.win.lift()
        except Exception:
            pass
        if check_updates:
            self.check_updates()

    # ── search ─────────────────────────────────────────────────────────────
    def _search(self) -> None:
        key = self._current_key()
        st = self._texts.get(key)
        for t in self._texts.values():
            t.tag_remove("hit", "1.0", "end")
            t.tag_remove("cur", "1.0", "end")
        self._hits, self._hit_i = [], -1
        q = self.q.get().strip()
        if st is None or not q:
            self.hit_lbl.set("")
            return
        pos = "1.0"
        while True:
            pos = st.search(q, pos, stopindex="end", nocase=True)
            if not pos:
                break
            end = f"{pos}+{len(q)}c"
            st.tag_add("hit", pos, end)
            self._hits.append(pos)
            pos = end
        n = len(self._hits)
        self.hit_lbl.set(self._L(f"{n} eşleşme", f"{n} match(es)") if n else self._L("eşleşme yok", "no match"))
        if n:
            self._next_hit()

    def _next_hit(self) -> None:
        key = self._current_key()
        st = self._texts.get(key)
        if st is None:
            return
        if not self.q.get().strip():
            self._next_section(st)
            return
        if not self._hits:
            self.hit_lbl.set(self._L("eşleşme yok", "no match"))
            return
        st.tag_remove("cur", "1.0", "end")
        self._hit_i = (self._hit_i + 1) % len(self._hits)
        pos = self._hits[self._hit_i]
        st.tag_add("cur", pos, f"{pos}+{len(self.q.get().strip())}c")
        st.see(pos)
        self.hit_lbl.set(self._L(f"{self._hit_i + 1} / {len(self._hits)}", f"{self._hit_i + 1} / {len(self._hits)}"))

    def _next_section(self, st) -> None:
        """Next with an empty search box: jump to the next heading of the page (and back to the top after the last)."""
        heads = self._headings(st)
        if not heads:
            self.hit_lbl.set(self._L("Önce aranacak sözcüğü yazın", "Type a word to search first"))
            return
        top = st.index("@0,0")
        after = [h for h in heads if st.compare(h, ">", top)]
        target = after[0] if after else heads[0]
        st.see("end")                      # scroll so that the heading lands at the top of the view
        st.see(target)
        st.yview(target)
        i = heads.index(target)
        self.hit_lbl.set(self._L(f"Bölüm {i + 1} / {len(heads)}", f"Section {i + 1} / {len(heads)}"))

    # ── updates ────────────────────────────────────────────────────────────
    def check_updates(self) -> None:
        self.nb.select(self.frames["about"])
        self.btn_check.state(["disabled"])
        self.status.set(self._L("Denetleniyor…", "Checking…"))
        updater.check_in_background(self.win, self._on_result)

    def _on_result(self, info: updater.UpdateInfo) -> None:
        try:
            if not self.win.winfo_exists():
                return
        except Exception:
            return
        self._update_info = info
        self.btn_check.state(["!disabled"])
        self._show_result(info)

    def _show_result(self, info: updater.UpdateInfo) -> None:
        L = self._L
        self.btn_download.pack_forget()
        notes = ""
        if info.status == "update_available":
            when = f" ({info.published})" if info.published else ""
            self.status.set(L(f"Yeni sürüm var: {info.latest}{when} — sizdeki: {info.current}", f"A new version is available: {info.latest}{when} — yours: {info.current}"))
            self.btn_download.configure(text=L("Güncelle…", "Update…"))
            self.btn_download.pack(side="left", padx=(0, 6), before=self.btn_release)
            notes = info.notes[:4000]
            if not pu.is_frozen() and pu.resource_path(".git").exists():
                notes = L(
                    "Kaynak kod kurulumu: proje klasöründe `git pull` çalıştırın, sonra kurulum betiğini (Install.bat / installer/install.sh) yeniden çalıştırın.\n\n",
                    "Source checkout: run `git pull` in the project folder, then run the installer script (Install.bat / installer/install.sh) again.\n\n",
                ) + notes
        elif info.status == "up_to_date":
            self.status.set(L(f"Güncelsiniz (sürüm {info.current}). En yeni yayın: {info.latest}.", f"You are up to date (version {info.current}). Latest release: {info.latest}."))
        elif info.status == "no_release":
            self.status.set(L("Henüz yayımlanmış bir sürüm bulunamadı.", "No published release was found yet."))
        else:
            self.status.set(L("Denetlenemedi: ", "Could not check: ") + info.message)
            notes = L("İnternet bağlantınızı ya da vekil (proxy) ayarlarınızı kontrol edin; sürüm sayfasını elle açabilirsiniz.", "Check your internet connection or proxy settings; you can open the releases page by hand.")
        self.notes.configure(state="normal")
        self.notes.delete("1.0", "end")
        self.notes.insert("1.0", notes)
        self.notes.configure(state="disabled")

    def _open_download(self) -> None:
        """The update window: download + SHA-256 check + install for an installed copy, git pull for a clone."""
        info = self._update_info
        if info:
            from gui.update_dialog import UpdateDialog

            UpdateDialog(self.win, self.lang, info=info if updater.install_kind() != "git" else None)

    def _open_report(self) -> None:
        from gui.update_dialog import ReportDialog

        ReportDialog(self.win, self.lang, where="Help")

    # ── clipboard ──────────────────────────────────────────────────────────
    def _clip(self, text: str, ok_tr: str, ok_en: str) -> None:
        try:
            self.win.clipboard_clear()
            self.win.clipboard_append(text)
            self.status.set(self._L(ok_tr, ok_en))
        except Exception:
            pass

    def _copy_sys(self) -> None:
        self._clip(pu.system_info(), "Sistem bilgisi panoya kopyalandı.", "System info copied to the clipboard.")

    def _copy_cite(self) -> None:
        self._clip(ver.CITATION_TEXT, "Atıf metni panoya kopyalandı.", "Citation copied to the clipboard.")


def populate_help(win: tk.Toplevel, tab: str | None = None, check_updates: bool = False) -> HelpWindow:
    return HelpWindow(win, tab=tab, check_updates=check_updates)
