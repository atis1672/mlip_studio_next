# Değişiklikler / Changelog

## Yayınlanmamış / Unreleased

- **Döngü kapandı:** (1) Aktif Öğrenme'de ince ayardan sonra "İnce ayarlı modeli Workbench'te kullan": Workbench model dosyası "Kendi model dosyan" olarak seçili açılır (`launch_workbench.py --model`). (2) Workbench sonuç penceresinde MD adımı seçiliyken "MD karelerini Aktif Öğrenme'ye gönder": yörüngeden eşit aralıklı kareler (en çok 200) havuza eklenir. (3) Aynı adla ikinci gönderim artık hata vermez: "Yeni proje / Var olan projeye ekle / Vazgeç" düğmeleri; aynı adlı proje varsa ona eklemek sorulur. / *Loop closed: (1) after fine-tuning, "Use the fine-tuned model in Workbench" opens Workbench with that model file selected as your own model (`launch_workbench.py --model`). (2) In the Workbench results window, with an MD step selected, "Send MD frames to Active Learning" adds evenly spaced frames (at most 200) to the pool. (3) A second send with the same name no longer fails: buttons "New project / Add to an existing project / Cancel"; if a project of that name exists you are asked whether to add to it.*
- **DFT maliyeti düşürüldü:** ilk turda varsayılan 5 seçim + 5 doğrulama yapısı (önceden 10 + 10); önceki turlardan doğrulama etiketi varsa yeni doğrulama yapısı sayısı 0 gelir ve nedeni yazılır; "CASTEP girdilerini hazırla" kaç DFT hesabı çıktığını (seçilen + doğrulama) bildirir. CASTEP başlatma dosyası ayarlıysa "Yap" düğmesi CASTEP'i çalıştırır, değilse eski yükleme yolu kalır. / *DFT cost reduced: the first round defaults to 5 selected + 5 validation structures (was 10 + 10); when earlier rounds already have validation labels the number of new validation structures starts at 0 with the reason shown; "Prepare CASTEP inputs" reports how many DFT calculations result (selected + validation). When a CASTEP start file is set, "Do it" runs CASTEP; otherwise the earlier load route stays.*
- **DFT'yi programdan çalıştırma (CASTEP):** DFT sekmesinde "CASTEP'i çalıştır": kendi kurulu CASTEP'inizi yapı yapı çağırır, bitenleri atlayarak kaldığı yerden devam eder, iptalde yalnızca kendi başlattığı süreci durdurur, çıktıları aynı denetimlerle (normal bitiş, SCF, kuvvetler, atom sırası) okuyup etiket olarak alır. Başlatma dosyası otomatik aranır veya elle seçilir; "CASTEP'i sına" 2 atomlu Si ile birkaç saniyede başlatma dosyasını ve lisansı sınar. Süre tahmini ilk yapı ölçüldükten sonra gösterilir. Materials Studio 17.1 / Windows'ta `RunCASTEP.bat` ile elle sınandı; diğer kurulumlar için komut şablonu `~/.mlip_active_learning.json` içindeki `castep_template` ile verilir (DMol³ henüz yok). / *Run DFT from the program (CASTEP): "Run CASTEP" on the DFT tab calls your own installed CASTEP one structure at a time, resumes by skipping finished ones, stops only the process it started on cancel, and reads the outputs with the same checks (normal end, SCF, forces, atom order) before taking them as labels. The start file is searched automatically or chosen by hand; "Test CASTEP" runs a 2-atom Si in a few seconds to check the start file and licence. A time estimate is shown after the first structure is measured. Tried by hand with Materials Studio 17.1 / Windows (`RunCASTEP.bat`); for other installations give a command template as `castep_template` in `~/.mlip_active_learning.json` (no DMol³ yet).*
- **Workbench → Aktif Öğrenme:** Workbench'teki Araçlar menüsünde "Yapıları Aktif Öğrenme'ye gönder…": yüklü yapıları yeni veya var olan bir Aktif Öğrenme projesinin havuzuna ekler ve pencereyi o projeyle açar. / *Workbench → Active Learning: Tools > "Send Structures to Active Learning…" adds the loaded structures to the pool of a new or existing Active Learning project and opens the window with that project.*
- **Rastgele seçim (kıyas için):** Seçim yöntemi listesinde tohumlu rastgele seçim; AL seçiminin rastgele seçime göre kazancını ölçmek için kontrol kolu. / *Random selection (for comparison): a seeded random method in the selection list, the control arm for measuring what AL selection gains over random picks.*
- **Makale paketi:** İnce ayar sekmesinde "Makale paketi hazırla": yöntem metni (TR/EN), manifest, model kaynakları ve CSV tablolar (tur başına seçim, etiketli yapılar, ince ayar sayıları) klasör ve zip olarak. Şekil çizmez. / *Paper package: "Prepare paper package" on the Fine-tune tab writes the method text (TR/EN), manifest, model references and CSV tables (selection per round, labelled structures, fine-tune numbers) as a folder and a zip. It draws no figures.*
- **Arayüz konforu (Aktif Öğrenme):** başlıkta proje adı; adım çubuğundaki adlar tıklanır; sayaç "toplam / aday / seçili / etiketli" olarak açıklanır; seçim tablosunda okunur durum adları ve özet satırı; Monte Carlo için "Hızlı deneme / Normal / Ayrıntılı" hazır ayarları, toplam enerji hesabı satırı ve yan yana alanlar. / *Window comfort (Active Learning): project name in the title; the step names are clickable; the counter reads "total / candidates / selected / labelled"; readable status names and a summary line in the selection table; Monte Carlo presets "Quick try / Normal / Detailed", a total-energy-evaluations line and fields next to their labels.*
- **Düzeltme (metin):** seçim tablosunda alt eşiğin altındaki yapılar için "model bu yapıyı yeterince biliyor" yazıyordu; alt eşik havuz ortancası olduğundan bu yanıltıcıydı, artık "alt eşiğin altında olduğu için bu turda seçilmedi" yazar. Eşik kuralı değişmedi. / *Fix (wording): the selection table said "the model knows this structure well enough" for structures below the lower threshold; since that threshold is the pool median this was misleading. It now says the structure was left out because it is below the lower threshold. The threshold rule did not change.*
- **Yeni proje / Proje aç sadeleşti (Aktif Öğrenme):** "Yeni proje" yalnızca proje adını sorar ve projeyi varsayılan klasörde (`~/MLIP Studio Next/projects/AL/<ad>`) oluşturur; konum isteğe bağlı değiştirilir, var olan bir klasörün üzerine yazılmaz. "Proje aç" bu klasördeki projeleri liste olarak gösterir (en yeni üstte); başka yerdeki ve eski (`MLIP_AL_project` alt klasörlü) projeler "Başka klasör…" ile açılır. Proje dosyaları değişmedi. / *New project / Open project simplified (Active Learning): "New project" only asks for a name and creates the project in the default folder (`~/MLIP Studio Next/projects/AL/<name>`); the location can be changed and an existing folder is never overwritten. "Open project" lists the projects in that folder (newest first); projects elsewhere and older ones (with an `MLIP_AL_project` subfolder) open with "Other folder…". Project files did not change.*
- **Workbench projeleri:** "+ Yeni" ad soran pencere açar, yeni "Proje aç" düğmesi (ve Dosya menüsü) proje listesini gösterir; proje değişince pencere yeni projeyle yeniden açılır (yüklü yapı/iş/sonuç varsa önce sorar, çalışan hesap varsa engeller). Program son kullanılan projeyle açılır. Hatalar artık kutuda gösterilir ve `~/.mlip_workbench_error.log` dosyasına yazılır. Proje sahibi sabit bir ad yerine işletim sistemi kullanıcı adıdır. Pencereler yarım ekrana sığacak kadar küçülebilir (en az yaklaşık 820×600). `launch_workbench.py` artık yalnızca `MLIP_SAMPLE_CIF` tanımlıysa örnek yapı yükler. / *Workbench projects: "+ New" opens a name window, a new "Open Project" button (and File menu entry) shows the project list; switching project reopens the window with the new project (it asks first when structures/jobs/results are loaded and refuses while a calculation runs). The program opens with the last used project. Errors are now shown in a box and written to `~/.mlip_workbench_error.log`. The project owner is the operating-system user name instead of a fixed name. Windows can shrink to fit half a screen (minimum about 820×600). `launch_workbench.py` now loads a sample structure only when `MLIP_SAMPLE_CIF` is set.*

