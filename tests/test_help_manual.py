"""Help as a full user manual (plan stage 41): a contents list, every menu item of the Workbench described in both
languages, all shortcuts in one section, voice commands in their own section, the physics page covering every method
the program offers (D3, MC, GCMC, KMC, cluster expansion, XRD, pores, hull and defects), troubleshooting for the new
features, and a "Section" list in the Help window that jumps to a heading (light and dark theme).
The text parts run anywhere; the window part needs a display (xvfb-run on Linux).
"""
import os, re, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if hasattr(sys.stdout, "reconfigure"):
    # a Windows console (cp1254) cannot show some marks in the check names (◉, ⤢ …): print them as "?" instead of stopping
    sys.stdout.reconfigure(errors="replace")
sys.path.insert(0, str(ROOT))
results = []


def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (extra and not cond) else ""))


tmp = Path(tempfile.mkdtemp(prefix="help41_"))
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = str(tmp / "settings")
os.environ["MLIP_STUDIO_ROOT"] = str(tmp / "root")
os.environ["MLIP_NO_UPDATE_CHECK"] = "1"
os.environ["HOME"] = str(tmp / "home")

from gui.manual import MANUAL, section_titles
from gui import docs_content as docs
from services.i18n.strings import UI_PAIRS


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


# ---- every menu item is in the manual, in both languages ---------------------------------------------------------
menu_src = (ROOT / "ui" / "workbench" / "menus.py").read_text(encoding="utf-8")
menu_src = menu_src[menu_src.index("# ---- File"):menu_src.index("def commands(")]
_known = {en for en, _tr in UI_PAIRS}
labels = [l for l in dict.fromkeys(re.findall(r'"([^"\n]{3,})"', menu_src)) if l in _known]
_names = re.findall(r'\(\s*"([^"]+)", (?:app|panel|key|helps|basics|windows|lambda|m_|size|views)', menu_src)
check("Menus: every entry has a Turkish pair", len(_names) > 40 and not [l for l in _names if l not in _known and l != "Dil / Language"], [l for l in _names if l not in _known])
tr_of_extra = {"Dil / Language": "Dil / Language"}      # the language menu has one name in both languages
tr_of = {**dict(UI_PAIRS), **tr_of_extra}
man_tr, man_en = flat(MANUAL["tr"]), flat(MANUAL["en"])
missing_en = [l for l in labels if l.rstrip(".") not in man_en]
missing_tr = [l for l in labels if tr_of.get(l, l).rstrip(".") not in man_tr]
check(f"Manual (en): all {len(labels)} menu items of the Workbench are described", len(labels) > 45 and not missing_en,
      str(missing_en))
check("Manual (tr): every menu item under its Turkish name", not missing_tr and all(l in tr_of for l in labels),
      str(missing_tr or [l for l in labels if l not in tr_of]))

# ---- structure: contents, numbering, the new sections --------------------------------------------------------------
for lg, menus, keys, voice in (("tr", "MENÜLER", "KLAVYE VE FARE KISAYOLLARI", "SESLİ KOMUT"),
                               ("en", "MENUS", "KEYBOARD AND MOUSE SHORTCUTS", "VOICE COMMANDS")):
    m = MANUAL[lg]
    heads = section_titles(m)
    toc = m[m.index(("İÇİNDEKİLER" if lg == "tr" else "CONTENTS") + "\n"):m.index(heads[0] + "\n---")]
    check(f"Manual ({lg}): a contents list names every section in order",
          len(heads) >= 22 and all(re.search(rf"^\s*{re.escape(h)}$", toc, flags=re.M) for h in heads), str(heads))
    check(f"Manual ({lg}): sections numbered 1..n", [int(h.split(".")[0]) for h in heads] == list(range(1, len(heads) + 1)))
    check(f"Manual ({lg}): menus, shortcuts and voice commands have their own sections",
          any(menus in h for h in heads) and any(keys in h for h in heads) and any(voice in h for h in heads))
    check(f"Manual ({lg}): every 'section N' reference points to an existing section",
          all(1 <= int(n) <= len(heads) for n in re.findall(r"(?:bölüm|section|sections|Bölüm|Section) (\d+)", m)))
    check(f"Manual ({lg}): the title still shows the version and no old release", "__VERSION__" not in m
          and "MANUAL v2.1" not in m and "KILAVUZU v2.1" not in m)
