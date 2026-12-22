## MLIP Active Learning Studio v2.3.0

**EN:** A larger Workbench: new Monte Carlo methods, formation energies, defects, XRD, pore analysis, model comparison, batch screening, a full Turkish interface and a user manual. It also corrects several calculations: please read "Results to recompute". Installs over v2.2.0.
**TR:** Daha geniş bir Workbench: yeni Monte Carlo yöntemleri, oluşum enerjileri, kusurlar, XRD, gözenek analizi, model karşılaştırma, toplu tarama, tamamı Türkçe arayüz ve kullanım kılavuzu. Birkaç hesap da düzeltildi: lütfen "Yeniden hesaplanması gereken sonuçlar" bölümünü okuyun. v2.2.0 üzerine kurulur.

---

## English

### Results to recompute
Results of v2.2.0 or earlier are affected in these cases:
- **Phonons, every earlier result:** frequencies between the q points that fit the supercell were wrong and false imaginary modes could appear (anatase TiO₂, 3×3×1 supercell: −2.97 THz instead of +0.82). The band structure, DOS, zero-point energy, free energy and heat capacity are affected. The new results agree with phonopy within 0.003 THz.
- **Monte Carlo with fixed atoms** (Workbench and Active Learning): the fixed atoms were moved too.
- **Kinetic Monte Carlo with a rare deep trap:** the diffusion coefficient could come out far too large.
- **Cluster-expansion Monte Carlo, semi-grand-canonical with Δμ ≠ 0:** the heat capacity was wrong.
- **GCMC:** a run without any accepted exchange reported "± 0.0"; with an insertion region, molecules leaked out of it.
- **Vibrations of a molecule:** rigid translations and rotations could enter the zero-point energy, the thermal energy and the number of imaginary frequencies.
- **Surface energy of a slab built from a crystal:** too low when the atoms of the crystal itself were not relaxed.
- **Comparison tab:** results without calculated E(V) or g(r) points were drawn with an assumed curve. Only calculated points are drawn now.
- **Space group:** found within 0.01 Å (was 0.001 Å); a relaxed crystal could be given a lower symmetry than it has.

### What's new
- **Find a structure online:** search the Crystallography Open Database (no account) or the Materials Project (your own key) and load the CIF; a warning when a measured structure has partly filled or overlapping sites.
- **Structure and trajectory analysis:** 18 analyses (g(r), hydrogen bonds, diffusion with an error bar, vibrational spectrum, residence time, crystal type, short-range order, point defects, polyhedra...) and ten ready sets by topic, for any structure or trajectory file.
- **Live view:** the atoms of the running calculation in 3D.
- **Particle Lab:** a separate window for nuclear and particle physics (teaching and demonstration; not for dose or shielding).
- **Monte Carlo:** hybrid (Hamiltonian) Monte Carlo as the default, constant pressure, independent chains with the R-hat convergence test, simulated annealing, basin hopping; in GCMC the Henry constant by Widom insertion and real-gas pressures (Peng-Robinson).
- **New calculations and tools:** formation energy and energy above the hull, slab and defect builder, defect formation energy, powder XRD, MOF pore analysis, D3 for every PBE-trained model.
- **Several models or structures:** the simple structures of an element (sc, bcc, fcc, hcp, diamond) in one click for a comparison, multi-model queue, comparison with a reference structure, committee error bars, batch screening of a folder into one CSV.
- **Jobs:** interrupted relaxations are resumed; every job folder gets its log, settings, plots, data and a `methods.txt` draft.
- **Interface:** Turkish texts throughout, floating child windows, structure editing in the 3D view, drag and drop, shortcuts, a full manual (F1).
- **Optional, off by default:** AI assistant, voice commands, connection to the Claude desktop app.
- **Warnings where a number cannot be trusted:** EOS, elastic constants, MSD, NVE, phonons, vacancies, NEB.

