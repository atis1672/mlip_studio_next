## MLIP Active Learning Studio v2.2.0

**EN:** From a fine-tuning tool to a full path: start screen, geometry comparison with VASP results, VASP / Quantum ESPRESSO / DMol³ inputs and an HPC package, SevenNet fine-tuning, paper figures, Monte Carlo, GCMC, kinetic Monte Carlo and cluster expansion in the Workbench, and from now on update notices and problem reports. Installs over v2.1.0.
**TR:** İnce ayar aracından baştan sona bir yola: başlangıç ekranı, VASP sonuçlarıyla geometri kıyası, VASP / Quantum ESPRESSO / DMol³ girdileri ve HPC paketi, SevenNet ince ayarı, makale şekilleri, Workbench'te Monte Carlo, GCMC, kinetik Monte Carlo ve küme açılımı; bundan sonra da güncelleme bildirimi ve sorun raporu. v2.1.0 üzerine kurulur.

---

## English

### What's new
- **Start screen:** one desktop shortcut, *MLIP Start*, opens a small screen that leads to the Workbench or Active Learning, with a guided example and the path to a paper.
- **Geometry comparison report (Workbench → Tools):** reference structure (VASP `CONTCAR`, `OUTCAR`, `vasprun.xml` or CIF) against the MLIP result: cell, RMSD, the same bonds; Markdown and CSV, also from the command line.
- **DFT codes in Active Learning:** CASTEP (unchanged), VASP, Quantum ESPRESSO and DMol³ (experimental): the program writes the inputs and reads the outputs back. Structures above 300 atoms can go into an HPC package (zip with a Slurm array script), marked "external only".
- **Fine-tuning:** SevenNet-0 can be fine-tuned besides MACE; fine-tuned SevenNet models load on Windows paths (fixed in 8c).
- **Paper package:** parity plots, RMSE/MAE per round and before/after figures (PNG 300 dpi + SVG); Workbench results can be added to it.
- **Workbench Monte Carlo (experimental):** atom, shake, whole-water and atom-swap moves; a second model watches the forces; optional parallel tempering; heat capacity, block-averaged error bars and g(r).
- **GCMC (experimental):** insertion and deletion of rigid molecules (water, CO₂, CH₄, N₂, H₂, Ar or a file) at given pressures: isotherm, density map, isosteric heat.
- **Kinetic Monte Carlo (Workbench → Tools):** hops typed in or taken from Workbench NEB results: diffusion coefficient per temperature and Arrhenius fit (one tracer, dilute limit).
- **Cluster expansion + MC (optional, icet):** cluster expansion fitted to MLIP energies, then canonical or semi-grand-canonical Monte Carlo (order-disorder, short-range order). icet goes into its own environment; `Install.bat` asks (needs the Microsoft C++ Build Tools on Windows).
- **Updates and problem reports:** at the first start the program asks once whether it may look for updates. Installed copies download the new installer, check its SHA-256 and install it; `git` copies pull. After an error, "Prepare a report…" shows a report with personal details removed, which the user can open as a GitHub issue. Nothing is sent without the user.

### Experimental or not tested on real data
- VASP output reading was tested on generated files only, not on output from a real VASP run.
- Quantum ESPRESSO: the program does not run `pw.x`; inputs and output reading were checked against reference outputs, not against a run from an HPC package.
- DMol³: checked with real `.outmol` files of benzene and anatase; spin-polarised runs were not tested.
- After an automatic update, reopening the program (installer `/MLIPRESTART`) is tested for the first time with this release.
- GCMC, the Workbench Monte Carlo and the cluster expansion trust the model: check the numbers that go into a paper with a few DFT calculations.
- Fine-tuning: **naive** is the recommended method; replay and LoRA are experimental.

### Note
- **Copies of v2.1.0 have no update notice yet:** install v2.2.0 once by hand (it installs over v2.1.0, projects are kept). From v2.2.0 on, the program offers new releases itself.
- The installer is not code-signed: Windows SmartScreen shows "More info" then "Run anyway". Check the `.sha256` file if you like.
- The installer file is still named `MLIP_Studio_Next_Setup_<version>.exe`.

## Türkçe

