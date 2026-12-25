## MLIP Active Learning Studio v2.4.0

**EN:** Two new tools build structures inside the program: Crystal Builder (space group, cell, atoms) and Molecule Sketcher (drawing or SMILES). GCMC is several times faster with most models and first checks how strongly the model attracts two guest molecules. Materials Studio .xsd files with symmetry are now read whole: please read "Results to recompute". The physics laboratories are a separate program now. Installs over v2.3.0.
**TR:** İki yeni araçla yapıyı programın içinde kurarsınız: Kristal kurucu (uzay grubu, hücre, atomlar) ve Molekül çizici (çizim ya da SMILES). GCMC çoğu modelde birkaç kat hızlandı ve önce modelin iki konuk molekülü ne kadar çektiğini denetliyor. Simetriyle kaydedilmiş Materials Studio .xsd dosyaları artık eksiksiz okunuyor: lütfen "Yeniden hesaplanması gereken sonuçlar" bölümünü okuyun. Fizik laboratuvarları artık ayrı bir program. v2.3.0 üzerine kurulur.

---

## English

### Results to recompute
Results of v2.3.0 or earlier are affected in these cases:
- **Materials Studio .xsd files saved with a space group:** the structure was loaded with atoms missing and without a warning (quartz: 1 atom instead of 9), or not at all. Repeat every calculation that started from such a file. Files saved as P1 and .car files are not affected.
- **D3 added to ORB, MatterSim, CHGNet and SevenNet:** the pair cutoff is now 40 Bohr, as for MACE (it was 95 Bohr). Forces do not change (below 0.00001 eV/Å in our check); the D3 energy per atom rises by about 0.7 meV in anatase TiO₂ and 1.9 meV in copper, the pressure by 0.02 and 0.05 GPa. Do not mix D3 energies of the two versions in one energy difference.

### What's new
- **Crystal Builder** (Tools menu): a crystal from the space group (530 settings of the 230 groups), the cell and the atoms of the asymmetric unit, with a live 3D view, formula, density and warnings for atoms too close or a wrong origin choice.
- **Molecule Sketcher** (Tools menu): atoms, bonds, ready groups and rings by mouse, a list of molecules with the usual MOF linkers, or a SMILES. Hydrogens are added and the geometry is cleaned (MMFF94, or UFF where MMFF94 has no numbers). The molecule goes into an empty box, onto a surface or into the widest void of a crystal.
- **GCMC and Henry constant without forces:** about 2 to 5 times faster per energy call, depending on the model (measured on 4 cloud cores with 57 atoms); direct-force ORB models gain nothing. The energies are the same.
- **Pair check before a GCMC isotherm:** the lowest interaction energy of two guest molecules is compared with a published ab initio value (water, CO2, CH4, N2, H2, Ar). For CO2, several models with D3 attract too strongly; the program says so, and the isotherm goes on.

### Fixed
- **Out of memory with D3:** a 500-atom MOF with ORB, MatterSim or CHGNet and D3 needed more than 15 GB and was stopped.
- **`methods.txt` was not written** for jobs with Monte Carlo or a Henry constant. For old jobs, "Methods text" in the jobs menu writes it again.
- **GCMC notes:** "Dispersion (D3) is off" no longer appears for models trained with dispersion, and "The reservoir is an ideal gas" no longer appears with Peng-Robinson or a fugacity. No number changed.
- **`gcmc_series.png`** is drawn for an isotherm with several pressures too.
- **Results window on a small screen:** buttons, axis titles and table headings are no longer cut; long lists of warnings fold.
- **A molecule in an empty box:** the volume, pressure and stress of the box are no longer shown as results.

