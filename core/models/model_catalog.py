"""Model metadata and licence handling.

Licences differ between checkpoints of the same family (for example most
MACE-MP checkpoints are MIT, but MACE-OMAT-0, MACE-MATPES, MACE-OFF23 and
MACE-POLAR are released under the Academic Software Licence, which forbids
commercial use). The licence is therefore resolved per *variant*.

Sources (checked December 2026):
- MACE code and model table: https://github.com/ACEsuit/mace , https://github.com/ACEsuit/mace-foundations
- ASL text: https://github.com/gabor1/ASL
- SevenNet: https://github.com/MDIL-SNU/SevenNet (MIT)
- ORB: https://github.com/orbital-materials/orb-models (Apache-2.0)
- MatterSim: https://github.com/microsoft/mattersim (MIT)
- CHGNet: https://github.com/CederGroupHub/chgnet (BSD-3-Clause, LBNL variant)
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class LicenseInfo:
    key: str
    name: str
    commercial_allowed: bool
    url: str
    summary_tr: str
    summary_en: str

    @property
    def requires_acceptance(self) -> bool:
        """Licences with use restrictions need the user's explicit acceptance."""
        return not self.commercial_allowed


LICENSES: dict[str, LicenseInfo] = {
    "MIT": LicenseInfo(
        "MIT", "MIT", True, "https://opensource.org/license/mit",
        "Serbest lisans: akademik ve ticari kullanıma açıktır.",
        "Permissive licence: academic and commercial use allowed.",
    ),
    "Apache-2.0": LicenseInfo(
        "Apache-2.0", "Apache-2.0", True, "https://www.apache.org/licenses/LICENSE-2.0",
        "Serbest lisans: akademik ve ticari kullanıma açıktır.",
        "Permissive licence: academic and commercial use allowed.",
    ),
    "BSD-3-Clause-LBNL": LicenseInfo(
        "BSD-3-Clause-LBNL", "BSD-3-Clause (LBNL Modified BSD)", True, "https://github.com/CederGroupHub/chgnet/blob/main/LICENSE",
        "Serbest lisans (BSD-3, LBNL değişikliğiyle): akademik ve ticari kullanıma açıktır.",
        "Permissive licence (BSD-3, LBNL variant): academic and commercial use allowed.",
    ),
    "ASL": LicenseInfo(
        "ASL", "Academic Software Licence (ASL)", False, "https://github.com/gabor1/ASL",
        "YALNIZCA AKADEMİK VE TİCARİ OLMAYAN KULLANIM. Üniversite, kâr amacı gütmeyen kuruluş veya kamu "
        "kurumunda yapılan ve satılacak bir ürüne, ticari bir ürün/hizmetin geliştirilmesine ya da ücretli "
        "hizmete yönelik olmayan araştırmalarla sınırlıdır.",
        "ACADEMIC NON-COMMERCIAL USE ONLY: research at an educational, non-profit or governmental "
        "institution that is not aimed at products for sale, improving a commercial product or service, "
        "or paid services.",
    ),
}

# Per-family default licence, then per-variant overrides.
FAMILY_LICENSE: dict[str, str] = {
    "MACE_MP": "MIT",
    "MACE_OFF23": "ASL",
    "MACE_POLAR": "ASL",
    "SevenNet": "MIT",
    "ORB_v2": "Apache-2.0",
    "MatterSim": "MIT",
    "CHGNet": "BSD-3-Clause-LBNL",
}

VARIANT_LICENSE: dict[tuple[str, str], str] = {
    ("MACE_MP", "small-omat-0"): "ASL",
    ("MACE_MP", "medium-omat-0"): "ASL",
    ("MACE_MP", "mace-matpes-pbe-0"): "ASL",
    ("MACE_MP", "mace-matpes-r2scan-0"): "ASL",
}

# Training data per variant, shown in the model inspector.
VARIANT_DATASET: dict[tuple[str, str], str] = {
    ("MACE_MP", "small"): "MPtrj (MACE-MP-0)",
    ("MACE_MP", "medium"): "MPtrj (MACE-MP-0)",
    ("MACE_MP", "large"): "MPtrj (MACE-MP-0)",
    ("MACE_MP", "medium-0b2"): "MPtrj (MACE-MP-0b2)",
    ("MACE_MP", "medium-0b3"): "MPtrj (MACE-MP-0b3)",
    ("MACE_MP", "medium-mpa-0"): "MPtrj + sAlex (MACE-MPA-0)",
    ("MACE_MP", "medium-omat-0"): "OMat24 (MACE-OMAT-0)",
    ("MACE_MP", "mace-matpes-r2scan-0"): "MATPES-r2SCAN (MACE-MATPES-r2SCAN-0)",
    ("MACE_OFF23", "small"): "SPICE v1 (MACE-OFF23)",
    ("MACE_OFF23", "medium"): "SPICE v1 (MACE-OFF23)",
    ("MACE_OFF23", "large"): "SPICE v1 (MACE-OFF23)",
    ("SevenNet", "7net-0"): "MPtrj (SevenNet-0)",
    ("SevenNet", "7net-mf-ompa"): "MPtrj + sAlex + OMat24 (SevenNet-MF-ompa)",
    ("SevenNet", "7net-mf-ompa:mpa"): "SevenNet-MF-ompa, MPtrj + sAlex fidelity",
    ("SevenNet", "7net-mf-ompa:omat24"): "SevenNet-MF-ompa, OMat24 fidelity",
    ("ORB_v2", "orb-v2"): "MPtrj + Alexandria (Orb-v2)",
    ("MatterSim", "MatterSim-v1.0.0-1M"): "MatterSim (1M parameters)",
    ("MatterSim", "MatterSim-v1.0.0-5M"): "MatterSim (5M parameters)",
    ("CHGNet", "0.3.0"): "MPtrj (CHGNet 0.3.0)",
    ("CHGNet", "r2scan"): "MP-r2SCAN, transfer learning (CHGNet r2scan)",
    ("CHGNet", "0.2.0"): "MPtrj (CHGNet 0.2.0, legacy)",
}


