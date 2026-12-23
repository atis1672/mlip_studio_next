# Parçacık Laboratuvarı / Particle Lab

*Türkçe:* `Particle_Lab.bat` (Linux/macOS: `bash Particle_Lab.sh`), başlangıç ekranındaki **Fizik laboratuvarları** kartı ya da Workbench'te *Araçlar > Parçacık Laboratuvarı*. / *English:* `Particle_Lab.bat` (Linux/macOS: `bash Particle_Lab.sh`), the **Physics laboratories** card of the start screen, or *Tools > Particle Lab* in the Workbench.

## Türkçe

| Sayfa | Ne hesaplanır | Neyle sınandı (`tests/test_particle_lab.py`) |
|---|---|---|
| **Çekirdek** | Nüklid haritası, bozunma zinciri (Bateman çözümü ve tek tek atomlar), Q değeri, eşik, Coulomb engeli, Gamow tepesi, füzyon hızları, fisyon enerjileri, reaktör kinetiği, Rutherford yörüngeleri, Woods-Saxon düzeyleri | ²³⁸U Qα = 4,27 MeV; Bosch-Hale tablosu; Rutherford formülü; sihirli sayılar 2–126; ²⁰⁸Pb proton yarıçapı 5,5 fm |
| **Maddeden geçiş** | İyonlaşma, saçılma, frenleme ışıması, fotoelektrik, Compton, çift oluşumu, yok olma, müon ve pion bozunumu, yalın çekirdek tepkimeleri | Proton menzili (PSTAR), en küçük iyonlaşma ve kritik enerji (PDG), foton zayıflaması (NIST), duş doruğu, enerji hesabı |
| **Çarpışma ve bozunum** | Breit-Wigner kütlesi, iki ve üç adımlı bozunum, selenoitte sarmal, detektör çözünürlüğü, tepe uydurma | Uydurulan kütleler PDG değerleriyle |
| **Hızlandırıcı** | FODO optiği, dağılım, betatron ve sinkrotron hareketi, kromatiklik ve iki sekstupol ailesiyle düzeltilmesi, RF kovası, hızlandırma ve geçiş enerjisi, sinkrotron ışıması, sönümleme ve denge emitansı; proton, elektron, pozitron, alfa, karbon iyonu | İnce mercek formülleri; izlenen parçacıkların ayarı, kromatikliği ve yörüngesi; LEP ve LHC'nin tur başına kaybı (126 MeV, 6,7 keV); S.Y. Lee'nin emitans formülü |
| **Işık kaynakları** | Dipol ışıması; ondülatör (harmonikler, akı, parlaklık, eşevreli pay); çok bükümlü akromat halkasında birim hücrenin optiği ve emitans; serbest elektron lazerinde kazanç, mikro demetlenme, doyum; lazerin plazmadaki dalgası ve onda hızlanan elektron | Elektronun yörüngesinden doğrudan hesaplanan tayf; MAX IV'ün yayımlanan emitansı (328 pm; hesap 282), tur kaybı (360 keV; 375), momentum sıkışması (3,07·10⁻⁴; 3,05·10⁻⁴); LCLS tasarımında ρ ve kazanç uzunluğu (4,3 m); doğrusal ve doğrusal olmayan plazma dalgasının kapalı formülleri |
| **Kristale çarpma** | EMT + ZBL moleküler dinamiği, boşluk ve ara yer sayımı, eşik araması, NRT | ASE'nin EMT'siyle aynı enerji ve kuvvet; iki atomda ZBL; enerji korunumu |

