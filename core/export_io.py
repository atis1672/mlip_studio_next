from pathlib import Path

def write_text_report(target_path: str | Path, content: str) -> Path:
    out = Path(target_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(str(content), encoding="utf-8")
    return out