### Fixed
- **ORB models on Windows** load without a C++ compiler ("cl is not found").
- **Fine-tuning MACE without stresses** in the DFT data (DMol³, for example) no longer stops at once.
- **CHGNet with a molecule** that has no cell no longer stops with "Singular matrix"; it is calculated in a box.
- **Installation behind a firewall:** if download.pytorch.org is closed, PyTorch is taken from PyPI.

### Not tested enough
- The new Monte Carlo methods were checked against exact results and with ASE's EMT. With real models (MACE-MP small, CHGNet, SevenNet-0) relaxation, EOS, elastic constants, phonons, vacancy, surface, adsorption, NEB, transition state, frequencies, MD and Monte Carlo were run on small cells (TiO₂, SrTiO₃, Si, Al, H₂O); GCMC and constant-pressure Monte Carlo only in short MACE runs. MatterSim was not run.
- IR intensities, dipoles and magnetic moments were not checked numerically.
- Reading VASP output was tested on generated files only, not on a real VASP run.
- Monte Carlo, GCMC and the cluster expansion trust the model: check the numbers that go into a paper with a few DFT calculations.
- An interrupted Monte Carlo job starts again from the beginning.

### Note
- The installer is not code-signed: Windows SmartScreen shows "More info" then "Run anyway". Check the `.sha256` file if you like.
- The installer file is still named `MLIP_Studio_Next_Setup_<version>.exe`.

## Türkçe

### Yeniden hesaplanması gereken sonuçlar
v2.2.0 ve öncesinin sonuçları şu durumlarda etkilenir:
- **Fonon, önceki bütün sonuçlar:** süper hücreye uyan q noktalarının arasındaki frekanslar yanlıştı ve gerçekte olmayan sanal modlar çıkabiliyordu (anataz TiO₂, 3×3×1 süper hücre: +0,82 yerine −2,97 THz). Bant yapısı, DOS, sıfır noktası enerjisi, serbest enerji ve ısı sığası etkilenir. Yeni sonuçlar phonopy ile 0,003 THz içinde uyuşuyor.
- **Sabit atomlu Monte Carlo** (Workbench ve Aktif Öğrenme): sabit atomlar da oynuyordu.
- **Seyrek ve derin tuzaklı kinetik Monte Carlo:** difüzyon katsayısı çok büyük çıkabiliyordu.
- **Küme açılımı Monte Carlo'su, yarı büyük kanonik ve Δμ ≠ 0:** ısı sığası yanlıştı.
- **GCMC:** hiç değiş tokuş kabul edilmeyen iş "± 0,0" yazıyordu; yerleştirme bölgesi seçilince moleküller bölgenin dışına sızıyordu.
- **Molekül titreşimi:** öteleme ve dönme modları sıfır noktası enerjisine, ısıl enerjiye ve sanal frekans sayısına karışabiliyordu.
- **Kristalden kurulan yüzeyin enerjisi:** kristalin kendi atomları gevşetilmemişse düşük çıkıyordu.
- **Karşılaştırma sekmesi:** hesaplanmış E(V) ya da g(r) noktası olmayan sonuçlar varsayılan bir eğriyle çiziliyordu. Artık yalnız hesaplanmış noktalar çizilir.
- **Uzay grubu:** 0,01 Å toleransla bulunur (önceden 0,001 Å); gevşetilmiş kristale olduğundan düşük simetri verilebiliyordu.