### Yenilikler
- **Başlangıç ekranı:** masaüstündeki tek kısayol, *MLIP Start*, Workbench'e ya da Aktif Öğrenme'ye götüren küçük bir ekran açar; örnekle deneme ve makaleye giden yol oradadır.
- **Geometri kıyas raporu (Workbench → Araçlar):** referans yapı (VASP `CONTCAR`, `OUTCAR`, `vasprun.xml` ya da CIF) ile MLIP sonucu: hücre, RMSD, aynı bağlar; Markdown ve CSV, komut satırından da.
- **Aktif Öğrenme'de DFT kodları:** CASTEP (değişmedi), VASP, Quantum ESPRESSO ve DMol³ (deneysel): program girdileri yazar ve çıktıları geri okur. 300 atom üstü yapılar "yalnız dış hesap" işaretiyle HPC paketine (Slurm dizi betikli zip) girebilir.
- **İnce ayar:** MACE'in yanında SevenNet-0 da ince ayarlanabilir; ince ayarlı SevenNet modeli Windows yolunda yüklenir (8c düzeltmesi).
- **Makale paketi:** parite grafikleri, tur başına RMSE/MAE ve önce/sonra şekilleri (PNG 300 dpi + SVG); Workbench sonuçları da eklenebilir.
- **Workbench'te Monte Carlo (deneysel):** atom, sarsma, bütün su molekülü ve atom değiş tokuşu hamleleri; ikinci model kuvvetleri izler; isteğe bağlı paralel tavlama; ısı sığası, blok ortalamalı hata çubukları ve g(r).
- **GCMC (deneysel):** verilen basınçlarda rijit molekül (su, CO₂, CH₄, N₂, H₂, Ar ya da dosya) ekleme ve çıkarma: izoterm, yoğunluk haritası, izosterik ısı.
- **Kinetik Monte Carlo (Workbench → Araçlar):** elle yazılan ya da Workbench NEB sonuçlarından alınan sıçramalar: sıcaklık başına difüzyon katsayısı ve Arrhenius doğrusu (tek parçacık, seyreltik sınır).
- **Küme açılımı + MC (isteğe bağlı, icet):** MLIP enerjilerine uydurulan küme açılımı, ardından kanonik ya da yarı-büyük kanonik Monte Carlo (düzen-düzensizlik, kısa erim düzeni). icet ayrı ortama kurulur; `Install.bat` sorar (Windows'ta Microsoft C++ Build Tools gerekir).
- **Güncelleme ve sorun raporu:** program ilk açılışta bir kez güncelleme denetlemeye izin ister. Kurulum paketiyle kurulmuş kopya yeni kurulum dosyasını indirir, SHA-256 değerini denetler ve kurar; `git` kopyası çeker. Bir hatadan sonra "Hata raporu hazırla…" kişisel bilgileri çıkarılmış bir rapor gösterir; kullanıcı bunu GitHub'da sorun olarak açabilir. Kullanıcı istemeden hiçbir şey gönderilmez.

### Deneysel ya da gerçek veriyle sınanmamış
- VASP çıktısı okuma yalnız üretilmiş dosyalarla sınandı, gerçek bir VASP koşusunun çıktısıyla sınanmadı.
- Quantum ESPRESSO: program `pw.x`'i çalıştırmaz; girdiler ve çıktı okuma başvuru çıktılarıyla denetlendi, HPC paketinden yapılmış bir koşuyla sınanmadı.
- DMol³: benzen ve anatazın gerçek `.outmol` dosyalarıyla denetlendi; spin polarize koşular sınanmadı.
- Otomatik güncellemeden sonra programın yeniden açılması (kurulum paketinde `/MLIPRESTART`) ilk kez bu sürümle sınanıyor.
- GCMC, Workbench Monte Carlo'su ve küme açılımı modele güvenir: makaleye girecek sayıları birkaç DFT hesabıyla denetleyin.
- İnce ayar: **naive** önerilen yöntemdir; replay ve LoRA deneyseldir.

### Not
- **v2.1.0 kopyalarında güncelleme bildirimi henüz yok:** v2.2.0'ı bir kez elle kurun (v2.1.0 üzerine kurulur, projeler korunur). v2.2.0'dan sonra program yeni sürümleri kendisi önerir.
- Kurulum paketi kod imzalı değildir: Windows SmartScreen'de "Ek bilgi" sonra "Yine de çalıştır". İsterseniz `.sha256` dosyasıyla denetleyin.
- Kurulum dosyasının adı hâlâ `MLIP_Studio_Next_Setup_<sürüm>.exe`.
