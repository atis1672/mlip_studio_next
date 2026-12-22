# Parçacık Laboratuvarı / Particle Lab

*Türkçe:* `Particle_Lab.bat` (Linux/macOS: `bash Particle_Lab.sh`), başlangıç ekranındaki **Parçacık ve çekirdek fiziği** kartı ya da Workbench'te *Araçlar > Parçacık Laboratuvarı*. / *English:* `Particle_Lab.bat` (Linux/macOS: `bash Particle_Lab.sh`), the **Particle and nuclear physics** card of the start screen, or *Tools > Particle Lab* in the Workbench.

## Türkçe

| Sayfa | Ne hesaplanır | Neyle sınandı (`tests/test_particle_lab.py`) |
|---|---|---|
| **Çekirdek** | Nüklid haritası, bozunma zinciri (Bateman çözümü ve tek tek atomlar), Q değeri, eşik, Coulomb engeli, Gamow tepesi, füzyon hızları, fisyon enerjileri, reaktör kinetiği, Rutherford yörüngeleri, Woods-Saxon düzeyleri | ²³⁸U Qα = 4,27 MeV; Bosch-Hale tablosu; Rutherford formülü; sihirli sayılar 2–126; ²⁰⁸Pb proton yarıçapı 5,5 fm |
| **Maddeden geçiş** | İyonlaşma, saçılma, frenleme ışıması, fotoelektrik, Compton, çift oluşumu, yok olma, müon ve pion bozunumu, yalın çekirdek tepkimeleri | Proton menzili (PSTAR), en küçük iyonlaşma ve kritik enerji (PDG), foton zayıflaması (NIST), duş doruğu, enerji hesabı |
| **Çarpışma ve bozunum** | Breit-Wigner kütlesi, iki ve üç adımlı bozunum, selenoitte sarmal, detektör çözünürlüğü, tepe uydurma | Uydurulan kütleler PDG değerleriyle |
| **Hızlandırıcı** | FODO optiği, dağılım, betatron ve sinkrotron hareketi, kromatiklik ve iki sekstupol ailesiyle düzeltilmesi, RF kovası, hızlandırma ve geçiş enerjisi, sinkrotron ışıması, sönümleme ve denge emitansı; proton, elektron, pozitron, alfa, karbon iyonu | İnce mercek formülleri; izlenen parçacıkların ayarı, kromatikliği ve yörüngesi; LEP ve LHC'nin tur başına kaybı (126 MeV, 6,7 keV); S.Y. Lee'nin emitans formülü |
| **Kristale çarpma** | EMT + ZBL moleküler dinamiği, boşluk ve ara yer sayımı, eşik araması, NRT | ASE'nin EMT'siyle aynı enerji ve kuvvet; iki atomda ZBL; enerji korunumu |

**Bilmeniz gerekenler**
- Nötronlar maddeden geçişte izlenmez ve çekirdek tepkimeleri yalındır: **doz, tedavi planı ya da zırh hesabı için kullanmayın** (Geant4, FLUKA, MCNP kullanın).
- Çarpışma sayfasında kinematik kesindir, olay oranları temsilidir.
- Hızlandırıcı tek parçacık fiziğidir: uzay yükü, iz alanları, mıknatıs hataları ve dipollerin zayıf odaklaması yoktur; ışıma ve kavite turda bir kez, dağılımın sıfır olduğu varsayılan bir yerde uygulanır.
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
| **Crystal hit** | EMT + ZBL molecular dynamics, counting vacancies and interstitials, threshold search, NRT | Same energy and forces as ASE's EMT; ZBL for a close pair; energy conservation |

**What to know**
- Neutrons are not followed through matter and nuclear reactions are simplified: **do not use it for dose, treatment or shielding decisions** (use Geant4, FLUKA, MCNP).
- On the collision page the kinematics is exact, the event rates are illustrative.
- The accelerator is single-particle physics: no space charge, wake fields, magnet errors or weak focusing of the dipoles; radiation and the cavity act once per turn, at a place assumed to be free of dispersion.
- EMT on the crystal page is a simple potential without energy loss to electrons; thresholds are good to roughly 10 eV.
- The fission fragment distribution is a model of five Gaussians. Critical masses and assemblies are left out on purpose; reactor kinetics works with a given reactivity, below prompt critical only.
- The NUBASE2020 table does not list branches to isomers; ⁹⁹Mo, for example, goes straight to ⁹⁹Tc.
- "Latest developments" was checked on 22 December 2026 and does not update itself.

## Veri ve yöntem kaynakları / Data and methods

- F.G. Kondev et al., NUBASE2020, *Chin. Phys. C* **45**, 030001 (2021); newer: ¹⁰⁴Te, I. Cox et al., *Nature* **654**, 52 (2026).
- H.-S. Bosch, G.M. Hale, *Nucl. Fusion* **32**, 611 (1992). G. Royer, *J. Phys. G* **26**, 1149 (2000). G.R. Keepin et al., *Phys. Rev.* **107**, 1044 (1957). V.E. Viola et al., *Phys. Rev. C* **31**, 1550 (1985).
- Particle Data Group, *Review of Particle Physics* and *Atomic and Nuclear Properties of Materials*. R.M. Sternheimer et al., *At. Data Nucl. Data Tables* **30**, 261 (1984).
- J.H. Hubbell, S.M. Seltzer, NIST X-Ray Mass Attenuation Coefficients. NIST PSTAR.
- J.F. Ziegler, J.P. Biersack, U. Littmark, *The Stopping and Range of Ions in Solids* (1985). M.J. Norgett, M.T. Robinson, I.M. Torrens, *Nucl. Eng. Des.* **33**, 50 (1975). K.W. Jacobsen et al., *Surf. Sci.* **366**, 394 (1996).
