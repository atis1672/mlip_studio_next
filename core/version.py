"""Single source of truth for the application version and project links.

Bump ``__version__`` here when you cut a release; CITATION.cff, CHANGELOG.md and
the Git tag (``v<version>``) must carry the same number.
"""
from __future__ import annotations

__version__ = "2.5.0"
RELEASE_DATE = "2027-01-02"

APP_NAME = "MLIP Active Learning Studio"
APP_SUBTITLE = "Materials AI Workbench"
AUTHORS = "Serdar Önen, Emre Genç"
LICENSE_NAME = "MIT License"

# Seal of the authors: the SHA-256 (of the UTF-8 text) of a sentence that is kept private. It does nothing in the program. Whoever
# can say the sentence was there when the seal was made; README, "Seal of the authors", says how to check it.
AUTHORSHIP_SEAL = "bccf7d09cd0cebdfd0035e91b701fa9aba30803d8672672aa6f4c4a2dc5e4fd4"

REPO_OWNER = "atis1672"
REPO_NAME = "mlip_studio_next"
REPO_URL = f"https://github.com/{REPO_OWNER}/{REPO_NAME}"
RELEASES_URL = f"{REPO_URL}/releases"
ISSUES_URL = f"{REPO_URL}/issues"
LATEST_RELEASE_API = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/releases/latest"

# Zenodo DOI of all versions: it always leads to the newest one and does not change with a release. The same number is ``doi:`` in
# CITATION.cff and in the README's "How to cite" section, which also gives the DOI of the released version alone.
DOI = "10.5281/zenodo.25628025"

CITATION_TEXT = (
    f"Onen, S., Genc, E. ({RELEASE_DATE[:4]}). {APP_NAME} — {APP_SUBTITLE} "
    f"(version {__version__}) [Computer software]. " + (f"https://doi.org/{DOI}" if DOI else REPO_URL)
)