### Moved
- **Particle Lab** is no longer in this program. It goes on, with an Optics and Laser Lab, as a separate free program: [Physics Campus](https://github.com/atis1672/physics-campus). The setup removes the old laboratory program and its shortcuts; your projects and saved files stay.

### Updating
- **Setup program (Windows):** nothing else to do; the model engines need not be installed again.
- **Source copy (git):** run `Install.bat` (Linux/macOS: `installer/install.sh`) once more, because the interface has a new package, RDKit. Until then only Molecule Sketcher does not work.

### Not tested enough
- The automatic tests run on Linux and Windows. The macOS tests are started by hand and were not run for this version.
- The pair check says whether two guests attract each other correctly, not whether the model describes the guest and the framework correctly: check loadings that go into a paper against DFT or experiment.
- Reading VASP output was tested on generated files only, not on a real VASP run.
- IR intensities, dipoles and magnetic moments were not checked numerically.
- An interrupted Monte Carlo job starts again from the beginning.

### Note
- The installer is not code-signed: Windows SmartScreen shows "More info" then "Run anyway". Check the `.sha256` file if you like.
- The installer file is still named `MLIP_Studio_Next_Setup_<version>.exe`.

## Türkçe

### Yeniden hesaplanması gereken sonuçlar
v2.3.0 ve öncesinin sonuçları şu durumlarda etkilenir:
- **Uzay grubuyla kaydedilmiş Materials Studio .xsd dosyaları:** yapı uyarı verilmeden eksik atomla yükleniyordu (kuvars: 9 yerine 1 atom) ya da hiç açılmıyordu. Böyle bir dosyadan başlayan her hesabı yineleyin. P1 olarak kaydedilen dosyalar ve .car dosyaları etkilenmez.
- **ORB, MatterSim, CHGNet ve SevenNet'e eklenen D3:** çift kesme uzaklığı artık MACE'teki gibi 40 Bohr (önceden 95 Bohr). Kuvvetler değişmez (denememizde fark 0,00001 eV/Å'ün altında); atom başına D3 enerjisi anataz TiO₂'de yaklaşık 0,7 meV, bakırda 1,9 meV, basınç 0,02 ve 0,05 GPa artar. İki sürümün D3'lü enerjilerini aynı enerji farkında karıştırmayın.

### Yenilikler
- **Kristal kurucu** (Araçlar menüsü): uzay grubundan (230 grubun 530 ayarı), hücreden ve asimetrik birimdeki atomlardan kristal; canlı 3B görünüm, formül, yoğunluk, çok yakın atom ve yanlış başlangıç noktası uyarısı.
- **Molekül çizici** (Araçlar menüsü): fareyle atom, bağ, hazır grup ve halka, yaygın MOF bağlayıcılarını da içeren molekül listesi ya da SMILES. Hidrojenler eklenir, geometri temizlenir (MMFF94; MMFF94'ün değeri olmayan yerde UFF). Molekül boş kutuya, yüzeyin üstüne ya da kristalin en geniş boşluğuna konur.
- **Kuvvetsiz GCMC ve Henry sabiti:** enerji çağrısı başına modele göre yaklaşık 2–5 kat hızlı (4 bulut çekirdeğinde, 57 atomla ölçüldü); doğrudan kuvvetli ORB modellerinde kazanç yok. Enerjiler aynıdır.
- **GCMC izoterminden önce çift sınaması:** iki konuk molekülün en düşük etkileşim enerjisi yayımlanmış ab initio değerle karşılaştırılır (su, CO2, CH4, N2, H2, Ar). CO2'de D3'lü birkaç model molekülleri fazla çekiyor; program bunu yazar, izoterm sürer.

### Düzeltilen
- **D3'te bellek yetmemesi:** 500 atomlu bir MOF, ORB, MatterSim ya da CHGNet ve D3 ile 15 GB'tan fazla bellek istiyor ve duruyordu.
- **`methods.txt` yazılmıyordu:** Monte Carlo ya da Henry sabiti içeren işlerde. Eski işlerde İşler menüsündeki "Yöntem metni" yeniden yazar.
- **GCMC notları:** dispersiyonla eğitilmiş modellerde "Dispersiyon (D3) kapalı", Peng–Robinson ya da fugasite seçiliyken "Rezervuar ideal gazdır" artık yazmaz. Sayılar değişmedi.
- **`gcmc_series.png`** birden çok basınçlı izotermde de çizilir.
- **Küçük ekranda sonuç penceresi:** düğmeler, eksen yazıları ve tablo başlıkları artık kesilmez; uzun uyarı listesi katlanır.
- **Boş kutudaki molekül:** kutunun hacmi, basıncı ve gerilmesi artık sonuç gibi gösterilmez.

### Taşınan
- **Parçacık Laboratuvarı** artık bu programda değil. Optik ve Lazer Laboratuvarı ile birlikte ayrı ve ücretsiz bir program olarak sürüyor: [Physics Campus](https://github.com/atis1672/physics-campus). Kurulum eski laboratuvar programını ve kısayollarını siler; projeleriniz ve kaydettiğiniz dosyalar kalır.

### Güncelleme
- **Kurulum programı (Windows):** başka bir şey gerekmez; model motorlarını yeniden kurmanız gerekmez.
- **Kaynak kopya (git):** arayüze yeni bir paket (RDKit) geldiği için `Install.bat`'ı (Linux/macOS: `installer/install.sh`) bir kez daha çalıştırın. O zamana kadar yalnız Molekül çizici çalışmaz.

### Yeterince sınanmamış
- Otomatik testler Linux ve Windows'ta çalışır. macOS testleri elle başlatılır; bu sürüm için çalıştırılmadı.
- Çift sınaması iki konuk molekülün birbirini doğru çekip çekmediğini söyler, modelin konukla iskelet arasını doğru verip vermediğini değil: makaleye girecek yüklemeleri DFT ya da deneyle denetleyin.
- VASP çıktısı okuma yalnız üretilmiş dosyalarla sınandı, gerçek bir VASP koşusuyla sınanmadı.
- IR şiddeti, dipol ve manyetik moment sayısal olarak denetlenmedi.
- Yarıda kalan Monte Carlo işi baştan başlar.

### Not
- Kurulum paketi kod imzalı değildir: Windows SmartScreen'de "Ek bilgi" sonra "Yine de çalıştır". İsterseniz `.sha256` dosyasıyla denetleyin.
- Kurulum dosyasının adı hâlâ `MLIP_Studio_Next_Setup_<sürüm>.exe`.
