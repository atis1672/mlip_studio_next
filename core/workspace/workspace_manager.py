from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


def _user_name() -> str:
    try:
        import getpass
        return getpass.getuser() or "user"
    except Exception:
        return "user"


@dataclass
class WorkspaceContext:
    """Supports both local single-user and collaborative multi-user research modes."""

    mode: str = "single_user"  # "single_user" | "multi_user"
    active_user: str = field(default_factory=lambda: _user_name())
    team_members: list[str] = field(default_factory=lambda: [_user_name()])
    activity_log: list[dict[str, Any]] = field(default_factory=list)

    def set_mode(self, mode: str, active_user: str | None = None) -> str:
        if mode not in ("single_user", "multi_user"):
            raise ValueError(f"Unsupported workspace mode: {mode}")
        self.mode = mode
        if active_user:
            self.active_user = active_user
            if active_user not in self.team_members:
                self.team_members.append(active_user)
        return self.mode

    def record_action(self, action: str, target: str, assignee: str | None = None) -> dict[str, Any]:
        entry = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "mode": self.mode,
            "actor": self.active_user,
            "assignee": assignee or self.active_user,
            "action": action,
            "target": target,
        }
        self.activity_log.append(entry)
        return entry
