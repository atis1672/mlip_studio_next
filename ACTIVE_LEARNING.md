# MLIP Active Learning Studio — Kullanım Kılavuzu / User Guide

<!-- TR -->
## Türkçe

### Bu program ne yapar?

Makine öğrenmeli potansiyelinizi (MLIP) **az sayıda DFT hesabıyla** geliştirir. Program, aday yapılar arasında modelin en çok yanıldığı ve birbirine en az benzeyenleri seçer; siz bunları CASTEP ile hesaplarsınız; program sonuçları okuyup MACE modelini ince ayarlar ve turu yeniden başlatır. Hangi yapının neden seçildiği her satırda yazılır; makale için yöntem metni taslağı otomatik hazırlanır.

Program girdi dosyalarını hazırlar. CASTEP bilgisayarınızda kuruluysa (Materials Studio) **"Yap" düğmesi CASTEP'i çalıştırır** ve sonuçları denetleyip etiket olarak alır; kurulu değilse hesabı siz Materials Studio'da (veya komut satırında) yaparsınız, çıktıyı program geri okur. Ayrıntı: "DFT'yi programdan çalıştırma" bölümü.

### Önce bunu okuyun: dikkat edilecek on nokta

> **1. Aynı DFT ayarı, her yapıda.** Fonksiyonel, kesme enerjisi, k-nokta aralığı ve pseudopotansiyel tüm yapılarda aynı olmalı. Biri farklıysa etiketler birbiriyle uyumsuz olur ve model bozulur.

> **2. Dosya adlarını değiştirmeyin.** Program, `.castep` dosyasının adından yapıyı tanır (örn. `s000001.castep`). Yeniden adlandırılan dosya "bu havuzun yapısı değil" diye reddedilir.

> **3. Materials Studio'da hücreyi ve atomları değiştirmeyin.** Programın yazdığı CIF'i düzenlemeden hesaplayın; simetri azaltma, ilkel hücreye geçme ve geometri optimizasyonu hücreyi değiştirir. "Stress" kutusunu işaretleyin; işaretlemezseniz etiketlerde gerilme olmaz ve gerilme hatası ölçülemez.

> **4. Mümkünse en az 10 doğrulama yapısı ayırın.** "Doğrulama yapısı sayısı" kutusu DFT maliyetini düşük tutmak için varsayılan olarak 5'tir; 10'dan azıyla sonuç yalnız kaba bir fikir verir ve sonuç ekranı bunu uyarır. Doğrulama yapıları da DFT hesabı gerektirir, bunu bütçenize katın.

> **5. "Fiziksel olmayabilir" işaretli yapılara DFT'den önce bakın.** Atomları çok yakın ya da aşırı bozulmuş yapıda SCF yakınsamaz ve hesap boşa gider. Şüpheli yapıyı seçimden çıkarın.

> **6. Eski turun dosyalarını yüklemeyin.** Bir klasörde önceki turlardan kalan `.castep` dosyaları varsa bunları seçmeyin; "başka yapı", "zaten yüklendi" ya da "hücre farklı" uyarısı alırsınız.

> **7. Yakınsamayan hesap etiket olmaz.** Program onu reddeder ve yapı seçili kalır; hesabı düzeltip yeniden çalıştırın. Reddedilen dosya sayısı ve nedeni Log'da yazar.

> **8. "Bitti" bir öneridir, kanıt değildir.** Doğrulama hatası hedefin altına inse bile sonucu doğrulama yapılarının sayısı ve türüyle birlikte değerlendirin. Karar sizindir.

> **9. İnce ayar için önce naive yöntemini kullanın.** Replay ve LoRA deneyseldir, gerçek veriyle yeterince denenmedi; replay CPU'da çok yavaştır.

> **10. İnce ayar sırasında bilgisayar uykuya girmesin.** CPU'da ince ayar uzun sürebilir. Güç ayarlarından uykuyu kapatın, programı kapatmayın. Kapanırsa o ince ayar yeniden başlar; etiketli veriniz zarar görmez.

### Hızlı başlangıç (ilk kez kullananlar için)

1. **Önce deneyin:** üstteki **Örnekle dene** düğmesine basın. CASTEP gerekmez; tüm döngü birkaç dakikada, ekrandaki adımlarla gösterilir. Örnekteki sayılar gerçek bir malzemeye ait değildir, yalnız akışı gösterir.
2. **Kendi çalışmanız için:** **Yeni proje**'ye basın, boş bir klasör seçin ve proje adını yazın.
3. **Havuz** sekmesinde **Dosya ekle…** ile yapılarınızı ekleyin (CIF, xyz, MD kareleri).
4. Her adımda **Şu an ne yapmalıyım?** kutusu sıradaki işi söyler; **Yap** düğmesi onu çalıştırır. Takılırsanız bu kutuya bakın.
5. Önceki çalışmanıza dönmek için **Proje aç** ve proje klasörünü seçin.

### Bir tur, yedi adım

Üstteki şerit adımları gösterir, "Şu an ne yapmalıyım?" kutusu sıradaki işi söyler, **Yap** düğmesi onu çalıştırır.

1. **Havuz:** aday yapıları ekleyin. İyi bir havuz çeşitlidir: denge yapısı, farklı sıcaklıklardaki MD kareleri, kusurlu ya da yüzeyli yapılar. İsterseniz rastgele kaydırma/gerinim ile türetilmiş kopyalar ekleyebilirsiniz.
   - Atomları çok yakın yapılar, kopyalar ve 300 atomdan büyük yapılar elenir. Eklenemeyen her dosya, nedeniyle birlikte bir kutuda listelenir (ör. "502 atom: DFT maliyeti çok yüksek (sınır 300)") ve Log'a da yazılır.
   - *300 atom sınırı yalnız bu programda:* buradaki yapılar DFT'ye gider ve büyük hücrede DFT çok pahalıdır. **Workbench'te atom sınırı yok;** büyük bir yapıyı (ör. 502 atomluk MIL-125) orada MLIP ile gevşetebilir, MD ya da EOS yapabilirsiniz. Kutudaki "Workbench'i aç" düğmesi Workbench'i açar.
   - *Dikkat:* havuza yalnız aşırı bozulmuş yapılar koymayın; model denge yakınında nasıl davrandığını öğrenemez.
   - **Monte Carlo** sekmesi: seçtiğiniz modelle Metropolis örneklemesi yapıp havuza aday kareler ekler. Yalnız tur başlamadan önce çalışır. Model bir bölgede yanlışsa zincir orada toplanabilir; bu yüzden üretilen kareler sonraki adımda yine belirsizlikle süzülür. Yalnız Demo modelle sınanmıştır; gerçek modelle ilk denemede küçük sayılarla başlayın.
2. **Modeller:** komite için en az iki model seçin (varsayılan MACE-MP medium). İlk turda hazır temel modeller kullanılır, eğitim gerekmez. Modeller ilk kullanımda indirilebilir, bağlantı gerekebilir.
3. **Belirsizlik:** komite her yapının kuvvetlerini hesaplar. Yapının puanı, komite üyelerinin kuvvet vektörleri arasındaki en büyük atom başına standart sapmadır (eV/Å). Büyük havuzda CPU'da zaman alır; **İptal** düğmesi vardır.
4. **Seçim:** belirsiz ve birbirinden farklı yapılar seçilir.
   - Alt eşiğin altındakiler "model zaten biliyor" diye elenir.
   - Üst eşiğin üstündekiler **fiziksel olmayabilir** diye işaretlenir ve DFT'den önce sizin kontrolünüzü ister.
   - Her satırın "Neden" sütunu seçimin sayılarını gösterir. Satıra sağ tıklayıp kopyalayabilirsiniz.
   - Yöntem kutusunda varsayılan **committee**'dir; **D-optimallik (deneysel)** yapı parmak izleri üzerinde en çok yeni bilgi getiren yapıları seçer. Hangisinin doğrulama hatasını daha çok düşürdüğü gerçek DFT ile henüz karşılaştırılmadı.
