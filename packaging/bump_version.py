"""Prepare a release: one command writes the new version everywhere it must agree (plan stage 9).

    python packaging/bump_version.py 2.2.0            (date = today)
    python packaging/bump_version.py 2.2.0 --date 2027-01-05
    python packaging/bump_version.py 2.2.0 --check    (only report what would change)

It changes core/version.py (__version__, RELEASE_DATE), CITATION.cff (version, date-released), the citation in
README.md, CHANGELOG.md (the
"Unreleased" entries become the "## 2.2.0 (date)" section, an empty "Unreleased" heading stays on top) and the
installer script's default version. RELEASE_NOTES.md is written by hand: the script stops if it does not name the new
version. It then prints the git commands: pushing the tag v2.2.0 makes GitHub Actions build and test the installer and
publish the release, and the copies of the program are offered the update from then on.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNRELEASED = "## Yayınlanmamış / Unreleased"


def bump(root: Path, version: str, date: str, check: bool = False) -> list[str]:
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit(f"version must look like 2.2.0, not {version!r}")
    changes: list[tuple[Path, str, str]] = []

    p = root / "core" / "version.py"
    s = p.read_text(encoding="utf-8")
    old = re.search(r'__version__ = "([^"]+)"', s).group(1)
    from_parts = tuple(int(x) for x in old.split("."))
    if tuple(int(x) for x in version.split(".")) <= from_parts:
        raise SystemExit(f"{version} is not newer than the current version {old}")
    n = re.sub(r'__version__ = "[^"]+"', f'__version__ = "{version}"', s, count=1)
    n = re.sub(r'RELEASE_DATE = "[^"]+"', f'RELEASE_DATE = "{date}"', n, count=1)
    changes.append((p, s, n))

    p = root / "CITATION.cff"
    s = p.read_text(encoding="utf-8-sig")
    n = re.sub(r'(?m)^version: "[^"]+"', f'version: "{version}"', s, count=1)
    n = re.sub(r'(?m)^date-released: "[^"]+"', f'date-released: "{date}"', n, count=1)
    changes.append((p, s, n))

    p = root / "CHANGELOG.md"
    s = p.read_text(encoding="utf-8-sig")
    if UNRELEASED not in s:
        raise SystemExit("CHANGELOG.md has no 'Unreleased' heading")
    if f"## {version} " in s or s.rstrip().endswith(f"## {version}"):
        raise SystemExit(f"CHANGELOG.md already has a {version} section")
    n = s.replace(UNRELEASED, f"{UNRELEASED}\n\n## {version} ({date})", 1)
    changes.append((p, s, n))

    p = root / "README.md"
    s = p.read_text(encoding="utf-8-sig")
    n = re.sub(r"\(version [0-9][^)]*\)", f"(version {version})", s, count=1)
    n = re.sub(r"version = \{[^}]+\}", f"version = {{{version}}}", n, count=1)
    changes.append((p, s, n))

    p = root / "packaging" / "windows" / "MLIPStudioNext.iss"
    raw = p.read_bytes()
    s = raw.decode("utf-8-sig")
    n = re.sub(r'(#define MyAppVersion ")[^"]+(")', rf'\g<1>{version}\g<2>', s, count=1)
    changes.append((p, s, n))

    notes = (root / "RELEASE_NOTES.md").read_text(encoding="utf-8-sig")
    first = notes.splitlines()[0] if notes.strip() else ""
    problems = [] if f"v{version}" in first else [
        f"RELEASE_NOTES.md: its first line must name v{version} (the notes shown in GitHub and in the program's update window)"]
    report = [f"{c[0].relative_to(root)}: {'changes' if c[1] != c[2] else 'no change'}" for c in changes] + problems
    if check or problems:
        return report
    for path, old_text, new_text in changes:
        # keep a byte-order mark where the file had one (CITATION.cff and the Inno Setup script carry one)
        bom = b"\xef\xbb\xbf" if path.read_bytes().startswith(b"\xef\xbb\xbf") else b""
        path.write_bytes(bom + new_text.encode("utf-8"))
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version")
    ap.add_argument("--date", default=_dt.date.today().isoformat())
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    report = bump(ROOT, a.version, a.date, a.check)
    for line in report:
        print(line)
    if any(line.startswith("RELEASE_NOTES.md") for line in report):
        print("\nWrite RELEASE_NOTES.md for this version first (TR and EN), then run this again.")
        return 1
    if not a.check:
        print(f"\nNext: python tests/test_release.py, then\n  git commit -am \"Release {a.version}\"\n  git tag v{a.version}\n  git push && git push origin v{a.version}\n"
              "GitHub Actions builds and tests the installer and publishes the release; copies of the program then offer the update.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
