## MLIP Active Learning Studio v2.5.0

**EN:** Thermal expansion, thermal conductivity and an interface builder are new, and GCMC takes gas mixtures. The window is new: menus by subject, one row of icons, undo and redo, and a command palette (Ctrl+K). Tilted surfaces such as (111), anatase (101) and rutile (110) were stacked wrongly by the slab builder, and elastic constants from a primitive cell were written along the wrong axes: please read "Results to recompute". Installs over v2.4.0; the model engines need one repair for thermal conductivity, see "Updating".
**TR:** Isıl genleşme, ısıl iletkenlik ve arayüzey kurucu yeni; GCMC artık gaz karışımlarıyla da çalışıyor. Pencere yenilendi: konuya göre menüler, tek satır simge, geri al ve ileri al, komut paleti (Ctrl+K). Yüzey kurucu (111), anataz (101) ve rutil (110) gibi eğik istifli yüzeyleri yanlış diziyordu, ilkel hücreyle alınan elastik sabitler de yanlış eksenlerde yazılıyordu: lütfen "Yeniden hesaplanması gereken sonuçlar" bölümünü okuyun. v2.4.0 üzerine kurulur; ısıl iletkenlik için model motorları bir kez onarılmalıdır, "Güncelleme" bölümüne bakın.

---

## English

### Results to recompute
- **Slabs built with Tools > Slab and Defect Builder in v2.3.0 or v2.4.0:** the layers were stacked wrongly on every surface whose stacking direction is tilted: (111) and higher indices of cubic crystals, anatase (101), rutile (110) and (101), prism and pyramid planes of hcp, most surfaces built from a primitive cell. Build them again and repeat calculations made with them. (001) and (100) of cubic and tetragonal crystals and (110) of cubic ones were right.
- **Adsorption and surface-energy steps that cut the slab from a crystal, v2.0.0 to v2.4.0:** for the same kind of surfaces, and only for some cell sizes and numbers of layers, a few atoms were put in a wrong place (a rounding error in ASE 3.30.0). Repeat results on tilted surfaces. Slabs loaded from a file are not affected.
- **Elastic constants from a primitive or rotated cell, up to v2.4.0:** C₁₁, C₁₂, C₄₄ (and their ± values from the model committee) stood along x, y, z of the loaded cell, not along the axes of the crystal, and the program did not say so. How to recognise them: the structure was a primitive cell (one-atom fcc cell, 60° or 109.5° angles), or a cubic crystal shows C₁₁, C₂₂, C₃₃ that differ, or values off the diagonal blocks (yz, xz, xy columns) that are not zero. Copper with EMT: 234 instead of 173 GPa for C₁₁. Repeat the step, or use a conventional cell. Right as they were: K, G, E, ν, Pugh ratio, Born stability, and all constants calculated with a conventional cell whose a lies along x and c along z. Constants of 2D layers have not changed.
- **Bulk modulus from the EOS of a crystal that is not cubic, up to v2.4.0:** the shape of the cell was kept while the volume changed, so B came out close to the Voigt value and too high against an experiment under pressure (anatase with MACE-MPA-0: 181.5 instead of 170.9 GPa; the more the crystal differs along its axes, the larger the difference). Repeat the EOS, or take K (Reuss) of the elastic step, which was right. V₀ and E₀ change very little when the cell had been relaxed first. Cubic crystals are not affected.
- **Surface energy and adsorption cut from a primitive cell, up to v2.4.0:** the Miller indices refer to the loaded cell and the program did not say so. With a primitive fcc cell (1 0 0) is the (1 1 1) surface of the crystal and (0 1 1) the (1 0 0) surface. The numbers are right for the plane that was cut; check its name when the structure file held a primitive cell of a centred lattice (fcc, bcc, diamond, rock salt, anatase, rhombohedral crystals). v2.5.0 names the plane.
- **Diffusion coefficients from the NVT run that the program added for an MSD, v2.4.0 or earlier:** the default thermostat (Langevin, friction 0.01 1/fs) slowed the atoms, so D came out too small. An NVT run added for an MSD now uses Bussi (CSVR). Repeat D values obtained with the old default.
- **Isosteric heat from GCMC with Peng-Robinson:** it is now counted from the enthalpy of the real gas and comes out slightly lower than before. All other GCMC results of a single gas are the same.
- **Settings to check, v2.4.0 and earlier:** turning the mouse wheel with the pointer over a closed list or a number box changed its value without a notice, for example the device, the precision, D3 or the adsorbate. The program cannot tell afterwards whether that happened. The settings a job really used stand in `methods.txt` in its folder (right click on the job, "Methods text"); compare them with what you meant before you use an important result. The wheel changes no value now.

