## MLIP Studio Next v2.0.0

**EN:** Major release of MLIP Active Learning Studio: every round now records what is needed to repeat and defend it, and the validation set is drawn independently of the training data. Works on top of v1.5.2; v1.5.0 and v1.5.1 should be replaced.
**TR:** MLIP Active Learning Studio için majör sürüm: her tur, tekrarlanması ve savunulması için gerekenleri kaydeder; doğrulama kümesi eğitim verisinden bağımsız seçilir. v1.5.2 üzerine kurulur; v1.5.0 ve v1.5.1 yerine bunu kurun.

---

## English

### What's new
- **Round manifest:** every round folder gets `manifest.json`, updated after each step: program, Python and package versions (including the model environments), committee members, selection settings, validation seed, DFT profile and SHA-256 checksums of CASTEP inputs and outputs, labelled data, training and model files. "Write report" collects all rounds in `report/manifest_rounds.json` and adds the software versions to the methods text.
- **Independent validation set:** structures from the same file or MD trajectory form one group; validation is drawn group-wise and only from groups without training picks. If too few independent structures exist, the round keeps a warning.
- **One DFT profile per project:** preparing CASTEP inputs warns when the settings differ from an earlier round, so labels from different DFT setups are not mixed.
- Includes everything in v1.5.2 (installer fix, demo fix, automatic tests, rewritten guide).

### Note
- Fine-tuning: **naive** is the recommended method; replay and LoRA are experimental. The program does not run CASTEP.
- The job queue of MLIP Studio Next is still kept in memory only. Monte Carlo sampling and a cluster (Slurm) file package are planned for the next releases.
- The installer is not code-signed: Windows SmartScreen shows "More info" then "Run anyway".

## Türkçe

### Yenilikler
- **Tur manifesti:** her tur klasöründe `manifest.json` bulunur ve her adımdan sonra güncellenir: program, Python ve paket sürümleri (model ortamları dahil), komite üyeleri, seçim ayarları, doğrulama tohumu, DFT profili ve CASTEP girdi/çıktılarının, etiketli verinin, eğitim ve model dosyalarının SHA-256 değerleri. "Rapor yaz" tüm turları `report/manifest_rounds.json` içinde toplar ve yazılım sürümlerini yöntem metnine ekler.
- **Bağımsız doğrulama kümesi:** aynı dosyadan veya aynı MD yörüngesinden gelen yapılar tek grup sayılır; doğrulama, eğitim için seçilmiş gruplar dışından çekilir. Bağımsız yapı yetmezse turda uyarı tutulur.
- **Projede tek DFT profili:** CASTEP girdileri hazırlanırken ayarlar önceki turdan farklıysa uyarılır; farklı DFT ayarlarıyla hesaplanmış etiketler karışmaz.
- v1.5.2'deki her şeyi içerir (kurulum paketi düzeltmesi, demo düzeltmesi, otomatik testler, yeniden yazılan kılavuz).

### Not
- İnce ayar: **naive** önerilen yöntemdir; replay ve LoRA deneyseldir. Program CASTEP'i çalıştırmaz.
- MLIP Studio Next iş kuyruğu hâlâ yalnızca bellekte tutulur. Monte Carlo örnekleme ve küme (Slurm) dosya paketi sonraki sürümler için planlıdır.
- Kurulum paketi kod imzalı değildir: Windows SmartScreen'de "Ek bilgi" sonra "Yine de çalıştır".