### Yenilikler
- **İnternette yapı bul:** Crystallography Open Database'de (üyeliksiz) ya da Materials Project'te (kendi anahtarınızla) arayıp CIF dosyasını yükleyin; ölçülmüş yapıda kısmen dolu ya da üst üste binen yerler varsa uyarı.
- **Yapı ve yörünge analizi:** 18 analiz (g(r), hidrojen bağı, hata paylı difüzyon, titreşim spektrumu, kalma süresi, kristal türü, kısa menzil düzeni, nokta kusuru, çokyüzlüler...) ve konuya göre on hazır takım; her yapı ve yörünge dosyası için.
- **Canlı görünüm:** çalışan hesabın atomları 3B görünümde.
- **Parçacık Laboratuvarı:** çekirdek ve parçacık fiziği için ayrı pencere (öğretim ve gösterim içindir; doz ve zırh hesabı için değildir).
- **Monte Carlo:** varsayılan olarak hibrit (Hamilton) Monte Carlo, sabit basınç, R̂ yakınsama ölçütlü bağımsız zincirler, benzetimli tavlama, havza sıçraması; GCMC'de Widom yerleştirmesiyle Henry sabiti ve gerçek gaz basıncı (Peng–Robinson).
- **Yeni hesap ve araçlar:** oluşum enerjisi ve zarf üstü enerji, yüzey ve kusur kurucu, kusur oluşum enerjisi, toz XRD, MOF gözenek analizi, PBE ile eğitilmiş her modelde D3.
- **Birden çok model ya da yapı:** bir elementin basit yapılarını (sc, bcc, fcc, hcp, elmas) karşılaştırma için tek tıkla kurma, çok modelli kuyruk, referans yapıyla karşılaştırma, komite hata çubukları, bir klasörü tek CSV'ye toplu tarama.
- **İşler:** yarıda kalan gevşetme sürdürülür; her iş klasöründe günlük, ayarlar, grafikler, veriler ve `methods.txt` taslağı bulunur.
- **Arayüz:** baştan sona Türkçe metinler, kayan alt pencereler, 3B görünümde yapı düzenleme, sürükle-bırak, kısayollar, tam kullanım kılavuzu (F1).
- **İsteğe bağlı, varsayılan kapalı:** yapay zekâ yardımcısı, sesli komut, Claude masaüstü bağlantısı.
- **Güvenilmeyecek sayılarda uyarı:** EOS, elastik sabitler, MSD, NVE, fonon, boşluk, NEB.

### Düzeltilen
- **ORB modelleri Windows'ta** C++ derleyicisi olmadan yüklenir ("cl is not found").
- **Gerilmesiz DFT verisiyle MACE ince ayarı** (örneğin DMol³) artık hemen durmaz.
- **CHGNet, hücresi olmayan molekülde** artık "Singular matrix" ile durmaz; molekül bir kutu içinde hesaplanır.
- **Güvenlik duvarı ardında kurulum:** download.pytorch.org kapalıysa PyTorch PyPI'den alınır.

### Yeterince sınanmamış
- Yeni Monte Carlo yöntemleri kesin sonuçlarla ve ASE'nin EMT modeliyle denetlendi. Gerçek modellerle (MACE-MP small, CHGNet, SevenNet-0) gevşetme, EOS, elastik sabit, fonon, boşluk, yüzey, adsorpsiyon, NEB, geçiş durumu, titreşim, MD ve Monte Carlo küçük hücrelerde çalıştırıldı (TiO₂, SrTiO₃, Si, Al, H₂O); GCMC ve sabit basınçlı Monte Carlo yalnız kısa MACE koşularıyla. MatterSim çalıştırılmadı.
- IR şiddeti, dipol ve manyetik moment sayısal olarak denetlenmedi.
- VASP çıktısı okuma yalnız üretilmiş dosyalarla sınandı, gerçek bir VASP koşusuyla sınanmadı.
- Monte Carlo, GCMC ve küme açılımı modele güvenir: makaleye girecek sayıları birkaç DFT hesabıyla denetleyin.
- Yarıda kalan Monte Carlo işi baştan başlar.

### Not
- Kurulum paketi kod imzalı değildir: Windows SmartScreen'de "Ek bilgi" sonra "Yine de çalıştır". İsterseniz `.sha256` dosyasıyla denetleyin.
- Kurulum dosyasının adı hâlâ `MLIP_Studio_Next_Setup_<sürüm>.exe`.