## 2.1.0 (2026-12-16)

- **Yeni ad ve simge:** program ailesinin adı **MLIP Active Learning Studio**; iki pencere **MLIP Workbench** (eski adı MLIP Studio Next) ve **MLIP Active Learning Studio**. Yeni simge (`assets/`, `packaging/icon.ico`) tüm pencerelerde ve kurulumda kullanılır. Exe adı `MLIP Workbench.exe`; kurulum klasörü `MLIP Active Learning Studio`. Güncellemede eski exe ve kısayollar kurulum sırasında kaldırılır. Proje klasörü (`~/MLIP Studio Next/projects`), `~/.mlip_studio` ve GitHub depo adı değişmedi; eski raporlar eski adı taşır. / *New name and icon: the program family is called **MLIP Active Learning Studio**; the two windows are **MLIP Workbench** (formerly MLIP Studio Next) and **MLIP Active Learning Studio**. A new icon is used in all windows and in the installer. The exe is `MLIP Workbench.exe`; the install folder is `MLIP Active Learning Studio`. On update the installer removes the old exe and shortcuts. The projects folder (`~/MLIP Studio Next/projects`), `~/.mlip_studio` and the GitHub repository name did not change; older reports keep the old name.*
- **İstatistik ve güven (M1, M2):** doğrulama hatası için bootstrap güven aralığı, önce/sonra farkı ve conformal hata sınırı ince ayar sonucunda ve yöntem metninde görünür. / *Statistics and trust: bootstrap confidence interval for the validation error, the before/after difference and a conformal error bound appear in the fine-tune result and the methods text.*
- **Fizik sınamaları (M3):** ince ayardan sonra simetri (öteleme, dönme, atom sırası) ve kısa NVE ile enerji korunumu sınanır; eşikler tahmindir. / *Physics checks: after fine-tuning, symmetry (translation, rotation, atom order) and energy conservation in a short NVE run are checked; the thresholds are estimates.*
- **D-optimal seçim (M4, deneysel):** Seçim sekmesinde yeni yöntem; varsayılan hâlâ committee. / *D-optimal selection (experimental): a new method in the Selection tab; committee remains the default.*
- **Monte Carlo:** Metropolis zincirleri (atom yer değiştirme, küçük sarsıntı), özilişki ve etkin örnek sayısı raporu; AL penceresinde sekme; tur başladıktan sonra reddedilir. Yalnız Demo modelle sınandı. / *Monte Carlo: Metropolis chains (atom displacement, small shake), autocorrelation and effective-sample-size report; a tab in the AL window; refused once a round has started. Tested with the Demo model only.*
- **Düzeltme (önemli):** aynı koşu adıyla kalmış eski bir koşunun checkpoint'i MACE tarafından yüklenebiliyor ve LoRA modelini bozabiliyordu; eski çıktılar artık ince ayardan önce `models/_old/` altına taşınır (silinmez). / *Fix (important): MACE could load the checkpoint of an earlier run with the same name and corrupt the LoRA model; old outputs are now moved to `models/_old/` before fine-tuning (never deleted).*
- **Düzeltme:** model ortamlarının alt süreçleri Windows'ta konsol penceresi açıyordu; artık açmıyor. AL penceresi Workbench'in kayıtlı dilini okuyor ve seçimi geri yazıyor. / *Fix: child processes of the model environments opened console windows on Windows; they no longer do. The AL window reads the Workbench's saved language and writes the choice back.*
- **Tur 1 yönlendirmesi:** bir tur kapandığında havuzda aday kalmadıysa "Havuza yeni yapı ekleyin" der; İnce ayar sekmesindeki "method / epochs / stress weight" etiketleri Türkçe ve İngilizce. / *Round 1 guidance: when a round closes and no candidates are left, the window asks for new structures; the "method / epochs / stress weight" labels of the Fine-tune tab are translated.*
- **Testler:** `test_stats`, `test_physics`, `test_selection_dopt` ve `test_mc` artık CI'de de çalışır. / *Tests: `test_stats`, `test_physics`, `test_selection_dopt` and `test_mc` now also run in CI.*