**Bilmeniz gerekenler**
- Nötronlar maddeden geçişte izlenmez ve çekirdek tepkimeleri yalındır: **doz, tedavi planı ya da zırh hesabı için kullanmayın** (Geant4, FLUKA, MCNP kullanın).
- Çarpışma sayfasında kinematik kesindir, olay oranları temsilidir.
- Hızlandırıcı tek parçacık fiziğidir: uzay yükü, iz alanları, mıknatıs hataları ve dipollerin zayıf odaklaması yoktur; ışıma ve kavite turda bir kez, dağılımın sıfır olduğu varsayılan bir yerde uygulanır.
- Işık kaynakları: MBA halkasında yalnız birim hücre tamdır, akromatın uçları ideal sayılır; bu yüzden emitans gerçek halkadan biraz küçük çıkar. Hibrit örgüler (ESRF-EBS, APS-U) bu hücreyle kurulamaz, yalnız yayımlanan değerleri gösterilir. Demet içi saçılma yoktur. FEL denklemleri tek frekanslı ve tek boyutludur; üç boyutun etkisi Ming Xie'nin formülüyle katılır. Plazma dalgası tek boyutludur, lazer zayıflamaz.
- "5. nesil ışık kaynağı" için kabul edilmiş bir tanım yoktur; çoğunlukla plazma hızlandırıcıyla beslenen küçük serbest elektron lazeri kastedilir.
- Kristal sayfasındaki EMT basit bir potansiyeldir ve elektronlara giden enerjiyi içermez; eşik değerleri kabaca 10 eV içinde güvenilirdir.
- Fisyon parça dağılımı beş Gauss'lu bir modeldir. Kritik kütle ve düzenek hesabı bilerek yoktur; reaktör kinetiği verilen reaktiviteyle ve yalnız ani kritikliğin altında çalışır.
- NUBASE2020 tablosu izomerlere giden dalları ayrı vermez; örneğin ⁹⁹Mo doğrudan ⁹⁹Tc'ye gider.
- "Son gelişmeler" 22 Aralık 2026'da denetlendi; kendiliğinden güncellenmez.

## English

