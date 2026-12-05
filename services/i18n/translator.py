from __future__ import annotations


CATALOGS: dict[str, dict[str, str]] = {
    "tr": {
        "dashboard": "Kontrol Paneli",
        "workbench": "3D Çalışma Alanı",
        "comparison": "Karşılaştırma",
        "notebook": "Bilimsel Defter",
        "generate_report": "Yayın Raporu Üret",
        "copy": "Kopyala",
        "export_pdf": "PDF Olarak Dışa Aktar",
        "analyze_ai": "AI ile Analiz Et",
        "interpret_result": "Sonucu Yorumla",
    },
    "en": {
        "dashboard": "Dashboard",
        "workbench": "3D Workspace",
        "comparison": "Comparison",
        "notebook": "Scientific Notebook",
        "generate_report": "Generate Report",
        "copy": "Copy",
        "export_pdf": "Export PDF",
        "analyze_ai": "Analyze With AI",
        "interpret_result": "Interpret Result",
    },
}


class Translator:
    """Lightweight internationalization helper preserving scientific symbols and units."""

    def __init__(self, locale: str = "tr") -> None:
        self.locale = locale if locale in CATALOGS else "tr"

    def set_locale(self, locale: str) -> str:
        if locale in CATALOGS:
            self.locale = locale
        return self.locale

    def t(self, key: str) -> str:
        return CATALOGS.get(self.locale, CATALOGS["tr"]).get(key, key)