## 2.0.0 (2026-12-12)

Majör sürüm: Active Learning Studio için tekrarlanabilirlik ve bilimsel güvenlik. / *Major release: reproducibility and scientific safeguards for Active Learning Studio.*


- **Tur manifesti:** her turun klasörüne `rounds/round_NNN/manifest.json` yazılır ve her adımdan sonra güncellenir: program, Python ve paket sürümleri (model ortamlarındaki torch, mace-torch, e3nn, ase, numpy … dahil), komite üyeleri ve model dosyası SHA-256 değerleri, seçim ayarları ve eşikler, doğrulama tohumu, DFT profili, CASTEP girdi/çıktı dosyalarının, etiketli verinin, eğitim ve model dosyalarının SHA-256 değerleri. Dosya sonradan değişirse veya kaybolursa `verify` bunu bildirir. "Rapor yaz" tüm turları `report/manifest_rounds.json` içinde toplar ve yöntem metnine yazılım sürümlerini ekler. Manifest hiçbir adımı engellemez. / *Round manifest: every round folder gets `rounds/round_NNN/manifest.json`, updated after each step, with program, Python and package versions (including those of the model environments), committee members and model SHA-256, selection settings, validation seed, DFT profile and SHA-256 of CASTEP inputs/outputs, labelled data, training and model files. `verify` reports files that changed or went missing. "Write report" collects all rounds into `report/manifest_rounds.json` and adds the software versions to the methods text. The manifest never blocks a step.*
- **Doğrulama kümesi bağımsız seçilir:** aynı dosyadan veya aynı MD yörüngesinden gelen yapılar (`md.xyz#17`, `md.xyz|rattle…`) tek grup sayılır; doğrulama için tüm gruplar birlikte ve eğitime seçilmiş ya da eğitimde kullanılmış gruplar dışından çekilir (sabit tohum, bir kez çekilen kimlikler saklanır). Bağımsız yapı yetmezse kalan kısım havuzdan tamamlanır ve turun uyarılarına ve manifeste yazılır. / *Independent validation set: structures from the same file or MD trajectory form one group; validation is drawn group-wise and only from groups that have no training picks (fixed seed, drawn ids are stored). If too few independent structures exist, the rest is filled from the pool and a warning is kept in the round and the manifest.*
- **Tek DFT profili denetimi:** bir turun DFT ayarları (fonksiyonel, kesme enerjisi, k-aralığı, spin, pseudopotansiyel, SCF toleransı) önceki turlardan farklıysa "DFT girdilerini hazırla" uyarı döndürür ve uyarı manifeste yazılır; farklı ayarlarla hesaplanmış etiketler tek eğitim kümesinde karışmamalıdır. / *One DFT profile per project: if a round's DFT settings differ from an earlier round, preparing the inputs returns a warning that is also stored in the manifest.*

## 1.5.2 (2026-12-12)

Düzeltme ve kullanılabilirlik sürümü: yeni özellik yok. / *Fix and usability release: no new features.*

