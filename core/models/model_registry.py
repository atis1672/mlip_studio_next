"""Every pretrained model the installed packages can load, with what it can do.

Names were checked against the pinned package sources:
mace-torch 0.3.17 (foundations_models.py), sevenn 0.13.0 (util.pretrained_name_to_path),
orb-models 0.5.5 (pretrained.ORB_PRETRAINED_MODELS), mattersim 1.2.5, chgnet 0.4.2.

``family`` is what the calculation worker dispatches on, ``variant`` is passed to
the package loader, ``group`` is the family shown in the interface.
"""
from __future__ import annotations

from dataclasses import dataclass, field

GROUPS = ("mace", "sevenn", "orb", "mattersim", "chgnet", "custom")
GROUP_LABELS = {
    "mace": "MACE",
    "sevenn": "SevenNet",
    "orb": "ORB",
    "mattersim": "MatterSim",
    "chgnet": "CHGNet",
    "custom": "Custom model",
}
GROUP_PACKAGES = {
    "mace": "mace-torch 0.3.17",
    "sevenn": "sevenn 0.13.0",
    "orb": "orb-models 0.5.5",
    "mattersim": "mattersim 1.2.5",
    "chgnet": "chgnet 0.4.2",
    "custom": ".model / .pth",
}
GROUP_TO_ENV = {"mace": "mace", "sevenn": "sevenn", "orb": "orb", "mattersim": "mattersim", "chgnet": "chgnet"}

# Worker family -> environment. Old family names stay valid for saved jobs.
FAMILY_TO_ENV = {
    "MACE_MP": "mace", "MACE_OFF23": "mace", "MACE_POLAR": "mace", "MACE_OMOL": "mace",
    "MACE_MDP": "mace", "MACE_ANICC": "mace",
    "SevenNet": "sevenn",
    "ORB": "orb", "ORB_v2": "orb",
    "MatterSim": "mattersim",
    "CHGNet": "chgnet",
}

# Custom model files: which loader and environment to use.
CUSTOM_TYPES = {
    "mace": ("MACE (.model)", "mace"),
    "sevenn": ("SevenNet (.pth)", "sevenn"),
    "mattersim": ("MatterSim (.pth)", "mattersim"),
    "chgnet": ("CHGNet (.pth)", "chgnet"),
}

OMNI_MODALS = (
    "mpa", "omat24", "matpes_pbe", "matpes_r2scan", "mp_r2scan", "oc20", "oc22", "odac23",
    "omol25_low", "omol25_high", "spice", "qcml", "pet_mad",
)
MH_HEADS = ("omat_pbe", "matpes_r2scan", "omol", "oc20")


@dataclass(frozen=True)
class ModelEntry:
    key: str
    group: str
    family: str
    variant: str
    name: str
    dataset: str
    level: str
    scope_tr: str
    scope_en: str
    license: str  # MIT | ASL | Apache-2.0 | BSD-3-Clause-LBNL | Custom
    molecular: bool = False
    direct: bool = False  # forces predicted directly, not as -dE/dx
    energy: bool = True  # False: dipole/polarizability-only model
    stress: bool = True
    head: bool = False
    modals: tuple[str, ...] = ()
    charge_spin: bool = False
    dipole: bool = False
    fukui: bool = False
    polarizability: bool = False
    magmom: bool = False
    confidence: bool = False
    committee: bool = False
    d3: str = "none"  # none | optional | builtin
    custom: bool = False
    notes_tr: str = ""
    notes_en: str = ""
    extra: dict = field(default_factory=dict, compare=False, hash=False)

    @property
    def env(self) -> str:
        return GROUP_TO_ENV.get(self.group, FAMILY_TO_ENV.get(self.family, "mace"))

    @property
    def conservative(self) -> bool:
        return not self.direct

    def scope(self, lang: str = "tr") -> str:
        return self.scope_tr if lang == "tr" else self.scope_en


_INORG_TR, _INORG_EN = "İnorganik malzemeler, 89 element", "Inorganic materials, 89 elements"


