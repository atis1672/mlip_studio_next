HELP_SECTIONS = {
    "models_devices": (
        "Model ve Cihaz Rehberi",
        "MACE, ORB, SevenNet, MatterSim ve CHGNet modelleri ayrı sanal ortamlarda izole çalışır. Hesap kurulumu "
        "sekmesinde paketlerdeki 55 hazır modelin hepsi listelenir; kendi .model / .pth dosyanızı da seçebilirsiniz. "
        "Modele özgü ayarlar kendiliğinden çıkar: SevenNet çok kaynaklı modellerde veri kaynağı (modal), MACE-MH'de "
        "model başı (head), MACE-POLAR / MACE-OMOL / Orb-v3 OMol modellerinde toplam yük ve spin çokluğu. "
        "CPU varsayılan güvenli seçenektir."
    ),
    "export_formats": (
        "Dışa Aktarma Biçimleri",
        "Yapılar CIF, XYZ/extxyz ve POSCAR biçimlerinde; analiz ve özet çıktıları metin/tablo "
        "biçiminde kaydedilebilir."
    ),
    "licenses": (
        "Model Lisansları",
        "Lisans model sürümüne göre değişir. MACE-MP-0, 0b2, 0b3 ve MPA-0 MIT; MACE-OMAT-0, MACE-MATPES, "
        "MACE-OFF23 ve MACE-POLAR ise ASL lisanslıdır (yalnızca akademik, ticari olmayan kullanım). "
        "MACE-OMOL, MACE-MDP ve MACE-MH de ASL'dir; MACE-ANICC paket belgesinde MIT olarak geçer. "
        "SevenNet ve MatterSim MIT, ORB Apache-2.0, CHGNet BSD-3 lisanslıdır. ASL lisanslı bir modeli ilk kullanımda "
        "lisansı okuyup onaylamanız istenir."
    ),
    "workflows": (
        "İş Akışı İlkeleri",
        "Birden çok hesap aynı anda seçilebilir; program sırayı kendisi kurar ve gereken ön adımları ekler "
        "(EOS, elastik, fonon, ısıl genleşme, ısıl iletkenlik ve NPT için önce hücre gevşetme; titreşim için optimizasyon; MSD ve RDF için MD). "
        "Her adım bir önceki adımın yapısını kullanır; adsorpsiyon ve geçiş durumu yapıları yalnızca titreşim, IR "
        "ve TS aramaya aktarılır. Her hesap seçili model ve yapı için Var / Dikkat / Yok olarak işaretlenir: Yok "
        "seçilemez, Dikkat başlatmadan önce onay ister. Başlatmadan önce bir kontrol listesi engelleri, onay isteyen "
        "uyarıları ve otomatik eklenen adımları gösterir. Projedeki bütün yapılara toplu uygulanabilir; bir adım "
        "başarısız olursa durmak ya da bağımsız adımlarla devam etmek seçilebilir. Sonuçlar her adım için ayrı "
        "klasöre yazılır; bitince özet (summary.md, results.json) ve grafiklerle bir sonuç penceresi açılır. "
        "MLIP sonuçları, özellikle bariyerler ve adsorpsiyon enerjileri, DFT ile doğrulanmalıdır."
    ),
    "calculations": (
        "Hesap Türleri",
        "Tek nokta enerji; yapı optimizasyonu; hücre + iyon gevşetme (yüzeyde yalnızca düzlem içi); EOS; elastik "
        "sabitler (kristalin kendi eksenlerinde 6x6 Cij, Voigt-Reuss-Hill modülleri; yüzey/2B katmanda N/m cinsinden düzlem içi sabitler); "
        "NVE / NVT / NPT MD; MSD ve RDF; titreşim frekansları, ZPE ve ısıl düzeltmeler; fonon bant yapısı, DOS ve "
        "ısıl özellikler; ısıl genleşme (yarı harmonik yaklaşım); örgü ısıl iletkenliği (fonon Boltzmann denklemi, BTE); IR spektrumu (MACE-POLAR); NEB / CI-NEB (başlangıç ve bitiş yapısı ister, TS'de sanal frekans "
        "kontrolü yapar); dimer yöntemiyle TS arama; adsorpsiyon enerjisi (site bulma, H2 / H2O / N2 referansları); "
        "yüzey enerjisi; boşluk oluşum enerjisi; CHGNet manyetik momentleri, MACE-POLAR dipol ve Fukui, MACE komitesi ve "
        "Orb-v3 belirsizlik tahmini. İnce ayar Active Learning programındadır."
    ),
    "windows": (
        "Pencereler",
        "Hesap kurulumu ayrı bir penceredir (üst çubukta 'Kurulum' ya da Hesap menüsü): solda model ailesi "
        "ve model, ortada hesaplar ve hesap bilgisi, sağda seçili model, iş akışı ve Başlat. Model kataloğu ve "
        "uyumluluk tablosu da ayrı pencerelerdir. İş akışındaki her adımın 'Ayarlar…' düğmesi o hesabın kendi giriş "
        "ekranını açar (NEB'de yapı karşılaştırması ve önizleme, adsorpsiyonda site bulma ve seçme, fononda süper hücre "
        "ve bant yolu, MD'de süre ve kare sayısı). Sonuç penceresinde her hesap türünün kendi sayfası vardır; tablolar "
        "CSV, grafikler PNG / SVG / PDF olarak kaydedilir."
    ),
    "language": (
        "Dil",
        "Görünüm > Dil / Language menüsünden Türkçe ya da İngilizce seçilir; seçim saklanır ve iki pencerede de geçerlidir."
    ),
}

def get_help_text(section_key: str | None = None) -> str:
    if section_key:
        title, body = HELP_SECTIONS.get(section_key, ("Yardım", "Bölüm bulunamadı."))
        return f"[{title}]\n{body}"
    return "\n\n".join(f"[{title}]\n{body}" for title, body in HELP_SECTIONS.values())
