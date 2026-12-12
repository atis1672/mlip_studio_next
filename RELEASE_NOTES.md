## MLIP Studio Next v1.5.1

**EN:** A hardening release for MLIP Active Learning Studio: no new features, fewer ways to lose data. Free for academic use.
**TR:** MLIP Active Learning Studio için sağlamlaştırma sürümü: yeni özellik yok, veri kaybı riskleri azaltıldı. Akademik kullanım için ücretsizdir.

---

## English

### What's new
- **Safer saving:** labelled data, the pool, the DFT profile and `order.json` are written atomically, so closing or crashing during a save cannot leave a half-written file.
- **Interrupted imports are repaired** when the project is opened; leftover temporary files are removed and the log says what was done.
- **Fine-tuned models are kept** even if the validation step fails afterwards; the reason is shown in the result notes.
- Temporary work folders of model runs are removed after errors and cancellations.
- **E0 note** on the result screen: why the energy error is given with the mean offset removed, and why the absolute energy error is not reliable for a single composition.
- Smaller installer: ASE test data is no longer bundled (about 3 MB).

### Note
- Fine-tuning: **naive** is the recommended method; replay and LoRA are experimental. The program does not run CASTEP.
- The job queue of MLIP Studio Next is still kept in memory only and is lost when the program closes.

## Türkçe

### Yenilikler
- **Daha güvenli kayıt:** etiketli veri, havuz, DFT profili ve `order.json` atomik yazılır; kayıt sırasında kapanma veya çökme yarım dosya bırakmaz.
- **Yarım kalan içe aktarmalar** proje açılırken onarılır; artakalan geçici dosyalar silinir ve log ne yapıldığını yazar.
- **İnce ayarlı modeller korunur:** sonradan doğrulama adımı hata verse bile modeller kaybolmaz; neden sonuç notlarında görünür.
- Model çalıştırmalarının geçici çalışma klasörleri hata ve iptalden sonra da silinir.
- Sonuç ekranında **E0 notu:** enerji hatasının neden ortalama ofset çıkarılarak verildiği ve tek bileşimli veride mutlak enerji hatasına neden güvenilmemesi gerektiği.
- Daha küçük kurulum paketi: ASE test verisi artık pakete girmiyor (yaklaşık 3 MB).

### Not
- İnce ayar: önerilen yöntem **naive**; replay ve LoRA deneyseldir. Program CASTEP'i çalıştırmaz.
- MLIP Studio Next'in iş kuyruğu hâlâ yalnızca bellekte tutulur; program kapanınca kaybolur.