def _mace_mp(variant: str, name: str, dataset: str, level: str = "PBE(+U)", lic: str = "MIT", **kw) -> ModelEntry:
    return ModelEntry(
        key=f"MACE_MP:{variant}", group="mace", family="MACE_MP", variant=variant, name=name,
        dataset=dataset, level=level, scope_tr=_INORG_TR, scope_en=_INORG_EN, license=lic,
        committee=True, d3="optional", **kw,
    )


def _orb(variant: str, dataset: str, direct: bool, omol: bool = False) -> ModelEntry:
    v3 = "-v3-" in variant
    d3 = "builtin" if "-d3-" in variant else "none"
    return ModelEntry(
        key=f"ORB:{variant}", group="orb", family="ORB", variant=variant, name=variant,
        dataset=dataset, level="ωB97M-V" if omol else ("PBE(+U)" + (" + D3" if d3 == "builtin" else "")),
        scope_tr="Moleküller" if omol else _INORG_TR, scope_en="Molecules" if omol else _INORG_EN,
        license="Apache-2.0", molecular=omol, direct=direct, stress=not omol, charge_spin=omol,
        confidence=v3, d3=d3,
    )


_SN = dict(group="sevenn", family="SevenNet", license="MIT")

MODELS: tuple[ModelEntry, ...] = (
    # --- MACE: Materials Project family -------------------------------------
    _mace_mp("small", "MACE-MP-0 small", "MPtrj"),
    _mace_mp("medium", "MACE-MP-0 medium", "MPtrj"),
    _mace_mp("large", "MACE-MP-0 large", "MPtrj"),
    _mace_mp("small-0b", "MACE-MP-0b small", "MPtrj"),
    _mace_mp("medium-0b", "MACE-MP-0b medium", "MPtrj"),
    _mace_mp("small-0b2", "MACE-MP-0b2 small", "MPtrj"),
    _mace_mp("medium-0b2", "MACE-MP-0b2 medium", "MPtrj"),
    _mace_mp("large-0b2", "MACE-MP-0b2 large", "MPtrj"),
    _mace_mp("medium-0b3", "MACE-MP-0b3 medium", "MPtrj"),
    _mace_mp("medium-mpa-0", "MACE-MPA-0 medium", "MPtrj + sAlex"),
    _mace_mp("small-omat-0", "MACE-OMAT-0 small", "OMat24", lic="ASL"),
    _mace_mp("medium-omat-0", "MACE-OMAT-0 medium", "OMat24", lic="ASL"),
    _mace_mp("mace-matpes-pbe-0", "MACE-MATPES-PBE-0", "MATPES-PBE", level="PBE (no U)", lic="ASL"),
    _mace_mp("mace-matpes-r2scan-0", "MACE-MATPES-r2SCAN-0", "MATPES-r2SCAN", level="r2SCAN", lic="ASL"),
    _mace_mp("mh-0", "MACE-MH-0", "OMat / OMol / OC20 / MATPES", level="multi-head", lic="ASL", head=True),
    _mace_mp("mh-1", "MACE-MH-1", "OMat / OMol / OC20 / MATPES", level="multi-head", lic="ASL", head=True),
    # --- MACE: molecular -----------------------------------------------------
    *(
        ModelEntry(
            key=f"MACE_OFF23:{v}", group="mace", family="MACE_OFF23", variant=v, name=f"MACE-OFF23 {v}",
            dataset="SPICE v1", level="ωB97M-D3(BJ)", scope_tr="Organik moleküller ve moleküler sıvılar (H C N O F P S Cl Br I)",
            scope_en="Organic molecules and molecular liquids (H C N O F P S Cl Br I)", license="ASL",
            molecular=True, committee=False,
        )
        for v in ("small", "medium", "large")
    ),
    *(
        ModelEntry(
            key=f"MACE_POLAR:{v}", group="mace", family="MACE_POLAR", variant=v,
            name=f"MACE-POLAR-1 {v[-1].upper()}", dataset="OMol25", level="ωB97M-V",
            scope_tr="Moleküler kimya, uzun menzilli elektrostatik", scope_en="Molecular chemistry, long-range electrostatics",
            license="ASL", molecular=True, stress=False, charge_spin=True, dipole=True, fukui=True,
        )
        for v in ("polar-1-s", "polar-1-m", "polar-1-l")
    ),
    ModelEntry(
        key="MACE_OMOL:extra_large", group="mace", family="MACE_OMOL", variant="extra_large",
        name="MACE-OMOL-0 extra-large", dataset="OMol25", level="ωB97M-V",
        scope_tr="Moleküller, geçiş metali kompleksleri, iyonlar", scope_en="Molecules, transition-metal complexes, ions",
        license="ASL", molecular=True, stress=False, charge_spin=True,
    ),
    ModelEntry(
        key="MACE_MDP:default", group="mace", family="MACE_MDP", variant="default", name="MACE-MDP",
        dataset="SPICE-α", level="ωB97M-D3(BJ)", scope_tr="Dipol ve polarizabilite (enerji ve kuvvet vermez)",
        scope_en="Dipole and polarizability (no energy or forces)", license="ASL", molecular=True,
        energy=False, stress=False, dipole=True, polarizability=True,
        notes_tr="Enerji ve kuvvet vermez; yalnızca dipol, yük ve polarizabilite hesaplar.",
        notes_en="Gives no energy or forces; computes dipole, charges and polarizability only.",
    ),
    ModelEntry(
        key="MACE_ANICC:default", group="mace", family="MACE_ANICC", variant="default", name="MACE-ANICC",
        dataset="ANI-1ccx", level="CCSD(T)", scope_tr="C, H, N, O molekülleri", scope_en="C, H, N, O molecules",
        license="MIT", molecular=True, stress=False,
        notes_tr="Lisans: paketin belgesinde MIT olarak geçiyor.", notes_en="Licence: listed as MIT in the package docstring.",
    ),
    # --- SevenNet --------------------------------------------------------------
    ModelEntry(key="SevenNet:7net-0", variant="7net-0", name="7net-0", dataset="MPtrj", level="PBE(+U)",
               scope_tr=_INORG_TR, scope_en=_INORG_EN, **_SN),
    ModelEntry(key="SevenNet:7net-0_22may2024", variant="7net-0_22may2024", name="7net-0 (22 May 2024)",
               dataset="MPtrj", level="PBE(+U)", scope_tr="İnorganik malzemeler (eski sürüm)",
               scope_en="Inorganic materials (older release)", **_SN),
    ModelEntry(key="SevenNet:7net-l3i5", variant="7net-l3i5", name="7net-l3i5", dataset="MPtrj", level="PBE(+U)",
               scope_tr="İnorganik malzemeler, daha yüksek dereceli", scope_en="Inorganic materials, higher order", **_SN),
    ModelEntry(key="SevenNet:7net-mf-0", variant="7net-mf-0", name="7net-mf-0", dataset="multi-fidelity",
               level="by fidelity", scope_tr="İnorganik malzemeler", scope_en="Inorganic materials",
               modals=("auto",), **_SN),
    ModelEntry(key="SevenNet:7net-mf-ompa", variant="7net-mf-ompa", name="7net-mf-ompa",
               dataset="MPtrj + sAlex / OMat24", level="by fidelity", scope_tr=_INORG_TR, scope_en=_INORG_EN,
               modals=("mpa", "omat24"), **_SN),
    ModelEntry(key="SevenNet:7net-omat", variant="7net-omat", name="7net-omat", dataset="OMat24", level="PBE(+U)",
               scope_tr=_INORG_TR, scope_en=_INORG_EN, **_SN),
    *(
        ModelEntry(key=f"SevenNet:{v}", variant=v, name=v, dataset="13 data sources", level="by fidelity",
                   scope_tr="Malzemeler, yüzeyler, MOF'lar, moleküller", scope_en="Materials, surfaces, MOFs, molecules",
                   modals=OMNI_MODALS, **_SN)
        for v in ("7net-omni", "7net-omni-i8", "7net-omni-i12")
    ),
    # --- ORB ---------------------------------------------------------------------
    _orb("orb-v3-conservative-inf-omat", "OMat24", direct=False),
    _orb("orb-v3-conservative-20-omat", "OMat24", direct=False),
    _orb("orb-v3-direct-inf-omat", "OMat24", direct=True),
    _orb("orb-v3-direct-20-omat", "OMat24", direct=True),
    _orb("orb-v3-conservative-inf-mpa", "MPtrj + Alexandria", direct=False),
    _orb("orb-v3-conservative-20-mpa", "MPtrj + Alexandria", direct=False),
    _orb("orb-v3-direct-inf-mpa", "MPtrj + Alexandria", direct=True),
    _orb("orb-v3-direct-20-mpa", "MPtrj + Alexandria", direct=True),
    _orb("orb-v3-conservative-omol", "OMol25", direct=False, omol=True),
    _orb("orb-v3-direct-omol", "OMol25", direct=True, omol=True),
    _orb("orb-v2", "MPtrj + Alexandria", direct=True),
    _orb("orb-mptraj-only-v2", "MPtrj", direct=True),
    _orb("orb-d3-v2", "MPtrj + Alexandria", direct=True),
    _orb("orb-d3-sm-v2", "MPtrj + Alexandria", direct=True),
    _orb("orb-d3-xs-v2", "MPtrj + Alexandria", direct=True),
    # --- MatterSim -----------------------------------------------------------------
    *(
        ModelEntry(key=f"MatterSim:{v}", group="mattersim", family="MatterSim", variant=v, name=v,
                   dataset="MatterSim training set", level="PBE(+U)",
                   scope_tr="Geniş sıcaklık ve basınç aralığı", scope_en="Wide temperature and pressure range",
                   license="MIT")
        for v in ("MatterSim-v1.0.0-1M", "MatterSim-v1.0.0-5M")
    ),
    # --- CHGNet ----------------------------------------------------------------------
    ModelEntry(key="CHGNet:0.3.0", group="chgnet", family="CHGNet", variant="0.3.0", name="CHGNet 0.3.0",
               dataset="MPtrj", level="PBE(+U)", scope_tr=_INORG_TR, scope_en=_INORG_EN,
               license="BSD-3-Clause-LBNL", magmom=True),
    ModelEntry(key="CHGNet:r2scan", group="chgnet", family="CHGNet", variant="r2scan", name="CHGNet r2scan",
               dataset="MP-r2SCAN", level="r2SCAN", scope_tr="İnorganik malzemeler", scope_en="Inorganic materials",
               license="BSD-3-Clause-LBNL", magmom=True),
    ModelEntry(key="CHGNet:0.2.0", group="chgnet", family="CHGNet", variant="0.2.0", name="CHGNet 0.2.0",
               dataset="MPtrj", level="PBE(+U)", scope_tr="İnorganik malzemeler (eski sürüm)",
               scope_en="Inorganic materials (older release)", license="BSD-3-Clause-LBNL", magmom=True),
    # --- Custom ------------------------------------------------------------------------
    ModelEntry(key="Custom:file", group="custom", family="Custom", variant="file", name="Custom model file",
               dataset="your DFT data", level="as trained", scope_tr="Eğitim verisine bağlı",
               scope_en="Depends on training data", license="Custom", custom=True),
)



