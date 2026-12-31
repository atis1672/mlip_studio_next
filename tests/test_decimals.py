"""Decimal numbers as they are shown (a comma in Turkish, a point in English), and the texts of a job in the language of the window (stage 87).

No window is needed. The windows themselves are gone over by test_every_widget.py and test_every_result.py."""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]
os.environ["MLIP_STUDIO_SETTINGS_DIR"] = tempfile.mkdtemp()
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
from services.i18n import decimals, i18n  # noqa: E402
from services.i18n.decimals import cell, shown  # noqa: E402

results = []


def check(name, ok, info=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{info}]" if not ok else ""))


# ---- how a text is written ---------------------------------------------------------------------------------------------------
SHOWN = {"E = -3.71234 eV, fmax = 0.0041 eV/Å": "E = -3,71234 eV, fmax = 0,0041 eV/Å", "1.25e-05 cm²/s": "1,25e-05 cm²/s", "+0.32 %": "+0,32 %", "± %0.5": "± %0,5",
         "0.1, 0.2, 1": "0,1; 0,2; 1", "0.1–0.5 Å": "0,1–0,5 Å", "3.2 / 4.1 W/(m·K)": "3,2 / 4,1 W/(m·K)", "10.5i": "10,5i", "q4 = 0.191": "q4 = 0,191",
         "(1.5, 2.25, 3) Å": "(1,5; 2,25; 3) Å", "V = 47.2 Å³ (-0.12%)": "V = 47,2 Å³ (-0,12%)", "0.5x": "0,5x", "3.1/2.4 GB": "3,1/2,4 GB"}
KEPT = ["2.5.0", "Python 3.12", "CC BY 4.0", "https://example.org/a/1.5", "10.5281/zenodo.25628025", "run_0.5.csv", r"C:\data 0.5\run 2.csv", "/home/x/1.5/out.json",
        "~/runs/0.5/x", "31.12.2026 05:12", "31.12 05:12", "1. adım", "mp-149", "I4_1/amd:1", "1,1,0", "6 Å", "E = 1,5 eV", "CuAu_L10.cif", "MACE-MP-0b3", "EMT/scale:1.05"]
bad = [(a, shown(a, "tr"), b) for a, b in SHOWN.items() if shown(a, "tr") != b or shown(b, "tr") != b]
check("a decimal comma in Turkish, and doing it twice changes nothing more", not bad, bad)
bad = [(a, shown(a, "tr")) for a in KEPT if shown(a, "tr") != a]
check("versions, addresses, DOIs, dates, paths and file names keep the point", not bad, bad)
check("English texts do not change", all(shown(a, "en") == a for a in [*SHOWN, *KEPT]))
check("a cell of a table: numbers and texts as shown, whole numbers and ticks as they are", [cell(x, "tr") for x in (0.5, "0.5", 3, True, None)] == ["0,5", "0,5", 3, True, None])

i18n.set_language("tr", persist=False)
i18n.STRINGS["zz"] = {"tr": "{v:.2f} Å: {f}", "en": "{v:.2f} Å: {f}"}
check("the numbers put into a message are written as in its language, a path stays", i18n.t("zz", v=0.5, f="/tmp/a 0.5") == "0,50 Å: /tmp/a 0.5"
      and i18n.t("zz", "en", v=0.5, f="x") == "0.50 Å: x", i18n.t("zz", v=0.5, f="/tmp/a 0.5"))

# ---- charts -------------------------------------------------------------------------------------------------------------------
try:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
except ImportError:
    print("SKIP: matplotlib is not installed in this Python")
else:
    def chart(lang):
        fig = Figure()
        FigureCanvasAgg(fig)
        ax = fig.add_subplot(121)
        ax.plot([0, 0.5, 1], [0.1, 0.2, 0.3], label="D = 1.5e-05")
        ax.legend()
        ax.set_title("V0 = 47.2")
        ax2 = fig.add_subplot(122, sharey=ax)
        ax2.semilogx([0.1, 10], [0.1, 0.3])
        decimals.figure(decimals.figure(fig, lang), lang)
        fig.canvas.draw()
        return [x.get_text() for x in ax.get_xticklabels() + ax.get_yticklabels()] + [ax.get_title(), ax.get_legend().get_texts()[0].get_text()], [x.get_text() for x in ax2.get_xticklabels()]

    tr, en = chart("tr"), chart("en")
    check("a chart in Turkish: ticks, title and legend with a comma", not [x for x in tr[0] if "." in x] and any("," in x for x in tr[0][:8]) and "1,5e-05" in tr[0][-1], tr)
    check("a chart in English is as it was, the powers of ten too", not [x for x in en[0] if "," in x] and tr[1] == en[1], (en, tr[1]))

