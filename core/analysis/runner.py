"""Runs a set of analyses and writes the report: report.md, values.json, one CSV per table and plot, PNG pictures."""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
from pathlib import Path

import numpy as np

from services.i18n import decimals
from services.i18n.decimals import shown
from core.analysis.base import REGISTRY, AnalysisError, Cancelled, L, Plot, Result, set_lang

COLORS = ("#2563eb", "#d97706", "#16a34a", "#dc2626", "#7c3aed", "#0891b2", "#be185d", "#65a30d")


def run(tr, steps: dict, lang: str = "en", progress=None, cancelled=None):
    """steps: {analysis key: settings}. Returns [(key, title, Result or None, reason)]. An analysis that does not apply to this
    structure is named with its reason and the others go on."""
    set_lang(lang)
    out = []
    for n, (key, params) in enumerate(steps.items()):
        a = REGISTRY[key]

        def tick(f, n=n, a=a):
            if cancelled is not None and cancelled():
                raise Cancelled()
            if progress is not None:
                progress((n + min(max(f, 0.0), 1.0)) / len(steps), a.title())
        tick(0.0)
        if len(tr) < a.needs_frames:
            out.append((key, a.title(), None, L(f"En az {a.needs_frames} kareli bir yörünge ister.", f"Needs a trajectory of at least {a.needs_frames} frames.")))
            continue
        try:
            out.append((key, a.title(), a.run(tr, {**a.defaults(), **params}, tick), ""))
        except AnalysisError as exc:
            out.append((key, a.title(), None, str(exc)))
        except Cancelled:
            raise
        except Exception as exc:                                       # one broken analysis must not cost the others
            out.append((key, a.title(), None, L("Beklenmeyen hata: ", "Unexpected error: ") + f"{type(exc).__name__}: {exc}"))
    if progress is not None:
        progress(1.0, "")
    return out


def draw(ax, p: Plot, ink: str = "#1b2430", muted: str = "#5a6575") -> None:
    if p.kind == "map" and p.image is not None:
        im, ext = p.image
        ax.imshow(im, origin="lower", extent=ext, aspect="equal", cmap="viridis", interpolation="nearest")
    elif p.kind == "bars":
        k = max(len(p.series), 1)
        for n, (name, x, y) in enumerate(p.series):
            ax.bar(np.asarray(x) + (n - (k - 1) / 2) * 0.8 / k, y, 0.8 / k, color=COLORS[n % 8], label=name or None)
    else:
        for n, (name, x, y) in enumerate(p.series):
            ax.plot(x, y, color=COLORS[n % 8], lw=1.4, label=name or None, marker="o" if len(np.atleast_1d(x)) < 15 else None, ms=3)
    for x, text in p.marks:
        ax.axvline(x, color=muted, lw=0.8, ls="--")
        if text:
            ax.text(x, 0.97, text, transform=ax.get_xaxis_transform(), fontsize=7, color=muted, va="top")
    ax.set_title(p.title, fontsize=9, color=ink, loc="left")
    ax.set_xlabel(p.xlabel, fontsize=8, color=ink)
    ax.set_ylabel(p.ylabel, fontsize=8, color=ink)
    ax.tick_params(labelsize=7, colors=muted)
    for s in ax.spines.values():
        s.set_color(muted)
    if any(s[0] for s in p.series) and len(p.series) <= 10:
        ax.legend(fontsize=7, frameon=False, labelcolor=ink)


def report_dir(project_dir) -> Path:
    base = Path(project_dir) / "Reports" / f"analysis_{dt.datetime.now():%Y%m%d_%H%M%S}"
    d, n = base, 2
    while d.exists():
        d, n = base.with_name(f"{base.name}_{n}"), n + 1
    d.mkdir(parents=True)
    return d


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", s.translate(str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU"))).strip("_").lower()[:40] or "x"