def _d3_choice(m: ModelEntry) -> ModelEntry:
    """D3 can be added to every model trained on PBE(+U) data (stage 26b): MACE-MP did it before; SevenNet, ORB,
    MatterSim and CHGNet get the same torch-dftd D3 (PBE parameters), added on top of the model by the worker. Not for
    models whose training data already hold dispersion (ORB -d3-, the ωB97M-D3(BJ) / ωB97M-V molecular models), nor for
    r2SCAN models (the PBE D3 parameters do not fit them). A custom model file may: the user knows its functional."""
    from dataclasses import replace
    if m.d3 != "none" or m.molecular:
        return m
    lvl = m.level.lower()
    if m.family in ("SevenNet", "ORB", "MatterSim", "CHGNet") and (lvl.startswith("pbe") or lvl == "by fidelity"):
        return replace(m, d3="optional")
    if m.family == "Custom":
        return replace(m, d3="optional")
    return m


MODELS = tuple(_d3_choice(m) for m in MODELS)
_BY_KEY = {m.key: m for m in MODELS}

# Old (family, variant) pairs used by v1.2 job specs and the license tests.
_LEGACY = {
    ("ORB_v2", "orb-v2"): "ORB:orb-v2",
    ("SevenNet", "7net-mf-ompa:mpa"): "SevenNet:7net-mf-ompa",
    ("SevenNet", "7net-mf-ompa:omat24"): "SevenNet:7net-mf-ompa",
    ("CHGNet", ""): "CHGNet:0.3.0",
}


