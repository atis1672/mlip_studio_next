"""Texts of the Optics & Laser Lab window, Turkish and English."""
from __future__ import annotations

from lab_common.texts import COMMON

T = {
    **COMMON,
    "title": ("Optik ve Lazer Laboratuvarı", "Optics & Laser Lab"),
    "cmd_hint": ("örnek: çift yarık başlat · 532 nm · KTP", "example: double slit start · 532 nm · KTP"),
    "beam": ("Işın", "Beam"), "polar": ("Polarizasyon", "Polarisation"), "waves": ("Kırınım ve girişim", "Diffraction"), "film": ("İnce film", "Thin film"), "laser": ("Lazer", "Laser"), "shg": ("İkinci harmonik", "Second harmonic"),
    "beam_d": ("Gauss demeti ve rezonatörler.", "Gaussian beams and resonators."), "polar_d": ("Polarize ışık ve elektro-optik aygıtlar.", "Polarised light and electro-optic devices."),
    "waves_d": ("Kırınım ve girişim.", "Diffraction and interference."), "film_d": ("Kaplamalar ve aynalar.", "Coatings and mirrors."), "laser_d": ("Lazerin zaman içindeki davranışı.", "How a laser behaves in time."), "shg_d": ("Yarı dalga boyunda ışık.", "Light at half the wavelength."),
    "out_range": ("{m}: {l:.4g} nm, verinin aralığı dışında ({a:.4g} … {b:.4g} nm).", "{m}: {l:.4g} nm is outside of its data ({a:.4g} … {b:.4g} nm)."),
    # forms
    "kind": ("Deney", "Experiment"), "lam": ("Dalga boyu (nm)", "Wavelength (nm)"), "example": ("Örnek", "Example"), "system": ("Elemanlar (mm)", "Elements (mm)"), "w0": ("Bel yarıçapı w₀ (mm)", "Waist radius w₀ (mm)"),
    "m2": ("Demet niteliği M²", "Beam quality M²"), "power": ("Güç (W)", "Power (W)"), "at": ("Baktığım yer z (mm)", "Look at z (mm)"), "cav_len": ("Ayna aralığı (mm)", "Mirror distance (mm)"),
    "radii": ("Ayna R₁, R₂ (mm; 0: düz)", "Mirrors R₁, R₂ (mm; 0: flat)"), "order": ("Enine mod", "Transverse mode"),
    "light": ("Gelen ışık ψ, χ (°)", "Incoming light ψ, χ (°)"), "delta": ("Faz farkı δ (°)", "Retardance δ (°)"), "axis": ("Hızlı eksen (°)", "Fast axis (°)"), "crystal": ("Kristal", "Crystal"), "ratio": ("Boy / elektrot aralığı", "Length / electrode gap"),
    "volts": ("Gerilim (V)", "Voltage (V)"), "kerr": ("Kerr sabiti (10⁻¹² m/V²)", "Kerr constant (10⁻¹² m/V²)"), "cell": ("Hücre: boy, aralık (mm)", "Cell: length, gap (mm)"), "field_t": ("Manyetik alan (T)", "Magnetic field (T)"),
    "len_mm": ("Kristal boyu (mm)", "Crystal length (mm)"), "analyser": ("Analizör açısı (°)", "Analyser angle (°)"), "look": ("Görünüm", "View"), "v_wave": ("dalga", "wave"), "v_sphere": ("Poincaré küresi", "Poincaré sphere"),
    "bias": ("Ön faz (°)", "Bias phase (°)"), "split": ("Birinci kola giden (%)", "Into the first arm (%)"), "drive": ("Sürüş", "Drive"), "d_both": ("iki kol", "both arms"), "d_one": ("tek kol", "one arm"), "depth": ("Faz kipleme derinliği (rad)", "Phase modulation (rad)"),
    "n12": ("Kırılma indisi n₁, n₂", "Index n₁, n₂"), "incidence": ("Geliş açısı (°)", "Angle of incidence (°)"),
    "size_mm": ("Açıklık boyu (mm)", "Opening size (mm)"), "size_g": ("Demet yarıçapı w (mm)", "Beam radius w (mm)"), "gap_s": ("Yarık aralığı (mm)", "Slit distance (mm)"), "count": ("Yarık sayısı", "Number of slits"),
    "place": ("Ekran", "Screen"), "near": ("belli uzaklıkta", "at a distance"), "far": ("mercek odağında", "in a lens focus"), "z_m": ("Uzaklık / odak (m)", "Distance / focus (m)"), "window": ("Hesap penceresi (mm)", "Window (mm)"),
    "path": ("Yol farkı (µm)", "Path difference (µm)"), "width_nm": ("Çizgi genişliği (nm)", "Line width (nm)"), "refl": ("Ayna yansıtması (%)", "Mirror reflectivity (%)"), "gap_fp": ("Ayna aralığı (mm)", "Mirror gap (mm)"), "index": ("Aradaki indis", "Index between"),
    "stack": ("Katmanlar (nm; q: λ₀/4, h: λ₀/2)", "Layers (nm; q: λ₀/4, h: λ₀/2)"), "around": ("Ön ortam, taban", "Front, substrate"), "lam0": ("Tasarım λ₀ (nm)", "Design λ₀ (nm)"), "range": ("Çizim aralığı (nm)", "Plot range (nm)"), "pol": ("Polarizasyon", "Polarisation"), "pol_u": ("polarize değil", "unpolarised"),
    "load_nk": ("Kendi n, k dosyam…", "My n, k file…"),
    "medium": ("Lazer ortamı", "Laser medium"), "crystal2": ("Kristal, kavite (mm)", "Crystal, cavity (mm)"), "cavity_mm": ("Kavite boyu (mm)", "Cavity length (mm)"), "spot": ("Demet yarıçapı (µm)", "Beam radius (µm)"), "loss2": ("Çıkış aynası, kayıp (%)", "Output, losses (%)"),
    "pump": ("Pompa gücü (W)", "Pump power (W)"), "hold": ("Pompalama süresi (µs)", "Pumping time (µs)"), "t0": ("Soğurucu geçirgenliği (%)", "Absorber transmission (%)"), "absorber": ("Kesit oranı, ESA (%)", "Cross section ratio, ESA (%)"),
    "modes": ("Mod sayısı", "Number of modes"), "spectrum": ("Tayf biçimi", "Spectrum"), "sh_flat": ("eşit", "flat"), "sh_gauss": ("Gauss", "Gaussian"), "lock": ("Faz kilidi (%)", "Phase lock (%)"),
    "type": ("Eşleme", "Matching"), "type1": ("tip I", "type I"), "type2": ("tip II", "type II"), "intensity": ("Şiddet (MW/cm²)", "Intensity (MW/cm²)"), "deff": ("d_eff (pm/V)", "d_eff (pm/V)"), "tilt": ("Açı sapması (mrad)", "Angle error (mrad)"),
    # experiments
    "k_path": ("Mercek dizisi", "Row of elements"), "k_cavity": ("Rezonatör", "Resonator"), "x_focus": ("tek mercek", "one lens"), "x_expander": ("demet genişletici", "beam expander"), "x_relay": ("4f düzeneği", "4f relay"), "x_plate": ("cam plaka", "glass plate"), "x_rod": ("GRIN çubuğu", "GRIN rod"),
    "k_plate": ("Dalga plakası", "Wave plate"), "k_pockels": ("Pockels hücresi", "Pockels cell"), "k_kerr": ("Kerr hücresi", "Kerr cell"), "k_faraday": ("Faraday (TGG)", "Faraday (TGG)"), "k_mzm": ("MZ kipleyici", "MZ modulator"), "k_surface": ("Yüzeyde yansıma", "Reflection"),
    "k_circle": ("Dairesel delik", "Round hole"), "k_slit": ("Tek yarık", "Single slit"), "k_double": ("Çift yarık", "Double slit"), "k_grating": ("Kırınım ağı", "Grating"), "k_square": ("Kare delik", "Square hole"), "k_gauss": ("Gauss demeti", "Gaussian beam"), "k_michelson": ("Michelson", "Michelson"), "k_fabry": ("Fabry–Pérot", "Fabry–Pérot"),
    "k_ar": ("Yansıma önleyici", "Antireflection"), "k_ar2": ("Üç katlı AR", "Three-layer AR"), "k_mirror": ("Çok katlı ayna", "Dielectric mirror"), "k_filter": ("Dar bant süzgeci", "Band-pass filter"), "k_gold": ("Altın film", "Gold film"), "k_own": ("Kendi yığınım", "My own stack"),
    "k_on": ("Açılış ve sürekli çıkış", "Switching on"), "k_active": ("Etkin Q-anahtar", "Active Q-switch"), "k_passive": ("Edilgen Q-anahtar", "Passive Q-switch"), "k_locked": ("Mod kilitleme", "Mode locking"),
    "k_BBO": ("BBO", "BBO"), "k_KTP": ("KTP", "KTP"), "k_LiNbO3": ("LiNbO₃", "LiNbO₃"), "k_KDP": ("KDP", "KDP"), "k_KD*P": ("KD*P", "KD*P"),
    "l_Nd:YAG": ("Nd:YAG", "Nd:YAG"), "l_Nd:YVO4": ("Nd:YVO₄", "Nd:YVO₄"), "l_Ti:Al2O3": ("Ti:safir", "Ti:sapphire"), "l_Ruby": ("yakut", "ruby"),
    # beam
    "p_width": ("Demet yarıçapı", "Beam radius"), "p_profile": ("Baktığım yerdeki şiddet", "Intensity where I look"), "p_gouy": ("Gouy fazı", "Gouy phase"), "p_stable": ("Kararlılık haritası", "Stability map"), "p_mode": ("Enine mod", "Transverse mode"),
    "bad_system": ("Anlaşılmayan eleman: “{s}”. Örnek: 100; f50; 200; n1.52x10; R300", "Unknown element: “{s}”. Example: 100; f50; 200; n1.52x10; R300"),
    "b_start": ("Girişte Rayleigh uzunluğu {zr}, yarım ıraksama {d:.4g} mrad", "At the entrance: Rayleigh length {zr}, half divergence {d:.4g} mrad"), "b_waist": ("Bel: z = {z:.5g} mm, w₀ = {w:.4g} µm, z_R = {r}", "Waist: z = {z:.5g} mm, w₀ = {w:.4g} µm, z_R = {r}"),
    "b_at": ("z = {z:.4g} mm: çap (1/e²) {d:.4g} mm, tepe şiddeti {i:.4g} {u}", "z = {z:.4g} mm: diameter (1/e²) {d:.4g} mm, peak intensity {i:.4g} {u}"), "b_end": ("Çıkışta çap {d:.4g} mm", "Diameter at the end {d:.4g} mm"),
    "b_note": ("Şiddet bir güvenlik sınırı değildir; lazer sınıfı hesaplanmaz.", "The intensity is no safety limit; no laser class is given."), "b_scale": ("Demet genişliği {k:.0f} kat büyütüldü", "Beam width enlarged {k:.0f} times"),
    "b_stable": ("kararlı", "stable"), "b_unstable": ("kararsız", "unstable"), "b_g": ("g₁ = {a:.4g}, g₂ = {b:.4g}, g₁g₂ = {c:.4g}", "g₁ = {a:.4g}, g₂ = {b:.4g}, g₁g₂ = {c:.4g}"), "b_no_mode": ("Kararsız: 0 ≤ g₁g₂ ≤ 1 olmalı. Aynalar demeti içeride tutamaz.", "Unstable: 0 ≤ g₁g₂ ≤ 1 is needed. The mirrors cannot hold the beam."),
    "b_mode": ("Bel w₀ = {w:.4g} µm, birinci aynadan {z:.4g} mm", "Waist w₀ = {w:.4g} µm, {z:.4g} mm from mirror 1"), "b_spots": ("Aynalarda yarıçap {a:.4g} ve {b:.4g} µm", "Radius on the mirrors {a:.4g} and {b:.4g} µm"),
    "b_fsr": ("Boyuna mod aralığı {a:.4g} MHz, enine mod aralığı {b:.4g} MHz", "Longitudinal mode spacing {a:.4g} MHz, transverse {b:.4g} MHz"), "b_round": ("Bir tur {a:.4g} ns", "One round trip {a:.4g} ns"),
    # polarisation
    "p_ellipse": ("Alanın çizdiği elips", "Ellipse of the field"), "p_analyser": ("Analizörden geçen", "Behind the analyser"), "p_stokes": ("Stokes bileşenleri", "Stokes components"), "p_mzm": ("Çıkış gücü", "Output power"), "p_phase": ("Çıkış fazı", "Output phase"), "p_side": ("Yan bantlar", "Side bands"),
    "p_fresnel": ("Yansıtma", "Reflectivity"), "p_rphase": ("Yansıyanın fazı", "Phase of the reflection"), "in": ("giren", "in"), "out": ("çıkan", "out"), "reflected": ("yansıyan", "reflected"), "order_n": ("mertebe", "order"), "inc_ax": ("geliş açısı (°)", "angle of incidence (°)"), "brewster": ("Brewster", "Brewster"),
    "o_circ": ("Çıkan: eliptiklik χ = {b:.2f}°, yönelim belirsiz", "Out: ellipticity χ = {b:.2f}°, no orientation"),
    "o_out": ("Çıkan: yönelim ψ = {a:.2f}°, eliptiklik χ = {b:.2f}°", "Out: orientation ψ = {a:.2f}°, ellipticity χ = {b:.2f}°"), "o_kind": ("Çıkan ışık {k}", "The light is {k}"), "s_linear": ("doğrusal polarize", "linearly polarised"), "s_left": ("sol dairesel", "left circular"), "s_right": ("sağ dairesel", "right circular"),
    "s_ell_left": ("sol eliptik", "left elliptic"), "s_ell_right": ("sağ eliptik", "right elliptic"), "left_": ("sol", "left"), "right_": ("sağ", "right"), "o_power": ("Analizörden geçen: %{p:.4g}", "Behind the analyser: {p:.4g} %"), "analyser_s": ("analizör", "analyser"),
    "o_verdet": ("TGG Verdet sabiti {v:.4g} rad/(T·m)", "TGG Verdet constant {v:.4g} rad/(T·m)"), "o_turn": ("Dönme {a:.4g}°; ışık geri dönerse iki katı", "Rotation {a:.4g}°; twice that for light sent back"), "o_isolator": ("Yalıtıcı için (45°) gereken boy {d:.4g} mm", "Length for an isolator (45°) {d:.4g} mm"),
    "o_vpi": ("Yarım dalga gerilimi V_π = {v:.4g} kV", "Half-wave voltage V_π = {v:.4g} kV"), "o_ret": ("Şimdiki faz farkı {d:.4g}°", "Retardance now {d:.4g}°"), "o_long": ("Boyuna hücre: V_π kristal boyuna bağlı değil", "Longitudinal cell: V_π does not depend on the length"), "o_trans": ("Enine hücre; doğal çift kırılma dengelenmiş sayılır", "Transverse cell; natural birefringence taken as compensated"),
    "o_vpi_m": ("V_π = {v:.4g} V (tepeden sıfıra)", "V_π = {v:.4g} V (maximum to zero)"), "o_mzm": ("Şimdiki geçirgenlik %{p:.4g}", "Transmission now {p:.4g} %"), "o_er": ("Sönüm oranı {d:.3g} dB", "Extinction ratio {d:.3g} dB"), "o_er_inf": ("Sönüm tam (kollar eşit)", "Complete extinction (equal arms)"),
    "o_chirp0": ("İt-çek sürüş: çıkışın fazı değişmez", "Both arms driven: the output phase stays"), "o_chirp1": ("Tek kol sürüş: çıkışın fazı da değişir (cıvıltı)", "One arm driven: the output phase changes too (chirp)"), "o_carrier": ("Faz kiplemede taşıyıcıda kalan %{p:.4g}", "Phase modulation leaves {p:.4g} % in the carrier"),
    "o_r": ("Yansıma: s %{s:.4g}, p %{p:.4g}", "Reflection: s {s:.4g} %, p {p:.4g} %"), "o_brewster": ("Brewster açısı {b:.3f}°: p yansımaz", "Brewster angle {b:.3f}°: no p reflection"), "o_total": ("Tam yansıma {c:.3f}° üzerinde", "Total reflection above {c:.3f}°"), "o_power_r": ("Gelen ışığın %{p:.4g} kadarı yansır (χ, ψ ile; ψ = 0: p)", "{p:.4g} % of this light is reflected (ψ = 0: p)"),
    # waves
    "p_screen": ("Ekranda şiddet", "Intensity on the screen"), "p_log": ("Aynısı, logaritmik", "The same, logarithmic"), "p_axis": ("Eksen üzerindeki şiddet", "Intensity on the axis"), "computed": ("hesap", "computed"), "formula": ("uzak alan formülü", "far-field formula"),
    "p_fringes": ("Çıkış A ve kontrast zarfı", "Output A and its envelope"), "p_zoom": ("İlk saçaklar", "First fringes"), "p_contrast": ("Kontrast", "Contrast"), "path_ax": ("yol farkı (µm)", "path difference (µm)"), "out_a": ("çıkış A", "output A"), "out_b": ("çıkış B", "output B"),
    "p_airy": ("Geçirgenlik tepeleri", "Transmission peaks"), "nu_ax": ("frekans kayması (GHz)", "frequency offset (GHz)"), "p_finesse": ("İncelik (finesse)", "Finesse"), "p_angle": ("Açıya göre geçirgenlik", "Transmission by angle"),
    "w_window": ("Açıklık pencereye sığmıyor: {w:.4g} mm. Pencereyi büyütün.", "The opening does not fit: {w:.4g} mm. Use a larger window."), "w_coarse": ("Açıklık bu ızgara için çok küçük. Pencereyi {w:.3g} mm altına indirin.", "The opening is too small for this grid. Use a window below {w:.3g} mm."),
    "w_nf": ("Fresnel sayısı {n:.3g}: {k}", "Fresnel number {n:.3g}: {k}"), "w_near": ("yakın alan", "near field"), "w_far": ("uzak alan", "far field"), "w_airy": ("İlk karanlık halka: yarıçap {r:.4g} mm (1,22 λz/D)", "First dark ring: radius {r:.4g} mm (1.22 λz/D)"),
    "w_slit": ("İlk karanlık çizgi {r:.4g} mm (λz/a)", "First dark line {r:.4g} mm (λz/a)"), "w_order": ("Saçak aralığı {r:.4g} mm (λz/d)", "Fringe distance {r:.4g} mm (λz/d)"), "w_talbot": ("Talbot uzaklığı {z:.4g} m", "Talbot distance {z:.4g} m"), "w_resolve": ("Birinci mertebede ayırma gücü {r}", "Resolving power in first order {r}"),
    "w_axis": ("Eksende I/I₀ = {i:.4g} (kapalı formül)", "On the axis I/I₀ = {i:.4g} (closed formula)"), "w_method": ("Yöntem: {m}", "Method: {m}"), "m_spectrum": ("açısal spektrum", "angular spectrum"), "m_transform": ("tek dönüşümlü Fresnel", "single-transform Fresnel"), "m_far": ("Fraunhofer", "Fraunhofer"),
    "w_cap": ("Ekran {z:.4g} m uzakta", "Screen at {z:.4g} m"), "w_cap_far": ("Odak uzaklığı {z:.4g} m olan merceğin odağı", "Focus of a lens of {z:.4g} m"), "w_side": ("Resmin kenarı {s:.4g} mm", "Side of the picture {s:.4g} mm"),
    "w_count": ("Bu yol farkına kadar {n:.4g} saçak geçer", "{n:.4g} fringes up to this path"), "w_contrast": ("Bu yol farkında kontrast %{v:.4g}", "Contrast at this path {v:.4g} %"), "w_lc": ("Eşevrelilik uzunluğu (1/e) {l:.4g} µm", "Coherence length (1/e) {l:.4g} µm"), "w_lc_inf": ("Tek renk: kontrast hiç azalmaz", "One colour: the contrast never falls"),
    "w_fsr": ("Tepe aralığı {a:.4g} GHz ({b:.4g} nm)", "Peak distance {a:.4g} GHz ({b:.4g} nm)"), "w_fin": ("İncelik π√R/(1−R) = {f:.4g}", "Finesse π√R/(1−R) = {f:.4g}"), "w_width": ("Tepe genişliği {w:.4g} MHz", "Peak width {w:.4g} MHz"), "w_coef": ("4R/(1−R)² = {c:.4g} (incelikten ayrı bir büyüklük)", "4R/(1−R)² = {c:.4g} (not the finesse)"),
    "w_life": ("Foton ömrü {p:.4g} ns", "Photon lifetime {p:.4g} ns"), "w_power": ("Ayırma gücü {r:.3g}", "Resolving power {r:.3g}"), "w_cap_mi": ("Yol farkı {p:.4g} µm", "Path difference {p:.4g} µm"), "w_cap_vis": ("Kontrast %{v:.3g}", "Contrast {v:.3g} %"), "w_cap_fp": ("Tarama: {p:.2f} tepe aralığı", "Scan: {p:.2f} peak distances"),
    # film
    "p_spectrum": ("Tayf", "Spectrum"), "p_angles": ("λ₀'da açıya göre yansıtma", "Reflectivity by angle at λ₀"), "p_field": ("Katmanların içindeki alan (dik geliş)", "Field inside (normal incidence)"),
    "bad_stack": ("Anlaşılmayan katman: “{s}”. Örnek: MgF2 100; (TiO2 q; SiO2 q)x8", "Unknown layer: “{s}”. Example: MgF2 100; (TiO2 q; SiO2 q)x8"), "bad_material": ("“{m}” malzemesi yok. Olanlar: {k}; ya da 2.1+0.01i gibi bir sayı", "No material “{m}”. Known: {k}; or a number such as 2.1+0.01i"),
    "bad_front": ("Ön ortam ışığı soğurmamalı.", "The front medium must not absorb."), "bad_table": ("Dosya okunamadı: {e}", "The file could not be read: {e}"), "loaded": ("{n} yüklendi: {a:.4g}–{b:.4g} nm, {k} satır", "{n} loaded: {a:.4g}–{b:.4g} nm, {k} rows"),
    "loaded_d": ("{n} yüklendi: {a:.4g}–{b:.4g} nm, {k} satır.\n\nKatman satırında bu adı kullanın, örneğin:\n{n} 50; SiO2 q", "{n} loaded: {a:.4g}–{b:.4g} nm, {k} rows.\n\nUse this name in the list of layers, for example:\n{n} 50; SiO2 q"),
    "f_now": ("{l:.4g} nm: R %{r:.4g}, T %{t:.4g}, A %{a:.3g}", "{l:.4g} nm: R {r:.4g} %, T {t:.4g} %, A {a:.3g} %"), "f_bare": ("Kaplamasız taban: R %{r:.4g}", "Bare substrate: R {r:.4g} %"), "f_layers": ("{n} katman, toplam {d:.4g} nm", "{n} layers, {d:.4g} nm in total"), "f_least": ("En az yansıma %{r:.3g}, {l:.4g} nm", "Least reflection {r:.3g} % at {l:.4g} nm"),
    "f_band": ("R > %99: {a:.4g}–{b:.4g} nm", "R > 99 %: {a:.4g}–{b:.4g} nm"), "f_part": ("{i}. katman ({m}) %{a:.3g} soğurur", "Layer {i} ({m}) absorbs {a:.3g} %"), "f_cap": ("λ₀'da yansıyan %{r:.3g}, geçen %{t:.3g}", "At λ₀ reflected {r:.3g} %, transmitted {t:.3g} %"),
    # laser
    "p_power": ("Çıkış gücü", "Output power"), "p_inversion": ("Terslenme", "Inversion"), "over_th": ("eşiğin katı", "times threshold"), "p_out": ("Çıkış – pompa eğrisi", "Output against pump"), "pump_ax": ("pompa (W)", "pump (W)"), "p_photons": ("Kavitedeki foton sayısı", "Photons in the cavity"),
    "out_mirror": ("çıkış aynası", "output mirror"), "switch_s": ("Q-anahtar", "Q-switch"), "absorber_s": ("soğurucu", "absorber"), "l_th": ("Eşik pompa gücü {p}; şimdiki pompa eşiğin {r:.3g} katı", "Threshold pump {p}; now {r:.3g} times threshold"), "l_life": ("Kavitede foton ömrü {a}, bir tur {b}", "Photon lifetime {a}, round trip {b}"),
    "l_out": ("Sürekli çıkış {p}, eğim verimi %{s:.3g}", "Steady output {p}, slope efficiency {s:.3g} %"), "l_relax": ("Gevşeme salınımı {f}", "Relaxation oscillation {f}"), "l_best": ("En çok çıkış veren ayna: %{t:.3g} geçiren ({p})", "Best output mirror: {t:.3g} % ({p})"), "l_spike": ("Açılıştaki en yüksek güç {p}", "Highest power at the start {p}"),
    "l_low": ("Terslenme eşiğin {r:.3g} katı: darbe oluşmaz. Pompayı ya da süreyi artırın.", "Inversion {r:.3g} times threshold: no pulse. Pump more or longer."), "l_need": ("Soğurucu için eşiğin {r:.3g} katı pompa gerekir: {p}", "The absorber needs {r:.3g} times the threshold: {p}"),
    "l_pulse": ("Darbe {e}, süre {w}, tepe {p}", "Pulse {e}, width {w}, peak {p}"), "l_used": ("Terslenme {a:.3g} → {b:.3g}: %{c:.3g} kullanıldı", "Inversion {a:.3g} → {b:.3g}: {c:.3g} % used"), "l_rate": ("Yineleme {f}, ortalama güç {p}", "Repetition {f}, mean power {p}"), "l_cap": ("t = {t}   güç {p}   terslenme {n:.3g}", "t = {t}   power {p}   inversion {n:.3g}"),
    "p_train": ("Darbe dizisi", "Pulse train"), "trips": ("tur", "round trips"), "per_mode": ("mod başına", "per mode"), "p_one": ("Tek darbe", "One pulse"), "p_modes": ("Modların gücü", "Power of the modes"), "mode_n": ("mod", "mode"),
    "k_period": ("Darbe aralığı {t} (mod aralığı {f})", "Time between pulses {t} (mode spacing {f})"), "k_width": ("Darbe süresi {w}", "Pulse width {w}"), "k_none": ("Fazlar kilitli değil: düzenli darbe yok", "Phases not locked: no clean pulse"), "k_peak": ("Tepe, ortalama gücün {p:.3g} katı", "Peak {p:.3g} times the mean power"),
    "k_limit": ("Bu ortamın bandına {m} mod sığar; en kısa darbe {t} (Gauss) ya da {s} (sech²)", "{m} modes fit into this medium; shortest pulse {t} (Gaussian) or {s} (sech²)"), "k_cap": ("Kavitedeki ışık: modların toplamı", "Light in the cavity: the sum of the modes"),
    # second harmonic
    "p_convert": ("İkinci harmoniğe dönen güç", "Power in the second harmonic"), "p_tune": ("Açı sapmasına göre verim (küçük sinyal)", "Efficiency by angle error (small signal)"), "p_index": ("Kırılma indisleri", "Refractive indices"), "matched": ("tam eşleme", "matched"), "now": ("şimdi", "now"),
    "s_angle": ("Eşleme açısı θ = {a:.2f}°, φ = {b:.2f}°", "Matching angle θ = {a:.2f}°, φ = {b:.2f}°"), "s_eff": ("Kristal sonunda dönüşüm %{e:.4g}", "Conversion at the end {e:.4g} %"), "s_dk": ("Δk = {d:.3g} 1/cm, eşevre uzunluğu {l:.4g} µm", "Δk = {d:.3g} 1/cm, coherence length {l:.4g} µm"), "s_dk0": ("Δk = 0 (tam eşleme)", "Δk = 0 (matched)"),
    "s_acc": ("Açı toleransı (tam genişlik) {a:.3g} mrad", "Angular acceptance (full width) {a:.3g} mrad"), "s_walk": ("Harmonik ışını {w:.3g} mrad kayar: kristal sonunda {d:.3g} µm", "The harmonic walks off by {w:.3g} mrad: {d:.3g} µm at the end"), "s_walk0": ("Bu kesimde θ yönünde kayma yok", "No walk-off in the θ direction for this cut"), "s_n": ("n(ω) hızlı {a:.4f}, yavaş {b:.4f}; n(2ω) hızlı {c:.4f}", "n(ω) fast {a:.4f}, slow {b:.4f}; n(2ω) fast {c:.4f}"),
    "s_plane": ("Düzlem dalga hesabı: odaklama ve ısınma yok.", "Plane waves: no focusing, no heating."), "s_none": ("{c}: {l:.5g} nm için bu tipte faz eşleme yok", "{c}: no phase matching of this type at {l:.5g} nm"), "s_none2": ("Başka bir dalga boyu, tip ya da kristal deneyin.", "Try another wavelength, type or crystal."), "s_cap": ("Dönüşüm %{e:.3g}", "Conversion {e:.3g} %"),
}