- **Kurulum paketi düzeltmesi (önemli):** ASE'nin dosya biçimi modülleri (`extxyz`, `cif` …) çalışırken adıyla yüklenir ve v1.5.0 ile v1.5.1 kurulum paketlerine girmemişti; kurulu Active Learning Studio'da havuza yapı eklemek ve "Örnekle dene" çalışmayabilirdi. Modüller artık pakete giriyor. / *Installer fix (important): ASE loads its file-format modules by name at run time and they were missing from the v1.5.0 and v1.5.1 installers, so adding structures to the pool and "Try the example" could fail in the installed Active Learning Studio. The modules are now bundled.*
- **Demo ve model çalıştırma düzeltmesi:** paketlenmiş programda Committee adımı worker'ı başlatmak için programın kendi exe'sini çalıştırıyor ve ikinci bir boş pencere açıyordu ("worker failed"). Demo modeli artık aynı süreçte çalışır; gerçek modeller kendi ortamlarında çalışmaya devam eder. / *Demo and model run fix: in the packaged program the committee step started the application's own exe as the worker and opened a second empty window ("worker failed"). The Demo model now runs in the same process; real models still run in their own environments.*
- **Otomatik test sistemi:** tam demo turu (havuz → committee → seçim → DFT girdileri → CASTEP içe aktarma → ince ayar → rapor) artık paketlenmiş programda `--selftest` ile, gerçek pencerede `--guitest` ile (dar pencerede satır sarma dahil) sınanır; CI paket içeriğini denetler (`packaging/check_bundle.py`), kurulum paketini sessizce kurup kurulu programı sınar; `v*` etiketinde release, kurulum paketi, `.sha256` dosyası ve SHA-256 satırı otomatik oluşturulur. Kendi bilgisayarınız için `python tests/local_check.py`; ayrıntı `TESTING.md`. / *Automatic test system: a whole demo round is run in the packaged program (`--selftest`) and through the real window (`--guitest`, including line wrapping in a narrow window); CI checks the bundle contents, installs the installer silently and tests the installed program; a `v*` tag creates the release with installer, `.sha256` file and SHA-256 line automatically. `python tests/local_check.py` for your own computer; see `TESTING.md`.*
- **Hatalar artık görünür:** pencereli programda düğme hataları sessizce kayboluyordu; şimdi hata kutusunda ve Log'da, ayrıca `~/.mlip_active_learning_error.log` dosyasında görünür. Bir arka plan işinin hatası Log'u durdurmaz. / *Errors are now visible: button errors used to vanish silently in the windowed program; they now appear in an error box, in the Log and in `~/.mlip_active_learning_error.log`.*
- **Kendi kendini sınama:** paketlenmiş program `--selftest` ile pencere açmadan havuz, `.extxyz` ve CIF okuma/yazmayı dener; kurulum paketi derlenirken CI bunu çalıştırır. / *Self-test: the packaged program can check pool, `.extxyz` and CIF read/write with `--selftest`; the CI runs it when the installer is built.*

- **Yeniden yazılan AL kılavuzu:** "dikkat edilecek on nokta" (sarı kutularla), hızlı başlangıç, kesinti ve kurtarma, sık yapılan hatalar, kısa sözlük; Türkçe ve İngilizce. / *Rewritten Active Learning guide: ten things to watch (in highlighted boxes), quick start, interruptions and recovery, common mistakes, short glossary; Turkish and English.*
- **Biçimlendirilmiş yardım penceresi:** başlıklar, kalın yazı, kod ve vurgu kutuları; metin pencere genişliğine göre sarılır. / *Styled help window: headings, bold, code and highlighted boxes; text wraps to the window width.*
- Fine-tune sonuç metni, havuz ve durum satırları pencere daralınca kesilmez, alt alta iner. / *The fine-tune result text, pool and status lines wrap instead of being cut when the window is narrowed.*
- **Doğrulama yapısı sayısı varsayılanı 5'ten 10'a çıktı** (kılavuz en az 10 öneriyor; her tur için ek DFT hesabı demektir, kutudan değiştirilebilir). / *The default number of validation structures is now 10 instead of 5 (the guide recommends at least 10; it means extra DFT calculations, and it can be changed in the box).*

## 1.5.1 (önerilen sürüm, 2026-12-12)

Sağlamlaştırma sürümü: yeni özellik yok; veri kaybı riskleri kapatıldı. / *Hardening release: no new features; data-loss risks closed.*

- **Atomik yazma:** etiketli veri (`labeled.extxyz`), havuz, DFT profili ve `order.json` önce geçici dosyaya yazılıp sonra yerine konur; yazarken kapanma dosyayı bozamaz. / *Atomic writes: labelled data, pool, DFT profile and `order.json` are written to a temporary file first, so a crash cannot leave a half-written file.*
- **Yarım kalan içe aktarma onarılır:** proje açılırken etiketli yapıların durumu ve tur adımı düzeltilir, artakalan `.tmp` dosyaları silinir; ne yapıldığı log'a yazılır. / *An interrupted import is repaired when the project is opened; leftover temporary files are removed and the log says what was done.*
- **İnce ayar sonrası doğrulama hata verirse eğitilen modeller korunur;** neden notlarda görünür. / *If validation fails after fine-tuning, the trained models are kept and the reason is shown in the notes.*
- Model çalıştırmalarının geçici çalışma klasörleri hata veya iptalde de silinir. / *Temporary work folders of model runs are removed after errors and cancellations too.*
- Sonuç ekranında **E0 (enerji ofseti) notu:** enerji hatasının neden ortalama ofset çıkarılarak verildiği ve tek bileşimli veride mutlak enerji hatasına güvenilmemesi gerektiği yazılır. / *Result screen: a note on the E0 energy offset.*
- Kurulum paketinden ASE test verisi çıkarıldı (yaklaşık 3 MB). / *ASE test data left out of the installer (about 3 MB).*

## 1.5.0 (önerilen sürüm, 2026-12-11)