def get_model(key: str) -> ModelEntry | None:
    return _BY_KEY.get(key)


def models_in_group(group: str) -> list[ModelEntry]:
    return [m for m in MODELS if m.group == group]


def find_model(family: str, variant: str) -> ModelEntry | None:
    """Look a model up by worker family and variant (old names accepted)."""
    family = family or ""
    variant = variant or ""
    if (family, variant) in _LEGACY:
        return _BY_KEY.get(_LEGACY[(family, variant)])
    if family == "ORB_v2":
        family = "ORB"
    base_variant = variant.split(":", 1)[0] if family == "SevenNet" else variant
    for m in MODELS:
        if m.family == family and m.variant == base_variant:
            return m
    return None


def dispersion_in_data(entry: ModelEntry | None, opts: dict | None = None) -> bool:
    """True when the training data of the model (or of the chosen modal or head) already hold dispersion: D3 is then not missing
    and must not be added. The same rule as data_dispersion() of the worker, which cannot import this module."""
    if entry is None:
        return False
    opts = opts or {}
    if entry.d3 == "builtin" or entry.family in ("MACE_OFF23", "MACE_POLAR", "MACE_OMOL") or (entry.family == "ORB" and "omol" in entry.variant):
        return True
    if entry.head and str(opts.get("head") or "") == "omol":
        return True
    return bool(entry.modals) and str(opts.get("modal") or "") in ("odac23", "omol25_low", "omol25_high", "spice")