| Page | What is calculated | Checked against (`tests/test_particle_lab.py`) |
|---|---|---|
| **Nucleus** | Nuclide chart, decay chains (Bateman's solution and single atoms), Q values, thresholds, Coulomb barrier, Gamow peak, fusion reactivities, fission energies, reactor kinetics, Rutherford orbits, Woods-Saxon levels | ²³⁸U Qα = 4.27 MeV; the Bosch-Hale table; Rutherford's formula; magic numbers 2–126; proton radius of ²⁰⁸Pb 5.5 fm |
| **Through matter** | Ionisation, scattering, bremsstrahlung, photoelectric effect, Compton, pair production, annihilation, muon and pion decay, simplified nuclear reactions | Proton ranges (PSTAR), minimum ionisation and critical energies (PDG), photon attenuation (NIST), shower maximum, energy balance |
| **Collisions and decays** | Breit-Wigner masses, two- and three-step decays, helices in a solenoid, detector resolution, peak fit | Fitted masses against the PDG values |
| **Accelerator** | FODO optics, dispersion, betatron and synchrotron motion, chromaticity and its correction with two sextupole families, RF bucket, acceleration and transition, synchrotron radiation, damping and equilibrium emittance; protons, electrons, positrons, alphas, carbon ions | Thin-lens formulas; tune, chromaticity and orbit of tracked particles; the loss per turn of LEP and LHC (126 MeV, 6.7 keV); S.Y. Lee's emittance formula |
| **Light sources** | Dipole radiation; undulator (harmonics, flux, brilliance, coherent part); optics of the unit cell and emittance of a ring of multi-bend achromats; gain, bunching and saturation of a free-electron laser; the wake of a laser in a plasma and an electron riding on it | Spectrum calculated directly from the electron's path; published emittance of MAX IV (328 pm; calculated 282), loss per turn (360 keV; 375), momentum compaction (3.07·10⁻⁴; 3.05·10⁻⁴); ρ and gain length of the LCLS design (4.3 m); closed formulas of the linear and nonlinear plasma wave |
| **Crystal hit** | EMT + ZBL molecular dynamics, counting vacancies and interstitials, threshold search, NRT | Same energy and forces as ASE's EMT; ZBL for a close pair; energy conservation |

**What to know**
- Neutrons are not followed through matter and nuclear reactions are simplified: **do not use it for dose, treatment or shielding decisions** (use Geant4, FLUKA, MCNP).
- On the collision page the kinematics is exact, the event rates are illustrative.
- The accelerator is single-particle physics: no space charge, wake fields, magnet errors or weak focusing of the dipoles; radiation and the cavity act once per turn, at a place assumed to be free of dispersion.
- Light sources: for the MBA ring only the unit cell is exact, the ends of the achromat are ideal, so the emittance comes out somewhat smaller than in the real ring. Hybrid lattices (ESRF-EBS, APS-U) cannot be built from this cell; only their published values are shown. No intrabeam scattering. The FEL equations have one frequency and one dimension; the effect of three dimensions enters through Ming Xie's formula. The plasma wave is one-dimensional and the laser does not weaken.
- There is no agreed definition of a "5th generation light source"; it mostly means a small free-electron laser fed by a plasma accelerator.
- EMT on the crystal page is a simple potential without energy loss to electrons; thresholds are good to roughly 10 eV.
- The fission fragment distribution is a model of five Gaussians. Critical masses and assemblies are left out on purpose; reactor kinetics works with a given reactivity, below prompt critical only.
- The NUBASE2020 table does not list branches to isomers; ⁹⁹Mo, for example, goes straight to ⁹⁹Tc.
- "Latest developments" was checked on 22 December 2026 and does not update itself.

## Veri ve yöntem kaynakları / Data and methods

- F.G. Kondev et al., NUBASE2020, *Chin. Phys. C* **45**, 030001 (2021); newer: ¹⁰⁴Te, I. Cox et al., *Nature* **654**, 52 (2026).
- H.-S. Bosch, G.M. Hale, *Nucl. Fusion* **32**, 611 (1992). G. Royer, *J. Phys. G* **26**, 1149 (2000). G.R. Keepin et al., *Phys. Rev.* **107**, 1044 (1957). V.E. Viola et al., *Phys. Rev. C* **31**, 1550 (1985).
- Particle Data Group, *Review of Particle Physics* and *Atomic and Nuclear Properties of Materials*. R.M. Sternheimer et al., *At. Data Nucl. Data Tables* **30**, 261 (1984).
- J.H. Hubbell, S.M. Seltzer, NIST X-Ray Mass Attenuation Coefficients. NIST PSTAR.
- Light sources: K.-J. Kim in *X-Ray Data Booklet*; T. Tanaka, H. Kitamura, *J. Synchrotron Rad.* **16**, 380 (2009); P. Elleaume et al., *Nucl. Instrum. Methods A* **455**, 503 (2000) (gap); A. Wolski, *Low-emittance storage rings*, arXiv:1507.02213; Z. Huang, K.-J. Kim, *Phys. Rev. ST Accel. Beams* **10**, 034801 (2007) (with M. Xie's fit); W. Lu et al., *Phys. Rev. ST Accel. Beams* **10**, 061301 (2007).
- Machines: MAX IV (P.F. Tavares et al., *J. Synchrotron Rad.* **21**, 862 (2014) and **25**, 1291 (2018)), Sirius (L. Liu et al., IPAC2021 MOXA03), ESRF and ESRF-EBS (IPAC2021 MOXA01), APS-U (ANL, *APS Storage Ring Parameters*, 2024), LCLS (P. Emma, PAC09 TH3PBI01; gain length: OSTI 973380), BELLA (A.J. Gonsalves et al., *Phys. Rev. Lett.* **122**, 084801 (2019)).
- J.F. Ziegler, J.P. Biersack, U. Littmark, *The Stopping and Range of Ions in Solids* (1985). M.J. Norgett, M.T. Robinson, I.M. Torrens, *Nucl. Eng. Des.* **33**, 50 (1975). K.W. Jacobsen et al., *Surf. Sci.* **366**, 394 (1996).
