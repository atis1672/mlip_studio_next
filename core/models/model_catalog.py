from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class ModelEntry:
    model_id: str
    family: str
    license_name: str
    commercial_allowed: bool
    source_url: str
    sha256: str = ""
    local_dir: Path = Path.home() / ".mace_studio" / "models"


DEFAULT_MODEL_CATALOG: dict[str, ModelEntry] = {
    "mace_mp_0": ModelEntry(
        model_id="mace_mp_0",
        family="MACE",
        license_name="MIT",
        commercial_allowed=True,
        source_url="https://github.com/ACEsuit/mace-foundations/releases",
    ),
    "sevennet_0": ModelEntry(
        model_id="sevennet_0",
        family="SevenNet",
        license_name="Apache-2.0",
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
        license_name="BSD-3-Clause / Modified MIT",
        commercial_allowed=True,
        source_url="https://github.com/CederGroupHub/chgnet",
    ),
}


class ModelLicenseHub:
    """Manages official model metadata, license acknowledgements, and local paths."""

    def __init__(self, catalog: dict[str, ModelEntry] | None = None) -> None:
        self.catalog = dict(catalog or DEFAULT_MODEL_CATALOG)
        self._accepted_licenses: set[str] = set()

    def accept_license(self, model_id: str) -> bool:
        if model_id not in self.catalog:
            return False
        self._accepted_licenses.add(model_id)
        return True

    def can_download(self, model_id: str) -> tuple[bool, str]:
        entry = self.catalog.get(model_id)
        if entry is None:
            return False, "Model not found in catalog"
        if model_id not in self._accepted_licenses:
            return False, f"License acknowledgement required ({entry.license_name})"
        return True, f"Ready to fetch from {entry.source_url}"
