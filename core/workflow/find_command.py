"""Finding a command by what is typed (the command palette, stage 76). No tkinter; tested without a display.

Every entry carries its Turkish and its English name, so "yüzey", "surface" and "slab" find the same command whatever the language of
the program. Letters are compared without their marks and the Turkish i and ı as one ("yuzey", "YÜZEY", "ısıl", "isil"). Each typed
word has to be found: as a whole word, as its beginning, inside it, or with a letter wrong.
"""
from __future__ import annotations

import difflib
from dataclasses import dataclass, field

from core.voice.commands import fold

# other words people type, for the calculations (by their id) and for the commands (by their English name)
CALC_WORDS = {
    "sp": "single point scf energy tek nokta enerji statik static",
    "opt": "geometry optimization relax relaxation gevşetme geometri minimize ionic",
    "cell": "cell relaxation vc-relax hücre gevşetme variable cell stress gerilme",
    "hull": "convex hull ehull stability kararlılık formation energy oluşum enerjisi faz",
    "eos": "equation of state bulk modulus hacim modülü birch murnaghan hal denklemi volume",
    "elastic": "elastic constants cij stiffness young shear modulus elastik esneklik sertlik hardness vickers debye ses hızı sound velocity",
    "nve": "molecular dynamics moleküler dinamik md microcanonical",
    "nvt": "molecular dynamics moleküler dinamik md langevin bussi thermostat termostat",
    "npt": "molecular dynamics moleküler dinamik md barostat pressure basınç",
    "mc": "monte carlo metropolis",
    "gcmc": "grand canonical monte carlo isotherm izoterm adsorption gaz tutunma gas uptake mof",
    "ce": "cluster expansion icet küme açılımı alloy alaşım",
    "msd": "diffusion difüzyon mean square displacement iletkenlik kayma",
    "rdf": "radial distribution pair correlation g(r) radyal dağılım",
    "freq": "frequency vibration titreşim zpe sıfır nokta infrared normal mode",
    "phon": "phonon fonon dos band dispersion dispersiyon",
    "qha": "thermal expansion ısıl genleşme quasi harmonic gibbs grüneisen",
    "bte": "thermal conductivity ısıl iletkenlik kappa boltzmann phono3py",
    "ir": "infrared spectrum kızılötesi spektrum",
    "neb": "nudged elastic band barrier bariyer transition state geçiş durumu reaction path",
    "ts": "transition state geçiş durumu dimer saddle eyer",
    "ads": "adsorption adsorpsiyon binding bağlanma energy enerji surface yüzey",
    "surf": "surface energy yüzey enerjisi slab wulff",
    "vac": "vacancy boşluk formation energy",
    "defect": "point defect nokta kusuru interstitial arayer ara yer substitution",
    "mag": "magnetic moment manyetik moment magmom spin",
    "dip": "dipole charge dipol yük",
    "unc": "uncertainty belirsizlik committee komite error hata",
}
COMMAND_WORDS = {
    "Compute Setup": "setup kurulum hesap ayarları calculation settings hesap seç",
    "Run Job": "start calculate başlat hesapla",
    "Stop Job": "cancel abort iptal kes",
    "Run the queue": "queue kuyruk sıra",
    "Slab and Defect Builder": "surface yüzey vacancy boşluk interstitial arayer ara yer katman miller",
    "Interface Builder": "heterostructure film substrate alttaş altlık epitaxy",
    "Fill the Pores with Molecules": "mof water su co2 solvent çözücü",
    "Crystal Builder": "space group uzay grubu unit cell birim hücre",
    "Molecule Sketcher": "smiles draw çiz",
    "Find a Structure Online (COD)": "download indir database veritabanı cif",
    "Load Structure (CIF/XYZ/POSCAR)": "open file dosya aç import",
    "Compatibility Table": "matrix matris hangi model",
    "Model Catalogue": "mace sevennet orb mattersim chgnet model seç",
    "Model Weights (Offline Use)": "download indir internet",
    "Batch Screening": "high throughput many structures çok yapı",
    "Kinetic Monte Carlo (NEB barriers)": "kmc diffusion difüzyon",
    "Powder XRD": "x-ray diffraction kırınım pattern desen",
    "Pore Analysis (MOF)": "pld lcd surface area yüzey alanı gözenek",
    "Competing Phases (Materials Project)": "hull mp api",
    "Structure and Trajectory Analysis": "point defect kusur interstitial arayer ara yer bond bağ coordination koordinasyon hydrogen md",
    "Geometry Comparison Report": "rmsd",
    "Compare Models with a Reference": "vasp dft reference referans rmsd",
    "Voice Commands": "speech konuşma ses microphone mikrofon",
    "Claude Desktop Link": "mcp ai yapay zeka",
    "AI Settings": "claude ollama key anahtar yapay zeka",
    "Simulation & Workspace Settings": "preferences options tercihler language dil theme tema",
    "Keyboard Shortcuts": "keys tuşlar kısayollar",
    "Full Screen": "f11 maximize",
    "Print Report": "pdf latex rapor",
    "About MLIP Workbench": "version sürüm licence cite atıf doi",
    "Path to a Paper": "article makale publication yayın",
    "Undo": "ctrl z",
    "Larger": "font yazı büyüt zoom", "Smaller": "font yazı küçült zoom", "Normal Size": "font yazı zoom",
    "Dark": "night gece mode modu black", "Light": "day gündüz mode modu white", "Türkçe": "turkish", "English": "ingilizce",
}

