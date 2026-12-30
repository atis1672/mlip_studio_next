# Başlangıçtan makaleye / From start to paper

Bu sayfa, başlangıç ekranındaki "Makaleye giden yol" rehberiyle aynı sırayı izler. Her adımın başında hangi pencerede yapıldığı yazar; gerekmeyen adımı atlayın.
*This page follows the same order as "Path to a paper" on the start screen. Each step starts with the window it is done in; skip any step you do not need.*

<!-- TR -->
## Türkçe

**Başlangıç:** "MLIP Start" kısayolu (ya da `MLIP_Start.bat` / `.sh` / `.command`) başlangıç ekranını açar. Aktif Öğrenme penceresindeki "Örnekle dene" düğmesi döngüyü örnek anataz yapılarıyla, model ya da CASTEP gerekmeden gösterir.

1. **Workbench: yapı ve model seçimi.** Yapı dosyanızı yükleyin (CIF, xyz, POSCAR) ve iki üç modelle gevşetin (Hesap kurulumu → Hücre + iyon gevşetme). Hücre parametrelerini deney ya da DFT değerleriyle karşılaştırın, en yakın modeli seçin.
   - Elinizde bir referans yapı varsa (ör. VASP sonucu: `CONTCAR`, `OUTCAR`, `vasprun.xml`), **Analiz → Geometri kıyas raporu** referansla MLIP sonucunu karşılaştırır: hücre, atom yer değiştirmesi (RMSD) ve aynı bağların uzunlukları. Rapor Markdown ve CSV olarak kaydedilir. Aynı rapor komut satırından da çıkar: `python -m core.reports.geometry_compare REF TEST --match-order -o rapor.md`.
   - NEB ile sıçrama bariyerlerini hesapladıysanız **Hesap → Kinetik Monte Carlo (NEB bariyerleri)** onlardan sıcaklık başına difüzyon katsayısı ve Arrhenius doğrusu çıkarır (tek parçacık, seyreltik sınır; ν varsayılan 10 THz).
   - Workbench'te atom sınırı yoktur; 500 atomluk bir MOF burada hesaplanabilir. Yalnız fonon süper hücresi 500 atomu geçince uyarı verilir.
2. **Workbench: kararlılık.** Seçtiğiniz modelle kısa bir MD (NVT, 300 K) çalıştırın. Yapı dağılmıyorsa model bu sıcaklıkta kararlıdır.
3. **Model yetmiyorsa: Aktif Öğrenme'ye gönderin.** Workbench sonuç penceresinde "MD karelerini Aktif Öğrenme'ye gönder".
   - Aktif Öğrenme havuzu varsayılan olarak en çok **300 atomlu** yapıları alır, çünkü seçilen her yapı DFT'ye gider. Daha büyük yapılar reddedilir ve bir kutu her dosyayı nedeniyle listeler. DFT'yi süper bilgisayarda yapacaksanız Havuz sekmesindeki kutuyla büyük yapıları "yalnız dış hesap" olarak alabilirsiniz.
4. **Aktif Öğrenme: turlar.** Komite → seçim → DFT → ince ayar. DFT için ya "Yap" düğmesi bilgisayarınızda kurulu CASTEP'i çalıştırır, ya da hesabı Materials Studio'da yapıp `.castep` çıktılarını "CASTEP çıktılarını yükle…" ile içe alırsınız. Büyük hücreler, VASP, DMol³ ya da Quantum ESPRESSO için "HPC paketi hazırla" girdileri, SHA-256 listesini ve örnek Slurm betiğini tek zip'e koyar; dönen sonuçlar "Dış sonuçları içe al" ile (kısmi de olur) alınır, tur bu arada bekler. Projede tek DFT kodu kullanılır: CASTEP, VASP, DMol³ (deneysel) ya da Quantum ESPRESSO; program VASP, DMol³ ve QE girdilerini yazar ve çıktılarını okur, bu üçünü kendisi çalıştırmaz. Çoğu zaman 1–3 tur yeter; "Şu an ne yapmalıyım?" kutusu sıradaki işi söyler. Kılavuz: [`ACTIVE_LEARNING.md`](../ACTIVE_LEARNING.md).
5. **Aktif Öğrenme → Workbench.** "İnce ayarlı modeli Workbench'te kullan" yeni modeli Workbench'e geçirir.
6. **Workbench: makale hesapları.** EOS, elastik sabitler, fonon, MD ile g(r) ve MSD. Büyük hücrede dizilim taraması (ör. MOF gözeneğinde su yerleşimi, katkı yerleri) için Monte Carlo adımı; belli basınçta gözeneğe kaç molekül girdiği (su izotermi) için GCMC adımı. Sonuç penceresindeki "Makale paketine ekle" o sonucun grafiklerini, verisini ve ayarlarını Aktif Öğrenme projesinin makale paketine koyar. Yayına girecek sayıları birkaç DFT hesabıyla kontrol edin.
7. **Aktif Öğrenme: makale paketi.** "Makale paketi hazırla" yöntem metnini (TR/EN), tur özetini, tabloları, atıfları ve (kutu açıksa) parite ve tur başına hata şekillerini bir klasöre yazar. Yöntem metnini göndermeden önce kendiniz okuyun.

