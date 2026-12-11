# MLIP Active Learning Studio — Kullanım Kılavuzu / User Guide

<!-- TR -->
## Türkçe

### Bu program ne yapar?

Makine öğrenmeli potansiyelinizi (MLIP) **az sayıda DFT hesabıyla** geliştirir. Program, aday yapılar arasında modelin en çok yanıldığı ve birbirine en az benzeyenleri seçer; siz bunları CASTEP ile hesaplarsınız; program sonuçları okuyup MACE modelini ince ayarlar ve turu yeniden başlatır. Hangi yapının neden seçildiği her satırda yazılır; makale için yöntem metni taslağı otomatik hazırlanır.

Program **CASTEP'i çalıştırmaz.** Girdi dosyalarını hazırlar, hesabı siz Materials Studio'da (veya komut satırında) yaparsınız, çıktıyı program geri okur.

### Bir tur, yedi adım

Üstteki şerit adımları gösterir, "Şu an ne yapmalıyım?" kutusu sıradaki işi söyler, **Yap** düğmesi onu çalıştırır.

1. **Havuz:** aday yapıları ekleyin (CIF, xyz, MD kareleri; isterseniz rastgele kaydırma/gerinim ile türetin). Atomları çok yakın yapılar ve kopyalar elenir.
2. **Modeller:** komite için model seçin (varsayılan MACE-MP medium). İlk turda hazır temel model kullanılır, eğitim gerekmez.
3. **Belirsizlik:** komite her yapının kuvvetlerini hesaplar. Yapının puanı, komite üyelerinin kuvvet vektörleri arasındaki en büyük atom başına standart sapmadır (eV/Å).
4. **Seçim:** belirsiz ve birbirinden farklı yapılar seçilir. Alt eşiğin altındakiler "model zaten biliyor" diye elenir; üst eşiğin üstündekiler **fiziksel olmayabilir** diye işaretlenir ve DFT'ye gönderilmeden önce sizin kontrolünüzü ister. Her satırın "Neden" sütunu sayıları gösterir.
5. **DFT:** program her yapı için bir klasör hazırlar (`.cell`, `.param`, `.cif`, toplu çalıştırma betiği ve `MATERIALS_STUDIO_ADIMLAR.txt`). Hesabı yapıp `.castep` dosyalarını klasörlere koyun, **CASTEP çıktılarını yükle**'ye basın.
6. **İnce ayar:** etiketli yapılarla MACE ince ayarlanır (üç tohumlu komite). Doğrulama yapılarında hata önce/sonra gösterilir, kısa bir MD kararlılık testi yapılır.
7. **Rapor ve yeni tur:** yöntem metni (Türkçe ve İngilizce) yazılır; **Turu bitir** sonra yeni turu açar.

### DFT hesabı için kurallar

- **Aynı ayarlar herkese:** fonksiyonel, kesme enerjisi, k-nokta aralığı ve pseudopotansiyel tüm yapılarda aynı olmalıdır; aksi hâlde etiketler birbiriyle uyumsuz olur. Program ayarları "DFT profili" olarak kaydeder ve içe aktarırken `.castep` dosyasıyla karşılaştırıp uyarır.
- Varsayılan profil Materials Studio 2017 "Fine" kalitesine göre (PBE, 571,4 eV, k-aralığı 0,04 1/Å) ayarlıdır. **Kesme enerjisi elemente göre değişir**; başka bir sistemde profilinizi kendi hesabınıza göre güncelleyin.
- Materials Studio'da hücreyi ve atomları **değiştirmeyin**, "Stress" kutusunu işaretleyin. Program hücreyi yeniden yönlendirmişse kuvvetleri ve gerilmeyi kendisi geri döndürür.
- Yakınsamamış ya da yarım kalan hesaplar etiket olarak alınmaz; neden listelenir ve yapı seçili kalır, yeniden çalıştırabilirsiniz.
- DMol3 ve CASTEP etiketlerini aynı projede **karıştırmayın.**

### Sonuçları nasıl okumalı?

