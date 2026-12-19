# -*- coding: utf-8 -*-
"""User manual shown in Help > Workbench Help (Turkish and English)."""

MANUAL = {
    "tr": """=================================================================================
 MLIP WORKBENCH — KULLANIM KILAVUZU (v2.1)
=================================================================================

1. AMAÇ
---------------------------------------------------------------------------------
MLIP Workbench, makine öğrenmeli atomlar arası potansiyellerle (MLIP) malzeme
hesapları yapan bir masaüstü çalışma alanıdır: MACE, SevenNet, ORB, MatterSim,
CHGNet ve kendi model dosyanız. Hesaplar ASE ile yapılır.

2. HIZLI BAŞLANGIÇ
---------------------------------------------------------------------------------
1) Dosya > Yapı yükle ile bir yapı açın (CIF, XYZ/extxyz, POSCAR, PDB...).
2) Üst çubuktaki "⚙ Hesap kurulumu" düğmesiyle (ya da Araçlar menüsünden) kurulum
   penceresini açın. Pencere üç sütundur: solda model ailesi ve model, ortada
   hesaplar, sağda seçili model, iş akışı ve Başlat.
3) Bir ya da daha fazla hesabı işaretleyin veya hazır bir iş akışı seçin.
4) İş akışındaki bir adımın "Ayarlar…" düğmesi o hesabın kendi giriş ekranını açar.
5) "İş akışını başlat"a basın; kontrol listesini okuyup onaylayın.
6) Bitince sonuç penceresi açılır: her hesap türünün kendi sayfası vardır.
"Hesap kurulumu" sekmesinde seçimin özeti, çalışma günlüğü ve ilerleme görünür.
"MLIP Start" kısayolu başlangıç ekranını açar: oradan iki pencereye, örnek
çalışmaya ve "Makaleye giden yol" rehberine geçilir.

3. MODELLER
---------------------------------------------------------------------------------
* Kurulu paketlerdeki 55 hazır model: MACE 25, SevenNet 9, ORB 15, MatterSim 2,
  CHGNet 3. Tabloda eğitim verisi, DFT düzeyi, kuvvet türü ve lisans görünür.
* "Kuvvet: Doğrudan" modellerde (orb-v2, Orb-v3 direct) kuvvetler enerjinin
  türevi değildir; elastik, NVE, frekans, NEB gibi hesaplarda onay istenir.
* Modele özgü ayarlar: SevenNet veri kaynağı (modal), MACE-MH model başı,
  MACE-POLAR / MACE-OMOL / Orb-v3 OMol için toplam yük ve spin çokluğu.
* Kendi modeliniz: "Kendi modelim" > model türü ve dosya (.model / .pth);
  ya da Model kataloğu > "Kendi modelini ekle".
* Model kataloğu (Araçlar > Model kataloğu): 55 modelde arama, aile / lisans /
  kuvvet türü / sistem süzgeci, ayrıntı kartı, lisans durumu ve "Bu modeli seç".
* Uyumluluk tablosu (Araçlar > Uyumluluk tablosu): hangi model grubunun hangi
  hesabı yapabildiği, yapı türüne göre. Başlığa tıklayınca grup modellere açılır;
  hücreye tıklayınca o model ve hesap seçilir.
* ASL lisanslı modeller yalnızca akademik, ticari olmayan kullanım içindir;
  ilk kullanımda lisans onayı istenir.

4. HESAPLARIN UYGUNLUĞU (Var / Dikkat / Yok)
---------------------------------------------------------------------------------
* Yapı türü otomatik algılanır: kristal, yüzey / 2B katman (bir eksende vakum),
  molekül. Gerekirse "Yapı türü" listesinden değiştirilir.
* Yok: seçilemez (ör. molekülde EOS, yüzeyde EOS, CHGNet dışında manyetik moment).
* Dikkat: seçilir, başlatmadan önce onay istenir (ör. yüzeyde hücre yalnızca
  düzlem içinde gevşetilir; doğrudan kuvvetli modelle elastik).
* Bir hesabın üstüne tıklayınca nedeni "Hesap bilgisi" kutusunda yazar.

5. İŞ AKIŞI
---------------------------------------------------------------------------------
* Sıra programca kurulur: hücre → optimizasyon → tek nokta → EOS → elastik →
  fonon → adsorpsiyon → yüzey → boşluk → NEB → TS → frekans → IR → NPT → NVT → NVE.
* Otomatik ön adımlar: EOS, elastik, fonon ve NPT için hücre gevşetme; titreşim
  için optimizasyon; MSD ve RDF için NVT; yalnızca modele özgü çıktı seçilirse
  tek nokta.
* Zincirleme: her adım bir önceki ana yapı adımının (hücre, optimizasyon, MD)
  çıktısını kullanır. Adsorpsiyon ve geçiş durumu yapıları yalnızca frekans, IR
  ve TS aramaya aktarılır. İsterseniz zincirlemeyi kapatın.
* MSD ve RDF ayrı bir MD istemez; son MD adımının yörüngesinden hesaplanır.
* Manyetik moment, dipol ve belirsizlik her adımda ek çıktı olarak kaydedilir.
* Yapılar: seçili yapı ya da projedeki tüm yapılar (toplu). Bir yapıya uymayan
  adım o yapıda atlanır ve raporda yazılır.
* Hata politikası: "Dur" ya da "Atla, bağımsız adımlarla devam et".

6. HESAPLAR: GİRDİLER VE ÇIKTILAR
---------------------------------------------------------------------------------
Tek nokta        : -                                 | E, E/atom, fmax, gerilme, basınç
Optimizasyon     : optimizer, fmax, adım, sabit atom | optimize yapı (CIF/XYZ/POSCAR), yakınsama
Hücre gevşetme   : + basınç (GPa)                    | gevşetilmiş hücre, hacim değişimi, uzay grubu
EOS              : EOS türü, gerinim, nokta sayısı   | V0, E0, B, B', E(V) eğrisi
Elastik          : gerinim, nokta, iyon gevşetme     | Cij, K/G (Voigt-Reuss-Hill), E, ν, Born kararlılığı;
                                                     | yüzeyde C11, C22, C12, C66 (N/m), 2B Young modülü
MD NVE/NVT/NPT   : T, adım, zaman adımı, süper hücre,| T, Epot, hacim, yoğunluk, basınç, enerji kayması,
                   termostat / barostat              | yörünge (extxyz), son kare
MSD              : uyum aralığı                      | MSD(t), D (cm²/s), element başına
RDF              : rmax, aralık, element çiftleri    | g(r), kısmi g(r)
Frekans / ZPE    : atomlar, yer değiştirme, T        | frekanslar, sanal modlar, ZPE, U/S/F (harmonik)
Fonon            : süper hücre, yer değiştirme, q-ağı| bant yapısı, DOS, en düşük frekans, F/S/Cv(T)
IR               : atomlar, yer değiştirme, genişlik | IR şiddetleri ve spektrum (MACE-POLAR)
NEB / CI-NEB     : bitiş yapısı (FS), ara yapı, görüntü| enerji profili, ileri/geri bariyer, ΔE, TS yapısı,
                   sayısı, interpolasyon, k, optimizer| TS'de sanal frekans kontrolü
TS arama (dimer) : TS tahmini, fmax                  | TS yapısı, eğrilik, sanal frekans kontrolü
Adsorpsiyon      : adsorbat, yükseklik, site türleri,| site başına E_ads, en kararlı site, referans
                   referans; kristalde hkl, katman   |
Yüzey enerjisi   : kristalde hkl/katman/vakum,       | γ (J/m²)
                   yüzeyde kristal referans dosyası  |
Boşluk oluşumu   : atom no, süper hücre, μ           | E_f, kullanılan μ
Monte Carlo      : T, adım sayısı, su hamlesi, yer   | kabul oranı, etkin örnek sayısı, enerji izi,
 (deneysel)        değiştiren çiftler, ikinci model, | hata çubuklu ortalama enerji, ısı sığası,
                   paralel tavlama (en yüksek T,     | g(r), paralel tavlamada sıcaklık başına E
                   kopya sayısı), g(r)               | ve ısı sığası, mc_trajectory.extxyz
Küme açılımı +   : yer değiştirmeler (ör. Cu: Cu, Au | CV hatası, ECI tablosu, uyum grafiği;
 MC (icet,          ya da O: O, X), kesme yarıçapları,| sıcaklık başına E, ısı sığası, kısa erim
 isteğe bağlı)      eğitim yapısı sayısı, MC türü,   | düzeni (kanonik) ya da bileşim (yarı-büyük
                   bileşim ya da Δμ, sıcaklıklar     | kanonik), model.ce, en düşük T yapısı
GCMC (deneysel)  : molekül (su, CO₂, CH₄, N₂, H₂, Ar | basınç başına ortalama molekül sayısı,
                   ya da dosya), T, basınç listesi   | izoterm (mmol/g; CSV, PNG, SVG), kabul
                   (kPa, ';' ile), en kısa mesafe,   | oranları, izosterik ısı, yoğunluk haritası
                   yerleştirme bölgesi, ikinci model | (.cube), gcmc_frames.extxyz, eşik üstü kareler

7. GİRİŞ EKRANLARI
---------------------------------------------------------------------------------
* Her hesabın kendi ekranı vardır: solda numaralı bölümler, sağda özet (hesap
  sayısı, atom sayısı, süre) ve uyarılar; bazılarında önizleme.
* NEB: bitiş yapısı başlangıçla karşılaştırılır (atom sayısı, sıra, hücre, en çok
  yer değiştiren atomlar); üstten görünümde hareket oku.
* Adsorpsiyon: "Siteleri bul" yüzeydeki üst / köprü / oyuk sitelerini listeler;
  denenecek siteler tek tek seçilir. Referans formülü yazılır.
* Fonon: otomatik süper hücre, atom ve yer değiştirme sayısı, örgüden bant yolu.
* MD: topluluk (NVE / NVT / NPT), toplam süre (ps), kare sayısı, MSD / RDF ayarları.
* Elastik: hesap sayısı ve gerinim düzeyleri; yüzeyde 2B notu.

8. SONUÇLAR
---------------------------------------------------------------------------------
* Her adım ayrı bir klasöre yazılır (Runs/JOB_WF_xxx/...). summary.md ve
  results.json iş klasöründedir.
* Sonuç penceresi: solda yapılar ve adımlar, sağda seçili adımın sayfası. Her hesap
  türü kendi düzenine sahiptir: üstte ana sayılar, altta grafik ve tablolar
  (ör. NEB enerji profili ve görüntü tablosu; fonon bant + DOS ve ısıl özellikler;
  Cij tablosu ve VRH modülleri; site tablosu; MD sıcaklık / enerji / hacim, MSD, RDF).
* "Modele özgü çıktılar" sekmesi: manyetik momentler, dipol / yükler, belirsizlik.
* Düğmeler: yapıyı 3B görünüme yükle, tabloyu CSV kaydet, grafiği PNG / SVG / PDF
  kaydet, adım klasörünü aç. Araçlar > İş akışı sonuçları ile yeniden açılır.
* "Makale paketine ekle": sonucun grafiklerini (PNG 300 dpi, SVG), tablolarını
  (CSV) ve ayarlarını seçtiğiniz Aktif Öğrenme projesinin makale paketine yazar.
* "MD karelerini Aktif Öğrenme'ye gönder": MD ya da Monte Carlo karelerini Aktif
  Öğrenme havuzuna aday olarak ekler (orada 300 atom sınırı geçerlidir).
* Araçlar > Geometri kıyas raporu: bir referans yapıyı (ör. VASP'ın CONTCAR,
  OUTCAR ya da vasprun.xml dosyası) MLIP sonucuyla karşılaştırır: hücre, RMSD ve
  aynı bağların uzunlukları. Rapor Markdown ve CSV olarak kaydedilir.
* Araçlar > Kinetik Monte Carlo (NEB bariyerleri): sıçramaları (başlangıç ve
  varış yeri, Ea, ν, yer değiştirme) elle yazın ya da bir Workbench çalışmasının
  results.json dosyasındaki NEB adımlarından alın. Sıcaklık başına difüzyon
  katsayısı D (hata çubuğuyla), yerlerde geçen süre oranı ve Arrhenius doğrusu
  verir; CSV, grafik ve rapor kaydedilir. Seyreltik sınır (tek parçacık); ν
  hesaplanmaz, varsayılan 10 THz.

9. DİL
---------------------------------------------------------------------------------
Üst menüde "Dil / Language" > Türkçe / English. Seçim saklanır.

10. 3B GÖRÜNÜM
---------------------------------------------------------------------------------
* Fareyle sürükle: döndür. Tekerlek: yakınlaştır / uzaklaştır. Atoma tıkla:
  seçim; "Distance" ve "Angle" açıkken iki ya da üç atom seçince mesafe / açı yazılır.
* Sağ tık (macOS'ta orta tuş ya da Ctrl+tık): Projeksiyon menüsü. Ortografik
  (varsayılan) paralel izdüşümdür, uzunlukları karşılaştırmak için uygundur;
  Perspektif derinlik hissi verir. Seçim ~/.mlip_studio/viewer.json'da saklanır.
* Üst satır: "↻ +30°" döndürür; 3D / XY / XZ / YZ hazır görünüşlerdir;
  "Save PS" görüntüyü PostScript (.ps) olarak kaydeder.
* Alt satır: Axes (eksenler), Cell (hücre), Selection, Distance, Angle,
  ViewCube, Orientation göstergelerini açar / kapatır.

11. PROJE KLASÖRLERİ VE DOSYALAR
---------------------------------------------------------------------------------
Bir proje klasörü şunları içerir: Structures (yapılar), Jobs (iş kayıtları), Runs
(her hesabın çıktısı: summary.md, results.json, yapı ve yörünge dosyaları), Results,
Reports (PDF / TeX / Markdown raporlar), Models, Notes (not defteri), Exports,
project.json, project_memory.json ve workbench_memory.json. Dil ve ayarlar
~/.mlip_studio/settings.json, lisans onayları accepted_licenses.json dosyasındadır.
Program varsayılan olarak boş bir projeyle açılır; örnek veriler yalnızca
MLIP_DEMO_DATA=1 ile gösterilir.

12. YARDIM, GÜNCELLEME VE SORUN BİLDİRME
---------------------------------------------------------------------------------
* Help menüsü: Çalışma alanı yardımı (bu kılavuz), Fizik ve matematik altyapısı,
  Kurulum rehberi, SSS / Sorun giderme, Lisanslar ve Hakkında.
* Help > Güncellemeleri denetle: GitHub'daki en yeni sürümü sorar; yeni sürüm varsa
  indirme / sürüm sayfası düğmesi çıkar. Hiçbir şey kendiliğinden indirilmez.
  Açılışta denetim "Hakkında" sekmesindeki kutuyla açılır (varsayılan kapalı).
* Sorun bildirirken Hakkında sekmesindeki "Sistem bilgisini kopyala" çıktısını ve
  install_log.txt dosyasını ekleyin.
* Bilimsel çalışmada atıf için "Atıf metnini kopyala" düğmesini kullanın.

13. MLIP ACTIVE LEARNING STUDIO (AKTİF ÖĞRENME PROGRAMI)
---------------------------------------------------------------------------------Aynı kurulumla gelen ikinci programdır: potansiyeli en az DFT hesabıyla geliştirmek
için hangi yapıların DFT ile hesaplanacağını seçer. Açmak için Araçlar >
MLIP Active Learning Studio... ya da Başlat menüsündeki kısayol.
* Akış: havuz -> komite belirsizliği -> seçim (her satırda gerekçe) -> DFT girdileri
  -> DFT hesabı -> çıktıları yükleme -> ince ayar -> yeni tur.
* DFT kodu projede tektir: CASTEP ("Yap" düğmesi kurulu CASTEP'i çalıştırır ya da
  Materials Studio'daki .castep çıktısı okunur), VASP (girdi yazar, vasprun.xml /
  OUTCAR okur), DMol³ (deneysel; girdi yazar, .outmol okur) ya da Quantum ESPRESSO
  (girdi ve SSSP psödopotansiyelleri yazar, .pwo okur). Süper bilgisayar
  için "HPC paketi" hazırlanır.
* Havuza varsayılan olarak en çok 300 atomlu yapılar alınır; Workbench'te sınır yok.
* İlk kez mi? Programda "Örnekle dene (CASTEP gerekmez)" düğmesi tüm döngüyü
  birkaç dakikada gösterir. Ayrıntılar için o programdaki "Yardım" düğmesine basın.
* İnce ayar MACE ve SevenNet-0 içindir ve yalnızca Active Learning programındadır.

14. UYARI
---------------------------------------------------------------------------------
MLIP sonuçları, özellikle reaksiyon bariyerleri ve adsorpsiyon enerjileri, DFT
ile doğrulanmalıdır. Isıl iletkenlik (BTE) bu sürümde yoktur; ince ayar bu
çalışma alanında değil, Active Learning programındadır.
Yazılım "olduğu gibi" sunulur; ayrıntılar Lisanslar sekmesindedir.
""",
    "en": """=================================================================================
 MLIP WORKBENCH — USER MANUAL (v2.1)
=================================================================================

1. PURPOSE
---------------------------------------------------------------------------------
MLIP Workbench is a desktop workbench for materials calculations with machine-
learning interatomic potentials (MLIPs): MACE, SevenNet, ORB, MatterSim, CHGNet
and your own model file. Calculations run with ASE.

2. QUICK START
---------------------------------------------------------------------------------
1) File > Load Structure (CIF, XYZ/extxyz, POSCAR, PDB...).
2) Open the setup window with "⚙ Compute Setup" in the top bar (or from Tools).
   It has three columns: model family and model on the left, calculations in the
   middle, selected model, workflow and Start on the right.
3) Tick one or more calculations, or choose a preset workflow.
4) A step's "Settings…" button opens that calculation's own input screen.
5) Press "Start workflow"; read and confirm the pre-run check.
6) A results window opens when done: every calculation type has its own page.
The "Compute setup" tab shows the selection summary, the run log and progress.
The "MLIP Start" shortcut opens the start screen: from there you reach both
windows, the example and the "Path to a paper" guide.

3. MODELS
---------------------------------------------------------------------------------
* All 55 pretrained checkpoints of the installed packages: MACE 25, SevenNet 9,
  ORB 15, MatterSim 2, CHGNet 3, with training data, DFT level, force type, licence.
* "Forces: Direct" models (orb-v2, Orb-v3 direct) do not compute forces as the
  energy derivative; elastic, NVE, frequency and NEB runs ask for confirmation.
* Model-specific options: SevenNet fidelity (modal), MACE-MH head, total charge
  and spin multiplicity for MACE-POLAR / MACE-OMOL / Orb-v3 OMol.
* Your own model: "Custom model" > model type and file (.model / .pth), or
  Model catalogue > "Add your own model".
* Model catalogue (Tools > Model Catalogue): search the 55 models, filter by family,
  licence, force type and system, see a detail card and licence status, choose.
* Compatibility table (Tools > Compatibility Table): which model group can do which
  calculation, per structure type. Click a header to expand a group into its models;
  click a cell to select that model and calculation.
* ASL-licensed models are for academic, non-commercial use; acceptance is asked
  on first use.

4. AVAILABILITY (Yes / Caution / No)
---------------------------------------------------------------------------------
* The structure type is detected: bulk crystal, slab / 2D layer (vacuum along one
  axis) or molecule. Override it in "Structure type" if needed.
* No: not selectable (e.g. EOS on a molecule or slab, magnetic moments without CHGNet).
* Caution: selectable, confirmed before the run (e.g. in-plane cell relaxation
  for slabs, elastic constants with a direct-force model).
* Click a calculation to see the reason in "Calculation info".

5. WORKFLOW
---------------------------------------------------------------------------------
* Order is set by the program: cell → optimisation → single point → EOS → elastic
  → phonons → adsorption → surface → vacancy → NEB → TS → frequencies → IR → NPT
  → NVT → NVE.
* Automatic steps: cell relaxation before EOS, elastic, phonons and NPT; an
  optimisation before vibrations; NVT for MSD and RDF; a single point when only
  model outputs are selected.
* Chaining: each step uses the output of the previous main-line step (cell,
  optimisation, MD). Adsorption and transition-state structures feed only
  frequencies, IR and the TS search. Chaining can be switched off.
* MSD and RDF use the last MD trajectory; no extra MD run.
* Magnetic moments, dipoles and uncertainty are saved with every step.
* Structures: selected structure or all project structures (batch). Steps that do
  not fit a structure are skipped for it and listed in the report.
* Failure policy: "Stop" or "Skip, continue with independent steps".

6. CALCULATIONS: INPUTS AND OUTPUTS
---------------------------------------------------------------------------------
Single point     : -                                 | E, E/atom, fmax, stress, pressure
Optimisation     : optimizer, fmax, steps, fixed atoms| optimised structure (CIF/XYZ/POSCAR), convergence
Cell relaxation  : + pressure (GPa)                  | relaxed cell, volume change, space group
EOS              : EOS type, strain, points          | V0, E0, B, B', E(V) curve
Elastic          : strain, points, ion relaxation    | Cij, K/G (Voigt-Reuss-Hill), E, ν, Born stability;
                                                     | slabs: C11, C22, C12, C66 (N/m), 2D Young's modulus
MD NVE/NVT/NPT   : T, steps, time step, supercell,   | T, Epot, volume, density, pressure, energy drift,
                   thermostat / barostat             | trajectory (extxyz), last frame
MSD              : fit window                        | MSD(t), D (cm²/s), per element
RDF              : rmax, bins, element pairs         | g(r), partial g(r)
Frequencies / ZPE: atoms, displacement, T            | frequencies, imaginary modes, ZPE, U/S/F (harmonic)
Phonons          : supercell, displacement, q-mesh   | band structure, DOS, lowest frequency, F/S/Cv(T)
IR               : atoms, displacement, width        | IR intensities and spectrum (MACE-POLAR)
NEB / CI-NEB     : final structure, TS guess, images,| energy profile, forward/backward barrier, ΔE,
                   interpolation, k, optimizer       | TS structure, imaginary-mode check at the TS
TS search (dimer): TS guess, fmax                    | TS structure, curvature, imaginary-mode check
Adsorption       : adsorbate, height, site types,    | E_ads per site, most stable site, reference
                   reference; for bulk hkl, layers   |
Surface energy   : bulk: hkl/layers/vacuum;          | γ (J/m²)
                   slab: bulk reference file         |
Vacancy          : atom number, supercell, μ         | E_f, μ used
Monte Carlo      : T, number of steps, water moves,  | acceptance, effective samples, energy trace,
 (experimental)    swap pairs, second model, paral-  | mean energy with error bar, heat capacity,
                   lel tempering (top T, replicas),  | g(r), E and heat capacity per temperature
                   g(r)                              | with tempering, mc_trajectory.extxyz
Cluster expansion: substitutions (e.g. Cu: Cu, Au or | CV error, ECI table, parity plot; per
 + MC (icet,        O: O, X), cutoffs, number of      | temperature E, heat capacity, short-range
 optional)          training structures, ensemble,    | order (canonical) or composition (semi-
                   composition or Δμ, temperatures   | grand canonical), model.ce, lowest-T cell
GCMC             : molecule (water, CO₂, CH₄, N₂, H₂,| mean molecule count per pressure, isotherm
 (experimental)    Ar or a file), T, pressure list   | (mmol/g; CSV, PNG, SVG), acceptance rates,
                   (kPa, with ';'), shortest         | isosteric heat, density map (.cube),
                   distance, insertion region, model | gcmc_frames.extxyz, frames over the threshold

7. INPUT SCREENS
---------------------------------------------------------------------------------
* Every calculation has its own screen: numbered sections on the left, a summary
  (number of calculations, atoms, duration) and notes on the right; some show a preview.
* NEB: the final structure is compared with the initial one (atom count, order,
  cell, largest displacements), with a top-view arrow.
* Adsorption: "Find sites" lists the top / bridge / hollow sites; choose which to
  try one by one. The reference formula is shown.
* Phonons: automatic supercell, number of atoms and displacements, band path from
  the lattice.
* MD: ensemble (NVE / NVT / NPT), total time (ps), frames, MSD / RDF settings.
* Elastic: number of calculations and strain levels; 2D note for slabs.

8. RESULTS
---------------------------------------------------------------------------------
* Every step writes to its own folder (Runs/JOB_WF_xxx/...); summary.md and
  results.json are in the job folder.
* The results window lists structures and steps on the left and the selected
  step's page on the right. Each calculation type has its own layout: key numbers
  on top, plots and tables below (e.g. NEB energy profile and image table; phonon
  bands + DOS and thermal properties; Cij table and VRH moduli; site table; MD
  temperature / energy / volume, MSD, RDF).
* "Model-specific outputs" tab: magnetic moments, dipole / charges, uncertainty.
* Buttons: load the structure into the 3D view, save tables as CSV, save the plot
  as PNG / SVG / PDF, open the step folder. Reopen from Tools > Workflow Results.
* "Add to paper package": writes the result's plots (PNG 300 dpi, SVG), tables (CSV)
  and settings into the paper package of an Active Learning project you choose.
* "Send MD frames to Active Learning": adds MD or Monte Carlo frames to the Active
  Learning pool as candidates (the 300-atom limit applies there).
* Tools > Geometry Comparison Report: compares a reference structure (e.g. a VASP
  CONTCAR, OUTCAR or vasprun.xml) with the MLIP result: cell, RMSD and the lengths
  of the same bonds. The report is saved as Markdown and CSV.
* Tools > Kinetic Monte Carlo (NEB barriers): type the hops (from and to site, Ea,
  nu, displacement) or take them from the NEB steps in a Workbench run's
  results.json. Gives the diffusion coefficient D per temperature (with an error
  bar), the time fraction per site and the Arrhenius line; CSV, plot and report
  are saved. Dilute limit (one tracer); nu is not computed, 10 THz by default.

9. LANGUAGE
---------------------------------------------------------------------------------
Top menu "Dil / Language" > Türkçe / English. The choice is saved.

10. 3D VIEW
---------------------------------------------------------------------------------
* Drag with the mouse: rotate. Wheel: zoom. Click an atom: select; with "Distance"
  and "Angle" on, selecting two or three atoms prints the distance / angle.
* Right click (macOS: middle button or Ctrl+click): Projection menu. Orthographic
  (default) is a parallel projection, good for comparing lengths; Perspective gives
  a sense of depth. The choice is stored in ~/.mlip_studio/viewer.json.
* Top row: "↻ +30°" rotates; 3D / XY / XZ / YZ are preset views; "Save PS" saves
  the picture as PostScript (.ps).
* Bottom row: toggles Axes, Cell, Selection, Distance, Angle, ViewCube and
  Orientation indicators.

11. PROJECT FOLDERS AND FILES
---------------------------------------------------------------------------------
A project folder contains: Structures, Jobs (job records), Runs (output of every
calculation: summary.md, results.json, structure and trajectory files), Results,
Reports (PDF / TeX / Markdown), Models, Notes (notebook), Exports, project.json,
project_memory.json and workbench_memory.json. Language and settings are in
~/.mlip_studio/settings.json, licence acceptances in accepted_licenses.json.
By default the program starts with an empty project; sample data is shown only
with MLIP_DEMO_DATA=1.

12. HELP, UPDATES AND REPORTING PROBLEMS
---------------------------------------------------------------------------------
* Help menu: Workbench Help (this guide), Physics & Mathematics Background,
  Installation Guide, FAQ / Troubleshooting, Licences and About.
* Help > Check for Updates asks GitHub for the newest version; if there is one, a
  download / release-page button appears. Nothing is downloaded automatically.
  The start-up check is switched on with the box on the About tab (off by default).
* When reporting a problem attach the output of "Copy system info" on the About tab
  and the install_log.txt file.
* For scientific work use the "Copy citation" button.

13. MLIP ACTIVE LEARNING STUDIO
---------------------------------------------------------------------------------The second program installed alongside this one: it chooses which structures to
compute with DFT so the potential improves with as few DFT calculations as
possible. Open it from Tools > MLIP Active Learning Studio... or the Start menu.
* Flow: pool -> committee uncertainty -> selection (with a reason per row) -> DFT
  inputs -> DFT calculation -> load the outputs -> fine-tuning -> next round.
* One DFT code per project: CASTEP ("Do it" runs the installed CASTEP, or the
  .castep output from Materials Studio is read), VASP (writes inputs, reads
  vasprun.xml / OUTCAR), DMol³ (experimental; writes inputs, reads .outmol) or
  Quantum ESPRESSO (writes inputs with the SSSP pseudopotentials, reads .pwo).
  For a supercomputer an "HPC package" is prepared.
* The pool takes structures of at most 300 atoms by default; the Workbench has no limit.
* First time? "Try the example (no CASTEP)" runs the whole loop in a few minutes.
  See the "Help" button in that program for details.
* Fine-tuning is for MACE and SevenNet-0 and lives only in the Active Learning program.

14. NOTE
---------------------------------------------------------------------------------
MLIP results, especially reaction barriers and adsorption energies, should be
validated with DFT. Thermal conductivity (BTE) is not in this version; fine-tuning is
not in this workbench but in the Active Learning program.
The software is provided "as is"; see the Licences tab for details.
""",
}
