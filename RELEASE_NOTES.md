## MLIP Active Learning Studio v2.1.0

**EN:** New name and icon (the program family is now MLIP Active Learning Studio; the windows are MLIP Workbench and MLIP Active Learning Studio) plus statistics, physics checks, D-optimal selection and Monte Carlo sampling for the active-learning rounds. Installs over v2.0.0.
**TR:** Yeni ad ve simge (program ailesi artık MLIP Active Learning Studio; pencereler MLIP Workbench ve MLIP Active Learning Studio) ve aktif öğrenme turları için istatistik, fizik sınamaları, D-optimal seçim ve Monte Carlo örnekleme. v2.0.0 üzerine kurulur.

---

## English

### What's new
- **New name and icon:** installer, shortcuts and all windows use the new icon. The installer removes the old `MLIP Studio Next` exe and shortcuts when it updates.
- **Statistics and trust:** bootstrap confidence interval for the validation error, before/after difference and a conformal error bound appear in the fine-tune result and the methods text.
- **Physics checks:** after fine-tuning, symmetry (translation, rotation, atom order) and energy conservation in a short NVE run are checked. The thresholds are estimates.
- **D-optimal selection (experimental):** a new method in the Selection tab; committee remains the default.
- **Monte Carlo (experimental):** Metropolis chains with autocorrelation and effective-sample-size report. Tested with the Demo model only.
- **Important fix:** MACE could load the checkpoint of an earlier run with the same name and corrupt the LoRA model. Old outputs are now moved to `models/_old/` before fine-tuning (never deleted).
- Fixes: no console windows from model environments on Windows; the AL window shares the saved language with the Workbench.

### Note
- Fine-tuning: **naive** is the recommended method; replay and LoRA are experimental. The program does not run CASTEP.
- The installer file is still named `MLIP_Studio_Next_Setup_<version>.exe`; the projects folder (`~/MLIP Studio Next/projects`) did not change.
- The installer is not code-signed: Windows SmartScreen shows "More info" then "Run anyway".

## Türkçe

### Yenilikler
- **Yeni ad ve simge:** kurulum paketi, kısayollar ve tüm pencereler yeni simgeyi kullanır. Güncellemede eski `MLIP Studio Next` exe'si ve kısayolları kaldırılır.
- **İstatistik ve güven:** doğrulama hatası için bootstrap güven aralığı, önce/sonra farkı ve conformal hata sınırı ince ayar sonucunda ve yöntem metninde görünür.
- **Fizik sınamaları:** ince ayardan sonra simetri (öteleme, dönme, atom sırası) ve kısa NVE ile enerji korunumu sınanır. Eşikler tahmindir.
- **D-optimal seçim (deneysel):** Seçim sekmesinde yeni yöntem; varsayılan hâlâ committee.
- **Monte Carlo (deneysel):** özilişki ve etkin örnek sayısı raporlu Metropolis zincirleri. Yalnız Demo modelle sınandı.
- **Önemli düzeltme:** aynı adlı eski bir koşunun checkpoint'i MACE tarafından yüklenebiliyor ve LoRA modelini bozabiliyordu. Eski çıktılar artık ince ayardan önce `models/_old/` altına taşınır (silinmez).
- Düzeltmeler: Windows'ta model ortamları konsol penceresi açmaz; AL penceresi Workbench'in kayıtlı dilini kullanır.

### Not
- İnce ayar: **naive** önerilen yöntemdir; replay ve LoRA deneyseldir. Program CASTEP'i çalıştırmaz.
- Kurulum dosyasının adı hâlâ `MLIP_Studio_Next_Setup_<sürüm>.exe`; proje klasörü (`~/MLIP Studio Next/projects`) değişmedi.
- Kurulum paketi kod imzalı değildir: Windows SmartScreen'de "Ek bilgi" sonra "Yine de çalıştır".
