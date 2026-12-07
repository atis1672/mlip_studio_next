## MLIP Studio Next v1.4.0

**EN:** A desktop workbench for machine-learning interatomic potentials (MLIP): MACE, SevenNet, ORB, MatterSim, CHGNet. Free for academic use.
**TR:** Makine öğrenmeli atomlar arası potansiyeller (MLIP) için masaüstü çalışma ortamı: MACE, SevenNet, ORB, MatterSim, CHGNet. Akademik kullanım için ücretsizdir.

---

## English

### What's new
- **New interface:** a dedicated "Calculation setup" window, model catalogue, model x calculation compatibility table, and calculation-specific input and result pages (NEB, adsorption, phonons, MD, elastic constants).
- **Complete Help window:** user guide, short physics and mathematics background (EOS, elastic constants, MD, MSD/RDF, phonons, NEB, surface and defect energies), installation guide, FAQ, licences, About.
- **Update check:** Help > Check for updates. Nothing is ever downloaded automatically; the startup check is off by default.
- **3D viewer:** perspective/orthographic fix, mouse-wheel zoom on Linux.
- **Installation guide for Windows, Linux and macOS:** `INSTALL.md` and Help > Installation Guide.
- Sample data is off by default; projects start empty.

### Installation
Install from source; see `INSTALL.md` (Windows: `Install.bat`, Linux/macOS: `installer/install.sh`).

### Known limits
- **The Windows `.exe` installer is not published in this release;** please install from source.
- **Linux and macOS support is experimental:** scripts are written and syntax-checked but not tested end to end.
- Thermal conductivity (BTE) and fine-tuning are not available in this version.

### Licence
The software is MIT-licensed. **Model checkpoints are not redistributed;** models are downloaded from their owners' pages. Some MACE models (OMAT, MATPES, OFF23, POLAR, OMOL, MDP, MH) are under the ASL licence and allow **academic, non-commercial use only**. Anyone needing commercial use must obtain models directly from their owners under the applicable licence (MIT / Apache / BSD models are recommended). Details: `THIRD_PARTY_LICENSES.md`.

---

## Türkçe

### Yenilikler
- **Yeni arayüz:** ayrı "Hesap kurulumu" penceresi, model kataloğu, model x hesap uyumluluk tablosu, her hesaba özel giriş ve sonuç sayfaları (NEB, adsorpsiyon, fonon, MD, elastik sabitler).
- **Tam Yardım penceresi:** kullanım kılavuzu, kısa fizik ve matematik altyapısı (EOS, elastik sabitler, MD, MSD/RDF, fonon, NEB, yüzey/kusur enerjileri), kurulum rehberi, SSS, lisanslar, hakkında.
- **Güncelleme denetimi:** Yardım > Güncellemeleri denetle. Hiçbir şey kendiliğinden indirilmez; açılışta denetim varsayılan olarak kapalıdır.
- **3B görünüm:** perspektif/ortografik düzeltmesi, Linux'ta fare tekerleği ile yakınlaştırma.
- **Windows, Linux ve macOS kurulum rehberi:** `INSTALL.md` ve Yardım > Kurulum Rehberi.
- Örnek veriler varsayılan olarak kapalı; projeler boş başlar.

### Kurulum
Kaynaktan kurulum için `INSTALL.md` dosyasına bakın (Windows: `Install.bat`, Linux/macOS: `installer/install.sh`).

### Bilinen sınırlar
- **Windows `.exe` kurucusu bu sürümde yayınlanmadı;** lütfen kaynaktan kurun.
- **Linux ve macOS desteği deneyseldir:** betikler yazıldı ve sözdizimi denetlendi, ancak uçtan uca denenmedi.
- Isıl iletkenlik (BTE) ve ince ayar bu sürümde yok.

### Lisans
Yazılım MIT lisanslıdır. **Model dosyaları dağıtılmaz;** modeller sahiplerinin sayfalarından indirilir. Bazı MACE modelleri (OMAT, MATPES, OFF23, POLAR, OMOL, MDP, MH) ASL lisanslıdır ve **yalnızca akademik, ticari olmayan** kullanıma izin verir. Ticari kullanım isteyenler modelleri doğrudan sahiplerinden, geçerli lisansıyla edinmelidir (MIT / Apache / BSD lisanslı modeller önerilir). Ayrıntı: `THIRD_PARTY_LICENSES.md`.

---
**Full changelog / Tam değişiklik listesi:** `CHANGELOG.md`