### MLIP Active Learning Studio (yeni program / new program)
- **Aktif öğrenme döngüsü:** havuz → komite belirsizliği → belirsizlik ve çeşitliliğe göre seçim (her satırda "neden") → CASTEP girdileri → Materials Studio'da yapılan hesabın `.castep` çıktısı → etiketli veri → MACE ince ayarı (naive, replay, LoRA; üç tohumlu komite) → yeni tur. / *Active-learning loop: pool, committee uncertainty, selection with a reason per row, CASTEP inputs, `.castep` output from Materials Studio, labelled data, MACE fine-tuning (naive, replay, LoRA; three-seed committee), next round.*
- **Gerçek Materials Studio 2017 çıktıları** için kendi `.castep` ayrıştırıcısı: serbest enerji, kuvvetler, gerilme tensörü; yeniden yönlendirilmiş hücrede kuvvet ve gerilme geri döndürülür; atomlar tür ve kesirli koordinatla eşlenir. DFT profili (PBE, 571,4 eV, 0,04 1/Å) içe aktarırken dosyayla karşılaştırılır. / *Own `.castep` reader for real Materials Studio 2017 output; forces and stress are rotated back for re-oriented cells; atoms matched by species and fractional position; DFT profile checked against each file.*
- **Doğrulama yapıları** (eğitimde kullanılmaz), önce/sonra kuvvet RMSE, kalibrasyon (Spearman) ve kısa MD kararlılık testi. / *Held-out validation structures, before/after force RMSE, calibration and a short MD stability test.*
- **Yöntem metni taslağı** (TR/EN, gerçek sayılarla, CASTEP / ASE / MACE kaynakları); cilalanan metinde sayı değişirse uyarı. / *Methods-text draft with real numbers and references.*
- **"Örnekle dene":** CASTEP olmadan tüm döngü; aynı örnek otomatik test olarak çalışır. / *"Try the example" runs the whole loop without CASTEP and doubles as the end-to-end test.*
- Arayüz: adım şeridi, "Şu an ne yapmalıyım?" kutusu, yarım ekranda kullanılabilir pencere, log ve tablolarda sağ tık / kopyala, **Yardım** düğmesi (`ACTIVE_LEARNING.md`). / *Window: step strip, guidance box, usable at half-screen width, right-click copy in log and tables, Help button.*
- Belirsizlik eşik önerisi artık güçlü (MAD tabanlı): küçük havuzda bozuk bir yapı üst eşiği şişirmez. / *Suggested uncertainty thresholds are robust (MAD-based): a broken structure no longer inflates the upper threshold in a small pool.*

### Gerçek denemeyle gelen düzeltmeler / Fixes from the real trial
- **İnce ayar sonucu aynı modelin önce/sonrasını gösterir:** temel model tek başına ve ince ayarlı tohumlar (ortalama ve aralık) için kuvvet, **stres** ve enerji; komite ortalaması ayrı satırdır; stres belirgin artarsa uyarı. İşçi artık stresi de tahmin eder. / *The fine-tune result compares the same model before and after (foundation alone vs. fine-tuned seeds, mean and range) for force, stress and energy; the committee mean is a separate line; a warning appears if stress rises clearly. The worker now also predicts stress.*
- **Seçilebilir stres ağırlığı (varsayılan 30):** MACE'in varsayılan 1'i anataz denemesinde stres hatasını yaklaşık üç katına çıkardı; 30 bunu yarıya indirdi, kuvvet doğruluğu değişmedi. / *Selectable stress weight (default 30): MACE's default 1 roughly tripled the stress error in the anatase trial; 30 halved it with force accuracy unchanged.*
- **Türkçe Windows'ta ince ayar:** alt Python süreçleri UTF-8 kipinde çalışır (`--help` çıktısı cp1254'te çöküyordu); MACE 0.3.17'nin varsayılan çok başlıklı ince ayarı naive ve LoRA için kapatıldı, replay için `--E0s=estimated` kullanılır ve temel veriden 300 yapı karıştırılır (CPU'da hızlı olsun diye). / *On Turkish Windows child Python processes run in UTF-8 mode (`--help` crashed under cp1254); MACE 0.3.17's default multihead fine-tuning is switched off for naive and LoRA, replay uses `--E0s=estimated` and mixes 300 foundation-data structures to stay fast on CPU.*
- **Kapalı tur:** "Turu bitir"den sonra ince ayar yeniden çalıştırılabilir (tur yeniden açılır); "no open round" hatası kalktı. / *After "Close round" the fine-tune can be run again (the round is reopened); the "no open round" error is gone.*
- **`.castep` hücre uyuşmazlığı mesajı** artık a, b, c, α, β, γ için dosya ve beklenen değerleri, farkı ve toleransı verir ve nedenini (başka yapı/tur ya da yuvarlama) söyler. / *The `.castep` cell-mismatch message now lists a, b, c, alpha, beta, gamma (file vs. expected), the difference and the tolerance, and says what it usually means.*
- **İçe aktarma geri bildirimi:** yüklenen/reddedilen sayısı, güncel etiketli sayısı ve hiçbir dosya yüklenmediğinde DFT adımında neden kalındığı Log'a yazılır; Seçim tablosunda sütun genişlikleri büyütüldü; adım metinleri "DFT sekmesi" olarak düzeltildi. / *Import feedback: loaded/rejected counts, the current labelled count and, if nothing loaded, why the DFT step stays open; wider columns in the Selection table; step texts now say "DFT tab".*

### Paketleme ve hat / Packaging and pipeline
- **Tek kurulum, iki program:** PyInstaller tek klasörde iki çalıştırılabilir dosya üretir (`MLIP Studio Next.exe`, `MLIP Active Learning Studio.exe`); Inno Setup iki Başlat menüsü girişi ve isteğe bağlı iki masaüstü kısayolu ekler; model motorları ortaktır. MLIP Studio Next'te *Araçlar > MLIP Active Learning Studio...* ikinci programı açar. / *One installation, two programs: PyInstaller builds both executables into one folder, Inno Setup adds both shortcuts, model environments are shared; MLIP Studio Next opens the second program from its Tools menu.*
- **GitHub Actions:** Aktif öğrenme testleri, işçi uçtan uca testi ve pencere testi (Linux, xvfb) sürüm hattına eklendi. / *CI runs the Active Learning tests, the worker end-to-end test and the window test (Linux, xvfb).*

## 1.4.0 (önerilen sürüm, 2026-12-05)

