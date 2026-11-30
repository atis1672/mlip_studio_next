HELP_SECTIONS = {
    "models_devices": (
        "Model ve Cihaz Rehberi",
        "MACE, ORB, SevenNet ve MatterSim modelleri ayr? sanal ortamlarda izole ?al???r. "
        "CPU varsay?lan g?venli se?enektir; CUDA se?ildi?inde GPU bellek ve uyumluluk kontrol edilir."
    ),
    "export_formats": (
        "D??a Aktarma Bi?imleri",
        "Yap?lar CIF, XYZ/extxyz ve POSCAR bi?imlerinde; analiz ve ?zet ??kt?lar? metin/tablo "
        "bi?iminde kaydedilebilir."
    ),
    "workflows": (
        "?? Ak??? ?lkeleri",
        "?nce yap? ve ortam do?rulamas? yap?l?r, ard?ndan optimizasyon, MD, titre?im, RDF, MSD "
        "ve EOS ad?mlar? s?rayla y?r?t?l?r."
    ),
}

def get_help_text(section_key: str | None = None) -> str:
    if section_key:
        title, body = HELP_SECTIONS.get(section_key, ("Yard?m", "B?l?m bulunamad?."))
        return f"[{title}]\n{body}"
    return "\n\n".join(f"[{title}]\n{body}" for title, body in HELP_SECTIONS.values())
