## MLIP Studio Next v1.5.0 (taslak / draft)

**EN:** Adds a second program to the same installation: **MLIP Active Learning Studio**, which improves a MACE potential with as few DFT calculations as possible. Free for academic use.
**TR:** Aynı kurulumla gelen ikinci program: **MLIP Active Learning Studio**, bir MACE potansiyelini en az sayıda DFT hesabıyla geliştirir. Akademik kullanım için ücretsizdir.

---

## English

### What's new
- **MLIP Active Learning Studio:** pool -> models -> uncertainty -> selection (with a written reason for each pick) -> CASTEP inputs -> you run CASTEP (e.g. in Materials Studio) -> `.castep` import -> MACE fine-tuning -> next round, plus a draft methods text (TR/EN).
- **Same-model before/after:** the result screen compares the foundation model alone with the fine-tuned seeds (force, stress, energy), separately from the committee mean.
- **Selectable stress weight** (default 30) for fine-tuning.
- **Clearer `.castep` import:** the cell-mismatch message lists a, b, c, alpha, beta, gamma, the differences and a hint; loaded/rejected counts and the labelled count are logged.
- **Fixes:** UTF-8 child processes on Turkish Windows, MACE 0.3.17 multihead handling for naive/LoRA, a closed round can be fine-tuned again, replay uses 300 foundation samples.

### Note
- Fine-tuning: **naive** is the recommended method; replay and LoRA are experimental. The program does not run CASTEP.

## Türkçe

### Yenilikler
- **MLIP Active Learning Studio:** havuz -> modeller -> belirsizlik -> seçim (her seçim için yazılı gerekçe) -> CASTEP girdileri -> CASTEP'i siz çalıştırırsınız (örn. Materials Studio) -> `.castep` içe aktarma -> MACE ince ayarı -> sonraki tur; ayrıca yöntem metni taslağı (TR/EN).
- **Aynı modelin önce/sonrası:** sonuç ekranı temel modeli tek başına ve ince ayarlı tohumları (kuvvet, stres, enerji) karşılaştırır; komite ortalaması ayrı satırdadır.
- İnce ayar için **seçilebilir stres ağırlığı** (varsayılan 30).
- **Daha açık `.castep` içe aktarma:** hücre uyuşmazlığı mesajı a, b, c, alfa, beta, gama değerlerini, farkları ve bir ipucunu verir; yüklenen/reddedilen ve etiketli sayıları Log'a yazılır.
- **Düzeltmeler:** Türkçe Windows'ta UTF-8 alt süreçler, naive/LoRA için MACE 0.3.17 çok başlık ayarı, kapalı turda ince ayarın yeniden çalıştırılması, replay için 300 temel örnek.

### Not
- İnce ayar: önerilen yöntem **naive**; replay ve LoRA deneyseldir. Program CASTEP'i çalıştırmaz.