### Yayın hazırlığı (kullanıcıya hazır paket)
- **Yardım penceresi** altı sekmeye genişledi: Kılavuz, Fizik ve matematik (kısa teori: MLIP, optimizasyon, EOS, elastik sabitler, MD, MSD/RDF, titreşim, fonon, NEB, yüzey/kusur enerjileri), Kurulum, SSS / sorun giderme, Lisanslar (MIT + model ve paket lisansları), Hakkında ve güncelleme. Her sekmede arama; Türkçe / İngilizce.
- **Güncelleme denetimi:** Help > Güncellemeleri denetle (GitHub sürümlerine bakar; hiçbir şey kendiliğinden indirilmez). Açılışta denetim isteğe bağlıdır ve varsayılan olarak kapalıdır.
- `core/version.py`: sürüm numarası tek yerde.
- **Linux ve macOS kurulumu:** `installer/install.sh`, `installer/uninstall.sh`, `MLIP_Studio_Next.sh`, `MLIP_Studio_Next.command`; Linux'ta uygulama menüsü girişi. `INSTALL.md` üç sistemi de anlatır (Yardım > Kurulum'da da görünür).
- **Windows kurulum sihirbazı (.exe):** PyInstaller + Inno Setup (`packaging/`), kullanıcı hesabına kurulur; model motorları `install.ps1 -SkipGui -NoShortcuts` ile sihirbazdan ya da Başlat menüsünden kurulur. GitHub Actions (`packaging/github_workflow_release.yml`; `.github/workflows/` içine kopyalayın) etiket (`v*`) itildiğinde kurulum dosyasını ve SHA-256'yı yayına ekler.
- Sonuç raporu ve klasör açma işlemleri Linux/macOS'ta da çalışır; 3B görünümde fare tekerleği Linux'ta da çalışır; "Save PNG" düğmesi gerçekte PostScript kaydettiği için "Save PS" olarak adlandırıldı.
- Örnek (uydurma) veriler varsayılan olarak kapalıdır; `MLIP_DEMO_DATA=1` ile açılır. Proje boş başlar.
- Yeni test dosyası: `tests/test_release.py`.

Arayüz, tasarım çalışmasındaki A seçeneklerine göre yeniden düzenlendi. Hesap motoru ve kurallar 1.3.0 ile aynı.

### Hesap kurulumu penceresi (1A)
- Kurulum artık ayrı, geniş bir pencere: solda model ailesi ve modeller (veri, kuvvet türü, lisans), ortada Var / Dikkat / Yok işaretli hesap kutucukları ve "Hesap bilgisi", sağda seçili modelin kartı, iş akışı adımları ve Başlat / Kuyruğa ekle.
- Üst çubukta "⚙ Hesap kurulumu" düğmesi; Araçlar menüsünde Hesap kurulumu, Model kataloğu ve Uyumluluk tablosu.
- "Hesap kurulumu" sekmesi özet gösteriyor: model, lisans, yapı, adımlar, Başlat; altında çalışma günlüğü ve ilerleme. Hesap çalışırken Başlat kapalı.
- Üst çubuktaki "▶ Çalıştır" da başlatmadan önceki kontrolü yapıyor; seçim yoksa kurulum penceresini açıyor.

### Model kataloğu ve uyumluluk tablosu (2A)
- Model kataloğu: arama, aile / lisans / kuvvet türü / sistem süzgeci, gruplu liste, ayrıntı kartı (kapsam, çıktılar, lisans durumu, seçili yapı türü için Var / Dikkat / Yok sayıları), "Bu modeli seç", lisans metni, kendi modelini ekleme.
- Uyumluluk tablosu: 10 model grubu × tüm hesaplar, yapı türüne göre (kristal / yüzey / molekül). Başlığa tıklayınca grup modellere açılıyor; hücreye tıklayınca model ve hesap seçiliyor; üzerine gelince nedeni yazıyor.

### Hesaba özel giriş ekranları (3A)
- Her adımın "Ayarlar…" düğmesi o hesabın kendi ekranını açıyor: numaralı bölümler, canlı özet ve uyarılar.
- NEB: bitiş yapısı başlangıçla karşılaştırılıyor (atom sayısı, sıra, hücre, en çok yer değiştiren atomlar), üstten görünümde hareket oku, görüntü ve kuvvet hesabı sayısı, sabit atom sayısı.
- Adsorpsiyon: "Siteleri bul" (kristal yüklüyse önce yüzeyi oluşturur), siteleri tek tek seçme, üstten görünümde siteler, referans formülü. Seçilen siteler hesap motoruna gidiyor (`selected_sites`).
- Fonon: otomatik süper hücre, atom ve yer değiştirme sayısı, örgüden bant yolu. MD: NVE / NVT / NPT göstergesi, toplam süre (ps), kare sayısı, MSD / RDF bölümleri. Elastik: hesap sayısı ve gerinim düzeyleri, 2B notu.
- Diğer hesaplar için bölümlere ayrılmış kısa formlar ve özet (ör. frekansta titreşen atom ve hesap sayısı, boşlukta çıkarılan atom).

### Hesaba özel sonuç sayfaları (3A)
- Sonuç penceresinde her hesap türünün kendi sayfası: üstte ana sayılar, altta grafik ve tablolar; NEB (profil + görüntüler, TS kontrolü), adsorpsiyon (site tablosu, kayan adsorbat işaretli), fonon (bant + DOS, ısıl özellikler), elastik (Cij tablosu, VRH, özdeğerler), EOS, optimizasyon / hücre (yakınsama, hücre parametreleri), tek nokta (gerilme, atom başına enerji), frekans (minimum / geçiş durumu kontrolü), IR, TS, yüzey, boşluk, MD (sıcaklık-enerji, hacim-basınç, MSD, RDF).
- "Modele özgü çıktılar" sekmesi: manyetik momentler, dipol / yükler, belirsizlik (eşiği aşan atomlar renkli).
- Tabloyu CSV, grafiği PNG / SVG / PDF kaydetme; yapıyı 3B görünüme yükleme; adım klasörünü açma.

