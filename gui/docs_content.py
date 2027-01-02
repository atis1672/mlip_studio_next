# -*- coding: utf-8 -*-
"""Help texts: physics & mathematics background and FAQ (Turkish / English).

The user guide itself is in gui/manual.py; the installation guide is read from
INSTALL.md (single source for GitHub and the Help window).
"""

PHYSICS = {
    "tr": """=================================================================================
 FİZİKSEL VE MATEMATİKSEL ALT YAPI (KISA ÖZET)
=================================================================================
Birimler: enerji eV, uzunluk Å, kuvvet eV/Å, gerilme ve basınç GPa
(1 eV/Å³ = 160,2177 GPa), yüzey enerjisi J/m² (1 eV/Å² = 16,0218 J/m²), sıcaklık K,
zaman fs / ps, yoğunluk g/cm³ (1 amu/Å³ = 1,66054 g/cm³). Hesaplar ASE üzerinden
yürür; kuvvet ve gerilmeyi seçilen potansiyel verir.

1. MAKİNE ÖĞRENMELİ ATOMLAR ARASI POTANSİYEL (MLIP)
---------------------------------------------------------------------------------
Born–Oppenheimer yaklaşımında çekirdekler, elektronların temel hâl enerjisinin
oluşturduğu yüzey E(R) üzerinde hareket eder. DFT bu yüzeyi her yapı için baştan
çözer; MLIP ise DFT verisinden öğrenilmiş bir yaklaşımla çok daha hızlı verir:

    E = Σ_i E_i( N_i ),   N_i = i atomunun kesme yarıçapı r_cut içindeki komşuları

Kuvvet ve gerilme enerjinin türevidir:

    F_i = − ∂E/∂r_i ,        σ_αβ = (1/V) ∂E/∂ε_αβ

* Bu durumda kuvvet korunumludur ve NVE'de enerji korunur. "Doğrudan kuvvet"
  modellerde (orb-v2, Orb-v3 direct) kuvvet ağın ayrı bir çıktısıdır, enerjinin
  türevi değildir; elastik, NVE, frekans ve NEB gibi türev isteyen hesaplarda
  program onay ister.
* Aileler: MACE, E(3)-eşdeğişen mesaj geçişli ağdır ve yüksek cisim dereceli
  (ACE tipi) özellikler kullanır; SevenNet, NequIP tabanlı eşdeğişen bir ağdır; ORB,
  grafik ağ simülatörü tipindedir; MatterSim, M3GNet tipi bir grafik ağdır; CHGNet,
  kristal grafik ağıdır ve manyetik momenti de tahmin eder.
* Eşdeğişenlik: yapıyı döndürünce E değişmez, F ve σ aynı dönmeyle dönüşür.
* Sınırlar: doğruluk, eğitim verisinin DFT düzeyini (çoğunlukla PBE / PBE+U)
  aşamaz. Kesme yarıçapının ötesindeki uzun menzilli etkiler (Coulomb, van der
  Waals) modelin kendisinde yoktur (uzun menzili modelleyen sürümler ve isteğe bağlı
  D3 düzeltmesi hariç). Eğitim dışı kimya ve yapılarda tahmin güvenilmez olabilir.
  Temel modellerde potansiyel yüzeyin hafif "yumuşaması" sık görülür: bariyerler,
  fonon frekansları ve modüller gerçek değerden biraz düşük çıkabilir. Önemli
  sonuçları DFT ya da deneyle doğrulayın.

2. GEOMETRİ OPTİMİZASYONU VE HÜCRE GEVŞETME
---------------------------------------------------------------------------------
Amaç E(R)'nin yerel minimumunu bulmaktır: BFGS / LBFGS (yarı-Newton), FIRE
(sönümlü dinamik), MDMin. Yakınsama ölçütü:

    max_i | F_i | < fmax        (eV/Å; fonon ve elastik için 0,01–0,02 önerilir)

Hücre gevşetmede hücrenin serbestlik dereceleri de değişkendir (ASE'nin
FrechetCellFilter / ExpCellFilter süzgeci). Denge koşulu σ = −P_dış·I'dır;
P_dış = 0 ise hücre gerilmesiz hâle gelir. Yüzeyde (vakum ekseni) hücre yalnızca
düzlem içinde gevşetilir.

3. DURUM DENKLEMİ (EOS)
---------------------------------------------------------------------------------
Hücre vektörleri ±gerinim % kadar ölçeklenir (varsayılan ±%2, 9 nokta; hacim
değişimi yaklaşık üç katıdır). Her noktada (isteğe bağlı iyon gevşetmesiyle) E(V)
hesaplanır ve noktalara bir denklem uyarlanır. Birch–Murnaghan (3. derece):

    E(V) = E0 + (9 V0 B0 / 16) { [(V0/V)^(2/3) − 1]³ B0' + [(V0/V)^(2/3) − 1]² [6 − 4 (V0/V)^(2/3)] }

    P = − ∂E/∂V ,        B = − V ∂P/∂V = V ∂²E/∂V² ,   B0 = B(V0),  B0' = ∂B/∂P

Kübik kristalde biçim basınçla değişmez, hücreyi her yönde aynı oranda ölçeklemek
yeterlidir. Öbür kristallerde ("Hücre biçimi: otomatik") her hacimde c/a gibi oranlar
ve atomlar, hacim sabitken gevşetilir: E(V) o hacmin en düşük enerjisidir ve B0
basınç deneyindeki, yani elastik sabitlerin Reuss değerine (K_R) karşılık gelir.
Biçim sabit tutulursa her nokta kayma enerjisi de taşır; B0 o zaman Voigt değerine
(K_V ≥ K_R) yaklaşır.

Çıktılar V0, E0, B0, B0'. Murnaghan ve Vinet denklemleri de seçilebilir. Gerinim
aralığı küçük tutulmalıdır; uyarlama, E(V)'nin minimum çevresindeki eğriliğine dayanır.

4. ELASTİK SABİTLER
---------------------------------------------------------------------------------
Doğrusal esneklik (Hooke yasası, Voigt gösterimi, i, j = 1…6):

    σ_i = Σ_j C_ij ε_j

Her gerinim bileşenine ±δ uygulanır (isteğe bağlı iyon gevşetmesiyle), gerilmeye
bir doğru uyarlanır: C_ij = ∂σ_i/∂ε_j; matris (C + Cᵀ)/2 ile simetrikleştirilir.

C_ij hangi eksenlerde yazıldığına bağlıdır. Gerinim yüklenen hücrenin Kartezyen
eksenlerinde uygulanır; ardından tensör kristalin geleneksel hücresinin eksenlerine
döndürülür: C'_ijkl = R_ia R_jb R_kc R_ld C_abcd, z ∥ c, y ∥ c × a, x = y × z (a, c'ye
dikse x ∥ a). Geleneksel hücreyi spglib bulur (0,01 Å); rombohedral kristalde altıgen
eksenler alınır. Yüklenen hücre zaten geleneksel ise kendi a, b, c'si kalır. Böylece
aynı kristalin ilkel ve geleneksel hücresi aynı C11, C12, C44'ü verir. Sonuç sayfası
eksenleri yazar; yüklenen hücrenin eksenlerindeki matris de sonuç dosyasında ve
elastic_constants.csv'dedir. Simetri bulunamazsa matris döndürülmez ve uyarı çıkar.
K, G, E ve ν eksenlere bağlı değildir. Trigonal kristalde C14'ün işareti a ekseninin
seçimine bağlıdır; yayımlanmış değerle karşılaştırırken buna bakın.

Çok kristalli ortalamalar (Voigt – Reuss – Hill):

    K_V = [ (C11+C22+C33) + 2 (C12+C13+C23) ] / 9
    G_V = [ (C11+C22+C33) − (C12+C13+C23) + 3 (C44+C55+C66) ] / 15
    S = C⁻¹ ;  K_R = 1 / [ (S11+S22+S33) + 2 (S12+S13+S23) ]
    G_R = 15 / [ 4 (S11+S22+S33) − 4 (S12+S13+S23) + 3 (S44+S55+S66) ]
    K_H = (K_V + K_R)/2 ,  G_H = (G_V + G_R)/2
    E = 9 K G / (3 K + G) ,   ν = (3 K − 2 G) / [ 2 (3 K + G) ]

Mekanik kararlılık (Born ölçütü): C'nin bütün özdeğerleri pozitif olmalıdır.
Yüzey / 2B katmanda sabitler yüklenen hücrenin düzlem içi eksenlerinde (döndürülmez)
ve N/m birimindedir: C_2B = C_3B × h (h: vakum ekseni boyunca hücre yüksekliği).
Vakum gerilmeye katkı vermediğinden sonuç vakum kalınlığına bağlı değildir. İzdüşüm Young modülü Y_x = (C11 C22 − C12²) / C22,
Poisson oranı ν_xy = C12 / C22; kararlılık: C11 > 0, C66 > 0, C11 C22 > C12².

Mühendislik özeti (aynı K_H, G_H ve hücrenin yoğunluğu ρ ile; n atomlu hücrenin hacmi
V):

    v_l = [ (K + 4G/3) / ρ ]^½ ,  v_t = (G / ρ)^½ ,  v_m = [ (2/v_t³ + 1/v_l³) / 3 ]^(−1/3)
    θ_D = (h / k_B) [ 3n / (4π V) ]^(1/3) v_m                      (Anderson 1963)
    H_V = 2 (k² G)^0,585 − 3          (Chen 2011) ,  k = G / K ,  hepsi GPa
    H_V = 0,92 k^1,137 G^0,708        (Tian 2012)

θ_D elastik Debye sıcaklığıdır: ses dalgalarını sayar, düşük sıcaklık değerine karşılık
gelir. Isı sığasından bulunan değerle birkaç yüzde içinde uyuşması beklenir; yüksek
sıcaklıktaki ölçümden bulunan değer daha düşüktür (bakırda 343 K yerine 321 K).
Ortalama modüller kullanıldığı için çok anizotrop kristalde biraz yüksek çıkar: bakırın
ölçülmüş sabitlerinden 352 K, bütün yönlerin ses hızından 345 K bulunur. Modelin K ve
G'deki hatası da θ_D'ye geçer, yaklaşık yarı oranında.

Sertlik ampiriktir: iki formül de ölçülmüş sertliklere uyarlanmıştır (çoğu kovalent ve
iyonik kristal). Tek fazlı, gözeneksiz, çok taneli bir katı içindir; tane boyutunu,
kusurları ve yükü bilmez. En iyi sonucu elmas yapılı ve benzeri sert kovalent
kristallerde verir. Güvenilmediği yerler: sünek metaller (alüminyumda Chen 1,3 GPa
verir, ölçülen 0,17 GPa), iyonik kristaller (MgO'da 22 GPa, ölçülen 3,9 GPa), 5 GPa'dan
yumuşak malzemeler (ikisi de büyük çıkar), çok anizotrop kristaller ve geçiş metali
borürleri (TiB2'de 50 GPa dolayı, ölçülen 25-32 GPa). Chen formülü k²G yaklaşık 2
GPa'nın altındayken negatif olur; program o zaman değer yazmaz ve bunu söyler. K/G >
1,75 olduğunda da uyarır. Kristal mekanik olarak kararsızsa bunların hiçbiri
hesaplanmaz. 2B katmanda da hesaplanmaz.

Materials Project karşılaştırması (isteğe bağlı, kendi API anahtarınızla): "Değerleri
getir" aynı formülün kayıtlarını indirir ve sizin kristalinizle aynı olanı arar: uzay
grubu, atom yerleri, hücre biçimi ve atomlar arası uzaklıklar tutmalı, atom başına
hacim en çok %10 ayrılmalıdır. Formülü aynı, yapısı başka fazın değeri alınmaz. Kayıtta
elastik veri yoksa ya da kayıt hatalıysa bu yazılır, sütun eklenmez. Oradaki değerler
deney değil DFT hesabıdır (belgelerine göre PBE); E, ν, K/G, ses hızları, θ_D ve
sertlik onların K, G ve yapısından aynı formüllerle bulunur. Matrisleri IEEE
eksenlerindedir ve tam sayıya yuvarlanmıştır; C_ij karşılaştırması için
sonucunuzun eksenlerine çevrilir. Monoklinik ve triklinik kristalde yalnız modüller
karşılaştırılır. Yanıt adımın klasöründe mp_elastic.json olarak saklanır, sonra
internet gerekmez. Veri CC BY 4.0 lisanslıdır; yayında Jain ve ark. 2013 ile de Jong ve
ark. 2015 anılır.

Kaynaklar: O. L. Anderson, J. Phys. Chem. Solids 24, 909 (1963); X.-Q. Chen ve ark.,
Intermetallics 19, 1275 (2011); Y. Tian ve ark., Int. J. Refract. Met. Hard Mater. 33,
93 (2012); sertlik formüllerinin sınırları: arXiv:2305.19991; düşük ve yüksek sıcaklık
θ_D: Q. Chen ve B. Sundman, Acta Mater. 49, 947 (2001); A. Jain ve ark., APL Mater. 1,
011002 (2013); M. de Jong ve ark., Sci. Data 2, 150009 (2015).

5. MOLEKÜLER DİNAMİK (NVE / NVT / NPT)
---------------------------------------------------------------------------------
Newton hareket denklemi m_i d²r_i/dt² = F_i, hız-Verlet ile Δt adımlarıyla çözülür:

    r(t+Δt) = r(t) + v(t) Δt + F(t) Δt² / (2m)
    v(t+Δt) = v(t) + [ F(t) + F(t+Δt) ] Δt / (2m)

* NVE: toplam enerji korunur; "enerji kayması" (eV/atom) sayısal doğruluğun
  ölçüsüdür. NVT: termostat (Nosé–Hoover zinciri, Bussi, Langevin, Berendsen,
  Andersen) sıcaklığı ayarlar; NPT: barostat basıncı (ve hücreyi) ayarlar.
* Anlık sıcaklık:  T = 2 E_kin / (f k_B),  f ≈ 3N − 3 serbestlik derecesi.
  Basınç  P = − tr(σ)/3 ile hesaplanır (kinetik katkı dahil).
* Zaman adımı en hızlı titreşimin periyodunun ~1/20'si olmalıdır: oksitlerde
  1–2 fs, hidrojen içerenlerde 0,5 fs. Dengeye gelme (equilibration) bölümü
  istatistikten çıkarılmalıdır. Isıl dalgalanma ∝ 1/√N olduğundan küçük hücrelerde
  süper hücre kullanın.

6. MSD VE DİFÜZYON
---------------------------------------------------------------------------------
    MSD(t) = ⟨ | r_i(t0 + t) − r_i(t0) |² ⟩          (atomlar ve t0 üzerinden)
    D = lim_{t→∞} MSD(t) / (2 d t) ,   d = 3  →  D = MSD / (6 t)     (Einstein)

D, MSD eğrisinin doğrusal bölgesine (uyarlama aralığı) uyarlanan doğrunun
eğiminden bulunur. 1 Å²/ps = 10⁻⁴ cm²/s. Katılarda D ≈ 0 olduğundan sonuç gürültüdür;
kısa yörünge ve küçük hücre sonuçları yanıltabilir.

7. RADYAL DAĞILIM FONKSİYONU VE KOORDİNASYON
---------------------------------------------------------------------------------
    g_ab(r) = ( V / (N_a N_b) ) · n_ab(r) / ( 4π r² Δr )

n_ab(r), r ile r+Δr arasındaki a–b çiftlerinin (yörünge boyunca ortalama) sayısıdır.
Koordinasyon sayısı  n(r) = 4π ρ ∫₀^r g(r') r'² dr'  ilk minimuma kadar alınır.
Periyodik hücrede en küçük görüntü kullanılır; r_max ≤ L/2 olmalıdır.

8. TİTREŞİM, ZPE VE ISIL DÜZELTMELER
---------------------------------------------------------------------------------
Hessian sonlu yer değiştirmeyle bulunur:  H_iα,jβ = − ∂F_jβ / ∂r_iα
≈ − [ F(+δ) − F(−δ) ] / (2δ). Kütle ağırlıklı matrisin özdeğerleri ω²'dir:

    ( M^(−1/2) H M^(−1/2) ) v = ω² v

Negatif özdeğer sanal frekanstır (eyer noktası ya da yetersiz gevşetme). Sıfır
noktası enerjisi ZPE = ½ Σ ħω_k. Harmonik yaklaşımda iç enerji, entropi ve serbest
enerji:  U = ZPE + Σ ħω / (e^{ħω/k_BT} − 1),  F = U − T S. Doğrusal olmayan
molekülde 3N−6, doğrusalda 3N−5 titreşim modu vardır.

9. FONON
---------------------------------------------------------------------------------
Süper hücre ve sonlu yer değiştirmelerle kuvvet sabitleri Φ bulunur; dinamik matris

    D_αβ^{κκ'}(q) = (1/√(m_κ m_κ')) Σ_l Φ_αβ(0κ; lκ') e^{ i q·R_l }
    D(q) e_qs = ω²_qs e_qs

Yol ve Γ, X, L gibi harfler yüklenen hücrenin Brillouin bölgesinindir. Hücre birden çok
ilkel hücre içeriyorsa (yüzey merkezli kristalin küp hücresi gibi) dallar katlanır ve
harfler ilkel hücredeki noktalar değildir: yayımlanmış bantlarla
karşılaştırmak için ilkel hücreyi yükleyin. Sonuç sayfası örgüyü ve kat sayısını yazar.

Bant yapısı ω_s(q) örgünün bant yolu boyunca, DOS g(ω) = Σ δ(ω − ω_qs) q-ağı
üzerinde hesaplanır. Isıl özellikler (x = ħω/k_BT):

    F_vib = ½ Σ ħω + k_BT Σ ln(1 − e^{−x}),   S = k_B Σ [ x/(e^x − 1) − ln(1 − e^{−x}) ]
    C_v = k_B Σ x² e^x / (e^x − 1)²

Dinamik kararlılık: bütün q'larda ω² ≥ 0. Γ'da üç akustik mod ≈ 0 olmalıdır. Sanal
modlar gerçek kararsızlığı ya da yetersiz süper hücre / gevşetmeyi gösterir.
Kuvvet sabiti, atomun süper hücredeki en yakın görüntülerine eşit paylaştırılır (Parlinski
1997). Süper hücreye tam uyan q noktaları kesindir, aradakiler aradeğerlemedir: sanal mod
yalnız aradaysa program "belirsiz" der; daha büyük süper hücreyle yineleyin.

10. KIZILÖTESİ (IR)
---------------------------------------------------------------------------------
Şiddet, dipol momentin normal koordinata türeviyle orantılıdır:
I_k ∝ | ∂μ / ∂Q_k |². Dipol, MACE-POLAR gibi dipol veren modellerden alınır.

11. NEB, TS ARAMA VE BARİYERLER
---------------------------------------------------------------------------------
NEB, başlangıç (IS) ve bitiş (FS) arasındaki N görüntüyü yaylarla bağlar. Her
görüntüye yola dik kuvvet ile yola paralel yay kuvveti uygulanır:

    F_i = F_i^⊥ + ( F_i^yay · τ̂_i ) τ̂_i ,   F_i^⊥ = − ∇E(R_i) + ( ∇E · τ̂_i ) τ̂_i

CI-NEB'de en yüksek enerjili görüntü yay kuvvetinden kurtulur ve yol boyunca
tırmanır:  F_max = − ∇E + 2 ( ∇E · τ̂ ) τ̂. Dimer yöntemi Hessian'ın en küçük
özdeğer yönünü arar ve o yönde tırmanır. Bariyerler:

    E_a(ileri) = E_TS − E_IS ,   E_a(geri) = E_TS − E_FS ,   ΔE = E_FS − E_IS

Gerçek bir geçiş durumunda tam bir sanal frekans bulunur (birinci mertebeden eyer
noktası); program bunu kontrol eder. MLIP bariyerleri sık sık düşük çıkar: DFT ile
doğrulayın.

12. ADSORPSİYON, YÜZEY VE KUSUR ENERJİLERİ
---------------------------------------------------------------------------------
    E_ads = E(yüzey+adsorbat) − E(yüzey) − E(adsorbat referansı)      (< 0: tutunur)
    γ = [ E_dilim − n · E_hacim ] / (2 A)    (iki yüzey; A yüzey alanı; n: dilimdeki hacim hücresi sayısı)
    E_f = E(kusurlu) − E(mükemmel) + μ        (μ: çıkarılan atomun kimyasal potansiyeli)

Adsorbat referansı gaz fazı molekülünden kurulur (ör. H için ½ E(H₂)); isterseniz
kendi referans enerjinizi girebilirsiniz. Yüzey enerjisi için dilim, hacim
kristalle aynı stokiyometride olmalıdır. Boşlukta μ varsayılan olarak gazlar için
½ E(X₂), diğer elementler için elemental kristalin atom başına enerjisidir (ya da
kendi değeriniz). Yüklü kusurlar ve elektrostatik düzeltmeler yoktur.

13. BELİRSİZLİK
---------------------------------------------------------------------------------
Komite (MACE) farklı ağırlıklı modellerin tahmin yayılımını verir (σ_E, σ_F);
Orb-v3 atom başına belirsizlik tahmini üretir. Yüksek belirsizlik, yapının eğitim
verisinden uzak olduğunu gösterir; sonuca güvenmeden önce DFT ile kontrol edin.

14. DİSPERSİYON (D3)
---------------------------------------------------------------------------------
    E = E_MLIP + E_D3 ,   E_D3 = − Σ_(i<j) Σ_(n=6,8) s_n · C_n,ij / r_ij^n · f_damp(r_ij)

PBE verisiyle eğitilmiş modeller, PBE'nin kendisi gibi, van der Waals çekimini
eksik verir. Grimme D3 bunu atom çiftleri üzerinden ekler; C6 katsayıları
atomların koordinasyonuna bağlıdır. Sönümleme f_damp kısa mesafede çift saymayı
önler: Becke–Johnson (bj) ya da sıfır (zero) sönümleme, PBE parametreleriyle.
Katmanlı yapılarda, MOF'larda, moleküler kristallerde ve adsorpsiyonda önemlidir.
Eğitim verisi dispersiyonu zaten içeren modellere eklenmez (çift sayılırdı);
7net-omni'nin odac23 veri kaynağı (MOF ve CO₂/H₂O, PBE-D3) bunlardandır.

15. MONTE CARLO, PARALEL TAVLAMA VE ISI SIĞASI
---------------------------------------------------------------------------------
    Metropolis kabulü      : P = min(1, exp(−ΔE / k_B T))
    Isı sığası (yapılanma) : C = (⟨E²⟩ − ⟨E⟩²) / (k_B T²)        (programda k_B / atom)
    Paralel tavlama takası : P = min(1, exp[(β_i − β_j)(E_i − E_j)]),  β = 1 / (k_B T)
    Sıcaklık merdiveni     : T_i = T_min (T_max / T_min)^(i/(n−1))

MC zaman vermez; dengedeki ortalamaları verir. Ardışık örnekler bağımsız
değildir: özilinti süresi τ ile etkin örnek sayısı N/τ olur, hata çubukları blok
ortalamalarından gelir. Adım boyu dengeleme sırasında kabul oranı 0,3–0,5 olacak
biçimde ayarlanır, sonra sabitlenir. MC yalnız potansiyel enerjiyi örnekler:
klasik toplam ısı sığası için atom başına 3/2 k_B ekleyin; Debye sıcaklığının
altındaki kuantum etkileri yoktur. Paralel tavlama, düşük sıcaklıktaki zincirin
enerji engellerinde takılmasını yüksek sıcaklıklarla takas ederek önler.

    Hibrit MC              : P = min(1, exp[−(ΔU + ΔK) / k_B T])
    Sabit basınç (NPT)     : P = min(1, exp[−(ΔU + P ΔV)/k_B T + (N+1) ln(V'/V)])
    Yakınsama ölçütü       : R̂ = √[(n−1)/n + B/W]   (B, W: parçalar arası ve parça içi varyans)

Hibrit MC her adımda rastgele hızlarla kısa bir MD yapar ve sonunu toplam enerji
değişimiyle kabul eder: bütün atomlar birlikte hareket eder ve dağılım zaman
adımından bağımsız olarak kesindir. Kristalde tek atom hamlelerinden çok daha az
enerji hesabı ister. Metropolis'te bir "tur", serbest atom sayısı kadar hamledir.
R̂, zincirlerin ilk ve ikinci yarılarını karşılaştırır; 1,05'in üstündeyse
ortalamalar henüz güvenilir değildir. R̂'nin küçük olması dengeyi kanıtlamaz:
hiçbir zincirin uğramadığı bir bölge görünmez kalır. Sabit atomlar hiçbir
hamlede oynatılmaz (yüzeyde varsayılan: en alttaki iki katman).

Benzetimli tavlama ve havza sıçraması (sarsma + gevşetme) en düşük enerjili
yapıyı arar; ortalama vermez ve bulunanın en düşük olduğunu kanıtlamaz. Aynı
yapının birkaç bağımsız aramada bulunması iyi bir işarettir.

16. BÜYÜK KANONİK MONTE CARLO (GCMC) VE ADSORPSİYON İZOTERMİ
---------------------------------------------------------------------------------
    Ekleme : P = min(1, β f V / (N+1) · exp(−β (U_yeni − U_eski − E_mol)))
    Silme  : P = min(1, N / (β f V) · exp(−β (U_yeni + E_mol − U_eski)))
    İzosterik ısı : q_st = k_B T − [⟨U N⟩ − ⟨U⟩⟨N⟩] / [⟨N²⟩ − ⟨N⟩²]

T, hacim V ve kimyasal potansiyel sabittir; μ, aynı katı molekülün ideal bir
deposundaki kaçışkanlık f ile verilir (ideal gazda f = P; doygunluğa yakın
basınçlarda kaçışkanlığı kendiniz girin). Çatı sabit tutulur, moleküller katı
cisim olarak eklenir, silinir, kaydırılır ve döndürülür. Her basınçtaki ⟨N⟩
izoterm noktasıdır (mmol/g). Sonuç modelin molekül–çatı etkileşimi kadar iyidir.
"Gerçek gaz" seçilirse kaçışkanlık basınçtan Peng–Robinson denklemiyle bulunur.
Bu hamleler yalnız enerji ister: kuvvetler hesaplanmaz, enerjiler aynıdır, hesap
modele göre 2–5 kat kısalır (SevenNet, MACE, MatterSim, CHGNet, korunumlu ORB).
Molekülün gevşetilmesi ve ikinci modelle izleme kuvvetleri kullanmayı sürdürür.

    Ön sınama (izotermden önce) : E_çift = min [ E(2 molekül) − 2 E_mol ]

Gözenek dolarken moleküller birbirine de tutunur. Model bu çekimi abartıyorsa
yükleme fazla çıkar ve bu, saatler sonra anlaşılır. Program bu yüzden önce iki
katı molekülün en düşük etkileşim enerjisini aynı modelle bulur (birkaç yüz küçük
hesap) ve yayımlanmış ab initio değerle karşılaştırır (kJ/mol):
    H₂O −21,0 (Klopper 2000)   CO₂ −6,02 (Hellmann 2014)   CH₄ −2,28 (Hellmann 2008)
    N₂ −1,31 (Hellmann 2013)   H₂ −0,475 (Patkowski 2008)  Ar −1,19 (Patkowski 2010)
Sınır RT'dir (298 K'de 2,5 kJ/mol): fark RT'yi aşarsa değen iki molekülün Boltzmann
ağırlığı e katından fazla yanlıştır ve program uyarır, hesabı durdurmaz. Dosyadan
alınan molekülde referans yoktur, yalnız enerji yazılır. Denetim molekül–gözenek
çekimini ve üç molekülün ortak etkisini sınamaz. Adım ayarlarından kapatılabilir.

    Henry sabiti (Widom)          : K_H = β V ⟨exp(−β ΔU)⟩ / m_çatı
    Sıfır yüklemede izosterik ısı : q_st = k_B T − ⟨ΔU e^(−βΔU)⟩ / ⟨e^(−βΔU)⟩

Widom yerleştirmesi boş çatıya rastgele deneme molekülleri koyar; düşük basınçta
yükleme K_H · P olur. İzotermden çok daha az hesap ister, iyi bir ilk adımdır.

17. KİNETİK MONTE CARLO (KMC)
---------------------------------------------------------------------------------
    Hız (harmonik geçiş durumu kuramı) : k = m · ν · exp(−E_a / k_B T)
    Zaman adımı : Δt = −ln(u) / R ,  R = Σ k   (u ∈ (0,1] rastgele)
    Difüzyon    : D = ⟨Δr²⟩ / (2 d ⟨t⟩)   (d: boyut sayısı; yürüyücüler üzerinden)
    Arrhenius   : D(T) = D₀ exp(−E_a,etkin / k_B T)

Reddetmesiz algoritma (Bortz–Kalos–Lebowitz / Gillespie): her adımda bir olay
k/R olasılıkla seçilir, saat −ln(u)/R ilerler. Tek parçacık, boş ağ (seyreltik
sınır): parçacıklar arası etkileşim ve yer kapma yoktur. ν hesaplanmaz (varsayılan
10 THz). E_a'daki 0,05 eV hata, 300 K'de hızı yaklaşık 2 kat değiştirir.

18. KÜME AÇILIMI (CLUSTER EXPANSION)
---------------------------------------------------------------------------------
    E(σ) = J₀ + Σ_α m_α J_α ⟨Π_(i∈α) σ_i⟩

Bir alt örgüdeki yerleşim (σ_i: hangi element ya da boşluk) çiftler, üçlüler ...
üzerinden etkin küme etkileşimleri J_α ile açılır. J_α, MLIP ile gevşetilmiş
eğitim yapılarına çapraz doğrulamayla uyarlanır (icet; CV hatası raporda);
sonra Monte Carlo milyonlarca yerleşimi hızla dener: kanonik (bileşim sabit, kısa
erim düzeni) ya da yarı büyük kanonik (Δμ sabit, bileşim değişir). Doğruluk CV
hatası ve kesme yarıçaplarıyla sınırlıdır.

19. TOZ X-IŞINI KIRINIMI (XRD)
---------------------------------------------------------------------------------
    Bragg : n λ = 2 d_hkl sin θ
    Şiddet: I_hkl ∝ |F_hkl|² · p_hkl · Lp(θ) ,   F_hkl = Σ_j f_j(θ) exp(2πi (h x_j + k y_j + l z_j)) · e^(−B_j s²)

Pik konumları hücreden, şiddetler atomların yerinden ve saçılma
çarpanlarından gelir (pymatgen). MLIP hücreleri çoğu zaman %0,5–2 büyük çıkar:
program önce ortak bir hücre ölçeği ve sıfır kayması bulur, sonra pikleri
eşleştirir. Tercihli yönelim, tane boyutu ve gerinim genişlemesi hesaba katılmaz.

20. GÖZENEK GEOMETRİSİ (LCD, PLD, BOŞLUK ORANI, YÜZEY ALANI)
---------------------------------------------------------------------------------
    d(x) = min_j ( |x − R_j| − r_vdW,j )        (bir noktanın en yakın atom yüzeyine uzaklığı)
    LCD = 2 · max d(x) ;   PLD = periyodik yapıyı boydan boya geçen en büyük sonda çapı

Sonda merkezi d ≥ r_sonda olan yerlere sığar. Erişilebilir hacim yapıyı boydan
boya geçen bölgelerdir; kapalı cepler ayrı sayılır. Erişilebilir yüzey alanı,
r_vdW + r_sonda yarıçaplı kürelerin dışarıda kalan noktalarından bulunur
(Shrake–Rupley); gözenek boyutu dağılımı Gelb–Gubbins tanımıyladır. Izgara
yöntemidir: Zeo++ ile birkaç yüzde fark beklenir.

21. OLUŞUM ENERJİSİ, KONVEKS ZARF VE KUSUR KİMYASAL POTANSİYELLERİ
---------------------------------------------------------------------------------
    ΔH_f = [ E(bileşik) − Σ_i n_i μ_i° ] / N                 (eV/atom; μ_i°: element referansı)
    E_zarf üstü = E/atom − min Σ_k x_k E_k/atom   (aynı bileşime ulaşan faz karışımlarının en düşüğü)
    Kusur : E_f = E(kusurlu) − E(ev sahibi) − Σ_i n_i μ_i ,   μ_i = μ_i° + Δμ_i
    Kararlılık bölgesi : Σ_i x_i Δμ_i = ΔH_f(ev sahibi),  her rakip faz için Σ x_i Δμ_i ≤ ΔH_f(faz)

Bütün enerjiler AYNI modelle hesaplanır; Materials Project'in çizelgedeki
enerjileri ampirik düzeltme içerdiği için bu ölçekte değildir. Zarf en düşük
enerjili karışım doğrusal programlamayla bulunur; zarf üstü enerji 0 ise faz
verilen rakipler arasında kararlıdır. Kusur enerjisi Δμ bölgesinin uçlarında
(element zengin / fakir) verilir. Yüklü kusurlar (Fermi düzeyi, görüntü yük
düzeltmesi) MLIP ile hesaplanamaz.

22. YAPI VE YÖRÜNGE ANALİZİ
    Bağ         : uzaklık < 1,2 x (kovalent yarıçapların toplamı); çarpan ayardan değişir.
    g(r)        : r uzaklığındaki çift sayısı / aynı yoğunlukta rastgele dağılımdaki sayı.
                  İlk minimuma kadar olan komşular ilk kabuktur.
    Hidrojen b. : verici–alıcı ≤ 3,5 Å ve H–verici–alıcı açısı ≤ 30°.
    Ömür, kalma : C(t) = ⟨n(0) n(t)⟩ / ⟨n⟩ (aralıklı: kopup yeniden kurulan sayılır);
                  süre C(t)'nin integralidir. C(t) %5'e inmediyse yalnız 1/e süresi verilir.
    Difüzyon    : MSD'nin gecikme penceresindeki eğimi / 6. α (log-log eğim) 1'e yakın değilse
                  hareket henüz difüzyon değildir. Hata payı: koşunun dört parçası arasındaki
                  ve atom grupları arasındaki yayılımın büyüğü.
    Titreşim    : hızların kütleyle ağırlıklı güç spektrumu. Klasik MD'dir; kuantum etkisi yoktur.
    Kristal türü: ortak komşu analizi, yerel uzaklığa uyarlanmış (Stukowski 2012); q4, q6
                  Steinhardt düzen parametreleri.
    Kısa menzil : Warren–Cowley α = 1 − p(B | A'nın komşusu) / c(B). 0: rastgele, < 0: farklı
                  komşu yeğlenir, > 0: ayrışma.
    Nokta kusuru: her atom kusursuz yapının en yakın yerine atanır (Wigner–Seitz); boş kalan yer
                  boşluk, iki atomlu yer arayer atomudur.
    Çokyüzlü    : karesel uzama ⟨(l/l0)²⟩ ve açı varyansı (Robinson 1971); ideal: 1 ve 0.
    Lindemann   : titreşim genliği / en yakın komşu uzaklığı; 0,1–0,15 üstü erimeye işarettir.

23. ISIL GENLEŞME (YARI HARMONİK YAKLAŞIM, QHA)
---------------------------------------------------------------------------------
Harmonik bir kristal ısınınca genleşmez. Yarı harmonik yaklaşımda fononlar her hacimde
harmonik kalır, ama frekansları hacme bağlıdır. Program birkaç hacimde (varsayılan 7)
yapıyı gevşetir, durgun örgü enerjisi E(V) ile fononları hesaplar ve her sıcaklıkta

    G(T, p) = min_V [ E(V) + F_vib(V, T) + pV ]

en düşük noktasını bulur; F(V) noktalarına üçüncü mertebe Birch–Murnaghan eğrisi
uyarlanır. Buradan:

    α_V = (1/V)(∂V/∂T)_p,   B_T = V (∂²F/∂V²)_T,   C_p = C_V + α_V² B_T V T
    B_S = B_T C_p / C_V,    γ = α_V B_T V / C_V

Kübik kristalde hücre her yönde aynı oranda ölçeklenir (α_a = α_V / 3). Ötekilerde hücre
biçimi her sabit hacimde gevşetilir; a(T), b(T), c(T) bu yol üzerinden okunur. Bunlar
kristalin geleneksel hücresinin kenarlarıdır, ilkel hücre yüklenmiş olsa da. Biçim
fononların değil durgun enerjinin en düşüğüne göre seçildiği için, çok yönlü kristallerde
tek tek eksenlerin α'sı toplam α_V'den daha az kesindir.
Sınırlar: hacme bağlı olmayan anharmoniklik ve metallerde elektronların ısıl payı yoktur;
polar kristallerde LO–TO yarılması yoktur (MgO'da α_V'yi yalnız %0,6 değiştirir);
yaklaşım erime sıcaklığının kabaca üçte ikisinden sonra bozulur. Sanal fonon veren hacimler
uyarlamaya katılmaz, beşten az hacim kalırsa sonuç verilmez. Denge hacmi hesaplanan en büyük
hacmin dışına çıkınca program sıcaklığı yazar: hacim üst sınırını büyütün.
Denetim: aynı kuvvetlerle phonopy'nin QHA'sı ile α_V farkı %0,03'ün altındadır (Al, Cu).
Modelin hatası bundan ayrıdır ve çok daha büyüktür. MACE-MPA-0 ile 300 K'de:
    Si  : α = 2,61·10⁻⁶ 1/K  (deney 2,62; Swenson 1983),  100 K'de −0,90 (deney −0,34)
    MgO : α_V = 38,1·10⁻⁶ 1/K (deney 31,2),  B_S = 144 GPa (deney 164; Anderson ve Zou 1990)
MgO'daki fark LO–TO eksiğinden gelmez: Born yükleri katılınca α_V 38,1'den 37,9'a iner.
Model örgüyü fazla yumuşak verirse α büyük, B küçük çıkar. Yayından önce E(V)'yi birkaç
DFT noktasıyla karşılaştırın.
Kaynaklar: Togo ve ark., Phys. Rev. B 81, 174301 (2010); Swenson, J. Phys. Chem. Ref. Data
12, 179 (1983); Anderson ve Zou, J. Phys. Chem. Ref. Data 19, 69 (1990).

24. ISIL İLETKENLİK (FONON BOLTZMANN DENKLEMİ, BTE)
---------------------------------------------------------------------------------
Yalıtkan ve yarı iletkende ısıyı fononlar taşır; iletkenliği sınırlayan, fononların
birbirine çarpmasıdır. Bunun için enerjinin üçüncü türevleri gerekir:

    Φ_αβγ(i, j, k) = ∂³E / (∂u_iα ∂u_jβ ∂u_kγ)

Program süper hücrede iki atomu birden yerinden oynatır, kuvvetleri modelle hesaplar ve
üçüncü (ve ikinci) mertebe kuvvet sabitlerini bulur. Simetri, gereken hücre sayısını
azaltır; sayı ayar ekranında yazar. Bir fononun çizgi genişliği (üç fonon süreçleri):

    Γ_λ(ω) = (18π/ħ²) Σ_λ'λ'' |Φ_−λλ'λ''|² { (n' + n'' + 1) δ(ω − ω' − ω'')
                                   + (n' − n'') [ δ(ω + ω' − ω'') − δ(ω − ω' + ω'') ] }
    τ_λ = 1 / 2Γ_λ(ω_λ)

Durulma süresi yaklaşımında (RTA) ısıl iletkenlik tensörü

    κ_αβ = (1/N V₀) Σ_λ C_λ v_λα v_λβ τ_λ,     Λ_λ = |v_λ| τ_λ  (ortalama serbest yol)

C_λ modun ısı sığası, v_λ grup hızıdır. RTA her çarpışmayı ısı akısını bozan sayar; oysa
normal (N) süreçler akıyı korur, bu yüzden RTA κ'yı küçük verir. "Tam çözüm" (LBTE) doğrusal
Boltzmann denkleminin çarpışma matrisini köşegenleştirir. Fark silisyumda birkaç yüzde,
elmas, grafen, BN ve düşük sıcaklıkta büyüktür. δ, dörtyüzlü yöntemiyle alınır. İsteğe
bağlı ekler: izotop saçılması (doğal bolluk; Tamura) ve tane sınırı, 1/τ += |v| / L.

κ tensörü, elastik sabitler gibi, kristalin geleneksel hücresinin eksenlerinde yazılır
(κ' = R κ Rᵀ); yüklenen hücrenin eksenlerindeki tensör sonuç dosyasında ve kappa.csv'dedir.
Üç köşegen değerin ortalaması eksenlere bağlı değildir. BORN dosyasındaki tensörler ise
yüklenen hücrenin eksenlerinde olmalıdır.

Yakınsama iki yönde gösterilir: q-ağı (üç ağ) ve üçüncü mertebe etkileşimin uzaklığı
(sabitler iki kısa uzaklıkta kesilip κ yeniden bulunur). İkisi yerleşmeden sayı kullanılmaz.
Hesap başlamadan ilk hücrelerin süresi ölçülür, toplam yazılır; verdiğiniz sınırı aşacaksa
durur. Yarım kalan iş kuvvetleri saklar ve kaldığı yerden sürer.

Sınırlar: dört fonon süreçleri ve frekansların sıcaklıkla değişmesi yoktur (yüksek sıcaklıkta
ve çok anharmonik kristalde κ büyük çıkar); metalde elektronların payı yoktur; nokta kusuru
yoktur. Polar kristalde LO–TO yarılması ancak DFT'den gelen Born yükleriyle eklenir (BORN
dosyası). Sanal fonon varsa sonuç verilmez. Camda ve sıvıda bu denklem geçerli değildir.
Denetim: argon için (Lennard-Jones), kuvvet sabitleri elle türetilmiş ayrı bir çözümle çizgi
genişlikleri %0,01, κ yüzde bir içinde aynıdır; tam çözümde fark en çok %3'tür (ızgara 7–9).
Modelin hatası çok daha büyüktür. MACE-MPA-0, 300 K, 64 atomlu süper hücre, W/(m·K):
    Si  : 59 (tam çözüm; RTA 58)  (deney 140–143; Kremer 2004, Touloukian 1970)
    MgO : 54 (tam çözüm; RTA 49), Born yükleriyle 51  (deney 53–55, 298 K; Dalton 2013)
MgO'daki uyum modelin genel başarısı sayılmaz: silisyumda aynı model κ'yı 2,4 kat küçük verir.
Genel amaçlı MLIP'ler κ'yı çoğunlukla küçük verir (Póta 2024). Yayın için aynı küçük hücrede DFT kuvvetleriyle ya da ince ayarlı modelle sınayın.
Kaynaklar: Togo, Chaput, Tanaka, Phys. Rev. B 91, 094306 (2015); Chaput, Phys. Rev. Lett. 110,
265506 (2013); Tamura, Phys. Rev. B 27, 858 (1983); Kremer ve ark., Solid State Commun. 131,
499 (2004); Dalton ve ark., Sci. Rep. 3, 2400 (2013); Póta ve ark., arXiv:2408.00755 (2024).

25. ARAYÜZEYLER VE İNCE FİLMLER
---------------------------------------------------------------------------------
İki farklı kristal aynı periyodik hücreye ancak yüzeylerinin ortak bir üst örgüsü varsa
sığar. Program her yüzeyin düzlem içi ilkel örgüsünün belirli bir alana kadar bütün üst
örgülerini çıkarır, indirgenmiş hücreleri karşılaştırır (Zur ve McGill 1984) ve filmi
alttaşa götüren dönüşümü bulur:

    A = B · F ,   F = R(θ) · U          (A, B: alttaşın ve filmin ortak hücresi, satır vektörler)

R filmin dönmesi (açı θ), U geriye kalan gerinimdir; U'nun öz değerlerinden 1 çıkarılınca iki
ana gerinim ε₁, ε₂ kalır. Bire bir büyümede ε = a_alttaş / a_film − 1. Yüzeylerin kendi
simetrisiyle aynı olan açılar bir kez listelenir. İndisler geleneksel hücreye göredir.
Gerinimi yalnız film ya da iki taraf yarı yarıya taşır. Film kalınlığı gerinime göre
değiştirilmez (Poisson etkisi); hücreyi sabit tutup atomları gevşetince kendiliğinden oturur.
Ara boş bırakılırsa karşılıklı atomlar kovalent yarıçaplarının toplamı kadar yaklaşır; van
der Waals ile tutunan katmanlarda (grafen, MoS₂) 3,2–3,5 Å yazın ve D3 kullanın.

    Yapışma işi : W = [ E(alttaş) + E(film) − E(arayüzey) ] / A

Üç hesap aynı hücrede ve aynı modelle yapılır; vakumlu, tek arayüzeyli yapı içindir. W > 0:
arayüzey ayrık yüzeylerden kararlıdır. Filmin gerinim enerjisi bu tanımda W'ye girmez.
Vakum 0 ise yığın periyodiktir ve iki arayüzey vardır: enerji farkını 2A'ya bölün; iki
arayüzey birbirinin aynı değilse yalnız ortalamaları bulunur.
Sınırlar: bulunan hücre bir başlangıçtır. Yanal kayma, sonlanma ve ara sonucu değiştirir;
birkaçını hesaplayıp en düşük enerjiliyi alın. Karışma, yeniden yapılanma ve dislokasyonlar
hücrenin dışında kalır. MLIP yük aktarımını açıkça hesaplamaz: polar ya da metal/oksit
arayüzeyinde DFT ile sınayın. Bant hizalanması ve engel yüksekliği bu programdan çıkmaz.
Denetim: arama, bütün vektör çiftlerini deneyen ayrı bir aramayla aynı hücreleri ve
gerinimleri verir; iki grafen katmanında bilinen 21,8° (28 atom) ve 13,2° (76 atom) açılarını
bulur (Cocemasov ve ark. 2013).
Kaynaklar: Zur ve McGill, J. Appl. Phys. 55, 378 (1984); Cocemasov, Nika ve Balandin, Phys.
Rev. B 88, 035428 (2013).

26. İYİ UYGULAMA
---------------------------------------------------------------------------------
* Önce yapıyı ve hücreyi gevşetin, sonra özellik hesaplayın (program ön adımları
  kendisi ekler).
* Süper hücre, gerinim genliği, zaman adımı ve fmax'a göre yakınsama sınaması yapın.
* Sonuçları bilinen bir referansla (DFT, deney) karşılaştırın; MLIP bir DFT
  yerine değil, DFT'yi tamamlayan bir ön eleme ve keşif aracıdır.
""",
    "en": """=================================================================================
 PHYSICAL AND MATHEMATICAL BACKGROUND (SHORT SUMMARY)
=================================================================================
Units: energy eV, length Å, force eV/Å, stress and pressure GPa
(1 eV/Å³ = 160.2177 GPa), surface energy J/m² (1 eV/Å² = 16.0218 J/m²),
temperature K, time fs / ps, density g/cm³ (1 amu/Å³ = 1.66054 g/cm³).
Calculations run through ASE; forces and stress come from the chosen potential.

1. MACHINE-LEARNING INTERATOMIC POTENTIALS (MLIP)
---------------------------------------------------------------------------------
In the Born–Oppenheimer approximation the nuclei move on the ground-state
energy surface E(R) of the electrons. DFT solves it from scratch for every
structure; an MLIP returns a much faster approximation learned from DFT data:

    E = Σ_i E_i( N_i ),   N_i = neighbours of atom i within the cutoff radius r_cut

Forces and stress are derivatives of the energy:

    F_i = − ∂E/∂r_i ,        σ_αβ = (1/V) ∂E/∂ε_αβ

* Forces are then conservative and NVE conserves energy. "Direct-force" models
  (orb-v2, Orb-v3 direct) predict forces as a separate network output, not as the
  energy derivative; for calculations that need derivatives (elastic, NVE,
  frequencies, NEB) the program asks for confirmation.
* Families: MACE is an E(3)-equivariant message-passing network with high
  body-order (ACE-type) features; SevenNet is a NequIP-based equivariant network;
  ORB is a graph-network-simulator type; MatterSim is an M3GNet-type graph network;
  CHGNet is a crystal graph network that also predicts magnetic moments.
* Equivariance: rotating the structure leaves E unchanged; F and σ rotate with it.
* Limits: accuracy cannot exceed the DFT level of the training data (mostly
  PBE / PBE+U). Long-range effects beyond the cutoff (Coulomb, van der Waals) are
  not in the model itself (except versions that model long range, and the optional
  D3 correction). Chemistry and structures outside the training data may be
  predicted unreliably. Foundation models often show a mild "softening" of the
  potential energy surface: barriers, phonon frequencies and moduli can come out a
  little too low. Check important results against DFT or experiment.

2. GEOMETRY OPTIMISATION AND CELL RELAXATION
---------------------------------------------------------------------------------
The aim is a local minimum of E(R): BFGS / LBFGS (quasi-Newton), FIRE (damped
dynamics), MDMin. Convergence criterion:

    max_i | F_i | < fmax        (eV/Å; 0.01–0.02 recommended for phonons and elastic)

In cell relaxation the cell degrees of freedom are variables too (ASE's
FrechetCellFilter / ExpCellFilter). The equilibrium condition is σ = −P_ext·I;
with P_ext = 0 the cell becomes stress-free. For slabs (vacuum axis) the cell is
relaxed in-plane only.

3. EQUATION OF STATE (EOS)
---------------------------------------------------------------------------------
The cell vectors are scaled by ±strain % (default ±2 %, 9 points; the volume
changes about three times as much). At each point E(V) is computed (optionally with
ion relaxation) and fitted. Birch–Murnaghan (3rd order):

    E(V) = E0 + (9 V0 B0 / 16) { [(V0/V)^(2/3) − 1]³ B0' + [(V0/V)^(2/3) − 1]² [6 − 4 (V0/V)^(2/3)] }

    P = − ∂E/∂V ,        B = − V ∂P/∂V = V ∂²E/∂V² ,   B0 = B(V0),  B0' = ∂B/∂P

In a cubic crystal pressure does not change the shape, and scaling the cell by the same
ratio in every direction is enough. In other crystals ("Cell shape: automatic") ratios
such as c/a and the atoms are relaxed at each fixed volume: E(V) is then the lowest
energy at that volume and B0 is that of an experiment under pressure, the Reuss value
(K_R) of the elastic constants. With a fixed shape each point also carries shear
energy, and B0 comes close to the Voigt value (K_V ≥ K_R).

Outputs are V0, E0, B0, B0'. Murnaghan and Vinet equations can be chosen too. Keep
the strain range small; the fit rests on the curvature of E(V) around the minimum.

4. ELASTIC CONSTANTS
---------------------------------------------------------------------------------
Linear elasticity (Hooke's law, Voigt notation, i, j = 1…6):

    σ_i = Σ_j C_ij ε_j

Each strain component is applied as ±δ (optionally with ion relaxation) and the
stress is fitted linearly: C_ij = ∂σ_i/∂ε_j; the matrix is symmetrised with
(C + Cᵀ)/2.

C_ij depends on the axes it is written along. The strain is applied along the Cartesian
axes of the loaded cell; the tensor is then turned to the axes of the crystal's
conventional cell: C'_ijkl = R_ia R_jb R_kc R_ld C_abcd, z ∥ c, y ∥ c × a, x = y × z
(x ∥ a where a is normal to c). spglib finds the conventional cell (0.01 Å); a
rhombohedral crystal takes hexagonal axes. A loaded cell that is conventional itself
keeps its own a, b, c. The primitive and the conventional cell of one crystal thus give
the same C11, C12, C44. The result page names the axes; the matrix along the axes of the
loaded cell is in the result file and in elastic_constants.csv. Without a symmetry the
matrix is not turned and a warning appears. K, G, E and ν do not depend on the axes. In
a trigonal crystal the sign of C14 depends on the choice of the a axis; look at this
when you compare with a published value.

Polycrystalline averages (Voigt – Reuss – Hill):

    K_V = [ (C11+C22+C33) + 2 (C12+C13+C23) ] / 9
    G_V = [ (C11+C22+C33) − (C12+C13+C23) + 3 (C44+C55+C66) ] / 15
    S = C⁻¹ ;  K_R = 1 / [ (S11+S22+S33) + 2 (S12+S13+S23) ]
    G_R = 15 / [ 4 (S11+S22+S33) − 4 (S12+S13+S23) + 3 (S44+S55+S66) ]
    K_H = (K_V + K_R)/2 ,  G_H = (G_V + G_R)/2
    E = 9 K G / (3 K + G) ,   ν = (3 K − 2 G) / [ 2 (3 K + G) ]

Mechanical stability (Born criterion): all eigenvalues of C must be positive.
For a surface / 2D layer the constants stand along the in-plane axes of the loaded cell
(they are not turned) and are in N/m: C_2D = C_3D × h (h: cell height
along the vacuum axis). Vacuum carries no stress, so the result does not depend on
the vacuum thickness. In-plane Young modulus Y_x = (C11 C22 − C12²) / C22,
Poisson ratio ν_xy = C12 / C22; stability: C11 > 0, C66 > 0, C11 C22 > C12².

Engineering summary (with the same K_H, G_H and the density ρ of the cell; V: volume of
the cell with n atoms):

    v_l = [ (K + 4G/3) / ρ ]^½ ,  v_t = (G / ρ)^½ ,  v_m = [ (2/v_t³ + 1/v_l³) / 3 ]^(−1/3)
    θ_D = (h / k_B) [ 3n / (4π V) ]^(1/3) v_m                      (Anderson 1963)
    H_V = 2 (k² G)^0.585 − 3          (Chen 2011) ,  k = G / K ,  all in GPa
    H_V = 0.92 k^1.137 G^0.708        (Tian 2012)

θ_D is the elastic Debye temperature: it counts sound waves and stands for the value at
low temperature. It should agree within a few per cent with the value from the heat
capacity; the value found from measurements at high temperature is lower (copper: 321 K
instead of 343 K). Because averaged moduli are used it comes out a little high for a
very anisotropic crystal: the measured constants of copper give 352 K, the sound
velocities of all directions 345 K. An error of the model in K and G goes on into θ_D,
at about half its size.

The hardness is empirical: both formulas were fitted to measured hardnesses (mostly
covalent and ionic crystals). It is meant for a dense, single-phase polycrystal; it
knows nothing of grain size, defects and load. It works best for hard covalent crystals
such as those with the diamond structure. Do not rely on it for ductile metals
(aluminium: Chen gives 1.3 GPa, the measured value is 0.17 GPa), for ionic crystals
(MgO: 22 GPa, measured 3.9 GPa), for materials softer than 5 GPa (both come out too
large), for very anisotropic crystals and for transition-metal borides (TiB2: about 50
GPa, measured 25-32 GPa). The Chen formula turns negative when k²G is below about 2
GPa; the program then gives no value and says so. It also warns when K/G > 1.75.
Nothing of this is computed for a mechanically unstable crystal, nor for a 2D layer.

Comparison with the Materials Project (optional, with your own API key): "Get the
values" downloads the entries with the same formula and looks for the one that is your
crystal: space group, atomic sites, shape of the cell and distances between the atoms
must agree, and the volume per atom may differ by 10 % at most. Values of another phase
with the same formula are not taken. When the entry has no elastic data or is faulty,
the program says so and adds no column. The values there are DFT calculations (PBE
according to the documentation), not measurements; E, ν, K/G, the sound velocities, θ_D
and the hardness are found from their K, G and structure with the same formulas. Their
matrix stands along the IEEE axes and is rounded to whole numbers; for the comparison
of C_ij it is turned to your axes. For monoclinic and triclinic crystals only the
moduli are compared. The answer is kept in the folder of the step as mp_elastic.json;
no internet is needed after that. The data are licensed CC BY 4.0; cite Jain et al.
2013 and de Jong et al. 2015 in a publication.

References: O. L. Anderson, J. Phys. Chem. Solids 24, 909 (1963); X.-Q. Chen et al.,
Intermetallics 19, 1275 (2011); Y. Tian et al., Int. J. Refract. Met. Hard Mater. 33,
93 (2012); limits of the hardness formulas: arXiv:2305.19991; θ_D at low and high
temperature: Q. Chen and B. Sundman, Acta Mater. 49, 947 (2001); A. Jain et al., APL
Mater. 1, 011002 (2013); M. de Jong et al., Sci. Data 2, 150009 (2015).

5. MOLECULAR DYNAMICS (NVE / NVT / NPT)
---------------------------------------------------------------------------------
Newton's equation m_i d²r_i/dt² = F_i is integrated with velocity Verlet:

    r(t+Δt) = r(t) + v(t) Δt + F(t) Δt² / (2m)
    v(t+Δt) = v(t) + [ F(t) + F(t+Δt) ] Δt / (2m)

* NVE conserves total energy; the "energy drift" (eV/atom) measures numerical
  accuracy. NVT: a thermostat (Nosé–Hoover chain, Bussi, Langevin, Berendsen,
  Andersen) controls temperature; NPT: a barostat controls pressure (and the cell).
* Instantaneous temperature:  T = 2 E_kin / (f k_B),  f ≈ 3N − 3 degrees of freedom.
  Pressure is  P = − tr(σ)/3  (kinetic part included).
* The time step should be about 1/20 of the fastest vibrational period: 1–2 fs for
  oxides, 0.5 fs with hydrogen. Discard the equilibration part before taking
  statistics. Fluctuations scale as 1/√N, so use supercells for small cells.

6. MSD AND DIFFUSION
---------------------------------------------------------------------------------
    MSD(t) = ⟨ | r_i(t0 + t) − r_i(t0) |² ⟩          (over atoms and origins t0)
    D = lim_{t→∞} MSD(t) / (2 d t) ,   d = 3  →  D = MSD / (6 t)     (Einstein)

D is fitted in the linear region of the MSD curve (fit window). 1 Å²/ps =
10⁻⁴ cm²/s. In solids D ≈ 0 and the result is noise; short trajectories and small
cells can mislead.

7. RADIAL DISTRIBUTION FUNCTION AND COORDINATION
---------------------------------------------------------------------------------
    g_ab(r) = ( V / (N_a N_b) ) · n_ab(r) / ( 4π r² Δr )

n_ab(r) is the (trajectory-averaged) number of a–b pairs between r and r+Δr. The
coordination number  n(r) = 4π ρ ∫₀^r g(r') r'² dr'  is taken up to the first
minimum. The minimum-image convention is used; r_max ≤ L/2 is required.

8. VIBRATIONS, ZPE AND THERMAL CORRECTIONS
---------------------------------------------------------------------------------
The Hessian comes from finite displacements:  H_iα,jβ = − ∂F_jβ / ∂r_iα
≈ − [ F(+δ) − F(−δ) ] / (2δ). The eigenvalues of the mass-weighted matrix are ω²:

    ( M^(−1/2) H M^(−1/2) ) v = ω² v

A negative eigenvalue is an imaginary frequency (saddle point or insufficient
relaxation). Zero-point energy ZPE = ½ Σ ħω_k. In the harmonic approximation:
U = ZPE + Σ ħω / (e^{ħω/k_BT} − 1),  F = U − T S. A non-linear molecule has 3N−6
vibrational modes, a linear one 3N−5.

9. PHONONS
---------------------------------------------------------------------------------
Force constants Φ come from a supercell with finite displacements; the dynamical
matrix is

    D_αβ^{κκ'}(q) = (1/√(m_κ m_κ')) Σ_l Φ_αβ(0κ; lκ') e^{ i q·R_l }
    D(q) e_qs = ω²_qs e_qs

The path and letters such as Γ, X, L are those of the Brillouin zone of the loaded cell. If
that cell holds more than one primitive cell (such as the cube of a face-centred crystal) the
branches are folded and the letters are not the points of the primitive cell: load the
primitive cell to compare with published bands. The result page names the lattice and how
many primitive cells there are.

The band structure ω_s(q) is computed along the lattice band path, the DOS
g(ω) = Σ δ(ω − ω_qs) on a q-mesh. Thermal properties (x = ħω/k_BT):

    F_vib = ½ Σ ħω + k_BT Σ ln(1 − e^{−x}),   S = k_B Σ [ x/(e^x − 1) − ln(1 − e^{−x}) ]
    C_v = k_B Σ x² e^x / (e^x − 1)²

Dynamical stability: ω² ≥ 0 at all q. The three acoustic modes at Γ should be ≈ 0.
A force constant is shared equally among the nearest images of an atom in the supercell
(Parlinski 1997). The q points that fit the supercell are exact, those between them are
interpolated: when a mode is imaginary only in between, the program says "undecided"; repeat
with a larger supercell.
Imaginary modes indicate a real instability or an insufficient supercell /
relaxation.

10. INFRARED (IR)
---------------------------------------------------------------------------------
The intensity is proportional to the derivative of the dipole moment along the
normal coordinate: I_k ∝ | ∂μ / ∂Q_k |². The dipole comes from models that provide
it, such as MACE-POLAR.

11. NEB, TS SEARCH AND BARRIERS
---------------------------------------------------------------------------------
NEB connects N images between initial (IS) and final (FS) states with springs.
Each image feels the force perpendicular to the path plus a spring force along it:

    F_i = F_i^⊥ + ( F_i^spring · τ̂_i ) τ̂_i ,   F_i^⊥ = − ∇E(R_i) + ( ∇E · τ̂_i ) τ̂_i

In CI-NEB the highest-energy image drops the spring force and climbs along the
path:  F_max = − ∇E + 2 ( ∇E · τ̂ ) τ̂. The dimer method looks for the direction of
the lowest Hessian eigenvalue and climbs along it. Barriers:

    E_a(forward) = E_TS − E_IS ,   E_a(backward) = E_TS − E_FS ,   ΔE = E_FS − E_IS

A true transition state has exactly one imaginary frequency (first-order saddle
point); the program checks this. MLIP barriers are often too low: verify with DFT.

12. ADSORPTION, SURFACE AND DEFECT ENERGIES
---------------------------------------------------------------------------------
    E_ads = E(slab+adsorbate) − E(slab) − E(adsorbate reference)      (< 0: binds)
    γ = [ E_slab − n · E_bulk ] / (2 A)    (two surfaces; A surface area; n: bulk cells in the slab)
    E_f = E(defective) − E(perfect) + μ     (μ: chemical potential of the removed atom)

The adsorbate reference is built from gas-phase molecules (e.g. ½ E(H₂) for H); you
can also enter your own reference energy. For the surface energy the slab must have
the same stoichiometry as the bulk. For vacancies μ is by default ½ E(X₂) for gases
and the energy per atom of the elemental crystal for other elements (or your own
value). Charged defects and electrostatic corrections are not included.

13. UNCERTAINTY
---------------------------------------------------------------------------------
A committee (MACE) gives the spread of predictions of models with different
weights (σ_E, σ_F); Orb-v3 produces a per-atom uncertainty estimate. High
uncertainty means the structure is far from the training data; check with DFT
before trusting the result.

14. DISPERSION (D3)
---------------------------------------------------------------------------------
    E = E_MLIP + E_D3 ,   E_D3 = − Σ_(i<j) Σ_(n=6,8) s_n · C_n,ij / r_ij^n · f_damp(r_ij)

Models trained on PBE data miss van der Waals attraction, like PBE itself.
Grimme's D3 adds it over atom pairs; the C6 coefficients depend on the atoms'
coordination. The damping f_damp avoids double counting at short range:
Becke–Johnson (bj) or zero damping, with PBE parameters. It matters for layered
structures, MOFs, molecular crystals and adsorption. It is not added to models
whose training data already contain dispersion (that would count it twice), such
as 7net-omni with the odac23 modal (MOFs with CO₂/H₂O, PBE-D3).

15. MONTE CARLO, PARALLEL TEMPERING AND HEAT CAPACITY
---------------------------------------------------------------------------------
    Metropolis acceptance      : P = min(1, exp(−ΔE / k_B T))
    Heat capacity (configur.)  : C = (⟨E²⟩ − ⟨E⟩²) / (k_B T²)        (in k_B per atom)
    Parallel tempering swap    : P = min(1, exp[(β_i − β_j)(E_i − E_j)]),  β = 1 / (k_B T)
    Temperature ladder         : T_i = T_min (T_max / T_min)^(i/(n−1))

MC gives no time; it gives equilibrium averages. Successive samples are not
independent: with the autocorrelation time τ the effective number of samples is
N/τ, and error bars come from block averages. The step size is tuned during
equilibration towards an acceptance of 0.3–0.5 and then frozen. MC samples only
the potential energy: for the classical total heat capacity add 3/2 k_B per atom;
quantum effects below the Debye temperature are not included. Parallel tempering
keeps the low-temperature chain from getting stuck behind energy barriers by
swapping with hotter chains.

    Hybrid MC                  : P = min(1, exp[−(ΔU + ΔK) / k_B T])
    Fixed pressure (NPT)       : P = min(1, exp[−(ΔU + P ΔV)/k_B T + (N+1) ln(V'/V)])
    Convergence test           : R̂ = √[(n−1)/n + B/W]   (B, W: variance between and within parts)

Hybrid MC runs a short MD with random velocities in every step and accepts its
end with the change of the total energy: all atoms move together and the
distribution is exact whatever the time step. In a crystal it needs far fewer
energy evaluations than single-atom moves. A Metropolis "sweep" is as many moves
as there are free atoms. R̂ compares the first and second halves of the chains;
above 1.05 the averages cannot be trusted yet. A small R̂ does not prove
equilibrium: a region no chain has visited stays invisible. Fixed atoms are not
moved by any move (default for a slab: the bottom two layers).

Simulated annealing and basin hopping (shake + relax) search for the structure
of lowest energy; they give no averages and do not prove that the structure found
is the global minimum. Finding it in several independent searches is a good sign.

16. GRAND-CANONICAL MONTE CARLO (GCMC) AND ADSORPTION ISOTHERMS
---------------------------------------------------------------------------------
    Insertion : P = min(1, β f V / (N+1) · exp(−β (U_new − U_old − E_mol)))
    Deletion  : P = min(1, N / (β f V) · exp(−β (U_new + E_mol − U_old)))
    Isosteric heat : q_st = k_B T − [⟨U N⟩ − ⟨U⟩⟨N⟩] / [⟨N²⟩ − ⟨N⟩²]

T, the volume V and the chemical potential are fixed; μ is set by the fugacity f
of an ideal reservoir of the same rigid molecule (f = P for an ideal gas; near
saturation enter fugacities yourself). The framework is kept fixed; molecules are
inserted, deleted, moved and rotated as rigid bodies. ⟨N⟩ at each pressure is a
point of the isotherm (mmol/g). The result is as good as the model's
molecule–framework interaction. With "real gas" the fugacity is computed from the
pressure with the Peng–Robinson equation of state. These moves need energies only:
forces are not calculated, the energies are the same, and the run is 2–5 times
shorter depending on the model (SevenNet, MACE, MatterSim, CHGNet, conservative
ORB). Relaxing the molecule and the second-model check still use forces.

    Pre-check (before the isotherm) : E_pair = min [ E(2 molecules) − 2 E_mol ]

While the pores fill, the molecules also hold on to each other. If the model
exaggerates this attraction, the loading comes out too high, and that is seen only
hours later. So the program first finds the lowest interaction energy of two rigid
molecules with the same model (a few hundred small calculations) and compares it
with a published ab initio value (kJ/mol):
    H₂O −21.0 (Klopper 2000)   CO₂ −6.02 (Hellmann 2014)   CH₄ −2.28 (Hellmann 2008)
    N₂ −1.31 (Hellmann 2013)   H₂ −0.475 (Patkowski 2008)  Ar −1.19 (Patkowski 2010)
The limit is RT (2.5 kJ/mol at 298 K): beyond it the Boltzmann weight of two
molecules in contact is wrong by more than a factor e, and the program warns; it
does not stop the calculation. For a molecule from a file there is no reference and
only the energy is given. The check does not cover the attraction between molecule
and pore, nor the joint effect of three molecules. It can be switched off in the
settings of the step.

    Henry constant (Widom)         : K_H = β V ⟨exp(−β ΔU)⟩ / m_framework
    Isosteric heat at zero loading : q_st = k_B T − ⟨ΔU e^(−βΔU)⟩ / ⟨e^(−βΔU)⟩

Widom insertion places random test molecules in the empty framework; at low
pressure the loading is K_H · P. It needs far fewer evaluations than an isotherm
and is a good first step.

17. KINETIC MONTE CARLO (KMC)
---------------------------------------------------------------------------------
    Rate (harmonic transition-state theory) : k = m · ν · exp(−E_a / k_B T)
    Time step : Δt = −ln(u) / R ,  R = Σ k   (u random in (0,1])
    Diffusion : D = ⟨Δr²⟩ / (2 d ⟨t⟩)   (d: number of dimensions; over the walkers)
    Arrhenius : D(T) = D₀ exp(−E_a,eff / k_B T)

Rejection-free algorithm (Bortz–Kalos–Lebowitz / Gillespie): each step picks one
event with probability k/R and the clock moves by −ln(u)/R. One tracer in an
empty network (dilute limit): no interactions between particles and no site
blocking. ν is not computed (10 THz by default). A 0.05 eV error in E_a changes
the rate by about a factor 2 at 300 K.

18. CLUSTER EXPANSION
---------------------------------------------------------------------------------
    E(σ) = J₀ + Σ_α m_α J_α ⟨Π_(i∈α) σ_i⟩

The occupation of a sublattice (σ_i: which element or a vacancy) is expanded over
pairs, triplets ... with effective cluster interactions J_α. The J_α are fitted
with cross-validation (icet; the CV error is in the report) to training
structures relaxed with the MLIP; Monte Carlo then tries millions of occupations
quickly: canonical (fixed composition, short-range order) or semi-grand-canonical
(fixed Δμ, the composition changes). Accuracy is limited by the CV error and the
cutoffs.

19. POWDER X-RAY DIFFRACTION (XRD)
---------------------------------------------------------------------------------
    Bragg     : n λ = 2 d_hkl sin θ
    Intensity : I_hkl ∝ |F_hkl|² · p_hkl · Lp(θ) ,   F_hkl = Σ_j f_j(θ) exp(2πi (h x_j + k y_j + l z_j)) · e^(−B_j s²)

Peak positions come from the cell, intensities from the atom positions and the
scattering factors (pymatgen). MLIP cells are often 0.5–2 % too large: the program
first finds a common cell scale and a zero shift, then matches the peaks.
Preferred orientation, crystallite size and strain broadening are not included.

20. PORE GEOMETRY (LCD, PLD, VOID FRACTION, SURFACE AREA)
---------------------------------------------------------------------------------
    d(x) = min_j ( |x − R_j| − r_vdW,j )        (distance of a point to the nearest atom surface)
    LCD = 2 · max d(x) ;   PLD = largest probe diameter that still runs through the periodic structure

A probe centre fits where d ≥ r_probe. The accessible volume is the region that
runs through the structure; closed pockets are counted apart. The accessible
surface area comes from the points of spheres of radius r_vdW + r_probe that stay
outside the others (Shrake–Rupley); the pore size distribution follows Gelb and
Gubbins. It is a grid method: expect a few per cent difference from Zeo++.

21. FORMATION ENERGY, CONVEX HULL AND DEFECT CHEMICAL POTENTIALS
---------------------------------------------------------------------------------
    ΔH_f = [ E(compound) − Σ_i n_i μ_i° ] / N              (eV/atom; μ_i°: elemental reference)
    E_above hull = E/atom − min Σ_k x_k E_k/atom   (the lowest mixture of phases with the same composition)
    Defect : E_f = E(defect) − E(host) − Σ_i n_i μ_i ,   μ_i = μ_i° + Δμ_i
    Stability region : Σ_i x_i Δμ_i = ΔH_f(host),  for every competing phase Σ x_i Δμ_i ≤ ΔH_f(phase)

All energies come from the SAME model; Materials Project's tabulated energies
contain empirical corrections and are not on this scale. The lowest mixture is
found by linear programming; an energy above the hull of 0 means the phase is
stable against the competing phases given. Defect energies are given at the
corners of the Δμ region (element-rich / element-poor). Charged defects (Fermi
level, image-charge corrections) cannot be computed with an MLIP.

22. STRUCTURE AND TRAJECTORY ANALYSIS
    Bond        : distance < 1.2 x (sum of the covalent radii); the factor is a setting.
    g(r)        : pairs at distance r / pairs in a random arrangement of the same density.
                  Neighbours up to the first minimum are the first shell.
    H bond      : donor–acceptor ≤ 3.5 Å and angle H–donor–acceptor ≤ 30°.
    Lifetime,   : C(t) = ⟨n(0) n(t)⟩ / ⟨n⟩ (intermittent: a contact that re-forms counts); the
    residence     time is the integral of C(t). If C(t) has not come down to 5 %, only the 1/e
                  time is given.
    Diffusion   : slope of the MSD in the lag window / 6. If α (the log-log slope) is not close
                  to 1 the motion is not diffusion yet. Error: the larger of the spread between
                  four parts of the run and the spread between groups of atoms.
                  Molecules move by their centre of mass, relative to the framework's centre
                  of mass; without a framework, to that of the whole system.
    Vibrations  : mass-weighted power spectrum of the velocities. Classical MD: no quantum effects.
    Crystal type: common neighbour analysis adapted to the local distance (Stukowski 2012); q4 and
                  q6 are Steinhardt's order parameters.
    Short range : Warren–Cowley α = 1 − p(B | neighbour of A) / c(B). 0: random, < 0: unlike
                  neighbours preferred, > 0: segregation.
    Point defect: each atom is given to the nearest site of the perfect structure (Wigner–Seitz);
                  an empty site is a vacancy, a site with two atoms holds an interstitial.
    Polyhedra   : quadratic elongation ⟨(l/l0)²⟩ and angle variance (Robinson 1971); ideal: 1 and 0.
    Lindemann   : vibration amplitude / nearest-neighbour distance; above 0.1–0.15 points to melting.

23. THERMAL EXPANSION (QUASI-HARMONIC APPROXIMATION, QHA)
---------------------------------------------------------------------------------
A harmonic crystal does not expand when heated. In the quasi-harmonic approximation the
phonons stay harmonic at every volume, but their frequencies depend on the volume. The
program relaxes the structure at several volumes (7 by default), computes the static lattice
energy E(V) and the phonons, and finds at each temperature the minimum

    G(T, p) = min_V [ E(V) + F_vib(V, T) + pV ]

with F(V) fitted by a third-order Birch–Murnaghan curve. From it:

    α_V = (1/V)(∂V/∂T)_p,   B_T = V (∂²F/∂V²)_T,   C_p = C_V + α_V² B_T V T
    B_S = B_T C_p / C_V,    γ = α_V B_T V / C_V

A cubic cell is scaled equally in every direction (α_a = α_V / 3). Other cells relax their
shape at each fixed volume, and a(T), b(T), c(T) are read along that path. They are the edges
of the conventional cell of the crystal, also when a primitive cell was loaded. The shape follows
the minimum of the static energy, not of the phonons, so in strongly anisotropic crystals the
α of a single axis is less exact than the total α_V.
Limits: anharmonicity that does not come from the volume and the thermal part of the electrons
of a metal are missing, and so is the LO-TO splitting of polar crystals (in MgO it changes α_V by
only 0.6 %); the approximation breaks down above roughly two thirds of the melting
temperature. Volumes with imaginary phonons are left out of the fit; with fewer than five
volumes left there is no result. When the equilibrium volume leaves the largest volume
computed, the program names the temperature: raise the upper volume limit.
Check: with the same forces, α_V differs from phonopy's QHA by less than 0.03 % (Al, Cu).
The error of the model is a separate matter and much larger. MACE-MPA-0 at 300 K:
    Si  : α = 2.61·10⁻⁶ 1/K  (experiment 2.62; Swenson 1983),  at 100 K −0.90 (exp. −0.34)
    MgO : α_V = 38.1·10⁻⁶ 1/K (exp. 31.2),  B_S = 144 GPa (exp. 164; Anderson and Zou 1990)
The difference in MgO does not come from the missing LO-TO splitting: with Born charges α_V goes
from 38.1 to 37.9 only. A model that makes the lattice too soft gives a large α and a small B. Compare E(V) with a few
DFT points before publishing.
References: Togo et al., Phys. Rev. B 81, 174301 (2010); Swenson, J. Phys. Chem. Ref. Data 12,
179 (1983); Anderson and Zou, J. Phys. Chem. Ref. Data 19, 69 (1990).

24. THERMAL CONDUCTIVITY (PHONON BOLTZMANN EQUATION, BTE)
---------------------------------------------------------------------------------
In an insulator or a semiconductor the phonons carry the heat, and what limits them is their
collisions with each other. That needs the third derivatives of the energy:

    Φ_αβγ(i, j, k) = ∂³E / (∂u_iα ∂u_jβ ∂u_kγ)

The program displaces two atoms at a time in a supercell, computes the forces with the model
and obtains the third-order (and second-order) force constants. Symmetry reduces the number of
cells; the settings screen shows it. The linewidth of a phonon (three-phonon processes):

    Γ_λ(ω) = (18π/ħ²) Σ_λ'λ'' |Φ_−λλ'λ''|² { (n' + n'' + 1) δ(ω − ω' − ω'')
                                   + (n' − n'') [ δ(ω + ω' − ω'') − δ(ω − ω' + ω'') ] }
    τ_λ = 1 / 2Γ_λ(ω_λ)

In the relaxation-time approximation (RTA) the conductivity tensor is

    κ_αβ = (1/N V₀) Σ_λ C_λ v_λα v_λβ τ_λ,     Λ_λ = |v_λ| τ_λ  (mean free path)

with C_λ the heat capacity and v_λ the group velocity of the mode. The RTA treats every
collision as a loss of heat current, but normal (N) processes conserve it, so the RTA gives too
small a κ. The "full solution" (LBTE) diagonalises the collision matrix of the linearised
Boltzmann equation. The difference is a few per cent in silicon and large in diamond, graphene,
BN and at low temperature. The δ functions use the tetrahedron method. Optional: isotope
scattering (natural abundance; Tamura) and grain boundaries, 1/τ += |v| / L.

Like the elastic constants, the κ tensor is written along the axes of the conventional cell of
the crystal (κ' = R κ Rᵀ); the tensor along the axes of the loaded cell is in the result file
and in kappa.csv. The mean of the three diagonal values does not depend on the axes. The
tensors of a BORN file have to stand along the axes of the loaded cell.

Convergence is shown in two directions: the q-mesh (three meshes) and the reach of the
third-order interaction (the constants are cut at two shorter distances and κ is computed
again). Do not use the number before both have settled. Before the real work the first cells are
timed and the total is written; if it would pass your limit, the step stops. A job that was
interrupted keeps its forces and goes on from there.

Limits: four-phonon processes and the change of the frequencies with temperature are missing (κ
comes out too large at high temperature and in very anharmonic crystals); in a metal the share of
the electrons is missing; so are point defects. In a polar crystal the LO-TO splitting enters only
with Born charges from DFT (BORN file). With imaginary phonons there is no result. The equation
does not hold for glasses and liquids.
Check: for argon (Lennard-Jones) a separate solution with force constants derived by hand gives
the same linewidths within 0.01 % and the same κ within about one per cent; for the full solution
the difference is at most 3 % (meshes 7-9).
The error of the model is much larger. MACE-MPA-0, 300 K, supercell of 64 atoms, W/(m·K):
    Si  : 59 (full solution; RTA 58)  (experiment 140-143; Kremer 2004, Touloukian 1970)
    MgO : 54 (full solution; RTA 49), 51 with Born charges  (experiment 53-55 at 298 K; Dalton 2013)
The agreement in MgO is no proof of the model: in silicon the same model gives a κ 2.4 times too
small. General-purpose MLIPs mostly give too small a κ (Pota 2024). For a publication, test with DFT forces in the same small cell or fine-tune the model.
References: Togo, Chaput, Tanaka, Phys. Rev. B 91, 094306 (2015); Chaput, Phys. Rev. Lett. 110,
265506 (2013); Tamura, Phys. Rev. B 27, 858 (1983); Kremer et al., Solid State Commun. 131, 499
(2004); Dalton et al., Sci. Rep. 3, 2400 (2013); Pota et al., arXiv:2408.00755 (2024).

25. INTERFACES AND THIN FILMS
---------------------------------------------------------------------------------
Two different crystals fit into one periodic cell only if their surfaces have a common
superlattice. The program lists every superlattice of the primitive in-plane lattice of each
surface up to a chosen area, compares the reduced cells (Zur and McGill 1984) and finds the
transformation that takes the film to the substrate:

    A = B · F ,   F = R(θ) · U          (A, B: common cell of substrate and film, row vectors)

R is the rotation of the film (angle θ), U the strain that is left; its eigenvalues minus 1
are the two principal strains ε₁, ε₂. For growth one on one ε = a_substrate / a_film − 1.
Angles that are the same by the symmetry of the surfaces are listed once. The indices refer to
the conventional cell. The strain is taken by the film only or by both sides, half each. The
thickness of the film is not adapted to the strain (Poisson effect); it settles by itself when
the atoms are relaxed at fixed cell. With the gap left empty, facing atoms come as near as the
sum of their covalent radii; for layers held by van der Waals forces (graphene, MoS₂) enter
3.2-3.5 Å and use D3.

    Work of adhesion : W = [ E(substrate) + E(film) − E(interface) ] / A

All three in the same cell and with the same model, for the structure with vacuum and one
interface. W > 0: the interface is more stable than the separated surfaces. The strain energy
of the film does not enter W in this definition. With vacuum 0 the stack is periodic and has two
interfaces: divide the energy difference by 2A; if the two are not alike only their mean is
found.
Limits: the cell found is a start. The lateral shift, the termination and the gap change the
result; compute a few and take the lowest energy. Intermixing, reconstruction and dislocations
lie outside the cell. An MLIP does not compute charge transfer explicitly: test polar and
metal/oxide interfaces with DFT. Band alignment and barrier heights do not come out of this
program.
Check: the search gives the same cells and strains as a separate search over all pairs of
vectors; for two graphene layers it finds the known angles 21.8° (28 atoms) and 13.2° (76 atoms)
(Cocemasov et al. 2013).
References: Zur and McGill, J. Appl. Phys. 55, 378 (1984); Cocemasov, Nika and Balandin, Phys.
Rev. B 88, 035428 (2013).

26. GOOD PRACTICE
---------------------------------------------------------------------------------
* Relax the structure and cell first, then compute properties (the program adds
  the required steps itself).
* Test convergence with respect to supercell, strain amplitude, time step and fmax.
* Compare results with a known reference (DFT, experiment); an MLIP complements
  DFT as a screening and exploration tool, it does not replace it.
""",
}