**Dürüst sınırlar:** ince ayar MACE ve SevenNet-0 içindir (SevenNet gerçek DFT verisinde henüz ölçülmedi); DMol³ okuması spin-polarize hesapla henüz sınanmadı; komite aynı temel modelden türediğinde üyeler birlikte yanılabilir; program kümeye doğrudan bağlanmaz (akış dosya tabanlıdır); VASP okuma yalnız yapay çıktılarla sınandı. Ayrıntı: `ACTIVE_LEARNING.md` → "Sınırlar".

<!-- EN -->
## English

**Start:** the "MLIP Start" shortcut (or `MLIP_Start.bat` / `.sh` / `.command`) opens the start screen. In the Active Learning window "Try the example" shows the active learning loop on sample anatase structures, with no model or CASTEP needed.

1. **Workbench: structure and model.** Load your structure file (CIF, xyz, POSCAR) and relax it with two or three models (Compute Setup → Cell + ion relaxation). Compare the cell parameters with experiment or DFT and pick the closest model.
   - If you have a reference structure (for example a VASP result: `CONTCAR`, `OUTCAR`, `vasprun.xml`), **Analysis → Geometry Comparison Report** compares it with the MLIP result: cell, atom displacement (RMSD) and the lengths of the same bonds. The report is saved as Markdown and CSV. The same report comes from the command line: `python -m core.reports.geometry_compare REF TEST --match-order -o report.md`.
   - If you computed hop barriers with NEB, **Calculation → Kinetic Monte Carlo (NEB barriers)** turns them into a diffusion coefficient per temperature and an Arrhenius line (one tracer, dilute limit; nu 10 THz by default).
   - The Workbench has no atom limit; a 500-atom MOF can be calculated there. Only a phonon supercell above 500 atoms gives a warning.
2. **Workbench: stability.** Run a short MD (NVT, 300 K) with the chosen model. If the structure holds together, the model is stable at this temperature.
3. **If the model is not good enough: send to Active Learning.** In the Workbench results window press "Send MD frames to Active Learning".
   - By default the Active Learning pool takes structures of **at most 300 atoms**, because every picked structure goes to DFT. Larger structures are refused, and a box lists each file with its reason. If DFT will run on a supercomputer, the box on the Pool tab accepts large structures as "external only".
4. **Active Learning: rounds.** Committee → selection → DFT → fine-tuning. For DFT either the "Do it" button runs the CASTEP installed on your computer, or you compute in Materials Studio and import the `.castep` outputs with "Load CASTEP outputs…". For large cells, VASP, DMol³ or Quantum ESPRESSO, "Prepare HPC package" puts the inputs, a SHA-256 list and an example Slurm script into one zip; the results come back with "Import external results" (partial is fine) and the round waits meanwhile. One DFT code per project: CASTEP, VASP, DMol³ (experimental) or Quantum ESPRESSO; the program writes VASP, DMol³ and QE inputs and reads their outputs, it does not run these three itself. One to three rounds are usually enough; the "What should I do now?" box names the next job. Guide: [`ACTIVE_LEARNING.md`](../ACTIVE_LEARNING.md).
5. **Active Learning → Workbench.** "Use the fine-tuned model in Workbench" takes the new model to the Workbench.
6. **Workbench: paper calculations.** EOS, elastic constants, phonons, g(r) and MSD from MD. For configuration sampling in a large cell (for example water in a MOF pore, dopant sites) the Monte Carlo step; for how many molecules enter the pores at a given pressure (a water isotherm) the GCMC step. "Add to paper package" in the results window puts that result's plots, data and settings into the paper package of an Active Learning project. Spot-check the numbers that go into the paper with a few DFT calculations.
7. **Active Learning: paper package.** "Prepare paper package" writes the methods text (TR/EN), the round summary, tables, citations and (box ticked) the parity and error-per-round figures into a folder. Read the methods text yourself before submitting.

**Honest limits:** fine-tuning is for MACE and SevenNet-0 (SevenNet not yet measured on real DFT data); DMol³ reading not yet checked with a spin-polarised run; when the committee derives from one foundation model its members can be wrong together; the program does not connect to a cluster directly (the flow is file based); VASP reading was tested with synthetic outputs only. Details: `ACTIVE_LEARNING.md` → "Limits".