- **Aynı modelin önce/sonrası:** temel model (örn. MACE-MP-medium) tek başına ve ince ayarlı üç tohumun ortalaması (aralığıyla), doğrulama yapılarında; kuvvet, **stres** ve enerji (sabit kayma çıkarılmış). Komite ortalaması ayrı bir satırdır, çünkü komitede başka model aileleri de olabilir. Stres hatası belirgin artarsa ekran uyarır. Varsayılan **stres ağırlığı 30**'dur (MACE'in 1'i, az sayıda etiketle stresi bozabiliyor); İnce ayar sekmesinden değiştirilebilir.
- **Enerji hatası:** CASTEP ile model arasındaki sabit kayma çıkarılarak verilir; tek bileşimli (örn. yalnız TiO₂) veride Ti ve O'nun ayrı referans enerjileri belirlenemez.
- **Kuvvet RMSE (önce/sonra):** doğrulama yapılarında hata. Doğrulama yapıları rastgele seçilir ve eğitimde hiç kullanılmaz; bu yüzden rapordaki hata dürüsttür. En az 10 doğrulama yapısı ayırın; 5 yapıyla sonuç kabadır.
- **Kalibrasyon (Spearman):** komite sapmasının gerçek hatayla uyumu. 1'e yakın iyidir; küçük doğrulama kümelerinde yanıltıcı olabilir. Zayıfsa eşikleri buna göre okuyun.
- **"Bitti":** doğrulama hatası hedefin (varsayılan 0,05 eV/Å) altına inince çıkan bir **öneridir**; karar sizindir.
- **Kararlılık testi:** yeni modelle kısa MD; atom çakışması ve enerji sürüklenmesi denetlenir. Geçmesi uzun MD'nin kararlı olacağını garanti etmez.

### Sınırlar (v1.5.0)

- İnce ayar yalnız **MACE** içindir; SevenNet, ORB ve MatterSim sonraki sürümlerde.
- Komite aynı temel modelden türediği için üyeler birlikte yanılabilir; belirsizlik gerçek hatayı küçümseyebilir. Kalibrasyon satırı buna işarettir.
- Çeşitlilik ölçüsü element çiftlerine ayrılmış mesafe histogramıdır; kimyasal çevre farklarının tamamını yakalamaz.
- Program CASTEP'i çalıştırmaz ve hesap kümesine bağlanmaz.
- **Replay** yöntemi MACE'in temel veri kümesinden örnek karıştırır ve CPU'da çok yavaştır; program varsayılan olarak 300 yapı karıştırır. Önce **naive** yöntemini deneyin.
- Küçük (5 yapılık) bir doğrulama kümesi ve çok bozulmuş yapılar denge yakınındaki doğruluk hakkında bilgi vermez; MD karelerinden doğrulama yapıları ekleyin.
- ASL lisanslı MACE modelleri yalnız akademik, ticari olmayan kullanım içindir.

### Dosyalar

Proje klasöründe `pool/`, `rounds/round_001/` (komite sonucu, seçim tablosu, açıklamalar, `castep/` iş klasörleri), `labeled/` (etiketli veri, `.extxyz`), `profile/dft_profile.json`, `report/` bulunur. Hiçbir şey üzerine yazılmaz; her adımdan sonra kaydedilir, programı kapatıp açtığınızda kaldığınız yerden devam edersiniz.

### Sorun giderme

- *"CASTEP dosyasındaki hücre farklı":* mesaj a, b, c, α, β, γ için dosyadaki ve beklenen değerleri ve farkı verir. Fark büyükse büyük olasılıkla başka bir yapının ya da başka bir turun `.castep` dosyasını seçtiniz, ya da Materials Studio hücreyi değiştirdi; küçükse yuvarlama farkıdır. Programın yazdığı CIF'i hiç düzenlemeden içe aktarın.
- *Profil uyarısı:* `.castep` dosyasındaki kesme enerjisi/fonksiyonel, DFT profilindekinden farklı. Ya hesabı profile göre yenileyin ya da profili hesaba göre güncelleyin; ikisini karıştırmayın.
- *İnce ayar komutu bulunamadı:* MACE ortamı kurulu değildir veya sürümü eski; **Install.bat**'ı yeniden çalıştırın.
- Log sekmesinde sağ tık: tümünü seç / kopyala / kaydet. Hata bildirirken log'u ekleyin.

### Atıf

Yöntem metni taslağı CASTEP, ASE ve MACE için kaynakları listeler. Programı kullandığınızı belirtmek için Help > Hakkında bölümündeki atıf metnini kullanın.

<!-- EN -->
## English

### What does this program do?

It improves your machine-learning interatomic potential (MLIP) with **as few DFT calculations as possible**. From a pool of candidate structures it picks those where the model is least certain and which differ most from each other; you compute them with CASTEP; the program reads the results, fine-tunes a MACE model and starts the next round. Every pick comes with its reason, and a draft of the methods text for your paper is written automatically.

The program **does not run CASTEP.** It prepares the input files, you run the calculation in Materials Studio (or on the command line), and the program reads the output back.

### One round, seven steps

The strip at the top shows the steps, the "What should I do now?" box names the next job, and the **Do it** button runs it.

