"""Ready sets of analyses for common topics, and the user's own sets (JSON files in <settings>/analysis_templates)."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from core.analysis.base import METALS, REGISTRY, L

IONS = ("Li", "Na", "K", "Mg", "Ca", "Zn", "Ag", "Cu")


@dataclass
class Template:
    key: str
    tr: str
    en: str
    about_tr: str
    about_en: str
    steps: dict = field(default_factory=dict)      # analysis key -> settings that differ from the defaults
    own: bool = False

    def title(self):
        return L(self.tr, self.en)

    def about(self):
        return L(self.about_tr, self.about_en)


TEMPLATES = [
    Template("general", "Genel bakış", "General overview", "Her yapı için ilk bakış.", "A first look at any structure.",
             {"summary": {}, "bonds": {}, "coordination": {}, "rdf": {}, "drift": {}}),
    Template("liquid", "Sıvı ve çözelti", "Liquid and solution", "Su, çözücüler, iyonlu çözeltiler: g(r), hidrojen bağı, difüzyon, titreşim.", "Water, solvents, ionic solutions: g(r), hydrogen bonds, diffusion, vibrations.",
             {"summary": {}, "species": {}, "rdf": {}, "hbonds": {}, "diffusion": {}, "vdos": {}}),
    Template("framework", "Gözenekli yapı ve konuk molekül (MOF, zeolit)", "Porous framework with guests (MOF, zeolite)", "Konuk nerede duruyor, metale ya da çerçeveye ne kadar bağlı, çerçeve bozuluyor mu?",
             "Where the guest sits, how long it stays at the metal or the frame, whether the framework is damaged.",
             {"summary": {}, "species": {}, "coordination": {}, "hbonds": {}, "residence": {}, "diffusion": {}, "profile": {"cube": "evet"}, "polyhedra": {}}),
    Template("perovskite", "Perovskit ve oksit", "Perovskite and oxide", "Oktahedra bozulması, eğilme, tolerans faktörü, bağ uzunlukları.", "Octahedral distortion, tilting, tolerance factor, bond lengths.",
             {"summary": {}, "polyhedra": {}, "bonds": {}, "angles": {}, "drift": {}}),
    Template("battery", "Pil malzemesi ve iyon iletkeni", "Battery material and ion conductor", "Hareketli iyonun difüzyonu, çevresi ve bir yerde ne kadar kaldığı.", "Diffusion of the mobile ion, its surroundings, and how long it stays.",
             {"summary": {}, "diffusion": {}, "rdf": {}, "residence": {}, "coordination": {}, "drift": {}}),
    Template("alloy", "Metal ve alaşım", "Metal and alloy", "Kristal türü, kısa menzil düzeni, erime ve faz dönüşümü.", "Crystal type, short-range order, melting and phase change.",
             {"summary": {}, "crystal": {}, "order": {}, "rdf": {}, "drift": {}}),
    Template("surface", "Yüzey, arayüz ve adsorpsiyon", "Surface, interface and adsorption", "Katman aralıkları, yoğunluk profili, yüzeydeki moleküller.", "Layer spacings, density profile, molecules at the surface.",
             {"summary": {}, "layers": {}, "profile": {}, "species": {}, "coordination": {}, "residence": {}}),
    Template("glass", "Cam ve amorf yapı", "Glass and amorphous structure", "Koordinasyon, açılar, Qⁿ dağılımı.", "Coordination, angles, Qⁿ distribution.",
             {"summary": {}, "rdf": {}, "coordination": {}, "angles": {}, "network": {}}),
    Template("molecule", "Molekül ve tepkime", "Molecule and reaction", "Bağ kopması ve oluşması, bağ uzunlukları, titreşim.", "Bonds breaking and forming, bond lengths, vibrations.",
             {"summary": {}, "species": {}, "bonds": {}, "angles": {}, "hbonds": {}, "vdos": {}}),
    Template("defect", "Kusurlu kristal ve ışınım hasarı", "Defective crystal and radiation damage", "Boş yer, ara yer, yerinden oynayan atomlar, difüzyon.", "Vacancies, interstitials, displaced atoms, diffusion.",
             {"summary": {}, "defects": {}, "coordination": {}, "drift": {}, "diffusion": {}}),
]


def folder() -> Path:
    root = os.environ.get("MLIP_STUDIO_SETTINGS_DIR")
    return (Path(root).expanduser() if root else Path.home() / ".mlip_studio") / "analysis_templates"


def own_templates() -> list[Template]:
    out = []
    try:
        files = sorted(folder().glob("*.json"))
    except OSError:
        return out
    for f in files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            steps = {k: {str(a): b for a, b in dict(v).items()} for k, v in dict(d["steps"]).items() if k in REGISTRY}
            name = str(d["name"])
        except (OSError, ValueError, KeyError, TypeError):
            continue                                                  # a damaged file is left out, the others still show
        if steps:
            out.append(Template("own:" + f.stem, name, name, str(d.get("about", "")), str(d.get("about", "")), steps, True))
    return out


def all_templates() -> list[Template]:
    return TEMPLATES + own_templates()


def save_own(name: str, steps: dict) -> Path:
    name = name.strip()
    if not name:
        raise ValueError("name")
    stem = re.sub(r"[^\w\- ]+", "_", name).strip() or "template"
    f = folder() / f"{stem}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"name": name, "steps": steps}, ensure_ascii=False, indent=1), encoding="utf-8")
    return f


def delete_own(key: str) -> bool:
    f = folder() / f"{key.split(':', 1)[-1]}.json"
    if key.startswith("own:") and f.parent == folder() and f.exists():
        f.unlink()
        return True
    return False


def suggest(tr) -> str:
    """The template that fits the composition best; only a starting point."""
    from core.analysis.trajectory import molecules
    el = set(tr.elements)
    n = {e: len(tr.index(e)) for e in el}
    met = {e for e in el if e in METALS}
    a = tr.frames[0]
    if not a.pbc.all() or not tr.periodic:
        return "surface" if a.pbc.any() else "alloy" if met == el and tr.natoms > 12 else "molecule"
    from core.analysis.base import heights
    h = heights(a.cell.array)
    s = a.get_scaled_positions() * h
    for k in range(3):                                               # a wide empty gap along one axis: a slab
        z = sorted(s[:, k])
        if max([b - c for b, c in zip(z[1:], z)] + [z[0] + h[k] - z[-1]]) > 7:
            return "surface"
    if met == el:
        return "alloy"
    if {"C", "H"} <= el and met and tr.natoms > 40:
        return "framework"
    if len(el) == 3 and not met & set(IONS[:2]):
        c = sorted(n.values())
        if c[0] == c[1] and c[2] == 3 * c[0]:
            return "perovskite"
    if el & {"Li", "Na"} and len(el) > 1:
        return "battery"
    if not met:
        _lab, g = molecules(a)
        if len(g) > 3 and max(len(q) for q in g) < 0.3 * tr.natoms:
            return "liquid"
        if el & {"Si", "P", "B", "Ge"} and "O" in el and tr.natoms > 60:
            return "glass"
        return "general"
    return "perovskite" if "O" in el else "general"


def fitted(tpl: Template, tr) -> dict:
    """The template's settings for this structure: the mobile ion of a battery material becomes the centre."""
    st = {k: dict(REGISTRY[k].defaults(), **v) for k, v in tpl.steps.items()}
    if not tpl.own:                                                    # a single structure: leave out what needs a trajectory
        st = {k: v for k, v in st.items() if len(tr) >= REGISTRY[k].needs_frames and (k != "defects" or len(tr) > 1)}
    if tpl.key == "battery":
        ion = next((e for e in IONS if e in tr.elements), None)
        if ion:
            for k in ("residence", "coordination"):
                if k in st:
                    st[k]["centre"] = ion
    return st
