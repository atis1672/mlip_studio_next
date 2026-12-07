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
hesaplanır ve bir denkleme uydurulur. Birch–Murnaghan (3. derece):

    E(V) = E0 + (9 V0 B0 / 16) { [(V0/V)^(2/3) − 1]³ B0' + [(V0/V)^(2/3) − 1]² [6 − 4 (V0/V)^(2/3)] }

    P = − ∂E/∂V ,        B = − V ∂P/∂V = V ∂²E/∂V² ,   B0 = B(V0),  B0' = ∂B/∂P

Çıktılar V0, E0, B0, B0'. Murnaghan ve Vinet denklemleri de seçilebilir. Gerinim
aralığı küçük tutulmalıdır; uyum, E(V)'nin minimum çevresindeki eğriliğine dayanır.

4. ELASTİK SABİTLER
---------------------------------------------------------------------------------
Doğrusal esneklik (Hooke yasası, Voigt gösterimi, i, j = 1…6):

    σ_i = Σ_j C_ij ε_j

Her gerinim bileşenine ±δ uygulanır (isteğe bağlı iyon gevşetmesiyle), gerilme
doğrusal uydurulur: C_ij = ∂σ_i/∂ε_j; matris (C + Cᵀ)/2 ile simetrikleştirilir.
Çok kristalli ortalamalar (Voigt – Reuss – Hill):

    K_V = [ (C11+C22+C33) + 2 (C12+C13+C23) ] / 9
    G_V = [ (C11+C22+C33) − (C12+C13+C23) + 3 (C44+C55+C66) ] / 15
    S = C⁻¹ ;  K_R = 1 / [ (S11+S22+S33) + 2 (S12+S13+S23) ]
    G_R = 15 / [ 4 (S11+S22+S33) − 4 (S12+S13+S23) + 3 (S44+S55+S66) ]
    K_H = (K_V + K_R)/2 ,  G_H = (G_V + G_R)/2
    E = 9 K G / (3 K + G) ,   ν = (3 K − 2 G) / [ 2 (3 K + G) ]

Mekanik kararlılık (Born ölçütü): C'nin bütün özdeğerleri pozitif olmalıdır.
Yüzey / 2B katmanda sabitler N/m birimindedir: C_2B = C_3B × h (h: vakum
ekseni boyunca hücre yüksekliği). Vakum gerilmeye katkı vermediğinden sonuç vakum
kalınlığına bağlı değildir. İzdüşüm Young modülü Y_x = (C11 C22 − C12²) / C22,
Poisson oranı ν_xy = C12 / C22; kararlılık: C11 > 0, C66 > 0, C11 C22 > C12².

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

D, MSD eğrisinin doğrusal bölgesinde (uyum aralığı) uydurulur. 1 Å²/ps =
10⁻⁴ cm²/s. Katılarda D ≈ 0 olduğundan sonuç gürültüdür; kısa yörünge ve küçük
hücre sonuçları yanıltabilir.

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

Bant yapısı ω_s(q) örgünün bant yolu boyunca, DOS g(ω) = Σ δ(ω − ω_qs) q-ağı
üzerinde hesaplanır. Isıl özellikler (x = ħω/k_BT):

    F_vib = ½ Σ ħω + k_BT Σ ln(1 − e^{−x}),   S = k_B Σ [ x/(e^x − 1) − ln(1 − e^{−x}) ]
    C_v = k_B Σ x² e^x / (e^x − 1)²

Dinamik kararlılık: bütün q'larda ω² ≥ 0. Γ'da üç akustik mod ≈ 0 olmalıdır. Sanal
modlar gerçek kararsızlığı ya da yetersiz süper hücre / gevşetmeyi gösterir.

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

14. İYİ UYGULAMA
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

Outputs are V0, E0, B0, B0'. Murnaghan and Vinet equations can be chosen too. Keep
the strain range small; the fit rests on the curvature of E(V) around the minimum.

4. ELASTIC CONSTANTS
---------------------------------------------------------------------------------
Linear elasticity (Hooke's law, Voigt notation, i, j = 1…6):

    σ_i = Σ_j C_ij ε_j

Each strain component is applied as ±δ (optionally with ion relaxation) and the
stress is fitted linearly: C_ij = ∂σ_i/∂ε_j; the matrix is symmetrised with
(C + Cᵀ)/2. Polycrystalline averages (Voigt – Reuss – Hill):

    K_V = [ (C11+C22+C33) + 2 (C12+C13+C23) ] / 9
    G_V = [ (C11+C22+C33) − (C12+C13+C23) + 3 (C44+C55+C66) ] / 15
    S = C⁻¹ ;  K_R = 1 / [ (S11+S22+S33) + 2 (S12+S13+S23) ]
    G_R = 15 / [ 4 (S11+S22+S33) − 4 (S12+S13+S23) + 3 (S44+S55+S66) ]
    K_H = (K_V + K_R)/2 ,  G_H = (G_V + G_R)/2
    E = 9 K G / (3 K + G) ,   ν = (3 K − 2 G) / [ 2 (3 K + G) ]

Mechanical stability (Born criterion): all eigenvalues of C must be positive.
For a surface / 2D layer the constants are in N/m: C_2D = C_3D × h (h: cell height
along the vacuum axis). Vacuum carries no stress, so the result does not depend on
the vacuum thickness. In-plane Young modulus Y_x = (C11 C22 − C12²) / C22,
Poisson ratio ν_xy = C12 / C22; stability: C11 > 0, C66 > 0, C11 C22 > C12².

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

The band structure ω_s(q) is computed along the lattice band path, the DOS
g(ω) = Σ δ(ω − ω_qs) on a q-mesh. Thermal properties (x = ħω/k_BT):

    F_vib = ½ Σ ħω + k_BT Σ ln(1 − e^{−x}),   S = k_B Σ [ x/(e^x − 1) − ln(1 − e^{−x}) ]
    C_v = k_B Σ x² e^x / (e^x − 1)²

Dynamical stability: ω² ≥ 0 at all q. The three acoustic modes at Γ should be ≈ 0.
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

14. GOOD PRACTICE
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
* Windows (kurulum sihirbazı): Başlat menüsü > MLIP Studio Next. Açılmazsa
  "MLIP Studio Next (konsol)" kısayoluyla açıp hata iletisini okuyun.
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
Bu beklenen davranıştır: program varsayılan olarak örnek (uydurma) veri
göstermez. Örnek verileri görmek için programı MLIP_DEMO_DATA=1 ortam değişkeniyle
başlatın (Windows: set MLIP_DEMO_DATA=1; Linux/macOS: export MLIP_DEMO_DATA=1).

HESAP "Yok" VEYA "Dikkat" GÖSTERİYOR
---------------------------------------------------------------------------------
Hesap, seçili model ve yapı türüne uymuyor (ör. molekülde EOS). Hesabı tıklayınca
"Hesap bilgisi" kutusu nedenini yazar; Uyumluluk tablosu (Araçlar menüsü) tüm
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
sürümdeyseniz Help > Güncellemeleri denetle.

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
Help > Hakkında sekmesindeki "Sistem bilgisini kopyala" düğmesinin çıktısını ve
install_log.txt dosyasını https://github.com/atis1672/mlip_studio_next/issues
adresindeki iletiye ekleyin.
""",
    "en": """=================================================================================
 FREQUENTLY ASKED QUESTIONS AND TROUBLESHOOTING
=================================================================================
THE PROGRAM DOES NOT START
---------------------------------------------------------------------------------
* Windows (setup wizard): Start menu > MLIP Studio Next. If it does not open, start
  "MLIP Studio Next (console)" and read the error message.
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
Compatibility table (Tools menu) shows all combinations.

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
