"""Single source of truth for the application version and project links.

Bump ``__version__`` here when you cut a release; CITATION.cff, CHANGELOG.md and
the Git tag (``v<version>``) must carry the same number.
"""
from __future__ import annotations

__version__ = "2.1.0"
RELEASE_DATE = "2026-12-12"

APP_NAME = "MLIP Active Learning Studio"
APP_SUBTITLE = "Materials AI Workbench"
AUTHORS = "Serdar Önen, Emre Genç"
LICENSE_NAME = "MIT License"

REPO_OWNER = "atis1672"
REPO_NAME = "mlip_studio_next"
REPO_URL = f"https://github.com/{REPO_OWNER}/{REPO_NAME}"
RELEASES_URL = f"{REPO_URL}/releases"
ISSUES_URL = f"{REPO_URL}/issues"
LATEST_RELEASE_API = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/releases/latest"

CITATION_TEXT = (
    f"Önen, S., Genç, E. ({RELEASE_DATE[:4]}). {APP_NAME} — {APP_SUBTITLE} "
    f"(version {__version__}) [Computer software]. {REPO_URL}"
)
