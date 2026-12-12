## MLIP Studio Next v1.5.2

**EN:** A fix and usability release for MLIP Active Learning Studio. **If you installed v1.5.0 or v1.5.1, please update:** in those installers adding structures to the pool and "Try the example" could fail. No new features. Free for academic use.
**TR:** MLIP Active Learning Studio için düzeltme ve kullanılabilirlik sürümü. **v1.5.0 veya v1.5.1 kurduysanız lütfen güncelleyin:** o kurulum paketlerinde havuza yapı ekleme ve "Örnekle dene" çalışmayabilir. Yeni özellik yok. Akademik kullanım için ücretsizdir.

---

## English

### What's new
- **Demo fix:** in the installed program the committee step opened a second empty window instead of running ("worker failed"); the Demo model now runs in the same process.
- **Automatic tests:** the release build now runs a whole demo round in the packaged program and through the real window, checks the bundle contents, and tests the installed program after a silent install before the release is published. See `TESTING.md`.
- **Installer fix:** the file-format modules of ASE (`extxyz`, `cif`, ...) are now bundled; they were missing from the v1.5.0 and v1.5.1 installers.
- **Errors are visible:** an error in a button is shown in an error box, in the Log and in `~/.mlip_active_learning_error.log` instead of disappearing.
- The packaged program has a `--selftest` (pool, `.extxyz`, CIF); the release build runs it.
- **Rewritten user guide** (Help button): ten things to watch, shown in highlighted boxes; quick start; interruptions and recovery; common mistakes; a short glossary.
- **Styled help window:** headings, bold text, code and highlighted boxes; the text wraps to the window width.
- The fine-tune result text, the pool line and the status line **wrap instead of being cut** when the window is narrowed.
- The default number of **validation structures is now 10** (was 5), as the guide recommends. This means more DFT calculations per project; change it in the box if you need fewer.

### Note
- Fine-tuning: **naive** is the recommended method; replay and LoRA are experimental. The program does not run CASTEP.
- The job queue of MLIP Studio Next is still kept in memory only and is lost when the program closes.

## Türkçe

### Yenilikler
- **Otomatik testler:** yayın derlemesi artık paketlenmiş programda ve gerçek pencerede tam bir demo turu çalıştırır, paket içeriğini denetler ve release yayınlanmadan önce kurulu programı sessiz kurulumla sınar. Ayrıntı: `TESTING.md`.
- **Demo düzeltmesi:** kurulu programda Committee adımı çalışmak yerine ikinci bir boş pencere açıyordu ("worker failed"); Demo modeli artık aynı süreçte çalışır.
- **Kurulum paketi düzeltmesi:** ASE'nin dosya biçimi modülleri (`extxyz`, `cif` …) artık pakete giriyor; v1.5.0 ve v1.5.1 kurulum paketlerinde eksikti.
- **Hatalar görünür:** bir düğmedeki hata kaybolmak yerine hata kutusunda, Log'da ve `~/.mlip_active_learning_error.log` dosyasında görünür.
- Paketlenmiş programın `--selftest` modu var (havuz, `.extxyz`, CIF); sürüm derlemesi bunu çalıştırır.
- **Yeniden yazılan kullanım kılavuzu** (Yardım düğmesi): vurgulu kutularda dikkat edilecek on nokta; hızlı başlangıç; kesinti ve kurtarma; sık yapılan hatalar; kısa sözlük.
- **Biçimlendirilmiş yardım penceresi:** başlıklar, kalın yazı, kod ve vurgu kutuları; metin pencere genişliğine göre sarılır.
- Fine-tune sonuç metni, havuz satırı ve durum satırı pencere daralınca **kesilmez, alt alta iner.**
- **Doğrulama yapısı sayısı varsayılanı artık 10** (önceden 5); kılavuz bunu öneriyor. Proje başına daha fazla DFT hesabı demektir; gerekirse kutudan değiştirin.

### Not
- İnce ayar: önerilen yöntem **naive**; replay ve LoRA deneyseldir. Program CASTEP'i çalıştırmaz.
- MLIP Studio Next'in iş kuyruğu hâlâ yalnızca bellekte tutulur; program kapanınca kaybolur.
