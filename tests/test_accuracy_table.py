"""The accuracy table (stage 84): docs/ACCURACY.md and README.md show the numbers of docs/accuracy/results.json and published.json,
every published value has a source and a temperature, and the calculated values are physically consistent. No model is needed."""
import json
import re
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "docs" / "accuracy"
sys.path.insert(0, str(DIR))
import accuracy  # noqa: E402

results = []


def check(name, cond, extra=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if (str(extra) and not cond) else ""), flush=True)


load = lambda n: json.loads((DIR / n).read_text(encoding="utf-8"))  # noqa: E731
pub, res, jobs = load("published.json"), load("results.json"), load("jobs.json")
page, readme = (ROOT / "docs" / "ACCURACY.md").read_text(encoding="utf-8"), (ROOT / "README.md").read_text(encoding="utf-8")

r = subprocess.run([sys.executable, str(DIR / "accuracy.py"), "check"], capture_output=True, text=True, encoding="utf-8", errors="replace")
check("the tables of the page and the README belong to results.json and published.json", r.returncode == 0, r.stdout + r.stderr)

src = pub["sources"]
bad = [(x["material"], x["key"]) for x in pub["rows"] if not x["sources"] or not all(x["temperature"].get(k) for k in ("tr", "en"))
       or (x["pbe"] is not None and not x["pbe_sources"]) or not all(s in src for s in x["sources"] + x["pbe_sources"] + x["second"])]
check("every published value has a source of the list and a temperature", not bad, bad)
used = {s for x in pub["rows"] for s in x["sources"] + x["pbe_sources"] + x["second"]} | set(re.findall(r"\[(\d+)\]", page.split("## Kaynaklar")[0]))
check("no source is listed without being used", set(src) == used, set(src) ^ used)
check("every source has a link", all("](https://" in v for v in src.values()))

m = res["materials"]
check("every line has a calculated value", all(x["key"] in m[x["material"]] for x in pub["rows"]))
cubic = [k for k in m if k != "TiO2"]
off = {k: (m[k]["B"], (m[k]["C11"] + 2 * m[k]["C12"]) / 3, m[k]["B_eos"]) for k in cubic}
check("cubic crystals: B = (C11 + 2 C12) / 3, and the EOS gives the same within 1.5 %", all(abs(b / c - 1) < 1e-3 and abs(e / b - 1) < 0.015 for b, c, e in off.values()), off)
t = m["TiO2"]
check("anatase: the EOS relaxes the shape, so it gives the Reuss and not the Voigt value", abs(t["B_eos"] / t["B"] - 1) < 0.01 and t["B_eos"] < 0.97 * t["B_voigt"], (t["B_eos"], t["B"], t["B_voigt"]))
said = [f"{t['B_eos']:.1f}", f"{t['B']:.1f}"]
check("the page writes the two numbers as calculated", all(x in page and x.replace(".", ",") in page for x in said), said)
ex = {(x["material"], x["key"]): x["exp"] for x in pub["rows"]}
off = {k: (ex[k, "B"], (ex[k, "C11"] + 2 * ex[k, "C12"]) / 3) for k in cubic}
check("published values: B fits C11 and C12 of the same measurement (MgO within 0.3 %)", all(abs(a / b - 1) < 0.003 for a, b in off.values()), off)
check("large differences are in the README, not only the small ones", "−24%" in readme and "%24" in readme)

sys.path.insert(0, str(ROOT))
from core.workflow.step_params import PARAMS  # noqa: E402

unknown = [(j["name"], s["id"], k) for j in jobs["jobs"] for s in j["steps"] for k in s["params"] if k not in {q.name for q in PARAMS.get(s["id"], ())}]
check("the jobs use only steps and settings the program has", not unknown, unknown)
check("every structure of the jobs is there", all((DIR / "structures" / j["structure"]).is_file() for j in jobs["jobs"]))

tr, en = page.split("## English")[0], page.split("## English")[1].split("## Kaynaklar")[0]
plain = re.sub(r"`[^`]*`|```.*?```|\(https?[^)]*\)", "", tr, flags=re.S)
check("Turkish part: decimal comma", not re.findall(r"\d\.\d", plain), re.findall(r".{12}\d\.\d.{5}", plain))
check("English part: decimal point", not re.findall(r"\d,\d(?!\d\d)", en), re.findall(r".{12}\d,\d.{5}", en))
check("no place left open in the page", "@" not in page)
print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