k_tr = MANUAL["tr"][MANUAL["tr"].index("KLAVYE VE FARE KISAYOLLARI\n-"):]
check("Manual: the shortcut section lists all main-window keys and the 3D, table and Help keys",
      all(k in k_tr for k in ("Ctrl+O", "Ctrl+S", "F5", "Esc", "F1", "Ctrl+/", "F9", "Ctrl+Z", "Ctrl+Y", "Del", "F3",
                              "Ctrl+C", "Büyüt")))
top_tr = man_tr[man_tr.index("* Üst çubuk,"):man_tr.index("* Pencere 3B görünüm")]
top_en = man_en[man_en.index("* Top bar,"):man_en.index("* The window is there")]
check("Manual: the top bar as it is now (icons, Listen when voice is on, the Job Monitor)",
      "Hesap kurulumu" in top_tr and "Compute Setup" in top_en and '"Dinle"' in top_tr and '"Listen"' in top_en
      and "İş İzleyici" in man_tr and "Job Monitor" in man_en)
check("Manual: several-model queue, report printing and the Help window's Section list are described",
      "Birkaç modelle kuyruğa ekle" in man_tr and "Queue with several models" in man_en and "Rapor yazdır" in man_tr
      and '"Bölüm" listesi' in man_tr and '"Section" list' in man_en)
check("Manual: the English text has no Turkish letters", not re.search("[çğışöüÇĞİŞÖÜ]", MANUAL["en"].replace("Türkçe", "")))

# ---- physics and FAQ cover the methods and the new features ---------------------------------------------------------
need_phys = {"tr": ("DİSPERSİYON (D3)", "PARALEL TAVLAMA", "GCMC", "KİNETİK MONTE CARLO", "KÜME AÇILIMI", "XRD",
                    "GÖZENEK", "KONVEKS ZARF", "q_st", "Δt = −ln(u) / R", "n λ = 2 d_hkl sin θ", "LCD", "PLD"),
             "en": ("DISPERSION (D3)", "PARALLEL TEMPERING", "GCMC", "KINETIC MONTE CARLO", "CLUSTER EXPANSION", "XRD",
                    "PORE GEOMETRY", "CONVEX HULL", "q_st", "Δt = −ln(u) / R", "n λ = 2 d_hkl sin θ", "LCD", "PLD")}
for lg in ("tr", "en"):
    ph = docs.PHYSICS[lg]
    nums = [int(x) for x in re.findall(r"^(\d+)\. \S", ph, flags=re.M)]
    check(f"Physics ({lg}): every method of the program has a section, numbered 1..n",
          all(k in ph for k in need_phys[lg]) and nums == list(range(1, len(nums) + 1)) and len(nums) >= 22,
          str([k for k in need_phys[lg] if k not in ph]) + str(nums))
check("Physics (en): no Turkish letters", not re.search("[çğışöüÇĞİŞÖÜ]", docs.PHYSICS["en"]))
check("FAQ: voice commands, a crash during a job, offline use and a small screen",
      all(k in docs.FAQ["tr"] for k in ("SESLİ KOMUT ÇALIŞMIYOR", "KAPANDI", "İNTERNET OLMAYAN", "DİZÜSTÜNDE"))
      and all(k in docs.FAQ["en"] for k in ("VOICE COMMANDS DO NOT WORK", "CLOSED DURING", "NO INTERNET", "LAPTOP")))
from services.i18n.strings import STRINGS
quoted = {"Kaldığı yerden sürdür": "jf_m_resume", "Resume where it stopped": "jf_m_resume",
          "Seçilenler internetsiz çalışıyor mu?": "wt_check_sel", "Do the selected run offline?": "wt_check_sel"}
check("FAQ: the button names it quotes are the program's own", all(k in docs.FAQ["tr"] + docs.FAQ["en"] for k in quoted)
      and all(k in str(STRINGS[v]) for k, v in quoted.items()))

# ---- the Help window: the Section list -----------------------------------------------------------------------------
import tkinter as tk

try:
    root = tk.Tk()