HELP = ("""KOMUTLAR (yazın ya da 🎤 / Ctrl+Boşluk ile söyleyin)

  çift yarık başlat            532 nm            uzaklık 2 m
  rezonatör                    mercek            Pockels 3 kV
  Brewster                     ayna              altın film
  Q anahtar başlat             mod kilitleme     KTP başlat
  durdur, tekrar, yavaş, hızlı, yakınlaş, uzaklaş, sola dön, sağa dön, sığdır
  resim kaydet, animasyon kaydet, veri kaydet

FARE: sol tuş döndürür, sağ tuş kaydırır, tekerlek yakınlaştırır, çift tık sığdırır.

YAZIMLAR
• Elemanlar (Işın sekmesi, mm): 100 boşluk, f50 mercek, R300 ayna, n1.52x10 cam plaka, g1.6x0.05x60 GRIN çubuğu.
• Katmanlar (İnce film): “TiO2 60; SiO2 94” nm; q çeyrek dalga, h yarım dalga; “(TiO2 q; SiO2 q)x8” sekiz kez.
  Malzeme: BK7, SiO2, MgF2, Al2O3, TiO2, Ag, Au, kristaller; ya da 2.1 veya 2.1+0.01i gibi bir sayı.
• Kendi verim: CSV ya da metin; dalga boyu (nm ya da µm) ya da enerji (eV), sonra n ve k. Başlıkta eps1, eps2 yazıyorsa
  dielektrik fonksiyonu sayılır. Kırılma indisi MLIP'ten çıkmaz; ölçümden ya da DFT'den gelir.

NE GERÇEK, NE YALINLAŞTIRILMIŞ?
• Işın: eksene yakın ışınlar (ABCD); mercek kusurları yoktur.
• Polarizasyon: Jones ve Mueller matrisleri kesindir; aygıtlarda alan düzgün sayılır.
• Kırınım: skaler dalga; açıklık dalga boyundan çok büyük olmalı.
• İnce film: düz ve düzgün katmanlar için kesin; pürüz ve tabanın arka yüzü yoktur.
• Lazer: noktasal oran denklemleri; ısınma ve uzaysal delik yanması yoktur.
• İkinci harmonik: düzlem dalgalar; odaklama ve ısınma yoktur.
• 3B Maxwell çözümü ve lazer güvenlik sınıfı yoktur. Gözlük ya da güvenli uzaklık için bu programı kullanmayın.
""", """COMMANDS (type them, or say them with 🎤 / Ctrl+Space)

  double slit start            532 nm            distance 2 m
  resonator                    lens              Pockels 3 kV
  Brewster                     mirror            gold film
  Q switch start               mode locking      KTP start
  stop, replay, slower, faster, zoom in, zoom out, turn left, turn right, fit
  save picture, save animation, save data

MOUSE: left button turns, right button moves, wheel zooms, double click fits.

HOW TO WRITE
• Elements (Beam tab, mm): 100 space, f50 lens, R300 mirror, n1.52x10 glass plate, g1.6x0.05x60 GRIN rod.
• Layers (Thin film): “TiO2 60; SiO2 94” in nm; q quarter wave, h half wave; “(TiO2 q; SiO2 q)x8” eight times.
  Materials: BK7, SiO2, MgF2, Al2O3, TiO2, Ag, Au, the crystals; or a number such as 2.1 or 2.1+0.01i.
• My own data: CSV or text; wavelength (nm or µm) or energy (eV), then n and k. With eps1, eps2 in the heading it is
  read as the dielectric function. An MLIP gives no refractive index; it comes from a measurement or from DFT.

WHAT IS REAL AND WHAT IS SIMPLIFIED?
• Beam: rays close to the axis (ABCD); no lens errors.
• Polarisation: Jones and Mueller matrices are exact; the field in a device is taken as uniform.
• Diffraction: scalar waves; the opening must be much larger than the wavelength.
• Thin film: exact for flat uniform layers; no roughness, no back side of the substrate.
• Laser: rate equations without space; no heating, no spatial hole burning.
• Second harmonic: plane waves; no focusing, no heating.
• No 3D Maxwell solver and no laser safety class. Do not use this program to choose goggles or a safe distance.
""")


def text(lang: str, key: str, **kw) -> str:
    s = T[key][0 if lang == "tr" else 1]
    return s.format(**kw) if kw else s
