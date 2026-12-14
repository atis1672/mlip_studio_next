"""Language shared with the Workbench.

The Workbench stores its language in ``~/.mlip_studio/settings.json`` (services.i18n). The Active Learning window
reads the same setting when it opens, so both programs start in the same language, and writes a change back.
This window has two languages only (Turkish, English); anything else counts as English.
"""
from __future__ import annotations


def shared_language() -> str:
    """'tr' or 'en'. Falls back to 'tr' (this window's old default) if the shared setting cannot be read."""
    try:
        from services.i18n import i18n
        return "tr" if i18n.get_language() == "tr" else "en"
    except Exception:
        return "tr"


def save_language(lang: str) -> None:
    """Write the choice to the shared setting. Never raises: a failed save must not break the window."""
    try:
        from services.i18n import i18n
        i18n.set_language("tr" if str(lang).lower() == "tr" else "en")
    except Exception:
        pass
