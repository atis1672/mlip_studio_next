"""The accuracy table: published values beside what the Workbench calculates.

  python docs/accuracy/accuracy.py run [name ...]   runs the jobs of jobs.json with the program's own worker (needs the MACE environment)
  python docs/accuracy/accuracy.py table            writes the tables into docs/ACCURACY.md and README.md (any Python 3, no packages)
  python docs/accuracy/accuracy.py check            says whether both files hold the tables that belong to results.json and published.json

"run" writes one folder per job into docs/accuracy/runs (not kept in the repository) and the numbers into results.json. With names
(Cu, Si ...) only those materials are run again. A job is the same as in the program: structure file, steps and settings of jobs.json.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORKER = ROOT / "services" / "calculators" / "mlip_worker.py"
PAGE, README = ROOT / "docs" / "ACCURACY.md", ROOT / "README.md"


def load(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------------------------------------------ calculation
def quantities(steps, wanted):
    """{key: number} of one job: a, c (Å); B, C11, C12, C44 (GPa); phonon frequencies (THz) by point and number of the branch."""
    out = {}
    for s in steps:
        r = s["results"]
        if s["id"] == "cell" and "a" in wanted:
            out["a"], out["c"] = r["cell_lengths_a"][0], r["cell_lengths_a"][2]
        elif s["id"] == "eos":
            out["B_eos"] = r["bulk_modulus_gpa"]
        elif s["id"] == "elastic":
            c = r["c_gpa"]
            # Reuss: the answer to hydrostatic pressure, which is what an experiment measures; the same as Voigt in a cubic crystal
            out.update(B=r["k_reuss_gpa"], B_voigt=r["k_voigt_gpa"], C11=c[0][0], C12=c[0][1], C44=c[3][3])
        elif s["id"] == "phon":
            for key, (label, branch) in wanted.items():
                if key.startswith("ph_"):
                    at = r["band_special_x"][r["band_labels"].index(label)]
                    k = min(range(len(r["band_x"])), key=lambda i: abs(r["band_x"][i] - at))
                    out[key] = sorted(r["band_thz"][k])[branch]
    return out


def run(names):
    import os
    old = load("results.json") if (HERE / "results.json").exists() else {"materials": {}}
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    cfg = load("jobs.json")
    for job in cfg["jobs"]:
        if names and job["material"] not in names:
            continue
        folder = HERE / "runs" / job["name"]
        folder.mkdir(parents=True, exist_ok=True)
        spec = dict(cfg["model"], structure_path=str(HERE / "structures" / job["structure"]), output_dir=str(folder), chain=True, on_fail="stop",
                    extras=[], errbar_members=[], lang="en",
                    steps=[{"id": s["id"], "auto": False, "params": s["params"], "analyses": []} for s in job["steps"]])
        (folder / "spec.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
        t0 = time.time()
        p = subprocess.run([sys.executable, "-u", str(WORKER), str(folder / "spec.json"), str(folder / "out.json")], env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode or not (folder / "out.json").exists():
            sys.exit(f"{job['name']}: the worker stopped\n{p.stderr[-2000:]}")
        out = json.loads((folder / "out.json").read_text(encoding="utf-8"))
        steps = out["structures"][0]["steps"]
        bad = [s for s in steps if s["status"] != "ok" or (s["id"] == "cell" and not s["results"]["converged"])]
        if bad:
            sys.exit(f"{job['name']}: {bad[0]['id']} failed: {bad[0]['error']}")
        m = old["materials"].setdefault(job["material"], {})
        for k, v in quantities(steps, job["read"]).items():
            m[k] = round(v, 4)
        prov = out["provenance"]
        old["provenance"] = {"model": prov["model_name"], "precision": prov["precision"], "packages": prov["packages"],
                             "weights_sha256": next(w["sha256"] for w in prov["weights"] if "mpa" in w["name"]), "date": prov["started"][:10]}
        (HERE / "results.json").write_text(json.dumps(old, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(f"{job['name']}: {time.time() - t0:.0f} s", flush=True)


# ---------------------------------------------------------------------------------------------------------------------- tables
def num(x, nd, lang, sign=False):
    t = f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"
    t = t.replace("-", "−")
    return t.replace(".", ",") if lang == "tr" else t


def percent(calc, ref, lang, nd=1):
    d = 100.0 * (calc / ref - 1.0)
    d = 0.0 if abs(d) < 0.5 * 10 ** -nd else d
    size, sg = num(abs(d), nd, lang), "" if d == 0 else ("+" if d > 0 else "−")
    return f"{sg}%{size}" if lang == "tr" else f"{sg}{size}%"


HEAD = {"tr": ["Malzeme", "Büyüklük", "Hesap", "Deney", "Fark", "PBE (yayımlanmış)", "Modelin PBE'den farkı", "Deneyin sıcaklığı", "Kaynak"],
        "en": ["Material", "Quantity", "Calculated", "Experiment", "Difference", "PBE (published)", "Model against PBE", "Temperature of the experiment", "Source"]}


def rows():
    """(material, row of published.json, calculated value)"""
    pub, res = load("published.json"), load("results.json")
    for r in pub["rows"]:
        yield r, res["materials"][r["material"]][r["key"]]


def full_table(lang, group):
    pub = load("published.json")
    out = ["| " + " | ".join(HEAD[lang]) + " |", "|---|---|---:|---:|---:|---:|---:|---|---|"]
    for r, calc in rows():
        if r["group"] != group:
            continue
        nd = r["digits"]
        pbe = r.get("pbe")
        seen = list(dict.fromkeys(f"[{s}]" for s in r["sources"] + ([] if pbe is None else r["pbe_sources"]) + r["second"]))
        out.append("| " + " | ".join([pub["materials"][r["material"]][lang], r["name"][lang], num(calc, nd, lang), num(r["exp"], nd, lang), percent(calc, r["exp"], lang),
                                      "–" if pbe is None else num(pbe, nd, lang), "–" if pbe is None else percent(calc, pbe, lang), r["temperature"][lang], ", ".join(seen)]) + " |")
    return "\n".join(out)


SHORT = {"tr": ["Malzeme", "Örgü sabiti", "Hacim modülü", "C₁₁", "C₄₄", "Fonon"], "en": ["Material", "Lattice constant", "Bulk modulus", "C₁₁", "C₄₄", "Phonon"]}


def short_table(lang):
    """README: one line per material, difference from experiment in per cent."""
    pub, res = load("published.json"), load("results.json")
    by = {(r["material"], r["key"]): r for r in pub["rows"]}
    out = ["| " + " | ".join(SHORT[lang]) + " |", "|---|---:|---:|---:|---:|---:|"]
    for m, name in pub["materials"].items():
        cells = []
        for k in ("a", "B", "C11", "C44", pub["short_phonon"][m]):
            r = by.get((m, k))
            cells.append("–" if r is None else percent(res["materials"][m][k], r["exp"], lang, 1 if k == "a" else 0))
        out.append(f"| {name[lang]} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def source_list():
    return "\n".join(f"- **[{k}]** {v}" for k, v in load("published.json")["sources"].items())


def put(text, tag, body):
    a, b = f"<!-- accuracy:{tag} -->", f"<!-- /accuracy:{tag} -->"
    i, j = text.index(a) + len(a), text.index(b)
    return text[:i] + "\n\n" + body + "\n\n" + text[j:]


def built():
    page, readme = PAGE.read_text(encoding="utf-8"), README.read_text(encoding="utf-8")
    for lang in ("tr", "en"):
        for g in ("lattice", "elastic", "phonon"):
            page = put(page, f"{g}-{lang}", full_table(lang, g))
    page = put(page, "sources", source_list())
    return {PAGE: page, README: put(put(readme, "short-tr", short_table("tr")), "short-en", short_table("en"))}


def main(argv):
    if not argv or argv[0] not in ("run", "table", "check"):
        sys.exit(__doc__)
    if argv[0] == "run":
        run(argv[1:])
    elif argv[0] == "table":
        for path, text in built().items():
            path.write_text(text, encoding="utf-8", newline="\n")
    else:
        old = [p.name for p, text in built().items() if p.read_text(encoding="utf-8") != text]
        print("tables are up to date" if not old else "out of date: " + ", ".join(old) + " (python docs/accuracy/accuracy.py table)")
        sys.exit(1 if old else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
