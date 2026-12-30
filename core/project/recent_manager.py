from __future__ import annotations

import json
from pathlib import Path


class RecentManager:
    """Persists recent projects, structures (up to 10), models, and jobs."""

    def __init__(self, state_dir: Path) -> None:
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.state_file = self.state_dir / "recent_state.json"
        self.data = self._load()

    def _load(self) -> dict[str, list[dict]]:
        if self.state_file.exists():
            try:
                loaded = json.loads(self.state_file.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    return {
                        "projects": list(loaded.get("projects", [])),
                        "structures": list(loaded.get("structures", [])),
                        "models": list(loaded.get("models", [])),
                        "jobs": list(loaded.get("jobs", [])),
                        "commands": list(loaded.get("commands", [])),      # the command palette: what was used last
                    }
            except Exception:
                pass
        return {"projects": [], "structures": [], "models": [], "jobs": []}

    def save(self) -> None:
        self.state_file.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")

    def add_item(self, category: str, item: dict, limit: int = 10) -> list[dict]:
        bucket = self.data.setdefault(category, [])
        key = item.get("path") or item.get("id") or item.get("name")
        bucket = [x for x in bucket if (x.get("path") or x.get("id") or x.get("name")) != key]
        bucket.insert(0, item)
        self.data[category] = bucket[:limit]
        self.save()
        return self.data[category]