1. **Pool:** add candidate structures (CIF, xyz, MD frames; optionally generate variants by random displacement or strain). Structures with atoms too close and duplicates are removed.
2. **Models:** choose the committee (default MACE-MP medium). The first round uses ready-made foundation models; no training is needed.
3. **Uncertainty:** the committee computes the forces of every structure. A structure's score is the largest per-atom standard deviation of the force vector across committee members (eV/Å).
4. **Selection:** uncertain and mutually different structures are picked. Those below the lower threshold are dropped as "already known"; those above the upper threshold are flagged because they **may be unphysical** and need your check before DFT. The "Why" column shows the numbers.
5. **DFT:** the program prepares one folder per structure (`.cell`, `.param`, `.cif`, a batch script and `MATERIALS_STUDIO_STEPS.txt`). Run the calculations, put the `.castep` files in the folders and press **Load CASTEP outputs**.
6. **Fine-tuning:** MACE is fine-tuned on the labelled structures (three seeds form the next committee). The error on the validation structures is shown before and after, and a short MD stability test is run.
7. **Report and next round:** methods text (Turkish and English) is written; **Close round** opens the next one.

### Rules for the DFT calculations

- **The same settings for every structure:** functional, cut-off energy, k-point spacing and pseudopotentials must be identical, otherwise the labels are inconsistent. The program stores them as the "DFT profile" and compares them with each `.castep` file on import.
- The default profile matches Materials Studio 2017 "Fine" quality (PBE, 571.4 eV, k-spacing 0.04 1/Å). **The cut-off depends on the elements**; for another system, update the profile to match your own calculation.
- In Materials Studio do **not** change the cell or the atoms, and tick "Stress". If the cell was re-oriented, the program rotates forces and stress back itself.
- Unconverged or unfinished calculations are not used as labels; the reason is listed and the structure stays selected so you can rerun it.
- **Do not mix** DMol3 and CASTEP labels in one project.

### Reading the results

- **Same model before/after:** the foundation model alone (e.g. MACE-MP-medium) against the mean of the three fine-tuned seeds (with their range) on the validation structures: force, **stress** and energy (constant offset removed). The committee mean is a separate line because the committee can hold other model families. The window warns if the stress error rises clearly. The default **stress weight is 30** (MACE's 1 can degrade stress when few labels exist); change it on the Fine-tune tab.
- **Energy error:** given with the constant offset between CASTEP and the model removed; for single-composition data (e.g. TiO₂ only) separate reference energies for Ti and O cannot be determined.
- **Force RMSE (before/after):** the error on validation structures. They are chosen at random and never used in training, so the reported error is honest. Keep at least 10 validation structures; with 5 the result is rough.
- **Calibration (Spearman):** how well the committee spread follows the real error. Close to 1 is good; it can mislead on small validation sets.
- **"Done":** a **suggestion** shown when the validation error falls below the target (default 0.05 eV/Å); the decision is yours.
- **Stability test:** a short MD with the new model; atom overlaps and energy drift are checked. Passing does not guarantee that long MD will be stable.

### Limits (v1.5.0)

- Fine-tuning is **MACE only**; SevenNet, ORB and MatterSim come in later versions.
- The **replay** method mixes in samples from MACE's foundation data and is very slow on CPU; the program mixes 300 structures by default. Try **naive** first.
- A small validation set (5 structures) of strongly distorted structures says little about accuracy near equilibrium; add validation structures taken from MD frames.
- The committee derives from one foundation model, so its members can be wrong together and the uncertainty can understate the real error. The calibration line is the warning sign.
- Diversity uses element-resolved distance histograms and does not capture every difference in chemical environment.
- The program does not run CASTEP or connect to a compute cluster.
- ASL-licensed MACE models are for academic, non-commercial use only.

### Files

The project folder holds `pool/`, `rounds/round_001/` (committee result, selection table, explanations, `castep/` job folders), `labeled/` (labelled data, `.extxyz`), `profile/dft_profile.json` and `report/`. Nothing is overwritten; the project is saved after every step, so after closing the program you continue where you stopped.

### Troubleshooting

- *"unit cell in the .castep file differs":* the message gives the file and expected values and the difference for a, b, c, alpha, beta, gamma. A large difference usually means the `.castep` file belongs to another structure or round, or Materials Studio changed the cell; a small one is rounding. Import the CIF written by the program without editing it.
- *Profile warning:* cut-off or functional in the `.castep` file differs from the DFT profile. Either rerun the calculation with the profile or update the profile to match it; do not mix the two.
- *Fine-tuning command not found:* the MACE environment is missing or too old; run **Install.bat** again.
- Right-click in the Log tab: select all / copy / save. Attach the log when you report a problem.

### Citation

The methods draft lists the references for CASTEP, ASE and MACE. To cite the program itself use the citation text in Help > About.