# a word that means one thing here, though others have it in their name ("kurulum" is Compute Setup, not the installation guide)
MEANS = {"kurulum": "Compute Setup", "setup": "Compute Setup", "gevşetme": "opt", "relax": "opt", "yüzey": "Slab and Defect Builder", "surface": "Slab and Defect Builder",
         "md": "nvt", "kuyruk": "Run the queue", "queue": "Run the queue", "run": "Run Job", "stop": "Stop Job"}


@dataclass
class Entry:
    key: str                                  # its name in the list of what was used last
    kind: str                                 # command | calc | project | structure
    names: tuple[str, str]                    # Turkish, English
    path: tuple[str, str] = ("", "")          # where it stands in the menus, Turkish and English
    accel: str = ""
    words: str = ""
    run: object = None
    why_not: str = ""                         # the reason it cannot run now
    icon: str = ""
    _index: list = field(default_factory=list, repr=False)

    def index(self) -> list[tuple[str, int]]:
        """(word, weight): the names count most, then the other words, then the menu."""
        if not self._index:
            for text, weight in ((" ".join(self.names), 6), (self.key.split(":", 1)[-1] if self.kind == "calc" else "", 8),
                                 (self.words, 4), *((p.rpartition(" › ")[2], 5 if " › " in p else 2) for p in self.path), *((p.rpartition(" › ")[0], 2) for p in self.path)):
                self._index += [(w, weight) for w in fold(text).split()]
        return self._index


_MEANS = {fold(k): v for k, v in MEANS.items()}


def score(query: str, e: Entry) -> float:
    """0: not found; the higher, the nearer."""
    said = fold(query).split()
    if not said:
        return 1.0
    total = 0.0
    for q in said:
        best = 0.0
        for w, weight in e.index():
            if w == q:
                s = 4.0
            elif w.startswith(q):
                s = 2.6 + len(q) / len(w)
            elif len(q) >= 3 and q in w:
                s = 1.5
            elif len(q) >= 4 and difflib.SequenceMatcher(None, q, w[:len(q) + 1]).ratio() >= 0.8:
                s = 1.0
            else:
                continue
            best = max(best, s * weight)
        if not best:
            return 0.0
        total += best
    whole = " ".join(said)
    if _MEANS.get(whole) in (e.names[1], e.key.removeprefix("calc:")):
        total += 60
    for name in map(fold, e.names):
        if name == whole:
            total += 40
        elif name.startswith(whole):
            total += 12
        elif whole in name:
            total += 5
    return total / len(said)


def find(query: str, entries: list[Entry], used: list[str] = ()) -> list[Entry]:
    """The entries that fit, the nearest first; with nothing typed all of them, what was used last first."""
    rank = {k: i for i, k in enumerate(used)}
    if not fold(query):
        first = sorted((e for e in entries if e.key in rank), key=lambda e: rank[e.key])
        return first + [e for e in entries if e.key not in rank]
    hits = [(near + (0.5 if e.key in rank else 0) - (0.4 if e.why_not else 0), -i, e) for i, e in enumerate(entries) if (near := score(query, e))]
    return [e for _s, _i, e in sorted(hits, key=lambda h: h[:2], reverse=True)]