# ---- every number field takes both ---------------------------------------------------------------------------------------------
bad = []
for f in [*ROOT.glob("ui/**/*.py"), *ROOT.glob("gui/*.py"), ROOT / "active_learning" / "gui.py"]:
    for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
        if re.search(r"\bfloat\([^()]*\.get\(\)", line) and "replace(" not in line and not re.search(r"order_var|frame_scale", line):      # a list of the program's own values; a slider
            bad.append(f"{f.name}:{n}")
check("no number is read from a field without allowing a comma", not bad, bad)
from core.workflow.step_params import parse_numlist  # noqa: E402
check("a list of numbers can be typed with commas or points", list(parse_numlist("0,5; 1,25")) == [0.5, 1.25] == list(parse_numlist("0.5; 1.25")), (parse_numlist("0,5; 1,25"),))

# ---- the texts of a job in the language of the window -------------------------------------------------------------------------
try:
    from services.calculators import mlip_worker as w
except ImportError as exc:
    print(f"SKIP: {exc}")
else:
    def job(lang):
        w.LANG, w.D3_USED["reason"] = lang, ""
        w.SAID.clear()
        why = w.L("frekanslar sanal", "the frequencies are imaginary")
        rec = {"error": f"ValueError: {w.L('Yapıda bu element yok: Xx', 'Not in the structure: Xx')}",
               "warnings": [w.L(f"3 hacim katılmadı: {why}.", f"3 volumes were left out: {why}."), w.L("Atlanan dosyalar: ", "Skipped files: ") + "a 0.5.cif", "plain English of a library"],
               "results": {"errorbars": {"note": w.L("Aralık 0,5 eV", "Range 0.5 eV")}, "x": [1.0, 2.0], "name": "Cu"}}
        rec["said"] = w.other_language(rec)
        w.LANG = "tr"
        return json.loads(json.dumps(rec))

    def seen(rec, lang):
        return [w.said_in(lang, rec, x) for x in [rec["error"], *rec["warnings"], rec["results"]["errorbars"]["note"], rec["results"]["name"]]]

    a, b = job("tr"), job("en")
    check("a job run in Turkish reads in English as one run in English, and the other way round", seen(a, "en") == seen(b, "en") and seen(a, "tr") == seen(b, "tr") and seen(a, "tr") != seen(a, "en"),
          (seen(a, "en"), seen(b, "en"), seen(a, "tr"), seen(b, "tr")))
    check("a reason inside a warning is translated too", seen(a, "en")[1] == "3 volumes were left out: the frequencies are imaginary.", seen(a, "en")[1])
    del a["said"]
    check("a job of an older version still shows what it wrote", seen(a, "en") == seen(a, "tr") and "element yok" in seen(a, "en")[0])

    # the page a job writes to its folder, and its files of data
    w.LANG = "tr"
    out = Path(tempfile.mkdtemp())
    w.write_summary({"structures": [{"name": "Cu", "formula": "Cu4", "natoms": 4, "kind": "bulk", "steps": [{"id": "eos", "name": "EOS", "status": "ok", "headline": "V0 = 47.2 Å³", "time_s": 1.5, "warnings": ["B' = 9.1"]}]}]}, out)
    text = (out / "summary.md").read_text(encoding="utf-8")
    csv = Path(w._csv(out / "a.csv", [("x", [0.5])])).read_text(encoding="utf-8")
    check("summary.md of a Turkish job has commas, its CSV files points", "V0 = 47,2 Å³" in text and "B' = 9,1" in text and "0.5" in csv, (text, csv))

i18n.set_language("en", persist=False)
print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
