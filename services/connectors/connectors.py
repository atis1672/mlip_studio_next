from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class ConnectorConfig:
    connector_type: str  # "obsidian" | "cloud" | "remote_ai"
    target: str
    enabled: bool = False


class ConnectorHub:
    """Opt-in external connectors (Obsidian vault, cloud drive, remote endpoints)."""

    DEFAULT_OBSIDIAN_VAULT = Path(r"G:\Drive'?m\Beyin\01 - Projeler (Projects)")

    def __init__(self) -> None:
        self.connectors: dict[str, ConnectorConfig] = {
            "obsidian": ConnectorConfig("obsidian", str(self.DEFAULT_OBSIDIAN_VAULT), enabled=False),
            "cloud": ConnectorConfig("cloud", "", enabled=False),
            "remote_ai": ConnectorConfig("remote_ai", "http://localhost:11434", enabled=False),
        }

    def configure(self, connector_type: str, target: str, enabled: bool = True) -> ConnectorConfig:
        cfg = ConnectorConfig(connector_type=connector_type, target=target, enabled=enabled)
        self.connectors[connector_type] = cfg
        return cfg

    def sync_obsidian_note(self, project_name: str, markdown_body: str, vault_dir: str | None = None) -> dict[str, Any]:
        cfg = self.connectors["obsidian"]
        target_root = Path(vault_dir or cfg.target or self.DEFAULT_OBSIDIAN_VAULT)
        if not cfg.enabled and vault_dir is None:
            return {"synced": False, "reason": "Obsidian connector is disabled"}
        target_root.mkdir(parents=True, exist_ok=True)
        safe_name = "".join(c if c.isalnum() or c in (" ", "_", "-") else "_" for c in project_name).strip() or "Project"
        out_file = target_root / f"{safe_name}_WORKBENCH_NOTE.md"
        out_file.write_text(markdown_body, encoding="utf-8")
        return {"synced": True, "path": str(out_file)}
