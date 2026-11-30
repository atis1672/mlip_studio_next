import datetime
import re

def format_timestamped_line(text: str, now: datetime.datetime | None = None) -> str:
    msg = str(text)
    if not msg.strip():
        return msg
    if re.match(r"^\[\d{2}:\d{2}:\d{2}\]", msg.lstrip()):
        return msg
    ts = (now or datetime.datetime.now()).strftime("%H:%M:%S")
    return f"[{ts}] {msg}"

def format_run_summary(
    task: str,
    energy_ev: float | None = None,
    max_force_eva: float | None = None,
    steps: int | None = None,
    extra: str | None = None,
) -> str:
    parts = [f"Task: {task}"]
    if energy_ev is not None:
        parts.append(f"Energy: {energy_ev:.5f} eV")
    if max_force_eva is not None:
        parts.append(f"Max Force: {max_force_eva:.4f} eV/A")
    if steps is not None:
        parts.append(f"Steps: {steps}")
    if extra:
        parts.append(extra)
    return " | ".join(parts)