### Diğer
- Özet satırlarında "kararlı: True" yerine "evet / hayır".
- Yeni dosyalar: `ui/workbench/setup_window.py`, `catalog_windows.py`, `step_screens.py`, `ui_kit.py`, `services/i18n/strings_screens.py`. `compute_panel.py` ve `results_window.py` yeniden yazıldı.

## 1.3.0 (2026-12-05)

### Bütün modeller
- Hesap kurulumu sekmesinde kurulu paketlerdeki 55 hazır modelin hepsi listeleniyor: MACE 25 (MP-0, 0b, 0b2, 0b3, MPA-0, OMAT-0, MATPES, MH-0/1, OFF23, POLAR-1, OMOL-0, MDP, ANICC), SevenNet 9 (7net-0, l3i5, mf-0, mf-ompa, omat, omni, omni-i8, omni-i12), ORB 15 (Orb-v3 conservative/direct, OMat/MPA/OMol ve Orb-v2 ailesi), MatterSim 2, CHGNet 3. Adlar paket kaynaklarından doğrulandı.
- Kendi model dosyası: MACE (.model), SevenNet, MatterSim ve CHGNet (.pth).
- Modele özgü ayarlar: SevenNet veri kaynağı (modal), MACE-MH model başı (head), MACE-POLAR / MACE-OMOL / Orb-v3 OMol için toplam yük ve spin çokluğu; MACE için isteğe bağlı D3.

### Çoklu hesap ve iş akışı
- Birden çok hesap birlikte seçilebiliyor; program sırayı kuruyor, gereken ön adımları "otomatik" olarak ekliyor ve her adımın girdisini gösteriyor. Adımlar bir önceki adımın yapısını kullanıyor (kapatılabilir).
- Hazır iş akışları: kristal temel özellikler, yüzey ve adsorpsiyon, MD paketi, reaksiyon yolu.
- Her hesap seçili model ve yapı türü için Var / Dikkat / Yok olarak işaretleniyor; nedeni "Hesap bilgisi" kutusunda yazıyor. Yapı türü (kristal / yüzey-2B katman / molekül) dosyadan otomatik algılanıyor, elle değiştirilebiliyor.
- Başlatmadan önce kontrol: eksik girdiler başlatmayı engelliyor, "Dikkat" durumları onay istiyor, otomatik eklenen ve çıkarılan adımlar listeleniyor.
- Toplu çalıştırma (projedeki bütün yapılar) ve hata politikası (dur / bağımsız adımlarla devam et).
- Her adımın ayar penceresi (optimizer, fmax, sabit atomlar, MD termostat/barostat, NEB görüntü sayısı, interpolasyon, yay sabiti, teğet yöntemi...).