5. **DFT:** **CASTEP girdilerini hazırla**'ya basın. Program her yapı için bir klasör yazar (`.cell`, `.param`, `.cif`, toplu çalıştırma betiği ve `MATERIALS_STUDIO_ADIMLAR.txt`). Hesabı yapın, `.castep` dosyalarını klasörlere koyun, **CASTEP çıktılarını yükle**'ye basın ve dosyaları seçin.
   - Yükleme sonunda Log "kaç dosya yüklendi, kaç tanesi reddedildi" ve "Etiketli yapı sayısı şimdi" satırlarını yazar. Hiç dosya yüklenmediyse DFT adımında kalırsınız; nedenler Log'daki REJECTED satırlarındadır.
6. **İnce ayar:** etiketli yapılarla MACE ince ayarlanır (üç tohum yeni komiteyi oluşturur). Doğrulama yapılarında hata önce/sonra gösterilir, kısa bir MD kararlılık testi yapılır.
   - Varsayılanlar: 40 epoch, öğrenme oranı 0,01, stres ağırlığı 30. İnce ayar sekmesinden değiştirilebilir; pencere CPU'da tahmini süreyi uyarır.
7. **Rapor ve yeni tur:** **Rapor yaz** yöntem metnini (Türkçe ve İngilizce) üretir; **Turu bitir** yeni turu açar. DFT'ye gönderilmemiş seçili yapılar havuza döner. Kapatılmış turu, başka ayarlarla yeniden ince ayarlamak için tekrar açabilirsiniz.

### DFT hesabı için kurallar

- **Aynı ayarlar herkese:** program ayarları "DFT profili" olarak kaydeder ve içe aktarırken her `.castep` dosyasıyla karşılaştırıp uyarır.
- Varsayılan profil Materials Studio 2017 "Fine" kalitesine göre (PBE, 571,4 eV, k-aralığı 0,04 1/Å) ayarlıdır. **Kesme enerjisi elemente göre değişir**; başka bir sistemde profilinizi kendi hesabınıza göre güncelleyin.
- Materials Studio'da hücreyi ve atomları **değiştirmeyin**, "Stress" kutusunu işaretleyin. Program hücreyi yeniden yönlendirmişse kuvvetleri ve gerilmeyi kendisi geri döndürür.
- Yakınsamamış ya da yarım kalan hesaplar etiket olarak alınmaz; neden listelenir ve yapı seçili kalır, yeniden çalıştırabilirsiniz.
- Bir projede **tek DFT kodu** kullanılır: CASTEP, VASP, DMol³ (deneysel) ya da Quantum ESPRESSO. İlk etiketten sonra öbürleri reddedilir, çünkü iki kodun enerjileri aynı sıfır noktasında değildir.

### Sonuçları nasıl okumalı?