### What's new
- **Thermal expansion** (quasi-harmonic approximation): volume and per-axis expansion coefficient, C_p, bulk modulus, Grüneisen parameter and Gibbs energy against temperature, and the cell at a chosen temperature. The result says above which temperature it cannot be trusted.
- **Lattice thermal conductivity:** the κ tensor against temperature from third-order force constants and the phonon Boltzmann equation (phono3py), with convergence, mean free paths and phonon lifetimes. It needs hundreds of supercells: the settings screen gives the number, the run measures the time first, and an interrupted job goes on where it stopped.
- **Interface builder** (Structure menu): joins surfaces of two crystals by lattice matching. The common cells are listed with atoms, area, strain and angle before anything is built; the result is a film on a substrate or a periodic stack.
- **Gas mixtures in GCMC:** one to four gases, with the loading and isosteric heat of each gas and the selectivity.
- **Elastic constants along the crystal's own axes**, with the axes named on the page, in the CSV file and in the methods text. Thermal conductivity, thermal expansion and surface planes follow the same rule, so a result can be compared with published values whatever cell the file holds.
- **Engineering summary, and the Materials Project beside your result** (elastic step): sound velocities, Debye temperature and an approximate Vickers hardness; with your own free API key also the DFT values of the same crystal from the Materials Project. Hardness is an empirical estimate, and the result says so for ductile metals.
- **Accuracy table:** seven crystals calculated with MACE-MPA-0 beside published measurements and PBE values, the poor results too: [docs/ACCURACY.md](https://github.com/atis1672/mlip_studio_next/blob/main/docs/ACCURACY.md).
- **Fill the pores with molecules** (Structure menu): puts a chosen number of molecules into the free space of a structure, as a start for a relaxation or an MD.
- **Diffusion of molecules:** the MSD is also computed for each kind of molecule, relative to the framework; the settings screen shows the smallest D the run can see. Pairs can be chosen for the RDF.
- **NEB and fixed atoms:** both ends of a NEB are in its settings; fixed atoms are chosen by clicking in the 3D view.
- **Menus by subject and one row of icons:** File, Edit, Structure, Calculation, Analysis, Active Learning, Tools, View and Help, none with more than eight commands. No command was removed and the keys are the same; the commands that were under Tools are now under their subject.
- **Command palette** (Ctrl+K or Ctrl+Shift+P): type a few letters in English or Turkish to find any command, calculation or recent file. A calculation only opens its settings, it never starts.
- **Undo, redo, cut, copy, paste** as icons, in the Edit menu and with the usual keys: text, calculation settings and edits of the structure.
- **Unsaved changes, recent files, Save As, text size, window place:** the program asks before an edited structure is lost and opens where you left it.
- **Explanations under the mouse** for the calculation settings and buttons, readable in both themes.
- **Simpler main window:** panels open and close and keep their size; the 3D view takes 55 % of the window instead of 21 % on a 1536×864 screen. Theme (Light, Dark, Same as the System), language, text size and full screen are in the View menu.
- **Results on a small screen:** nothing is cut, a divider shares the width between the list of steps and the page, and a chart and a table that do not fit side by side go below each other.
- **Turkish:** computed numbers are written with a decimal comma, and the terms and the spelling of the whole program were checked. The warnings of a job follow the language of the window. English texts and data files keep the point.

### Fixed
- **Pointer on Windows:** the double arrow is seen only over the divider between panels.
- **Taskbar on Windows:** started from the source folder, the program shows its own icon instead of Python's.
- **After a change of language** some texts of the open window stayed in the old one.
- **Switching to the dark theme** in a running program left some text dark and unreadable.
- **A fixed atom in different places at the two ends of a NEB** was calculated silently; the program now asks first.
- **A settings screen could lock the window** when it opened.
- **Timers of closed windows** could now and then call a page opened later.

### Updating
- **Setup program (Windows):** after the update choose "Install or repair model engines" in the Start menu once: thermal conductivity needs phono3py (about 6 MB). No installed package changes its version. Everything else works without it.
- **Source copy (git):** run `Install.bat` (Linux/macOS: `installer/install.sh`) once more, for the same reason.

### Not tested enough
- The automatic tests run on Linux and Windows. The macOS tests are started by hand and were not run for this version.
- Thermal conductivity depends strongly on the model. MACE-MPA-0 at 300 K gives silicon 59 W/(m·K) against 140-143 in experiment, and MgO 54 against 53-55. General-purpose models mostly give too small a value: check numbers for a paper against experiment or DFT.
- Thermal expansion with MACE-MPA-0 at 300 K: silicon 2.61·10⁻⁶ 1/K (experiment 2.62), MgO 38.1·10⁻⁶ 1/K by volume (experiment 31.2).
- The comparison with the Materials Project was tested with saved answers only, not with the real server.
- In polar crystals the LO-TO splitting is included only with a BORN file; without it the results carry a warning.
- Reading VASP output was tested on generated files only, not on a real VASP run.
- IR intensities, dipoles and magnetic moments were not checked numerically.
- An interrupted Monte Carlo job starts again from the beginning.

### Note
- The installer is not code-signed: Windows SmartScreen shows "More info" then "Run anyway". Check the `.sha256` file if you like.
- The installer file is still named `MLIP_Studio_Next_Setup_<version>.exe`.

## Türkçe

### Yeniden hesaplanması gereken sonuçlar
- **2.3.0 ve 2.4.0'da Araçlar > Yüzey ve kusur kurucu ile kurulmuş slablar:** istif yönü eğik olan bütün yüzeylerde katmanlar yanlış dizildi: kübik kristallerde (111) ve daha yüksek indisler, anataz (101), rutil (110) ve (101), hcp'de prizma ve piramit yüzeyleri, ilkel hücreden kurulan yüzeylerin çoğu. Yeniden kurun ve onlarla yapılan hesapları yineleyin. Kübik ve tetragonal kristallerde (001) ve (100), kübikte (110) doğruydu.
- **Slabı kristalden kendisi kesen adsorpsiyon ve yüzey enerjisi adımları, 2.0.0-2.4.0:** aynı tür yüzeylerde, yalnız bazı hücre boyutu ve katman sayılarında birkaç atom yanlış yere kondu (ASE 3.30.0'da bir yuvarlama hatası). Eğik istifli yüzeylerdeki sonuçları yineleyin. Dosyadan yüklenen slablar etkilenmez.
- **İlkel ya da döndürülmüş hücreyle alınmış elastik sabitler, 2.4.0 ve öncesi:** C₁₁, C₁₂, C₄₄ (ve model komitesinden gelen ± değerleri) kristalin eksenlerinde değil, yüklenen hücrenin x, y, z eksenlerinde yazılıyordu; program bunu söylemiyordu. Nasıl anlaşılır: yapı ilkel hücreydi (tek atomlu fcc hücresi, 60° ya da 109,5° açılar) ya da kübik kristalde C₁₁, C₂₂, C₃₃ birbirinden farklı ya da yz, xz, xy sütunlarında köşegen dışı sıfırdan farklı sayılar var. EMT ile bakırda C₁₁ 173 yerine 234 GPa. Adımı yineleyin ya da geleneksel hücre kullanın. Doğru olanlar: K, G, E, ν, Pugh oranı, Born kararlılığı ve a'sı x, c'si z boyunca duran geleneksel hücreyle alınmış bütün sabitler. 2B katmanların sabitleri değişmedi.
- **Kübik olmayan kristalde EOS'tan hacim modülü, 2.4.0 ve öncesi:** hacim değişirken hücrenin biçimi sabit tutuluyordu; B bu yüzden Voigt değerine yakın, basınç deneyine göre yüksek çıkıyordu (MACE-MPA-0 ile anatazda 170,9 yerine 181,5 GPa; kristal eksenleri boyunca ne kadar farklıysa fark o kadar büyür). EOS'u yineleyin ya da elastik adımın K (Reuss) değerini alın, o doğruydu. Hücre önceden gevşetilmişse V₀ ve E₀ çok az değişir. Kübik kristaller etkilenmez.
- **İlkel hücreden kesilen yüzeylerde yüzey enerjisi ve adsorpsiyon, 2.4.0 ve öncesi:** Miller indisleri yüklenen hücreye göredir, program bunu söylemiyordu. İlkel fcc hücresinde (1 0 0), kristalin (1 1 1) yüzeyidir; (0 1 1) ise (1 0 0) yüzeyidir. Sayılar kesilen düzlem için doğrudur; dosyada merkezli bir örgünün (fcc, bcc, elmas, kaya tuzu, anataz, rombohedral kristaller) ilkel hücresi varsa düzlemin adını denetleyin. 2.5.0 düzlemi yazar.
- **MSD için programın eklediği NVT koşusundan alınan difüzyon katsayıları, 2.4.0 ve öncesi:** varsayılan termostat (Langevin, sürtünme 0,01 1/fs) atomları yavaşlatıyor, D olduğundan küçük çıkıyordu. MSD için eklenen NVT artık Bussi (CSVR) kullanır. Eski varsayılanla alınmış D değerlerini yineleyin.
- **Peng–Robinson ile GCMC'nin izosterik ısısı:** artık gerçek gazın entalpisine göre verilir ve öncekinden biraz düşük çıkar. Tek gazın diğer bütün GCMC sonuçları aynıdır.
- **Denetlenecek ayarlar, 2.4.0 ve öncesi:** imleç kapalı bir listenin ya da sayı kutusunun üstündeyken tekerleği çevirmek, değeri fark ettirmeden değiştiriyordu (ör. cihaz, hassasiyet, D3, adsorbat). Bunun olup olmadığı sonradan anlaşılmaz. Bir işin gerçekten kullandığı ayarlar, o işin klasöründeki `methods.txt` dosyasında yazar (işe sağ tıklayın, "Yöntem metni"); önemli bir sonucu kullanmadan önce istediğiniz ayarlarla karşılaştırın. Artık tekerlek hiçbir değeri değiştirmez.

### Yenilikler
- **Isıl genleşme** (yarı harmonik yaklaşım): sıcaklığa göre hacimce ve eksen başına genleşme katsayısı, C_p, hacim modülü, Grüneisen parametresi ve Gibbs enerjisi, seçilen sıcaklıktaki hücre. Sonuç, hangi sıcaklıktan sonra güvenilmez olduğunu yazar.
- **Örgü ısıl iletkenliği:** üçüncü mertebe kuvvet sabitleri ve fonon Boltzmann denklemiyle (phono3py) sıcaklığa göre κ tensörü; yakınsama, ortalama serbest yollar ve fonon ömürleri. Yüzlerce süper hücre ister: ayar ekranı sayıyı yazar, koşu önce süreyi ölçer, yarım kalan iş kaldığı yerden sürer.
- **Arayüzey kurucu** (Yapı menüsü): iki kristalin yüzeylerini örgü uyumuyla birleştirir. Ortak hücreler kurulmadan önce atom sayısı, alan, gerinim ve açıyla listelenir; sonuç alttaş üstünde film ya da periyodik yığındır.
- **GCMC'de gaz karışımları:** bir ile dört gaz; her gazın yüklemesi ve izosterik ısısı, seçicilik.
- **Elastik sabitler kristalin kendi eksenlerinde:** eksenler sayfada, CSV dosyasında ve yöntem metninde yazılır. Isıl iletkenlik, ısıl genleşme ve yüzey düzlemleri de aynı kurala uyar; dosyada hangi hücre olursa olsun sonuç yayımlanmış değerlerle karşılaştırılabilir.
- **Mühendislik özeti ve sonucunuzun yanında Materials Project** (elastik adım): ses hızları, Debye sıcaklığı ve yaklaşık Vickers sertliği; kendi ücretsiz API anahtarınızla aynı kristalin Materials Project'teki DFT değerleri. Sertlik ampirik bir tahmindir, sünek metalde sonuç bunu yazar.
- **Doğruluk tablosu:** MACE-MPA-0 ile hesaplanan yedi kristal, yayımlanmış ölçümlerin ve PBE değerlerinin yanında, zayıf sonuçlarıyla: [docs/ACCURACY.md](https://github.com/atis1672/mlip_studio_next/blob/main/docs/ACCURACY.md).
- **Gözenekleri molekülle doldur** (Yapı menüsü): yapının boşluklarına seçilen sayıda molekül koyar; gevşetme ya da MD için başlangıç yapısı verir.
- **Moleküllerin difüzyonu:** MSD her molekül türü için ayrıca, çerçeveye göre hesaplanır; ayar ekranı koşuyla görülebilecek en küçük D'yi yazar. RDF'te çift seçilir.
- **NEB ve sabit atomlar:** NEB'in iki ucu da ayarlarında; sabit atomlar 3B görünümde tıklanarak seçilir.
- **Konuya göre menüler, tek satır simge:** Dosya, Düzen, Yapı, Hesap, Analiz, Aktif Öğrenme, Araçlar, Görünüm ve Yardım; hiçbirinde sekizden çok komut yok. Hiçbir komut kaldırılmadı, tuşlar aynı; eskiden Araçlar'da duran komutlar artık kendi konusunun altında.
- **Komut paleti** (Ctrl+K ya da Ctrl+Shift+P): Türkçe ya da İngilizce birkaç harf yazınca her komut, hesap ve son dosya bulunur. Hesap yalnız ayarlarını açar, hiç başlatmaz.
- **Geri al, ileri al, kes, kopyala, yapıştır:** simge olarak, Düzen menüsünde ve bilinen tuşlarla; yazıda, hesap ayarlarında ve yapı düzenlemede.
- **Kaydedilmemiş değişiklik sorusu, son dosyalar, Farklı kaydet, yazı boyutu, pencere yeri:** düzenlenmiş yapı kaybolmadan önce program sorar, pencere bıraktığınız yerde açılır.
- **Açıklama kutuları:** hesap ayarları ve düğmeler için, iki temada da okunur.
- **Sade ana pencere:** paneller açılıp kapanır, boyutları hatırlanır; 1536×864 ekranda 3B görünüm pencerenin %21'i yerine %55'ini alır. Tema (Açık, Koyu, Sistemle aynı), dil, yazı boyutu ve tam ekran Görünüm menüsünde.
- **Küçük ekranda sonuçlar:** hiçbir şey kesilmez; adım listesiyle sayfanın arasındaki çizgi sürüklenir, yan yana sığmayan grafik ve tablo alt alta geçer.
- **Türkçe:** hesaplanan sayılar ondalık virgülle yazılır; bütün programın terimleri ve imlası denetlendi. Bir işin uyarıları pencerenin diline uyar. Veri dosyalarında nokta kalır.

### Düzeltilen
- **Windows'ta imleç:** çift ok yalnız paneller arasındaki çizginin üstünde görünür.
- **Windows'ta görev çubuğu:** kaynak klasöründen açılan program Python'un değil, kendi simgesini gösterir.
- **Dil değişince** açık pencerede bazı metinler eski dilde kalıyordu.
- **Program açıkken koyu temaya geçince** bazı yazılar koyu kalıp okunmuyordu.
- **Yeri NEB'in iki ucunda farklı olan sabit atom** sessizce hesaplanıyordu; artık önce sorulur.
- **Ayar ekranı açılırken pencere kilitlenebiliyordu.**
- **Kapanan pencerelerin zamanlayıcıları** seyrek olarak sonradan açılan bir sayfayı çağırabiliyordu.

### Güncelleme
- **Kurulum programı (Windows):** güncellemeden sonra Başlat menüsünden "Model motorlarını kur veya onar"ı bir kez çalıştırın: ısıl iletkenlik phono3py ister (yaklaşık 6 MB). Kurulu paketlerin sürümü değişmez. Geri kalan her şey onsuz da çalışır.
- **Kaynak kopya (git):** aynı nedenle `Install.bat`'ı (Linux/macOS: `installer/install.sh`) bir kez daha çalıştırın.

### Yeterince sınanmamış
- Otomatik testler Linux ve Windows'ta çalışır. macOS testleri elle başlatılır; bu sürüm için çalıştırılmadı.
- Isıl iletkenlik modele çok bağlıdır. MACE-MPA-0, 300 K'de silisyum için 59 W/(m·K) verir (deney 140–143), MgO için 54 (deney 53–55). Genel amaçlı modeller çoğunlukla küçük değer verir: makaleye girecek sayıları deney ya da DFT ile denetleyin.
- MACE-MPA-0 ile 300 K'de ısıl genleşme: silisyum 2,61·10⁻⁶ 1/K (deney 2,62), MgO hacimce 38,1·10⁻⁶ 1/K (deney 31,2).
- Materials Project karşılaştırması yalnız kaydedilmiş yanıtlarla sınandı, gerçek sunucuyla değil.
- Polar kristalde LO–TO yarılması yalnız BORN dosyasıyla hesaba girer; dosya yoksa sonuçta uyarı çıkar.
- VASP çıktısı okuma yalnız üretilmiş dosyalarla sınandı, gerçek bir VASP koşusuyla sınanmadı.
- IR şiddeti, dipol ve manyetik moment sayısal olarak denetlenmedi.
- Yarıda kalan Monte Carlo işi baştan başlar.

### Not
- Kurulum paketi kod imzalı değildir: Windows SmartScreen'de "Ek bilgi" sonra "Yine de çalıştır". İsterseniz `.sha256` dosyasıyla denetleyin.
- Kurulum dosyasının adı hâlâ `MLIP_Studio_Next_Setup_<sürüm>.exe`.