LICENSES["Custom"] = LicenseInfo(
    "Custom", "Custom model", True, "",
    "Kendi modeliniz: lisans, eğitimde kullandığınız temel modele ve verilere bağlıdır.",
    "Your own model: the licence depends on the base model and data used in training.",
)
FAMILY_LICENSE.update({"MACE_OMOL": "ASL", "MACE_MDP": "ASL", "MACE_ANICC": "MIT", "ORB": "Apache-2.0", "Custom": "Custom"})


def variant_license(family: str, variant: str | None = None) -> LicenseInfo:
    """Licence of one checkpoint. The full model registry is the first source."""
    from core.models.model_registry import find_model  # noqa: PLC0415

    entry = find_model(family, variant or "")
    if entry is not None and entry.license in LICENSES:
        return LICENSES[entry.license]
    key = VARIANT_LICENSE.get((family, variant or ""), FAMILY_LICENSE.get(family, "MIT"))
    return LICENSES[key]


def variant_dataset(family: str, variant: str | None = None) -> str:
    known = VARIANT_DATASET.get((family, variant or ""))
    if known:
        return known
    from core.models.model_registry import find_model  # noqa: PLC0415

    entry = find_model(family, variant or "")
    return f"{entry.dataset} ({entry.name})" if entry is not None else "-"


@dataclass
class ModelEntry:
    model_id: str
    family: str
    license_name: str
    commercial_allowed: bool
    source_url: str
    sha256: str = ""
    local_dir: Path = Path.home() / ".mlip_studio" / "models"


DEFAULT_MODEL_CATALOG: dict[str, ModelEntry] = {
    "mace_mp_0": ModelEntry(
        model_id="mace_mp_0",
        family="MACE",
        license_name="MIT (MACE-MP-0/0b/MPA-0); ASL for OMAT-0, MATPES, OFF23, POLAR",
        commercial_allowed=False,  # depends on the variant; see variant_license()
        source_url="https://github.com/ACEsuit/mace-foundations",
    ),
    "sevennet_0": ModelEntry(
        model_id="sevennet_0",
        family="SevenNet",
        license_name="MIT",
        commercial_allowed=True,
        source_url="https://github.com/MDIL-SNU/SevenNet",
    ),
    "orb_v2": ModelEntry(
        model_id="orb_v2",
        family="ORB",
        license_name="Apache-2.0",
        commercial_allowed=True,
        source_url="https://github.com/orbital-materials/orb-models",
    ),
    "mattersim_1": ModelEntry(
        model_id="mattersim_1",
        family="MatterSim",
        license_name="MIT",
        commercial_allowed=True,
        source_url="https://github.com/microsoft/mattersim",
    ),
    "chgnet_0_3": ModelEntry(
        model_id="chgnet_0_3",
        family="CHGNet",
        license_name="BSD-3-Clause (LBNL Modified BSD)",
        commercial_allowed=True,
        source_url="https://github.com/CederGroupHub/chgnet",
    ),
}


def _acceptance_file() -> Path:
    return Path.home() / ".mlip_studio" / "accepted_licenses.json"


class ModelLicenseHub:
    """Model metadata plus the user's explicit licence acceptances.

    Acceptances are only recorded through :meth:`accept_license`, which the UI
    calls after the user has read the licence and clicked to accept it. They are
    stored per licence (for example ``ASL``) in ``~/.mlip_studio``.
    """

    def __init__(self, catalog: dict[str, ModelEntry] | None = None, store: Path | None = None) -> None:
        self.catalog = dict(catalog or DEFAULT_MODEL_CATALOG)
        self._store = store or _acceptance_file()
        self._accepted_licenses: set[str] = self._load()

    def _load(self) -> set[str]:
        try:
            data = json.loads(self._store.read_text(encoding="utf-8"))
            return {str(x) for x in data.get("accepted", [])}
        except Exception:
            return set()

    def _save(self) -> None:
        try:
            self._store.parent.mkdir(parents=True, exist_ok=True)
            self._store.write_text(json.dumps({"accepted": sorted(self._accepted_licenses)}, indent=2), encoding="utf-8")
        except Exception:
            pass

    def is_accepted(self, license_key: str) -> bool:
        return license_key in self._accepted_licenses

    def accepted(self) -> set[str]:
        return set(self._accepted_licenses)

    def needs_acceptance(self, family: str, variant: str | None = None) -> bool:
        lic = variant_license(family, variant)
        return lic.requires_acceptance and not self.is_accepted(lic.key)

    def accept_license(self, license_key: str) -> bool:
        """Record that the user accepted ``license_key``. Call only from a user action."""
        if license_key not in LICENSES:
            return False
        self._accepted_licenses.add(license_key)
        self._save()
        return True

    def revoke_license(self, license_key: str) -> None:
        self._accepted_licenses.discard(license_key)
        self._save()

    def can_download(self, model_id: str) -> tuple[bool, str]:
        entry = self.catalog.get(model_id)
        if entry is None:
            return False, "Model not found in the catalogue"
        return True, f"{entry.license_name} | {entry.source_url}"
