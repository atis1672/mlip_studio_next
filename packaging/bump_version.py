"""Prepare a release: one command writes the new version everywhere it must agree (plan stage 9).

    python packaging/bump_version.py 2.2.0            (date = today)
    python packaging/bump_version.py 2.2.0 --date 2027-01-05
    python packaging/bump_version.py 2.2.0 --check    (only report what would change)

It changes core/version.py (__version__, RELEASE_DATE), CITATION.cff (version, date-released), the citation in
README.md (version and year), CHANGELOG.md (the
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


def _read(p: Path) -> tuple[str, bytes, str]:
    """Text with "\\n" line ends, plus the byte-order mark and the line end the file had.

    A Windows checkout (git core.autocrlf=true) gives CRLF files; they are written back with CRLF, a LF file stays LF,
    so the tool never changes line endings or the byte-order mark of a file it edits."""
    raw = p.read_bytes()
    bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
    nl = "\r\n" if b"\r\n" in raw else "\n"
    return raw[len(bom):].decode("utf-8").replace("\r\n", "\n"), bom, nl


def bump(root: Path, version: str, date: str, check: bool = False) -> list[str]:
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit(f"version must look like 2.2.0, not {version!r}")
    changes: list[tuple[Path, str, str]] = []
    fmt: dict[Path, tuple[bytes, str]] = {}

    def read(path: Path) -> str:
        text, bom, nl = _read(path)
        fmt[path] = (bom, nl)
        return text

    p = root / "core" / "version.py"
    s = read(p)
    old = re.search(r'__version__ = "([^"]+)"', s).group(1)
    from_parts = tuple(int(x) for x in old.split("."))
    if tuple(int(x) for x in version.split(".")) <= from_parts:
        raise SystemExit(f"{version} is not newer than the current version {old}")
    n = re.sub(r'__version__ = "[^"]+"', f'__version__ = "{version}"', s, count=1)
    n = re.sub(r'RELEASE_DATE = "[^"]+"', f'RELEASE_DATE = "{date}"', n, count=1)
    changes.append((p, s, n))

    p = root / "CITATION.cff"
    s = read(p)
    n = re.sub(r'(?m)^version: "[^"]+"', f'version: "{version}"', s, count=1)
    n = re.sub(r'(?m)^date-released: "[^"]+"', f'date-released: "{date}"', n, count=1)
    changes.append((p, s, n))

    p = root / "CHANGELOG.md"
    s = read(p)
    if UNRELEASED not in s:
        raise SystemExit("CHANGELOG.md has no 'Unreleased' heading")
    if f"## {version} " in s or s.rstrip().endswith(f"## {version}"):
        raise SystemExit(f"CHANGELOG.md already has a {version} section")
    n = s.replace(UNRELEASED, f"{UNRELEASED}\n\n## {version} ({date})", 1)
    changes.append((p, s, n))

    p = root / "README.md"
    s = read(p)
    n = re.sub(r"\(version [0-9][^)]*\)", f"(version {version})", s, count=1)
    n = re.sub(r"version = \{[^}]+\}", f"version = {{{version}}}", n, count=1)
    n = re.sub(r"(Onen, S\., Genc, E\. \()\d{4}(\))", rf"\g<1>{date[:4]}\g<2>", n, count=1)                 # the year of the release, as in
    n = re.sub(r"(year\s*= \{)\d{4}(\})", rf"\g<1>{date[:4]}\g<2>", n, count=1)                              # core/version.py and CITATION.cff
    n = re.sub(r"(@software\{onen_genc_mlip_studio_)\d{4}", rf"\g<1>{date[:4]}", n, count=1)
    changes.append((p, s, n))

    p = root / "packaging" / "windows" / "MLIPStudioNext.iss"
    s = read(p)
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
        # same byte-order mark and line ends as the file had (written as bytes: no text-mode newline translation)
        bom, nl = fmt[path]
        path.write_bytes(bom + new_text.replace("\n", nl).encode("utf-8"))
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
