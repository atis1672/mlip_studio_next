"""Paper package: everything a methods section and its supplement need, in one folder and one zip.

Contents (all written from what the project recorded, nothing is estimated or invented):
  methods_en.md / yontem_tr.md   method text with the settings and software versions
  manifest_rounds.json           per-round record with file hashes
  references.txt                 model references the method text cites
  tables/selection_round_N.csv   every pool structure of that round: status, uncertainty, rank, reason
  tables/labeled.csv             every DFT-labelled structure: atoms, energy, largest force, role, round
  tables/finetune_metrics.csv    the numbers of the last fine-tune, one per row
  tables/finetune_by_round.csv   the fine-tune numbers of every round (the values the result screen shows)
  figures/                       optional: parity plots, error per round, before/after (PNG 300 dpi + SVG), each with its CSV
  workbench/                     Workbench results added with "Add to paper package" (figure, data, settings)
  README.txt                     what each file is (TR/EN)
Figures are optional (on by default); each can be redrawn from its CSV, so the author keeps the choice of style.
"""
from __future__ import annotations

import csv
import json
import zipfile
from pathlib import Path

import numpy as np

from active_learning.labeled import KEY_ENERGY, KEY_FORCES, load_labeled

README = """Makale paketi / Paper package
TR: Bu klasör MLIP Active Learning Studio projesinden otomatik üretildi. yontem_tr.md ve methods_en.md yöntem metnidir (kullanılan ayarlar ve yazılım sürümleriyle);
    tables/ klasöründeki CSV dosyaları ek tablolar içindir; references.txt metinde anılan model kaynaklarıdır; manifest_rounds.json her turun kaydı ve dosya özetleridir (sha256).
    figures/ (isteğe bağlı): parite grafikleri, tur başına hata ve önce/sonra karşılaştırması, PNG (300 dpi) ve SVG; her şeklin verisi yanındaki CSV'dedir,
    şekli kendi biçiminizde yeniden çizebilirsiniz. workbench/: Workbench'ten "Makale paketine ekle" ile eklenen sonuçlar (şekil, veri, ayarlar).
    Metni gönderimden önce kendiniz okuyun.
EN: This folder was generated from a MLIP Active Learning Studio project. yontem_tr.md and methods_en.md are the method text (with the settings and software versions used);
    the CSV files in tables/ are for the supplement; references.txt lists the model references the text cites; manifest_rounds.json is the record of each round with file hashes (sha256).
    figures/ (optional): parity plots, error per round and the before/after comparison as PNG (300 dpi) and SVG; the data of each figure is in the CSV next to it,
    so you can redraw it in your own style. workbench/: results added from the Workbench with "Add to paper package" (figure, data, settings).
    Read the text yourself before submitting.
"""


def _csv(path: Path, header, rows) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    return path


def build(session, with_zip: bool = True, figures: bool = True) -> dict:
    """Write the package into ``<project>/report/paper_package`` (the report files are refreshed first).
    ``figures``: also draw the figures (their CSV data are written in any case when there is data)."""
    files = [Path(p) for p in session.write_report()]
    root = session.project.root / "report" / "paper_package"
    root.mkdir(parents=True, exist_ok=True)
    out: list = []
    for f in files:                                   # method texts + manifest_rounds.json
        if f.exists():
            (root / f.name).write_bytes(f.read_bytes())
            out.append(root / f.name)
    facts = session.report_facts()
    refs = facts.get("model_refs") or []
    ref_file = root / "references.txt"
    ref_file.write_text("\n".join(str(r) for r in refs) + ("\n" if refs else ""), encoding="utf-8")
    out.append(ref_file)

    for rec in session.project.data["rounds"]:
        sel = session.project.round_dir(rec["n"]) / "selection.json"
        if not sel.exists():
            continue
        data = json.loads(sel.read_text(encoding="utf-8"))
        rows = [[r["id"], r["status"], f"{r['uncertainty']:.6g}", r.get("rank") or "", r.get("worst_atom") or "",
                 r.get("source", ""), r.get("explain_en", "")] for r in data["rows"]]
        out.append(_csv(root / "tables" / f"selection_round_{rec['n']}.csv",
                        ["id", "status", "committee_force_std_eV_per_A", "rank", "most_disputed_atom", "source", "reason_en"], rows))

    lab = load_labeled(session.project.labeled_file)
    rows = []
    for a in lab:
        f = a.arrays.get(KEY_FORCES)
        rows.append([a.info.get("al_id"), a.get_chemical_formula(), len(a), f"{a.info.get(KEY_ENERGY, float('nan')):.8g}",
                     f"{float(np.abs(f).max()):.6g}" if f is not None and len(f) else "", a.info.get("al_role"), a.info.get("al_round"),
                     a.info.get("energy_kind")])
    if rows:
        out.append(_csv(root / "tables" / "labeled.csv",
                        ["id", "formula", "n_atoms", "energy_eV", "max_abs_force_eV_per_A", "role", "round", "energy_kind"], rows))

    m = facts.get("metrics")
    if m:
        flat = [[k, v] for k, v in m.items() if isinstance(v, (int, float, str, bool)) or v is None]
        out.append(_csv(root / "tables" / "finetune_metrics.csv", ["quantity", "value"], flat))

    from active_learning.report import ROUND_SUMMARY_HEADER, round_summary_rows
    by_round = round_summary_rows(session.project.data.get("rounds", []))
    if by_round:
        out.append(_csv(root / "tables" / "finetune_by_round.csv", ROUND_SUMMARY_HEADER, by_round))

    notes: list = []
    fig_dir = root / "figures"
    if fig_dir.exists():                              # drop figures of an earlier build, so no stale picture stays
        for old in fig_dir.iterdir():
            if old.is_file():
                old.unlink()
    if figures:
        from active_learning.figures import write_figures
        fres = write_figures(session.project, fig_dir, lang=getattr(session, "lang", "en"))
        out += [Path(p) for p in fres["files"]]
        notes += fres["notes"]
    wb = root / "workbench"                           # results the Workbench added ("Add to paper package")
    if wb.exists():
        out += sorted(p for p in wb.rglob("*") if p.is_file())

    readme = root / "README.txt"
    text = README
    try:                                              # how to cite the program itself (same text as Help > About)
        from core.version import CITATION_TEXT
        text += f"\nProgramın atfı / Citing the program:\n  {CITATION_TEXT}\n"
    except Exception:
        pass
    if not figures:
        text += "\nŞekiller bu pakette çizilmedi (kutu kapalıydı). / Figures were not drawn for this package (box unticked).\n"
    if notes:
        text += "\n" + "\n".join(notes) + "\n"
    wb_items = sorted({p.relative_to(root).parts[1] for p in out if p.is_relative_to(wb)}) if wb.exists() else []
    if wb_items:
        text += "\nworkbench/:\n" + "\n".join(f"  - {x}" for x in wb_items) + "\n"
    readme.write_text(text, encoding="utf-8")
    out.append(readme)
    zpath = None
    if with_zip:
        zpath = session.project.root / "report" / "paper_package.zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for p in out:
                z.write(p, p.relative_to(root).as_posix())
    return {"folder": str(root), "zip": str(zpath) if zpath else None, "files": [str(p) for p in out], "notes": notes}