- **Aynı modelin önce/sonrası:** temel model (örn. MACE-MP-medium) tek başına ve ince ayarlı üç tohumun ortalaması (aralığıyla), doğrulama yapılarında; kuvvet, **stres** ve enerji (sabit kayma çıkarılmış). Komite ortalaması ayrı bir satırdır, çünkü komitede başka model aileleri de olabilir. Stres hatası belirgin artarsa ekran uyarır. Varsayılan **stres ağırlığı 30**'dur (MACE'in 1'i, az sayıda etiketle stresi bozabiliyor).
- **Enerji hatası:** CASTEP ile model arasındaki sabit kayma (E0) çıkarılarak verilir; tek bileşimli (örn. yalnız TiO₂) veride Ti ve O'nun ayrı referans enerjileri belirlenemez, bu yüzden mutlak enerji hatasına değil kuvvet ve stres hatasına bakın.
- **Kuvvet RMSE (önce/sonra):** doğrulama yapılarında hata. Doğrulama yapıları rastgele seçilir ve eğitimde hiç kullanılmaz; bu yüzden rapordaki hata dürüsttür. Sayı küçükse (10'dan az) ekran uyarır.
- **Kalibrasyon (Spearman):** komite sapmasının gerçek hatayla uyumu. 1'e yakın iyidir; küçük doğrulama kümelerinde yanıltıcı olabilir. Zayıfsa belirsizlik eşiklerine fazla güvenmeyin.
- **"Bitti":** doğrulama hatası hedefin (varsayılan 0,05 eV/Å) altına inince çıkan bir **öneridir**; karar sizindir.
- **Kararlılık testi:** yeni modelle kısa MD; atom çakışması ve enerji sürüklenmesi denetlenir. Geçmesi uzun MD'nin kararlı olacağını garanti etmez.
- **Güven aralığı (bootstrap):** doğrulama yapıları yeniden örneklenerek kuvvet hatası ve önce/sonra farkı için %95 aralık verilir. Aralık sıfırı içeriyorsa fark anlamlı değildir; yapı sayısı küçükse aralığın kendisi de güvenilir değildir.
- **Simetri ve enerji korunumu sınamaları:** model, yapı ötelendiğinde veya döndürüldüğünde aynı enerjiyi vermelidir; kısa NVE koşusunda toplam enerji kaymamalıdır. Eşikler tahmindir. Geçmek doğruluk kanıtı değil, tutarlılık işaretidir.

### Kesinti ve kurtarma

- **Her adımdan sonra proje kaydedilir.** Etiketli veri, havuz, DFT profili ve proje dosyası önce geçici dosyaya yazılıp yerine konur; kayıt sırasında kapanma yarım dosya bırakmaz.
- **Programı DFT beklerken kapatabilirsiniz.** Açınca kaldığınız yerden devam edersiniz.
- **İçe aktarma ortasında kapanırsa**, proje açılırken program durumu onarır ve ne yaptığını Log'a `[INFO]` satırı olarak yazar.
- **İnce ayar sırasında kapanırsa** o ince ayar yeniden başlar; etiketli veri korunur. İnce ayar bitip doğrulama hata verirse eğitilen modeller **kaybolmaz**; neden sonuç notlarında görünür.
- **Büyük bir değişiklikten önce** (örn. replay ya da LoRA denemek) proje klasörünün bir kopyasını alın.

### Sık yapılan hatalar

- `.castep` ya da CIF dosyasını yeniden adlandırmak.
- Programın yazdığı CIF'i Materials Studio'da açıp kaydetmek (hücre ya da simetri değişir).
- Bazı yapılarda farklı kesme enerjisi ya da k-aralığı kullanmak.
- Stress'i işaretlemeden hesaplamak.
- Doğrulama yapılarını eğitime katmaya çalışmak ya da çok az doğrulama yapısı ayırmak.
- Önceki turun `.castep` dosyalarını yeni ture yüklemek.
- Yalnız komite ortalamasına bakıp temel modelle aynı-model karşılaştırmasını görmezden gelmek.
- Replay ya da LoRA'yı ilk deneme olarak seçmek.
- Proje klasörünü program açıkken taşımak ya da içindeki dosyaları elle düzenlemek.

### Kısa sözlük

- **Havuz:** aday yapıların tamamı. **Tur:** seçimden ince ayara kadar bir döngü.
- **Komite:** birlikte tahmin yapan birkaç model; birbirinden ayrılmaları belirsizliktir.
- **Etiket:** DFT'den gelen enerji, kuvvet ve gerilme. **Etiketli veri:** etiketleri olan yapılar.
- **Doğrulama yapıları:** eğitimde kullanılmayan, yalnız modelin doğruluğunu ölçmek için ayrılan etiketli yapılar.
- **İnce ayar:** hazır temel modeli sizin etiketlerinizle yeniden eğitmek. **Naive:** yalnız kendi etiketlerinizle ince ayar.

### Sınırlar (v2.0)

- İnce ayar **MACE** ve **SevenNet** (SevenNet-0, yalnız naive) içindir; ORB ve MatterSim yok. SevenNet ince ayarı gerçek DFT verisinde henüz ölçülmedi.
- Komite aynı temel modelden türediği için üyeler birlikte yanılabilir; belirsizlik gerçek hatayı küçümseyebilir. Kalibrasyon satırı buna işarettir.
- Çeşitlilik ölçüsü element çiftlerine ayrılmış mesafe histogramıdır; kimyasal çevre farklarının tamamını yakalamaz.
- Program yalnız bilgisayarınızda kurulu CASTEP'i çalıştırır; hesap kümesine bağlanmaz. Küme için "HPC paketi" (girdiler, SHA-256 listesi, örnek Slurm betiği) hazırlanır; sonuçlar "Dış sonuçları içe al" ile ya da komut satırıyla alınır.
- VASP okuma, gerçek bir VASP çıktısıyla değil, ASE'nin okuyucusu ve testte üretilen yapay `vasprun.xml` ile sınandı. İlk gerçek VASP sonuçlarını alırken Log'daki uyarıları okuyun.
- Quantum ESPRESSO okuması resmi QE test takımının gerçek çıktılarıyla sınandı; programın yazdığı `.pwi` girdisi henüz gerçek pw.x ile çalıştırılmadı. Program pw.x'i kendisi çalıştırmaz; Windows'ta HPC paketiyle Linux makine ya da küme kullanın.
- Havuza varsayılan olarak en çok 300 atomlu yapılar alınır; büyükleri gerekçesiyle reddedilir (Workbench'te sınır yoktur). Havuz sekmesindeki kutuyla büyük yapılar "yalnız dış hesap" olarak alınabilir.
- **Replay** yöntemi MACE'in temel veri kümesinden örnek karıştırır ve CPU'da çok yavaştır; program varsayılan olarak 300 yapı karıştırır. Replay henüz hiçbir sistemde ölçülmedi; deneyseldir.
- Küçük bir doğrulama kümesi ve çok bozulmuş yapılar denge yakınındaki doğruluk hakkında bilgi vermez; MD karelerinden doğrulama yapıları ekleyin.
- ASL lisanslı MACE modelleri yalnız akademik, ticari olmayan kullanım içindir.
- **Doğrulama yapıları bağımsız olmayabilir:** tek bir CIF'in titreştirilmiş kopyalarından seçilmişlerse birbirine çok benzerler. Program bunu uyarır; sonuç yön gösterir, kesin değildir.
- **LoRA** mutlak enerji ofsetini öğrenmez; ofseti çıkarılmış enerji hatası da iyileşmeyebilir. İlk gerçek denemede (tek sistem: TiO₂ anataz, tek oksijen boşluğu) kuvvet hatası LoRA ile belirgin düştü, naive yöntemde düşmedi. Bu tek bir sistemdir; yöntemleri kendi sisteminizde aynı doğrulama yapılarıyla karşılaştırın.
- **Monte Carlo** ve **D-optimallik** deneyseldir. Bu penceredeki Monte Carlo yalnız atom yer değiştirme ve küçük sarsıntı hareketlerini yapar. Workbench'teki Monte Carlo adımında (Hesap kurulumu → Dinamik) ayrıca su molekülünü bütün olarak taşıyan/döndüren ve iki atomun yerini değiştiren hamleler, ikinci bir modelle belirsizlik izleme, isteğe bağlı paralel tavlama, ısı sığası, hata çubukları ve g(r) vardır; atom sınırı yoktur. Molekül ekleme/çıkarma (GCMC) Workbench'te ayrı bir adımdır (Hesap kurulumu → Dinamik → GCMC); boşluk hareketi yoktur.
- Simetri ve enerji korunumu eşikleri tahmindir; gerçek modellerde ölçülerek ayarlanacaktır.
- DFT ayarlarını (fonksiyonel, kesme enerjisi, spin) siz seçersiniz, program önermez. Spin-polarize bir hesapta toplam spin yaklaşık sıfır çıkarsa, daha düşük enerjili manyetik bir çözümün denenmediği anlamına gelebilir.

### Dosyalar

Proje klasöründe `pool/`, `rounds/round_001/` (komite sonucu, seçim tablosu, açıklamalar, `castep/` iş klasörleri, `models/`), `labeled/` (etiketli veri, `.extxyz`), `profile/dft_profile.json`, `report/` bulunur. Her turun klasöründe `manifest.json` vardır: kullanılan program ve paket sürümleri, komite üyeleri, seçim ayarları, doğrulama tohumu, DFT profili ve havuz, girdi, çıktı, etiketli veri, eğitim ve model dosyalarının SHA-256 değerleri. Her adımdan sonra kendiliğinden güncellenir; "Rapor yaz" hepsini `report/manifest_rounds.json` içinde toplar ve yöntem metnine yazılım sürümlerini ekler. Dosyaları elle düzenlemeyin; tüm değişiklikleri program yapar. İnce ayardan önce aynı koşu adıyla kalmış eski çıktılar silinmez, `rounds/round_NNN/models/_old/` altına taşınır; böylece MACE eski bir koşunun dosyasını yanlışlıkla yüklemez.

### DFT'yi bu programdan çalıştırmak (CASTEP)

Program bir DFT motoru taşımaz; sizin kurulu CASTEP'inizi çağırır. **DFT** sekmesinde: (1) "CASTEP girdilerini hazırla"; (2) "CASTEP başlatma dosyası" kutusuna Materials Studio'daki `RunCASTEP.bat` yolunu yazın veya "Otomatik bul"a basın; (3) "CASTEP'i sına" ile 2 atomlu Si'nin birkaç saniyede bittiğini görün; (4) çekirdek sayısını seçip "CASTEP'i çalıştır". Yapılar sırayla çalışır; durdurursanız tekrar basınca biten yapılar atlanır. Süre sistemin boyutuna çok bağlıdır; ilk yapı bitince ölçülen süreye göre kalan süre yazılır. Bitenler normal bitiş, SCF ve kuvvet denetiminden geçerse etiket olur; geçmeyenler nedenleriyle Log'a yazılır. Materials Studio 17.1 / Windows'ta elle sınandı. Elle çalıştırmak (run_all dosyası veya Materials Studio) ve "CASTEP çıktılarını yükle…" yolu aynen duruyor.

### VASP, süper bilgisayar paketi ve büyük yapılar

**DFT kodu seçimi.** DFT sekmesindeki "DFT kodu" kutusunda CASTEP (varsayılan) ya da VASP seçilir. Seçim projeye ilk girdiler hazırlanınca yazılır; ilk etiketten sonra öbür kodun sonucu alınmaz. CASTEP yolu hiç değişmedi.

**VASP girdileri.** "VASP girdilerini hazırla" her yapı için `POSCAR` (elementler gruplu), `INCAR`, `KPOINTS`, `order.json`, `.cif` ve `POTCAR_NEEDED.txt` yazar. Ayarlar aynı DFT profilinden gelir: fonksiyonel → `GGA`/`METAGGA`, kesme enerjisi → `ENCUT`, spin → `ISPIN`, k-aralığı → `KPOINTS` ızgarası (CASTEP girdileriyle aynı ızgara). **POTCAR dosyaları VASP lisansıyla dağıtılır; program onları yazmaz ve pakete koymaz.** Hangi POTCAR'ın gerektiği `POTCAR_NEEDED.txt` dosyasındadır; kümede kendi POTCAR'larınızı ekleyin. VASP bu programdan çalıştırılmaz.

**VASP çıktılarını okuma.** "VASP çıktılarını yükle" `vasprun.xml` (tercih edilen) ya da `OUTCAR` okur, son iyonik adımı alır. Etiket olmadan önce şunlar denetlenir: hesap normal bitti mi, elektronik döngü yakınsadı mı, hücre ve atomlar yazılanla aynı mı (CASTEP'teki eşleme), DFT ayarları profille uyuşuyor mu (ENCUT, GGA, ISPIN, PREC, k-ızgarası). POTCAR başlıkları kayda geçer. Enerji türü CASTEP'teki gibi seçilir (varsayılan `free_energy` = TOTEN).

**HPC paketi.** "HPC paketi hazırla (süper bilgisayar)…" turun tüm iş klasörlerini tek bir zip'e koyar: `jobs/`, `jobs.txt`, `manifest.json`, `SHA256SUMS`, `submit_slurm.sh` (Slurm dizi işi; `#SBATCH` satırlarını kümenize göre düzenleyin) ve `README.txt`. Tur "dış hesap bekleniyor" olarak işaretlenir; program kapatılabilir, açılınca bekleme sürer ve "Şu an ne yapmalıyım?" kutusu kaç işin geldiğini söyler. Kümede: `sbatch --array=1-N submit_slurm.sh`.

**Sonuçları geri alma.** "Dış sonuçları içe al (zip / klasör)…" kümeden dönen zip'i ya da klasörü okur. Kısmi sonuç alınır; tur eksikler gelene kadar bekler. Girdisi paketteki girdiden farklı olan iş reddedilir (SHA-256 karşılaştırması), nedeni Log'a yazılır. Bir kısmı hiç gelmeyecekse "Gelenlerle devam et" beklemeyi bırakır ve gelen etiketlerle ince ayara geçer (en az bir etiket gerekir).

**Komut satırı (pencere gerekmez).** Kümede ya da uzak bir makinede:
- `python -m active_learning.cli pack   <proje klasörü> [--out paket.zip]`
- `python -m active_learning.cli status <proje klasörü>`
- `python -m active_learning.cli import <proje klasörü> <sonuçlar.zip | klasör>`
- `python -m active_learning.cli goon   <proje klasörü>`
- `python -m active_learning.cli limits <proje klasörü> [--local N] [--external N] [--mc-start N]`
Yalnız ASE, NumPy ve SciPy gerekir; model paketi ve Tkinter gerekmez.

**Büyük yapılar.** Havuz sekmesindeki "Büyük yapıları dış hesap (HPC) için havuza al, en çok … atom" kutusu varsayılan olarak kapalıdır; kapalıyken eski davranış (300 atom üstü reddedilir) aynen sürer. Açılınca 300 atomun üstündeki yapılar (belirttiğiniz sınıra kadar) "yalnız dış hesap" olarak havuza girer: yerel "Yap" / "CASTEP'i çalıştır" bunları atlar ve Log'a yazar, HPC paketine girerler. Monte Carlo'nun başlangıç sınırı ayrıdır (`mc_start_max_atoms`, varsayılan 2000); büyük bir yapıdan çıkan Monte Carlo örnekleri de "yalnız dış hesap" olarak işaretlenir.

### DMol³ (deneysel) ve SevenNet ince ayarı

**DMol³.** DFT sekmesindeki "DFT kodu" kutusunda DMol3 ayrı bir motor olarak seçilebilir; CASTEP ve VASP yolları değişmedi, projede yine tek DFT kodu olur. "DMol3 girdilerini hazırla (deneysel)" her yapı için `<kod>.car` (Materials Studio'ya açılır), `<kod>.cif`, `<kod>.input` (Calculate gradient, fonksiyonel, temel küme varsayılan `dnp`, Symmetry off, spin) ve `DMOL3_AYARLAR.txt` yazar. "DMol3 çıktılarını yükle" `.outmol` dosyasını okur: enerji son `Ef` satırından (Ha → eV), kuvvetler `df` bloğundaki türevlerden ya da yanındaki `.grad` dosyasından (eksi işaretle, Ha/bohr → eV/Å), atomlar yazılan yapıyla konumdan eşlenir. Geometri optimizasyonu çıktısında ilk adım (yani programın yazdığı yapı) etiket olur.
- DMol³ tek nokta hesabında gerilme vermez; bu projede ince ayar gerilmesiz yapılır.
- Yalnız enerji hesaplayan bir iş ("Calculate energy") kuvvet içermez ve nedeni yazılarak reddedilir. Kuvvet için programın yazdığı `.input` dosyasını ya da kuvvet hesaplayan bir işi kullanın.
- Enerji DFT-D düzeltmesini içeriyorsa uyarı verilir: bütün yapılar aynı dağılım ayarıyla hesaplanmalı.
- Durum: gerçek DMol³ 2017 çıktılarıyla sınandı: bir enerji işi (ayarlar, DFT-D dahil enerji, kuvvet yoksa ret) ve 15 Å kutuda benzen geometri optimizasyonu (ilk adımın enerjisi ve kuvvetleri; kuvvetler optimizasyonun atomları taşıdığı yönü gösteriyor; DMol³'ün atomları başka bir periyodik görüntüye taşıması doğru eşleniyor), ayrıca 5 × 5 × 2 k-noktalı anataz optimizasyonu (aynı denetimler). Spin-polarize hesapla ve Symmetry açık bir kuvvet işiyle henüz sınanmadı; bu yüzden DMol³ "deneysel" kalır ve her etiket bunu söyleyen bir uyarı taşır.

**SevenNet ince ayarı.** İnce ayar sekmesinde "ince ayarlanacak model" kutusunda MACE (varsayılan) ya da SevenNet seçilir. SevenNet seçilince SevenNet-0, SevenNet'in kendi `sevenn train` komutu ve kendi `fine_tune` ön ayarıyla, her tohum için ayrı ayrı ince ayarlanır (yalnız naive yöntem). Model ayarları kurulu SevenNet'in ön ayarından okunur; programın değiştirdiği yalnız epoch, öğrenme oranı (0,01 bırakılırsa SevenNet'in varsayılanı 0,004), parti büyüklüğü, tohum, stres terimi ve veri dosyalarıdır.
- **Enerji sıfır noktası:** DFT kodunun ve SevenNet-0'ın enerji sıfırı farklıdır (CASTEP toplam enerjileri atom başına binlerce eV uzakta olabilir). Eğitimden önce DFT enerjileri, eğitim yapılarında SevenNet-0'ın tahminine göre element başına bir kaydırmayla SevenNet-0'ın ölçeğine taşınır (`energy_shift.json`). Kuvvetler, gerilme ve enerji farkları değişmez; ince ayarlı modelin mutlak enerjisi SevenNet-0'ın ölçeğindedir.
- **Ölçüm:** bu makinede ASE'nin EMT potansiyeliyle üretilmiş Cu etiketleriyle (fiziksel doğruluk değil, eğitimin işlediğini ölçer) 10 epoch, 10 eğitim yapısında, ayrılmış doğrulama yapılarında kuvvet RMSE 0,165 eV/Å'dan 0,044 eV/Å'a indi. Gerçek DFT verisinde henüz ölçülmedi; MACE ile aynı doğrulama yapılarında karşılaştırın.
- İnce ayarlı SevenNet modeli (`.pth`) "İnce ayarlı modeli Workbench'te kullan" ile Workbench'e "SevenNet (.pth)" model dosyası olarak geçer. Gereken: SevenNet ortamı (kurulumdaki `sevenn` ortamı).

### Quantum ESPRESSO

**Ne yapar.** DFT sekmesindeki "DFT kodu" kutusunda QE seçilir; CASTEP, VASP ve DMol³ yolları değişmedi, projede yine tek DFT kodu olur. Quantum ESPRESSO ücretsiz ve açık kaynaktır, üniversite kümelerinin çoğunda kuruludur; VASP'taki gibi lisans sorunu yoktur.
- **Girdiler.** "Quantum ESPRESSO girdilerini hazırla" her yapı için `<kod>.pwi` (pw.x için scf hesabı; kuvvet ve gerilme açık), `<kod>.cif` ve `order.json` yazar. Kesmeler Ry cinsindendir (`ecutwfc`, `ecutrho`; varsayılan 50 ve 400 Ry), yayma Marzari-Vanderbilt 0,01 Ry, k-ızgarası CASTEP ve VASP girdileriyle aynı aralıktan hesaplanır. Fonksiyonel PBE değilse `input_dft` yazılır; spin-polarize profilde `nspin = 2` ve her tür için başlangıç manyetizasyonu yazılır.
- **Psödopotansiyeller.** Önerilen küme SSSP'dir (efficiency). "Psödopotansiyel klasörü" kutusuna UPF dosyalarınızın klasörünü verin: program her element için adı element simgesiyle başlayan dosyayı bulur (`Ti.pbe…`, `ti_pbe_v1.4…`); bir element için birden çok dosya varsa tahmin etmez, seçmenizi ister. Kullanılan setin adı ve her dosyanın SHA-256 değeri turla birlikte saklanır ve yöntem metnine yazılır. Dosyalar girdilerin yanındaki `pseudo/` klasörüne ve HPC paketine kopyalanır; girdi `pseudo_dir` içermez, pw.x klasörü `ESPRESSO_PSEUDO` değişkeninden alır (`run_all.sh` ve Slurm betiği bunu ayarlar). `ecutwfc` için elementlerinizin SSSP tablosundaki en büyük değerini, `ecutrho` için 8 katını kullanın.
- **Çalıştırma.** Program pw.x'i kendisi çalıştırmaz (VASP ve DMol³ gibi). Linux'ta `run_all.sh`, kümede HPC paketi kullanılır. Windows'ta pw.x kurmak zahmetlidir; Windows'ta HPC paketini Linux makineye ya da kümeye götürün.
- **Okuma.** "QE çıktılarını yükle" `.pwo` dosyasını (başka adla kaydedilmiş bir pw.x çıktısını da) okur: enerji `!` satırından (yayma varsa serbest enerji; hibrit fonksiyonelde `!!` satırı), kuvvetler Ry/bohr'dan eV/Å'a, gerilme Ry/bohr³'ten eV/Å³'e. Etiket olmadan önce şunlar denetlenir: `JOB DONE`, SCF yakınsaması, pw.x hata kutusu, kuvvetlerin varlığı, atom sayısı ve yazılan yapıyla konum eşlemesi (başka periyodik görüntüye taşınmış atomlar dahil), profil uyumu (ecutwfc, ecutrho, fonksiyonel, spin, psödopotansiyel dosyaları). relax ya da md çıktısında ilk adım (programın yazdığı yapı) uyarıyla etiket olur.
- **Durum.** Okuyucu, Quantum ESPRESSO 7.3.1'in resmi test takımındaki kuvvet içeren 82 gerçek pw.x çıktısının hepsini okudu (scf, relax, md, vc-relax, spin-polarize, DFT+U, hibrit fonksiyoneller); ASE'nin de okuyabildiği 73 çıktıda enerji, kuvvet ve konumlar ASE ile aynı. ASE, DFT+U çıktılarını okuyamıyor; program bu yüzden kendi okuyucusunu kullanır. **Programın yazdığı girdi henüz gerçek pw.x ile çalıştırılmadı:** bu makinede Ubuntu'nun QE 6.7 paketi her girdide (QE'nin kendi örneğinde de) çöktü. İlk gerçek hesabınızda Log'daki uyarıları okuyun.

### Makale paketi ve kıyas

İnce ayar sekmesindeki "Makale paketi hazırla" yöntem metnini (TR/EN), manifesti, model kaynaklarını ve CSV tabloları `report/paper_package` klasörüne ve zip'e yazar. Yanındaki "Şekilleri de çiz" kutusu (varsayılan açık) `figures/` klasörüne parite grafiklerini (enerji ve kuvvet, ince ayar öncesi ve sonrası), tur başına hata grafiğini (RMSE ve MAE) ve aynı modelin önce/sonra karşılaştırmasını PNG (300 dpi) ve SVG olarak çizer; her şeklin verisi yanındaki CSV'dedir, şekli kendi biçiminizde yeniden çizebilirsiniz. CSV'deki komite RMSE'si ince ayar sonuç ekranındaki sayıyla aynıdır. Parite verisi ince ayar sırasında kaydedilir; bu sürümden önce yapılmış ince ayarlar için şekil çıkmaz. Workbench sonuç penceresindeki "Makale paketine ekle" düğmesi o sonucun grafiklerini, tablolarını ve ayarlarını seçtiğiniz projenin `report/paper_package/workbench/` klasörüne yazar; paket hazırlanırken zip'e girer. Metni göndermeden önce kendiniz okuyun. Seçim yöntemi listesindeki "Rastgele (kıyas için)" aynı sayıda yapıyı rastgele seçer; aynı sayıda DFT ile iki yöntemin doğrulama hatasını karşılaştırmak, Aktif Öğrenme'nin kazancını göstermenin yoludur. Workbench'te Araçlar > "Yapıları Aktif Öğrenme'ye gönder…" yüklü yapıları havuza ekler.

### Sorun giderme

- *"CASTEP dosyasındaki hücre farklı":* mesaj a, b, c, α, β, γ için dosyadaki ve beklenen değerleri ve farkı verir. Fark büyükse büyük olasılıkla başka bir yapının ya da başka bir turun `.castep` dosyasını seçtiniz, ya da Materials Studio hücreyi değiştirdi; küçükse yuvarlama farkıdır. Programın yazdığı CIF'i hiç düzenlemeden içe aktarın.
- *"Bu havuzun yapısı değil":* dosya adı bir yapı numarasıyla eşleşmiyor; dosyayı yeniden adlandırdıysanız eski adına döndürün.
- *"Zaten yüklendi":* bu yapı daha önce içe aktarıldı; yeniden yüklemenize gerek yok.
- *Profil uyarısı:* `.castep` dosyasındaki kesme enerjisi/fonksiyonel, DFT profilindekinden farklı. Ya hesabı profile göre yenileyin ya da profili hesaba göre güncelleyin; ikisini karıştırmayın.
- *İnce ayar komutu bulunamadı:* MACE ortamı kurulu değildir veya sürümü eski; **Install.bat**'ı yeniden çalıştırın.
- *Stres hatası arttı uyarısı:* ince ayar az sayıdaki etikete fazla uymuş olabilir; epoch ya da öğrenme oranını azaltın, stres ağırlığını gözden geçirin.
- Log sekmesinde sağ tık: tümünü seç / kopyala / kaydet. Hata bildirirken log'u ekleyin.

### Workbench içinde çalışmak

Bu program MLIP Workbench'in ortasında "★ Aktif Öğrenme çalışma alanı (AL)" sekmesi olarak da açılır: adım şeridindeki "4 Aktif Öğrenme'ye gönder", Araçlar → Aktif Öğrenme Stüdyosu ya da Pencere → Aktif Öğrenme çalışma alanı. Dil ve tema Workbench'ten gelir; iş sürerken Workbench'te proje değiştirilemez. Pencere → Aktif Öğrenme görünümleri havuz, modeller, belirsizlik, seçim, DFT, ince ayar, rapor ve kayıt özetlerini ayrı, salt okunur pencerelerde açar; Pencere → Basamakla / Yatay döşe / Dikey döşe / Tümünü kapat bunları düzenler. Tema (Açık / Koyu / Sistem) üst çubuktaki kutudan seçilir ve bütün pencerelerde ortaktır.

### Atıf

Yöntem metni taslağı CASTEP, ASE ve MACE için kaynakları listeler. Programı kullandığınızı belirtmek için Help > Hakkında bölümündeki atıf metnini kullanın.

<!-- EN -->
## English

### What does this program do?

It improves your machine-learning interatomic potential (MLIP) with **as few DFT calculations as possible**. From a pool of candidate structures it picks those where the model is least certain and which differ most from each other; you compute them with CASTEP; the program reads the results, fine-tunes a MACE model and starts the next round. Every pick comes with its reason, and a draft of the methods text for your paper is written automatically.

The program prepares the input files. If CASTEP is installed on your computer (Materials Studio), **the "Do it" button runs CASTEP** and takes the checked results as labels; otherwise you run the calculation in Materials Studio (or on the command line) and the program reads the output back. Details: the section "Running DFT from this program".

### Read this first: ten things to watch

> **1. The same DFT settings for every structure.** Functional, cut-off energy, k-point spacing and pseudopotentials must be identical. If one differs, the labels are inconsistent and the model gets worse.

> **2. Do not rename files.** The program recognises a structure from the name of its `.castep` file (e.g. `s000001.castep`). A renamed file is rejected as "not a structure of this pool".

> **3. Do not change the cell or atoms in Materials Studio.** Calculate the CIF written by the program unedited; symmetry reduction, switching to the primitive cell and geometry optimisation change the cell. Tick "Stress"; if you do not, the labels have no stress and the stress error cannot be measured.

> **4. Keep at least 10 validation structures if you can.** The "Validation structures" box defaults to 5 to keep the DFT cost low; with fewer than 10 the result is only a rough idea, and the results screen says so. Validation structures need DFT too, so include them in your budget.

> **5. Check structures flagged "may be unphysical" before DFT.** With atoms very close or a heavily distorted structure the SCF does not converge and the calculation is wasted. Remove doubtful structures from the selection.

> **6. Do not load files of an earlier round.** If a folder still holds `.castep` files from earlier rounds, do not select them; you would get "another structure", "already imported" or "cell differs" warnings.

> **7. An unconverged calculation is not a label.** The program rejects it and the structure stays selected; fix and rerun it. The number of rejected files and the reason are in the Log.

> **8. "Done" is a suggestion, not proof.** Even when the validation error falls below the target, judge the result together with the number and kind of validation structures. The decision is yours.

> **9. Use the naive method for fine-tuning first.** Replay and LoRA are experimental and not tested enough on real data; replay is very slow on CPU.

> **10. Do not let the computer sleep during fine-tuning.** On CPU it can take long. Turn off sleep in the power settings and do not close the program. If it is closed, that fine-tuning starts again; your labelled data is not harmed.

### Quick start (first time)

1. **Try it first:** press **Try the example** above. No CASTEP needed; the whole loop is shown in a few minutes with the on-screen steps. The numbers in the example do not belong to a real material, they only show the flow.
2. **For your own work:** press **New project**, choose an empty folder and type a project name.
3. On the **Pool** tab add your structures with **Add files…** (CIF, xyz, MD frames).
4. At every step the **What should I do now?** box names the next job and the **Do it** button runs it. If you get stuck, look at this box.
5. To return to earlier work press **Open project** and choose the project folder.

### One round, seven steps

The strip at the top shows the steps, the "What should I do now?" box names the next job, and the **Do it** button runs it.

1. **Pool:** add candidate structures. A good pool is varied: the equilibrium structure, MD frames at different temperatures, defective or surface structures. You can also add copies made by random displacement or strain.
   - Structures with atoms too close, duplicates and structures above 300 atoms are removed. Every file that could not be added is listed in a box with its reason (for example "502 atoms: DFT cost will be very high (limit 300)") and also written to the Log.
   - *The 300-atom limit is only in this program:* structures here go to DFT, and DFT on a large cell is very expensive. **The Workbench has no atom limit;** a large structure (for example the 502-atom MIL-125) can be relaxed there with MLIPs or run in MD or EOS. The box's "Open the Workbench" button opens it.
   - The **Monte Carlo** tab: Metropolis sampling with the model you choose adds candidate frames to the pool. It runs only before a round has started. If the model is wrong in some region the chain can pile up there, so the frames are filtered by uncertainty in the next step. It has been tested with the Demo model only; start with small numbers the first time with a real model.
   - *Attention:* do not fill the pool with strongly distorted structures only; the model then never learns how it behaves near equilibrium.
2. **Models:** choose at least two models for the committee (default MACE-MP medium). The first round uses ready-made foundation models, no training is needed. Models may be downloaded on first use, which may need a connection.
3. **Uncertainty:** the committee computes the forces of every structure. A structure's score is the largest per-atom standard deviation of the force vector across committee members (eV/Å). On CPU a large pool takes time; there is a **Cancel** button.
4. **Selection:** uncertain and mutually different structures are picked.
   - Those below the lower threshold are dropped as "already known".
   - Those above the upper threshold are flagged because they **may be unphysical** and need your check before DFT.
   - The method box defaults to **committee**; **D-optimality (experimental)** picks the structures that add the most new information over the structure fingerprints. Which one lowers the validation error more has not yet been compared with real DFT.
   - The "Why" column of every row shows the numbers behind the pick. Right-click a row to copy it.
5. **DFT:** press **Prepare CASTEP inputs**. The program writes one folder per structure (`.cell`, `.param`, `.cif`, a batch script and `MATERIALS_STUDIO_STEPS.txt`). Run the calculations, put the `.castep` files in the folders, press **Load CASTEP outputs** and select the files.
   - After loading, the Log states how many files were loaded and rejected and "Labelled structures now". If no file was loaded, you stay at the DFT step; the reasons are in the REJECTED lines of the Log.
6. **Fine-tuning:** MACE is fine-tuned on the labelled structures (three seeds form the next committee). The error on the validation structures is shown before and after, and a short MD stability test is run.
   - Defaults: 40 epochs, learning rate 0.01, stress weight 30. You can change them on the Fine-tune tab; the window warns about the estimated time on CPU.
7. **Report and next round:** **Write report** produces the methods text (Turkish and English); **Close round** opens the next one. Selected structures that were not sent to DFT return to the pool. You can reopen a closed round to fine-tune again with other settings.

### Rules for the DFT calculations

- **The same settings for every structure:** the program stores them as the "DFT profile" and compares them with each `.castep` file on import.
- The default profile matches Materials Studio 2017 "Fine" quality (PBE, 571.4 eV, k-spacing 0.04 1/Å). **The cut-off depends on the elements**; for another system, update the profile to match your own calculation.
- In Materials Studio do **not** change the cell or the atoms, and tick "Stress". If the cell was re-oriented, the program rotates forces and stress back itself.
- Unconverged or unfinished calculations are not used as labels; the reason is listed and the structure stays selected so you can rerun it.
- A project uses **one DFT code**: CASTEP, VASP, DMol³ (experimental) or Quantum ESPRESSO. After the first label the others are refused, because the energies of two codes do not share a zero point.

### Reading the results

- **Same model before/after:** the foundation model alone (e.g. MACE-MP-medium) against the mean of the three fine-tuned seeds (with their range) on the validation structures: force, **stress** and energy (constant offset removed). The committee mean is a separate line because the committee can hold other model families. The window warns if the stress error rises clearly. The default **stress weight is 30** (MACE's 1 can degrade stress when few labels exist).
- **Energy error:** given with the constant offset (E0) between CASTEP and the model removed; for single-composition data (e.g. TiO₂ only) separate reference energies for Ti and O cannot be determined, so look at the force and stress errors rather than the absolute energy error.
- **Force RMSE (before/after):** the error on validation structures. They are chosen at random and never used in training, so the reported error is honest. The window warns if there are fewer than 10.
- **Calibration (Spearman):** how well the committee spread follows the real error. Close to 1 is good; it can mislead on small validation sets. If it is weak, do not trust the uncertainty thresholds too much.
- **"Done":** a **suggestion** shown when the validation error falls below the target (default 0.05 eV/Å); the decision is yours.
- **Stability test:** a short MD with the new model; atom overlaps and energy drift are checked. Passing does not guarantee that long MD will be stable.
- **Confidence interval (bootstrap):** the validation structures are resampled to give a 95% interval for the force error and for the before/after difference. If the interval contains zero the difference is not significant; with few structures the interval itself is unreliable.
- **Symmetry and energy-conservation checks:** the model must give the same energy when the structure is translated or rotated, and total energy must not drift in a short NVE run. The thresholds are estimates. Passing is a sign of consistency, not proof of accuracy.

### Interruptions and recovery

- **The project is saved after every step.** Labelled data, the pool, the DFT profile and the project file are written to a temporary file first and then put in place; closing during a save cannot leave a half-written file.
- **You may close the program while waiting for DFT.** When you open it you continue where you stopped.
- **If the program closed in the middle of an import**, the program repairs the state when the project is opened and writes what it did to the Log as an `[INFO]` line.
- **If it closed during fine-tuning**, that fine-tuning starts again; the labelled data is kept. If fine-tuning finishes but validation then fails, the trained models are **not lost**; the reason is shown in the result notes.
- **Before a big change** (e.g. trying replay or LoRA) copy the project folder.

### Common mistakes

- Renaming a `.castep` or CIF file.
- Opening the CIF written by the program in Materials Studio and saving it (cell or symmetry changes).
- Using a different cut-off or k-spacing for some structures.
- Calculating without "Stress".
- Trying to train on the validation structures, or keeping too few of them.
- Loading `.castep` files of an earlier round into the new round.
- Looking only at the committee mean and ignoring the same-model comparison with the foundation model.
- Choosing replay or LoRA as the first attempt.
- Moving the project folder while the program is open, or editing the files inside it by hand.

### Short glossary

- **Pool:** all candidate structures. **Round:** one loop from selection to fine-tuning.
- **Committee:** several models that predict together; their disagreement is the uncertainty.
- **Label:** the energy, forces and stress from DFT. **Labelled data:** structures that have labels.
- **Validation structures:** labelled structures kept out of training, used only to measure the model's accuracy.
- **Fine-tuning:** retraining the ready-made foundation model with your labels. **Naive:** fine-tuning on your own labels only.

### Limits (v2.0)

- Fine-tuning is for **MACE** and **SevenNet** (SevenNet-0, naive only); not ORB or MatterSim. SevenNet fine-tuning has not yet been measured on real DFT data.
- The **replay** method mixes in samples from MACE's foundation data and is very slow on CPU; the program mixes 300 structures by default. Replay has not yet been measured on any system; it is experimental.
- A small validation set of strongly distorted structures says little about accuracy near equilibrium; add validation structures taken from MD frames.
- The committee derives from one foundation model, so its members can be wrong together and the uncertainty can understate the real error. The calibration line is the warning sign.
- Diversity uses element-resolved distance histograms and does not capture every difference in chemical environment.
- The program runs only the CASTEP installed on your computer; it does not connect to a compute cluster. For a cluster it writes an "HPC package" (inputs, SHA-256 list, example Slurm script); results come back with "Import external results" or the command line.
- VASP reading was tested with ASE's reader and synthetic `vasprun.xml` files made in the tests, not with a real VASP output. Read the warnings in the Log when you import the first real VASP results.
- Quantum ESPRESSO reading was checked with real outputs of the official QE test suite; the `.pwi` input the program writes has not yet been run with a real pw.x. The program does not run pw.x itself; on Windows use the HPC package on a Linux machine or a cluster.
- By default the pool takes structures of at most 300 atoms; larger ones are refused with the reason (the Workbench has no such limit). The box on the Pool tab accepts large structures as "external only".
- ASL-licensed MACE models are for academic, non-commercial use only.
- **The validation structures may not be independent:** if they were picked from displaced copies of a single CIF they are very similar to each other. The program warns about it; the result indicates a direction and is not conclusive.
- **LoRA** does not learn the absolute energy offset, and the offset-removed energy error may not improve. In the first real trial (one system: TiO₂ anatase, a single oxygen vacancy) LoRA lowered the force error clearly and the naive method did not. That is one system; compare the methods on your own system with the same validation structures.
- **Monte Carlo** and **D-optimality** are experimental. Monte Carlo in this window makes only atom displacement and small shake moves. The Monte Carlo step in the Workbench (Compute Setup → Dynamics) also moves and rotates whole water molecules, swaps two atoms of different elements, checks the uncertainty with a second model and offers parallel tempering, heat capacity, error bars and g(r); it has no atom limit. Insertion and removal of molecules (GCMC) is a separate Workbench step (Compute Setup → Dynamics → GCMC); there are no vacancy moves.
- The symmetry and energy-conservation thresholds are estimates and will be tuned by measuring real models.
- You choose the DFT settings (functional, cut-off, spin); the program does not suggest them. If a spin-polarised calculation ends with a total spin near zero, a lower-energy magnetic solution may not have been tried.

### Files

The project folder holds `pool/`, `rounds/round_001/` (committee result, selection table, explanations, `castep/` job folders, `models/`), `labeled/` (labelled data, `.extxyz`), `profile/dft_profile.json` and `report/`. Every round folder also holds `manifest.json`: program and package versions, committee members, selection settings, validation seed, DFT profile and SHA-256 checksums of the pool, inputs, outputs, labelled data, training and model files. It is updated after every step; "Write report" collects all rounds in `report/manifest_rounds.json` and adds the software versions to the methods text. Do not edit the files by hand; the program makes all the changes. Before fine-tuning, old outputs left under the same run name are not deleted but moved to `rounds/round_NNN/models/_old/`, so MACE cannot load a file from an earlier run by mistake.

### Running DFT from this program (CASTEP)

The program ships no DFT engine; it calls the CASTEP you have installed. On the **DFT** tab: (1) "Prepare CASTEP inputs"; (2) put the path of Materials Studio's `RunCASTEP.bat` in the "CASTEP start file" box or press "Find automatically"; (3) "Test CASTEP" should finish a 2-atom Si in a few seconds; (4) choose the number of cores and press "Run CASTEP". Structures run one after the other; if you stop, pressing it again skips the finished ones. The time depends strongly on system size; after the first structure the remaining time is estimated from the measured one. Finished runs become labels if they pass the normal-end, SCF and force checks; the others are listed with their reasons in the Log. Tried by hand with Materials Studio 17.1 / Windows. Running by hand (the run_all file or Materials Studio) and the "Load CASTEP outputs…" route stay as they were.

### VASP, the supercomputer package and large structures

**Choosing the DFT code.** The "DFT code" box on the DFT tab offers CASTEP (default) or VASP. The choice is written into the project when the first inputs are prepared; after the first label, results from the other code are refused. The CASTEP path did not change.

**VASP inputs.** "Prepare VASP inputs" writes for every structure `POSCAR` (elements grouped), `INCAR`, `KPOINTS`, `order.json`, the `.cif` and `POTCAR_NEEDED.txt`. The settings come from the same DFT profile: functional → `GGA`/`METAGGA`, cut-off → `ENCUT`, spin → `ISPIN`, k-spacing → the `KPOINTS` grid (the same grid as the CASTEP inputs). **POTCAR files are distributed under the VASP licence; the program neither writes nor packs them.** `POTCAR_NEEDED.txt` lists which POTCARs are needed; add your own on the cluster. VASP is not run from this program.

**Reading VASP outputs.** "Load VASP outputs" reads `vasprun.xml` (preferred) or `OUTCAR` and takes the last ionic step. Before a result becomes a label the program checks that the run ended normally, the electronic loop converged, the cell and atoms are the ones that were written (the same matching as for CASTEP) and the DFT settings agree with the profile (ENCUT, GGA, ISPIN, PREC, k-grid). POTCAR titles are recorded. The energy kind is chosen as for CASTEP (default `free_energy` = TOTEN).

**HPC package.** "Prepare HPC package (supercomputer)…" puts all job folders of the round into one zip: `jobs/`, `jobs.txt`, `manifest.json`, `SHA256SUMS`, `submit_slurm.sh` (a Slurm array job; edit the `#SBATCH` lines for your cluster) and `README.txt`. The round is marked as "waiting for external DFT"; you can close the program, the waiting state survives reopening and the "What should I do now?" box says how many jobs have come back. On the cluster: `sbatch --array=1-N submit_slurm.sh`.

**Bringing results back.** "Import external results (zip / folder)…" reads the zip or folder that comes back from the cluster. Partial results are accepted; the round waits until the rest arrives. A job whose input differs from the packed input is refused (SHA-256 comparison) and the reason goes to the Log. If some jobs will never come back, "Go on with what came back" stops waiting and moves on to fine-tuning with the labels that arrived (at least one label is needed).

**Command line (no window).** On the cluster or a remote machine:
- `python -m active_learning.cli pack   <project folder> [--out package.zip]`
- `python -m active_learning.cli status <project folder>`
- `python -m active_learning.cli import <project folder> <results.zip | folder>`
- `python -m active_learning.cli goon   <project folder>`
- `python -m active_learning.cli limits <project folder> [--local N] [--external N] [--mc-start N]`
Only ASE, NumPy and SciPy are needed; no model package and no Tkinter.

**Large structures.** The box "Accept large structures for external (HPC) DFT, up to … atoms" on the Pool tab is off by default; while it is off the old behaviour (above 300 atoms is refused) is unchanged. When ticked, structures above 300 atoms (up to the limit you give) enter the pool as "external only": the local "Do it" / "Run CASTEP" skip them and say so in the Log, and they go into the HPC package. The Monte Carlo start limit is separate (`mc_start_max_atoms`, default 2000); Monte Carlo samples from a large structure are also marked "external only".

### DMol³ (experimental) and SevenNet fine-tuning

**DMol³.** The "DFT code" box on the DFT tab offers DMol3 as a separate engine; the CASTEP and VASP paths did not change and a project still uses one DFT code. "Prepare DMol3 inputs (experimental)" writes for every structure `<id>.car` (opens in Materials Studio), `<id>.cif`, `<id>.input` (Calculate gradient, functional, basis set default `dnp`, Symmetry off, spin) and `DMOL3_SETTINGS.txt`. "Load DMol3 outputs" reads the `.outmol`: the energy from the last `Ef` line (Ha → eV), the forces from the derivatives in the `df` block or from the `.grad` file next to it (minus sign, Ha/bohr → eV/Å); atoms are matched to the written structure by position. In a geometry-optimisation output the first step (the structure the program wrote) becomes the label.
- DMol³ gives no stress for a single point; fine-tuning in such a project runs without the stress term.
- A job that only calculated the energy ("Calculate energy") has no forces and is refused with that reason. For forces use the `.input` file the program wrote, or a task that calculates forces.
- A warning is given when the energy includes the DFT-D correction: every structure must use the same dispersion setting.
- Status: checked with real DMol³ 2017 outputs: an energy job (settings, energy with DFT-D, refusal when there are no forces) and a geometry optimisation of benzene in a 15 Å box (the first step's energy and forces; the forces point the way the optimiser moved the atoms; DMol³ moving atoms into another periodic image is matched correctly), and also a geometry optimisation of anatase with a 5 × 5 × 2 k-point grid (same checks). Not yet checked with a spin-polarised run or a force job with Symmetry on, so DMol³ stays "experimental" and every label carries a warning that says so.

**SevenNet fine-tuning.** The "model to fine-tune" box on the Fine-tune tab offers MACE (default) or SevenNet. With SevenNet, SevenNet-0 is fine-tuned with SevenNet's own `sevenn train` and its own `fine_tune` preset, once per seed (naive method only). The model settings are read from the installed SevenNet's preset; the program changes only the epochs, the learning rate (left at 0.01 it becomes SevenNet's default 0.004), the batch size, the seed, the stress term and the data files.
- **Energy zero:** a DFT code and SevenNet-0 put the zero of energy in different places (CASTEP total energies can be thousands of eV per atom away). Before training the DFT energies are moved onto SevenNet-0's scale by a per-element shift fitted against SevenNet-0's predictions on the training structures (`energy_shift.json`). Forces, stress and energy differences are unchanged; the fine-tuned model's absolute energies are on SevenNet-0's scale.
- **Measured:** on this machine, with Cu labels made by ASE's EMT potential (this measures that the training works, not physical accuracy), 10 epochs on 10 training structures lowered the force RMSE on held-out validation structures from 0.165 to 0.044 eV/Å. Not yet measured on real DFT data; compare with MACE on the same validation structures.
- "Use the fine-tuned model in Workbench" takes a fine-tuned SevenNet model (`.pth`) to the Workbench as a "SevenNet (.pth)" model file. Needed: the SevenNet environment (the installer's `sevenn` environment).

### Quantum ESPRESSO

**What it does.** Choose QE in the "DFT code" box on the DFT tab; the CASTEP, VASP and DMol³ paths did not change and a project still uses one DFT code. Quantum ESPRESSO is free and open source and installed on most university clusters; there is no licence question as with VASP.
- **Inputs.** "Prepare Quantum ESPRESSO inputs" writes for every structure `<id>.pwi` (an scf run for pw.x with forces and stress), `<id>.cif` and `order.json`. Cut-offs are in Ry (`ecutwfc`, `ecutrho`; default 50 and 400 Ry), smearing Marzari-Vanderbilt 0.01 Ry, and the k-point grid comes from the same spacing as the CASTEP and VASP inputs. A functional other than PBE is written as `input_dft`; a spin-polarised profile writes `nspin = 2` and a starting magnetisation per species.
- **Pseudopotentials.** The recommended set is SSSP (efficiency). Give the folder of your UPF files in "Pseudopotential folder": the program takes, per element, the file whose name starts with the element symbol (`Ti.pbe…`, `ti_pbe_v1.4…`); when several files fit one element it does not guess but asks you to choose. The set's name and every file's SHA-256 are kept with the round and written into the methods text. The files are copied into `pseudo/` next to the inputs and into the HPC package; the input has no `pseudo_dir`, pw.x takes the folder from `ESPRESSO_PSEUDO` (`run_all.sh` and the Slurm script set it). Use the largest SSSP value of your elements for `ecutwfc` and 8 times it for `ecutrho`.
- **Running.** The program does not run pw.x itself (as for VASP and DMol³). On Linux use `run_all.sh`, on a cluster the HPC package. pw.x is awkward to install on Windows; there, take the HPC package to a Linux machine or a cluster.
- **Reading.** "Load QE outputs" reads `.pwo` files (and pw.x outputs saved under another name): the energy from the `!` line (the free energy with smearing; the `!!` line for hybrid functionals), forces from Ry/bohr to eV/Å, stress from Ry/bohr³ to eV/Å³. Before a label is taken it checks: `JOB DONE`, SCF convergence, pw.x's error box, forces present, atom count and the match by position with the written structure (atoms moved to another periodic image included), and the profile (ecutwfc, ecutrho, functional, spin, pseudopotential files). In a relax or md output the first step (the structure the program wrote) becomes the label, with a warning.
- **Status.** The reader read all 82 real pw.x outputs with forces in the official test suite of Quantum ESPRESSO 7.3.1 (scf, relax, md, vc-relax, spin-polarised, DFT+U, hybrid functionals); on the 73 that ASE can read too, energy, forces and positions equal ASE's. ASE cannot read the DFT+U outputs, so the program uses its own reader. **The inputs the program writes have not yet been run with a real pw.x:** on this machine Ubuntu's QE 6.7 package crashed on every input (on QE's own example too). Read the warnings in the Log on your first real run.

### Paper package and comparison

"Prepare paper package" on the Fine-tune tab writes the method text (TR/EN), manifest, model references and CSV tables into `report/paper_package` and a zip. The "Also draw the figures" box next to it (ticked by default) draws into `figures/` the parity plots (energy and forces, before and after fine-tuning), the error per round (RMSE and MAE) and the same model before/after, as PNG (300 dpi) and SVG; the data of each figure is in the CSV next to it, so you can redraw it in your own style. The committee RMSE in the CSV is the number on the fine-tune result screen. Parity data are recorded during fine-tuning, so fine-tunes made before this version give no figures. "Add to paper package" in the Workbench results window writes that result's plots, tables and settings into `report/paper_package/workbench/` of the project you choose; they go into the zip when the package is prepared. Read the text yourself before submitting. "Random (for comparison)" in the selection method list picks the same number of structures at random; comparing the validation error of the two methods with the same number of DFT calculations is how to show what Active Learning gains. In the Workbench, Tools > "Send Structures to Active Learning…" adds the loaded structures to a pool.

### Troubleshooting

- *"unit cell in the .castep file differs":* the message gives the file and expected values and the difference for a, b, c, alpha, beta, gamma. A large difference usually means the `.castep` file belongs to another structure or round, or Materials Studio changed the cell; a small one is rounding. Import the CIF written by the program without editing it.
- *"not a structure of this pool":* the file name does not match a structure id; if you renamed the file, restore its original name.
- *"already imported":* this structure was imported before; you do not need to load it again.
- *Profile warning:* cut-off or functional in the `.castep` file differs from the DFT profile. Either rerun the calculation with the profile or update the profile to match it; do not mix the two.
- *Fine-tuning command not found:* the MACE environment is missing or too old; run **Install.bat** again.
- *Stress error went up:* the fine-tune may be over-fitting the few labels; reduce epochs or learning rate and review the stress weight.
- Right-click in the Log tab: select all / copy / save. Attach the log when you report a problem.

### Working inside the Workbench

This program also opens as the "★ Active Learning Workspace (AL)" tab in the middle of MLIP Workbench: "4 Send to Active Learning" on the step strip, Tools → Active Learning Studio or Window → Active Learning Workspace. Language and theme come from the Workbench; while a job runs the Workbench cannot switch projects. Window → Active Learning Views opens read-only summaries of the pool, models, uncertainty, selection, DFT, fine-tuning, report and log in their own windows; Window → Cascade / Tile Horizontally / Tile Vertically / Close All arranges them. The theme (Light / Dark / System) is chosen in the box in the top bar and is shared by every window.

### Citation

The methods draft lists the references for CASTEP, ASE and MACE. To cite the program itself use the citation text in Help > About.