def env_for(entry: ModelEntry, custom_type: str = "mace") -> str:
    if entry.custom:
        return CUSTOM_TYPES.get(custom_type, CUSTOM_TYPES["mace"])[1]
    return entry.env


def committee_variants(variant: str) -> list[str]:
    """Three MACE-MP checkpoints of the same generation for a committee."""
    if variant.endswith("-0b2"):
        return ["small-0b2", "medium-0b2", "large-0b2"]
    if variant.endswith("-0b"):
        return ["small-0b", "medium-0b", "medium"]
    if "omat" in variant:
        return ["small-omat-0", "medium-omat-0", "medium-mpa-0"]
    return ["small", "medium", "large"]


def spread_members(entry: ModelEntry | None, accepted: tuple[str, ...] | set[str] = (), limit: int = 2) -> list[str]:
    """Other variants of the same family for error bars (plan stage 30): same environment, same training level
    (PBE(+U) with PBE(+U), molecular with molecular), no multi-fidelity models, no built-in D3, and only licences that
    need no acceptance, are the model's own, or were accepted. MACE-MP prefers its committee checkpoints."""
    if entry is None or entry.custom or not entry.energy:
        return []
    from core.models.model_catalog import LICENSES  # noqa: PLC0415

    def ok(m: ModelEntry) -> bool:
        lic = LICENSES.get(m.license)
        return (m.key != entry.key and m.family == entry.family and m.env == entry.env and m.energy
                and m.molecular == entry.molecular and m.level == entry.level and not m.modals and m.d3 != "builtin"
                and (lic is None or not lic.requires_acceptance or m.license == entry.license or m.license in accepted))

    pool = [m for m in MODELS if ok(m)]
    order = committee_variants(entry.variant) if entry.family == "MACE_MP" else []
    pool.sort(key=lambda m: (order.index(m.variant) if m.variant in order else len(order), MODELS.index(m)))
    return [m.variant for m in pool[:limit]]