FAQ = {
    "tr": """=================================================================================
 SIK SORULAN SORULAR VE SORUN GİDERME
=================================================================================
PROGRAM AÇILMIYOR
---------------------------------------------------------------------------------
* Windows (kurulum sihirbazı): Başlat menüsü > MLIP Workbench. Açılmazsa
  "MLIP Workbench (konsol)" kısayoluyla açıp hata iletisini okuyun.
* Windows (kaynak kod): MLIP_Studio_Next.bat console. "Henüz kurulmamış" derse
  önce Install.bat çalıştırın.
* Linux / macOS: ./MLIP_Studio_Next.sh (macOS'ta MLIP_Studio_Next.command). Hata
  "No module named _tkinter" ise Python'un Tk desteği eksiktir:
    Ubuntu/Debian: sudo apt install python3-tk      Fedora: sudo dnf install python3-tkinter
    macOS (Homebrew): brew install python-tk@3.12   (ya da python.org sürümünü kullanın)
* macOS "açılamıyor, geliştirici doğrulanamadı": dosyaya sağ tık > Aç.

"PyTorch DLL HATASI" / WinError 126 (Windows)
---------------------------------------------------------------------------------
Microsoft Visual C++ Redistributable eksik ya da yeniden başlatma bekliyor.
Bilgisayarı yeniden başlatıp kurulumu yeniden çalıştırın; sürerse
https://aka.ms/vc14/vc_redist.x64.exe adresinden elle kurun.

MODEL AĞIRLIKLARI İNMİYOR
---------------------------------------------------------------------------------
Ağırlıklar ilk hesapta internetten iner (MACE: ~/.cache/mace). Kurumsal ağda
HTTPS_PROXY / HTTP_PROXY ortam değişkenlerini ayarlayın. Çevrimdışıysanız dosyayı
başka bir bilgisayardan indirip "Kendi modelim" ile seçebilirsiniz.

MatterSim KURULMADI
---------------------------------------------------------------------------------
Windows'ta Microsoft C++ Build Tools, Linux'ta gcc/g++ ve python3-dev, macOS'ta
Xcode Command Line Tools (xcode-select --install) gerekir. Diğer modeller bundan
etkilenmez.

PROJE BOŞ AÇILIYOR, ÖRNEK SONUÇLAR YOK
---------------------------------------------------------------------------------
Bu beklenen davranıştır: program varsayılan olarak örnek (yapay) veri
göstermez. Örnek verileri görmek için programı MLIP_DEMO_DATA=1 ortam değişkeniyle
başlatın (Windows: set MLIP_DEMO_DATA=1; Linux/macOS: export MLIP_DEMO_DATA=1).

HESAP "Yok" VEYA "Dikkat" GÖSTERİYOR
---------------------------------------------------------------------------------
Hesap, seçili model ve yapı türüne uymuyor (ör. molekülde EOS). Hesabı tıklayınca
"Hesap bilgisi" kutusu nedenini yazar; Uyumluluk tablosu (Hesap menüsü) tüm
kombinasyonları gösterir.

ASL LİSANSLI MODEL ONAY İSTİYOR
---------------------------------------------------------------------------------
MACE-OMAT, MATPES, OFF23, POLAR gibi modeller yalnızca akademik, ticari olmayan
kullanıma açıktır. Onayınız ~/.mlip_studio/accepted_licenses.json dosyasına
yazılır. Ticari kullanımda MIT / Apache / BSD lisanslı modelleri seçin.

HESAPLAR ÇOK YAVAŞ
---------------------------------------------------------------------------------
Varsayılan CPU'dur. Atom sayısı, MD adımı ve model boyutu (small < medium < large)
süreyi belirler. Önce küçük bir hücrede ve "small" modelle deneyin. GPU kullanımı
için ilgili model ortamına CUDA'lı PyTorch kurulmalıdır (gelişmiş kullanım).

3B GÖRÜNÜMDE YAKINLAŞTIRMA ÇALIŞMIYOR (Linux)
---------------------------------------------------------------------------------
Sürüm 1.4.0 ve sonrasında fare tekerleği Linux'ta da desteklenir. Eski bir
sürümdeyseniz Yardım > Güncellemeleri denetle.

SESLİ KOMUT ÇALIŞMIYOR
---------------------------------------------------------------------------------
* Araçlar > Sesli komut: motor "Kapalı" mı? Model indirildi mi ("Model hazır")?
* "Dene" düğmesine basıp konuşun: bir şey yazmıyorsa mikrofon gelmiyordur. Windows
  Ses ayarları > Giriş'te varsayılan mikrofonu ve Gizlilik > Mikrofon iznini
  denetleyin.
* "Bu motorun paketleri kurulu değil" diyorsa Install.bat'ı yeniden çalıştırın. Kurulum sihirbazı
  (setup .exe) sürümünde sesli komut yoktur.
* Yanlış anlıyorsa: Vosk yerine Whisper (base ya da small) seçin, komutu kısa ve
  tam söyleyin; komut listesindeki sözcükleri kullanın. Model arayüz dilindedir:
  arayüz İngilizceyken komutları İngilizce söyleyin.
* Ayrıntılı denetim: program klasöründe arayüz ortamının Python'uyla
    python -m core.voice.check
  çalıştırın; kurulu paketleri, mikrofonu, ses düzeyini ve indirilen her modelin
  aynı kayıtta ne duyduğunu yazar.

PROGRAM HESAP SIRASINDA KAPANDI
---------------------------------------------------------------------------------
Bir dahaki açılışta "yarıda kalan işler" penceresi çıkar: "Şimdi sürdür" bitmiş
adımları korur, gevşetme son kayıt noktasından sürer. Pencereyi kapattıysanız
İşler panelinde işe sağ tık > "Kaldığı yerden sürdür".

İNTERNET OLMAYAN BİR YERDE ÇALIŞACAĞIM
---------------------------------------------------------------------------------
Önceden Hesap > Model ağırlıkları (çevrimdışı kullanım) penceresinden
kullanacağınız modelleri indirin ve "Seçilenler internetsiz çalışıyor mu?" ile
deneyin.
Sesli komut modeli de bir kez indirildikten sonra internetsiz çalışır.

DİZÜSTÜNDE PENCERELER SIĞMIYOR
---------------------------------------------------------------------------------
Ekran 700 pikselden kısaysa İşler paneli kendiliğinden kapanır (İş İzleyici'deki
▾ ile açılır). Alt pencereler çalışma alanında açılır; "Büyüt" bir pencereyi bu
alanı dolduracak kadar büyütür, Görünüm > Pencereleri diz > Basamakla hepsini dizer. Windows
ölçeklemesi %150 ise %125 daha çok yer bırakır.

AYARLAR VE KAYITLAR NEREDE?
---------------------------------------------------------------------------------
Dil ve ayarlar : ~/.mlip_studio/settings.json  (Windows: C:\\Users\\<ad>\\.mlip_studio)
Lisans onayları: ~/.mlip_studio/accepted_licenses.json
Python ortamları: Windows %LOCALAPPDATA%\\MLIPStudioNext\\envs ; Linux/macOS
                  ~/.local/share/mlip_studio_next/envs  (MLIP_STUDIO_ENVS ile değişir)
Projeler       : <program klasörü>\\projects ; kurulum sihirbazı sürümünde
                  Belgeler değil, ~/MLIP Studio Next/projects
Kurulum kaydı  : install_log.txt

HATA BİLDİRME
---------------------------------------------------------------------------------
Yardım > Hakkında sekmesindeki "Sistem bilgisini kopyala" düğmesinin çıktısını ve
install_log.txt dosyasını https://github.com/atis1672/mlip_studio_next/issues
adresindeki iletiye ekleyin.
""",
    "en": """=================================================================================
 FREQUENTLY ASKED QUESTIONS AND TROUBLESHOOTING
=================================================================================
THE PROGRAM DOES NOT START
---------------------------------------------------------------------------------
* Windows (setup wizard): Start menu > MLIP Workbench. If it does not open, start
  "MLIP Workbench (console)" and read the error message.
* Windows (source): MLIP_Studio_Next.bat console. If it says "not installed yet",
  run Install.bat first.
* Linux / macOS: ./MLIP_Studio_Next.sh (macOS: MLIP_Studio_Next.command). If the
  error is "No module named _tkinter", Python lacks Tk support:
    Ubuntu/Debian: sudo apt install python3-tk      Fedora: sudo dnf install python3-tkinter
    macOS (Homebrew): brew install python-tk@3.12   (or use the python.org build)
* macOS "cannot be opened, developer cannot be verified": right-click > Open.

"PYTORCH DLL ERROR" / WinError 126 (Windows)
---------------------------------------------------------------------------------
The Microsoft Visual C++ Redistributable is missing or a restart is pending.
Restart the computer and run the installer again; if it persists install it by hand
from https://aka.ms/vc14/vc_redist.x64.exe.

MODEL WEIGHTS DO NOT DOWNLOAD
---------------------------------------------------------------------------------
Weights are downloaded on the first calculation (MACE: ~/.cache/mace). On a
corporate network set the HTTPS_PROXY / HTTP_PROXY environment variables. If you
are offline, download the file on another computer and pick it with "My own model".

MatterSim WAS NOT INSTALLED
---------------------------------------------------------------------------------
Windows needs Microsoft C++ Build Tools, Linux gcc/g++ and python3-dev, macOS the
Xcode Command Line Tools (xcode-select --install). Other models are unaffected.

THE PROJECT STARTS EMPTY, NO SAMPLE RESULTS
---------------------------------------------------------------------------------
This is intended: by default the program shows no sample (made-up) data. To see the
sample data start the program with the environment variable MLIP_DEMO_DATA=1
(Windows: set MLIP_DEMO_DATA=1; Linux/macOS: export MLIP_DEMO_DATA=1).

A CALCULATION SHOWS "No" OR "Caution"
---------------------------------------------------------------------------------
The calculation does not fit the selected model and structure type (e.g. EOS for a
molecule). Clicking it writes the reason in the "Calculation info" box; the
Compatibility table (Calculation menu) shows all combinations.

AN ASL-LICENSED MODEL ASKS FOR CONFIRMATION
---------------------------------------------------------------------------------
Models such as MACE-OMAT, MATPES, OFF23, POLAR are open for academic,
non-commercial use only. Your acceptance is stored in
~/.mlip_studio/accepted_licenses.json. For commercial use pick MIT / Apache / BSD
licensed models.

CALCULATIONS ARE VERY SLOW
---------------------------------------------------------------------------------
The default is CPU. Atom count, MD steps and model size (small < medium < large)
set the time. Try a small cell and the "small" model first. For GPU use a CUDA
build of PyTorch must be installed in the model environment (advanced).

ZOOM DOES NOT WORK IN THE 3D VIEW (Linux)
---------------------------------------------------------------------------------
From version 1.4.0 the mouse wheel is supported on Linux too. If you have an older
version, use Help > Check for Updates.

VOICE COMMANDS DO NOT WORK
---------------------------------------------------------------------------------
* Tools > Voice Commands: is the engine "Off"? Is the model downloaded ("Model
  ready")?
* Speak with "Try": if nothing appears, no sound arrives. Check the default
  microphone in Windows Sound settings > Input and the permission in Privacy >
  Microphone.
* If it says the engine's packages are not installed, run Install.bat again. The setup wizard
  version (setup .exe) has no voice commands.
* If it mishears: choose Whisper (base or small) instead of Vosk, say the command
  short and whole, and use the words in the command list. The model follows the
  interface language: with an English interface, say the commands in English.
* A detailed check: in the program folder run, with the interface environment's
  Python,
    python -m core.voice.check
  It lists the installed packages, the microphone, the loudness, and what every
  downloaded model hears in the same recording.

THE PROGRAM CLOSED DURING A CALCULATION
---------------------------------------------------------------------------------
At the next start an "unfinished jobs" window appears: "Resume now" keeps the
finished steps, a relaxation goes on from its last save point. If you closed that
window: right-click the job in the Jobs panel > "Resume where it stopped".

I WILL WORK WHERE THERE IS NO INTERNET
---------------------------------------------------------------------------------
Beforehand, download the models you will use in Calculation > Model Weights (Offline
Use) and test them with "Do the selected run offline?". A voice model also works offline
once downloaded.

WINDOWS DO NOT FIT ON A LAPTOP
---------------------------------------------------------------------------------
When the window is shorter than 700 pixels the Jobs panel folds by itself (▾ in
the Job Monitor opens it). Child windows open in the work area; "Enlarge" makes
one fill that area and View > Arrange Windows > Cascade arranges them all. A Windows scaling of
125 % leaves more room than 150 %.

WHERE ARE SETTINGS AND FILES?
---------------------------------------------------------------------------------
Language & settings: ~/.mlip_studio/settings.json  (Windows: C:\\Users\\<name>\\.mlip_studio)
Licence acceptance : ~/.mlip_studio/accepted_licenses.json
Python environments: Windows %LOCALAPPDATA%\\MLIPStudioNext\\envs ; Linux/macOS
                     ~/.local/share/mlip_studio_next/envs  (change with MLIP_STUDIO_ENVS)
Projects           : <program folder>\\projects ; in the setup-wizard build
                     ~/MLIP Studio Next/projects
Install log        : install_log.txt

REPORTING A PROBLEM
---------------------------------------------------------------------------------
Attach the output of the "Copy system info" button on the Help > About tab and the
install_log.txt file to a message at
https://github.com/atis1672/mlip_studio_next/issues.
""",
}