def save(folder, tr, results, steps: dict, lang: str = "en", source: str = "", pictures: bool = True) -> dict:
    set_lang(lang)
    folder = Path(folder)
    from core.version import __version__
    md = [f"# {L('Yapı ve yörünge analizi', 'Structure and trajectory analysis')}: {tr.name}", "",
          f"- {L('Kaynak', 'Source')}: `{source or tr.name}`",
          f"- {tr.natoms} {L('atom', 'atoms')}, {len(tr)} {L('kare', 'frames')}" + (f", {tr.dt_fs:g} fs {L('arayla', 'apart')}" if len(tr) > 1 and tr.time_known else ""),
          f"- MLIP Active Learning Studio {__version__}, {dt.datetime.now():%Y-%m-%d %H:%M}", ""]
    values, files = {}, []
    for key, title, res, why in results:
        md += [f"## {title}", ""]
        if res is None:
            md += [f"*{L('Yapılmadı', 'Not done')}: {why}*", ""]
            continue
        md += [f"- {shown(x, lang)}" for x in res.lines] + [f"- ⚠ {shown(x, lang)}" for x in res.warnings] + [""]
        values[key] = res.values
        for n, t in enumerate(res.tables, 1):
            f = folder / f"{key}_{_slug(t.title)}_{n}.csv"
            _csv(f, t.columns, t.rows)
            files.append(f)
            short = t.rows[:25]
            md += [f"**{t.title}**", "", "| " + " | ".join(map(str, t.columns)) + " |", "|" + "---|" * len(t.columns)] + ["| " + " | ".join(shown(c, lang).replace("|", "/") for c in q) + " |" for q in short]
            md += ([f"*{L('Tamamı', 'All of it')}: {f.name} ({len(t.rows)})*"] if len(t.rows) > 25 else []) + [""]
        for n, p in enumerate(res.plots, 1):
            f = folder / f"{key}_{n}_{_slug(p.title)}"
            _plot_csv(f.with_suffix(".csv"), p)
            files.append(f.with_suffix(".csv"))
            if pictures:
                from matplotlib.backends.backend_agg import FigureCanvasAgg
                from matplotlib.figure import Figure
                fig = Figure(figsize=(6.2, 3.6), dpi=150, layout="constrained")
                FigureCanvasAgg(fig)
                draw(fig.add_subplot(), p)
                decimals.figure(fig, lang)
                fig.savefig(f.with_suffix(".png"))
                files.append(f.with_suffix(".png"))
                md += [f"![{p.title}]({f.name}.png)", ""]
        for name, text in res.files.items():
            (folder / name).write_text(text, encoding="utf-8")
            files.append(folder / name)
            md += [f"- `{name}`", ""]
    md += [f"## {L('Kullanılan ayarlar', 'Settings used')}", "", "```json", json.dumps(steps, ensure_ascii=False, indent=1), "```", ""]
    (folder / "report.md").write_text("\n".join(md), encoding="utf-8")
    (folder / "values.json").write_text(json.dumps(values, ensure_ascii=False, indent=1, default=_plain), encoding="utf-8")
    return {"dir": folder, "md": folder / "report.md", "values": folder / "values.json", "files": files}


def _plain(o):
    return o.item() if isinstance(o, np.generic) else o.tolist() if isinstance(o, np.ndarray) else str(o)


def _csv(f, cols, rows):
    with open(f, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        w.writerows(rows)


def _plot_csv(f, p: Plot):
    if p.kind == "map" and p.image is not None:
        im, (x0, x1, y0, y1) = p.image
        ny, nx = im.shape
        _csv(f, [p.xlabel, p.ylabel, "value"], [[f"{x0 + (i + .5) * (x1 - x0) / nx:.4f}", f"{y0 + (j + .5) * (y1 - y0) / ny:.4f}", f"{im[j, i]:.6g}"] for j in range(ny) for i in range(nx)])
        return
    same = all(len(s[1]) == len(p.series[0][1]) and np.allclose(s[1], p.series[0][1]) for s in p.series) if p.series else True
    if same and p.series:
        _csv(f, [p.xlabel or "x", *(s[0] or p.ylabel or "y" for s in p.series)], [[f"{v:.8g}" for v in q] for q in np.column_stack([p.series[0][1], *(s[2] for s in p.series)])])
    else:
        _csv(f, ["series", p.xlabel or "x", p.ylabel or "y"], [[s[0], f"{a:.8g}", f"{b:.8g}"] for s in p.series for a, b in zip(s[1], s[2])])


__all__ = ["run", "save", "draw", "report_dir", "Result"]