### Yeni hesaplar
- Elastik sabitler (3B Cij ve VRH modülleri, Born kararlılığı; yüzeyde 2B, N/m), fonon bant + DOS + ısıl özellikler (ASE Phonons), titreşim frekansı / ZPE / harmonik ısıl düzeltmeler, IR spektrumu (MACE-POLAR), NPT MD (MTK ve Berendsen; yüzeyde düzlem içi), NVE enerji kayması, MSD ve RDF aynı MD yörüngesinden, NEB / CI-NEB (IDPP, iki aşamalı NEB→CI-NEB, ODE optimizer, TS'de sanal frekans kontrolü), dimer ile TS arama, adsorpsiyon enerjisi (site bulma ve gaz referansları), yüzey enerjisi, boşluk oluşum enerjisi.
- Modele özgü çıktılar her adımda kaydediliyor: CHGNet manyetik momentleri, MACE-POLAR dipol / Fukui, MACE komitesi ve Orb-v3 belirsizlik tahmini.
- Sonuç penceresi: adım listesi, sayılar, uyarılar ve her adım için grafik; `summary.md` ve `results.json` iş klasörüne yazılıyor.
- Bu sürümde yok: ısıl iletkenlik (BTE) ve ince ayar. Arayüzde görünüyorlar, "bu sürümde yok" olarak işaretli.

### Dil
- Üst menüde "Dil / Language": Türkçe ve İngilizce. Seçim `~/.mlip_studio/settings.json` dosyasında saklanıyor; ilk açılışta sistem dili Türkçeyse Türkçe başlıyor.

### Teknik
- Hesap motoru ayrı bir betik oldu (`services/calculators/mlip_worker.py`); eski (v1.2) kuyruk işleri de çalışmaya devam ediyor.
- Yeni modüller: `core/models/model_registry.py`, `core/workflow/` (hesap kataloğu, yapı türü, uygunluk kuralları, planlayıcı, ayarlar, ön kontrol), `services/i18n/i18n.py`, `ui/workbench/step_dialogs.py`, `ui/workbench/results_window.py`.
- Kurulum değişmedi; yeni paket gerekmiyor.

## 1.2.0 (2026-12-05)

### Yeni model: CHGNet
- CHGNet (chgnet 0.4.2) hesap paneline eklendi; seçilebilir sürümler `0.3.0` (MPtrj, varsayılan), `r2scan` (MP-r2SCAN transfer learning) ve `0.2.0` (eski). Model ağırlıkları paketle birlikte geldiği için ilk hesapta indirme yapılmaz.
- Kendi ortamında çalışır (`%LOCALAPPDATA%\MLIPStudioNext\envs\chgnet`); `Install.bat` bu ortamı da kurar ve test eder. Windows için hazır paket olduğundan C++ derleyicisi gerekmez.
- Lisans: BSD-3-Clause (LBNL Modified BSD); akademik ve ticari kullanıma açık. Model kartı, yardım metni ve lisans dosyaları güncellendi.

### Kurulum
- **Tek tıkla Windows kurulumu** (`Install.bat` → `installer/install.ps1`): Python 3.12'yi (yoksa), PyTorch için gereken Microsoft Visual C++ Redistributable'ı (yoksa; lisansı kullanıcı Microsoft'un penceresinde onaylar) ve isteğe bağlı olarak MatterSim için Microsoft C++ Build Tools'u indirir. İndirilen kurulum dosyalarının dijital imzası doğrulanır.
- Her model için ayrı ortam, `%LOCALAPPDATA%\MLIPStudioNext\envs` altında; sürümler `installer/requirements/*.txt` dosyalarında Windows ve Python 3.12 için sabitlendi (torch 2.15.0 CPU, mace-torch 0.3.17, orb-models 0.5.5, sevenn 0.13.0, mattersim 1.2.5).
- Kurulumdan sonra her ortamda uygulamanın kullandığı içe aktarmalar denenir (`installer/check_env.py`); PyTorch DLL hatası ayrıca tanınır ve çözüm önerilir.
- Masaüstü ve Başlat menüsü kısayolları; `MLIP_Studio_Next.bat` başlatıcısı; `Uninstall.bat` ile kaldırma.
- Yeniden çalıştırma güvenli: güncel ortamlar atlanır, paket listesi değişen ortamlar güncellenir.

### Uyumluluk düzeltmeleri
- **Açılış hatası düzeltildi:** `main_window.py` ve `workbench_window.py` tanımsız bir değişken (`p_w`) kullanıyordu; `MLIP_STUDIO_ROOT` ortam değişkeni tanımlı değilse iki pencere de açılırken çöküyordu.
- ORB: `ORBCalculator` hem orb-models ≤ 0.5 (`orb_models.forcefield.calculator`) hem ≥ 0.6 (`orb_models.forcefield.inference.calculator`) yolundan yüklenir.
- MACE: `mace_mp`, `mace_off`, `mace_polar` artık yalnızca gerektiğinde içe aktarılır; eski mace-torch ile MACE-MP/OFF hesapları çalışır.
- SevenNet: `sevenn.calculator` kullanılır (eski `sevenn.sevennet_calculator` yedek).
- SevenNet: `7net-mf-ompa` çok kaynaklı bir model ve veri kaynağı (`modal`) belirtilmeden çalışmıyordu ("modal argument missing" hatası). Artık `7net-mf-ompa:mpa` ve `7net-mf-ompa:omat24` seçenekleri var ve seçilen kaynak modele iletiliyor.
- MatterSim: seçilen kontrol noktası (1M / 5M) gerçekten yüklenir; önceden arayüz 5M gösterirken 1M modeli çalışıyordu. 1M seçeneği eklendi.
- Bir modelin ortamı kurulu değilse hesap başka bir modelin ortamında sessizce çalıştırılmaz; açık bir hata mesajı verilir.
- Ortam konumları: önce `MLIP_<AD>_PYTHON`, sonra uygulama klasörü, en son eski `~/<ad>_env` konumu (eski kurulumlar çalışmaya devam eder).

### Lisans ve gizlilik
- Lisans artık model sürümüne göre gösterilir. MACE-OMAT-0, MACE-MATPES, MACE-OFF23 ve MACE-POLAR ASL (yalnızca akademik, ticari olmayan kullanım) olarak işaretlendi.
- "License Check" artık lisansı kullanıcı adına kabul etmiyor; ASL lisanslı bir model ilk kez çalıştırılmadan önce lisans metni gösterilip açık onay isteniyor. Onay `~/.mlip_studio/accepted_licenses.json` dosyasında tutulur.
- Etiket düzeltmeleri: SevenNet MIT (önce Apache-2.0 yazıyordu), CHGNet BSD-3-Clause (LBNL; önce "Modified MIT" yazıyordu), MACE-MP eğitim verisi sürüme göre gösteriliyor.
- Ollama: varsayılan model yerel `qwen2.5:14b`. Adı `:cloud` / `-cloud` ile biten modellerin Ollama'nın sunucularında çalıştığı gizlilik notunda yazıyor ve ilk kullanımda uyarı veriliyor.
- Kişisel klasör yolları kaldırıldı (`connectors.py` içindeki Obsidian yolu, durum dosyasındaki kullanıcı yolu).
- Uygulama adı her yerde "MLIP Studio Next" (önce bazı pencerelerde "MACE Studio NEXT"); "Hakkında" penceresindeki yazarlar `CITATION.cff` ile aynı.
- `THIRD_PARTY_LICENSES.md` eklendi.

### Diğer
- Bozulmuş Türkçe karakterler onarıldı (`help_content.py`, `translator.py`, `main_window.py`, `workbench_window.py`, README, CITATION).
- Depoya yanlışlıkla eklenmiş `.pyc` dosyaları kaldırıldı.

### Yazarların karar vermesi gerekenler
- `LICENSE` dosyasındaki telif satırı yalnızca bir yazarı, `CITATION.cff` ise iki yazarı listeliyor. Katkı sahiplerinin hepsini telif satırına eklemek ya da "MLIP Studio Next contributors" yazmak yazarların kararıdır; bu sürümde değiştirilmedi.
- Model kartındaki RMSE değerlerinin kaynağı belirtilmeli.