except tk.TclError as exc:
    print("SKIP: no display", exc)
    root = None

if root is not None:
    from services.i18n import i18n
    i18n.set_language("tr", persist=False)
    from ui.workbench.workbench_window import MaterialsWorkbenchApp
    from ui import theme

    def settle(ms=300):
        end = time.time() + ms / 1000
        while time.time() < end:
            root.update()
            time.sleep(0.02)

    root.geometry("1440x900+0+0")
    app = MaterialsWorkbenchApp(root)
    app.lang_var.set("tr"); app._on_lang_change()
    settle(600)
    for mode in ("light", "dark"):
        app.set_theme(mode); settle(200)
        app.open_help_window(); settle(400)
        hw = app._popup_windows.get("help"); ctl = hw._help_ctl
        st = ctl._texts["guide"]
        names = ctl.section_names()
        heads = section_titles(MANUAL["tr"])
        check(f"Help ({mode}): the Section list holds the manual's contents and every numbered section",
              "İÇİNDEKİLER" in names and all(h in names for h in heads), str(names[:5]))
        i = names.index(next(h for h in heads if h.startswith("16.")))
        ctl.cb_sec.current(i); ctl.cb_sec.event_generate("<<ComboboxSelected>>"); settle(200)
        top = st.get("@0,0", "@0,0 lineend").strip()
        check(f"Help ({mode}): choosing a section puts its heading at the top of the page", top == names[i], top)
        bar = ctl.cb_sec.master
        right = max(w.winfo_x() + w.winfo_width() for w in bar.winfo_children())
        squeezed = [str(w) for w in bar.winfo_children() if w.winfo_width() + 1 < w.winfo_reqwidth()]
        check(f"Help ({mode}): the search bar with the Section list fits the window (nothing cut off or squeezed)",
              right <= bar.winfo_width() + 1 and ctl.cb_sec.winfo_width() > 150 and not squeezed,
              f"{right} > {bar.winfo_width()} {squeezed}")
        ctl.cb_sec.event_generate("<Button-1>", x=10, y=8); settle(300)
        pd = str(ctl.cb_sec) + ".popdown.f.l"
        bg = st.tk.call(pd, "cget", "-background")
        pw = int(st.tk.call("winfo", "width", str(ctl.cb_sec) + ".popdown"))
        st.tk.call("ttk::combobox::Unpost", str(ctl.cb_sec)); settle(100)
        check(f"Help ({mode}): the open list follows the theme and is wider than the box (long headings read whole)",
              str(bg).lower() == theme.palette()["surface"].lower() and pw >= ctl.cb_sec.winfo_width() + 200, f"{bg} {pw}")
        ctl.show("physics"); settle(300)
        pn = ctl.section_names()
        check(f"Help ({mode}): on the Physics tab the list shows the physics sections",
              any("KÜME AÇILIMI" in n for n in pn) and not any("MENÜLER" in n for n in pn))
        for tab in ("install", "licenses"):                     # Markdown files: shown without the marks
            ctl.show(tab); settle(200)
            page = ctl._texts[tab]
            text = page.get("1.0", "end")
            check(f"Help ({mode}): {tab} without Markdown marks, with bold words", "**" not in text and "`" not in text and "|" not in text
                  and "](" not in text and page.tag_ranges("bold"), [x for x in text.splitlines() if "**" in x or "`" in x or "|" in x or "](" in x][:3])
            if tab == "licenses":
                check(f"Help ({mode}): a table row names the licence after its item", "• ASE: LGPL-2.1-or-later" in text, text[-400:])
        ctl.show("about"); settle(200)
        check(f"Help ({mode}): on the About tab the list is empty and disabled",
              not ctl.section_names() and str(ctl.cb_sec.cget("state")) == "disabled")
        ctl.show("guide"); settle(200)
        if mode == "dark":
            ctl.lang_var.set("English"); ctl._on_lang(); settle(300)
            en = ctl.section_names()
            check("Help: reading in English switches the list and its label",
                  "CONTENTS" in en and any("VOICE COMMANDS" in n for n in en) and ctl.lbl_sec.cget("text") == "Section:")
        hw.destroy(); app._popup_windows.pop("help", None); settle(100)
    root.destroy()

bad = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
