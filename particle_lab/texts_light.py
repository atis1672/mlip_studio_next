"""Texts of the light sources page, Turkish and English."""
from __future__ import annotations

T = {
    "light": ("Işık kaynakları", "Light sources"), "light_d": ("Elektronlardan ışık: dipolden lazere.", "Light from electrons: from dipole to laser."),
    "kind": ("Kaynak", "Source"), "k_bend": ("Dipol mıknatıs (1. ve 2. nesil)", "Bending magnet (1st and 2nd gen.)"), "k_undulator": ("Ondülatör (3. nesil)", "Undulator (3rd generation)"), "k_mba": ("MBA halkası (4. nesil)", "MBA ring (4th generation)"),
    "k_fel": ("Serbest elektron lazeri (4. nesil)", "Free-electron laser (4th generation)"), "k_plasma": ("Plazma hızlandırıcı (sonrası)", "Plasma accelerator (what follows)"),
    "e_gev": ("Elektron (GeV)", "Electrons (GeV)"), "b_t": ("Dipol alanı (T)", "Dipole field (T)"), "ma": ("Akım (mA)", "Current (mA)"), "kev": ("Foton enerjisi (keV)", "Photon energy (keV)"),
    "und2": ("Periyot (mm), K", "Period (mm), K"), "per2": ("Adet, harmonik", "Number, harmonic"), "emit2": ("Emitans x, y (pm)", "Emittance x, y (pm)"), "betas": ("β x, y (m)", "β x, y (m)"), "spread": ("Enerji yayılımı (%)", "Energy spread (%)"),
    "mba2": ("Akromat, dipol", "Achromats, dipoles"), "ucell": ("Hücre, dipol (m)", "Cell, dipole (m)"), "tunes": ("Faz/2π: x, y", "Phase/2π: x, y"), "circ": ("Çevre (m)", "Circumference (m)"), "ph2": ("Foton keV, ε_y pm", "Photon keV, ε_y pm"),
    "ka": ("Tepe akımı (kA)", "Peak current (kA)"), "emit_n": ("Norm. emitans (µm)", "Norm. emittance (µm)"), "beta": ("β (m)", "β (m)"),
    "density": ("Yoğunluk (10¹⁸/cm³)", "Density (10¹⁸/cm³)"), "laser2": ("Lazer a₀, λ (nm)", "Laser a₀, λ (nm)"), "pulse": ("Darbe süresi (fs)", "Pulse length (fs)"), "inject": ("Giren elektron (MeV)", "Electron put in (MeV)"),
    # graphs
    "p_flux": ("Foton/(s·mrad·%0,1)", "Photons/(s·mrad·0.1 %)"), "p_vert": ("Düşey açıya göre", "By vertical angle"), "in_plane": ("yatay polarize", "in the plane"), "across": ("düşey polarize", "across it"), "p_pulse": ("Gözlemcinin gördüğü darbe", "Pulse seen by the observer"),
    "p_axis": ("Eksende tayf", "Spectrum on the axis"), "p_brill": ("Parlaklık (K azaldıkça)", "Brilliance (K going down)"), "p_div": ("Açısal dağılım", "Angular distribution"), "one_e": ("tek elektron", "one electron"),
    "p_cell": ("Birim hücrede β ve D", "β and D in a unit cell"), "p_scale": ("Emitans / E²", "Emittance / E²"), "dip_ax": ("halkadaki dipol sayısı", "dipoles in the ring"), "tme": ("en küçük (TME)", "minimum (TME)"), "dba": ("en küçük (DBA)", "minimum (DBA)"),
    "rings": ("gerçek halkalar", "real rings"), "this": ("bu halka", "this ring"), "p_coh": ("Eşevreli pay", "Coherent part"),
    "p_grow": ("Işığın gücü", "Power of the light"), "p_bunch": ("Mikro demetlenme", "Bunching"), "p_phase2": ("Faz uzayı", "Phase space"), "ph_ax": ("faz (rad)", "phase (rad)"),
    "p_wake": ("Lazerin arkasındaki dalga", "Wake of the laser"), "p_force": ("Elektrona etkiyen kuvvet", "Force on an electron"), "p_energy": ("Elektronun enerjisi", "Energy of the electron"),
    # legend
    "l_el": ("elektronlar", "electrons"), "l_light": ("ışık", "light"), "l_dip": ("dipoller", "dipoles"), "l_gain": ("enerji kazanan", "gains energy"), "l_lose": ("ışığa enerji veren", "gives energy to the light"), "l_field": ("ışığın alanı", "field of the light"),
    "l_plasma": ("plazma elektronları", "plasma electrons"), "l_laser": ("lazer darbesi", "laser pulse"), "l_one": ("hızlanan elektron", "the electron"),
    # bending magnet
    "ls_ec": ("Kritik foton enerjisi {e:.4g} keV", "Critical photon energy {e:.4g} keV"), "ls_radius": ("Eğrilik yarıçapı {r:.4g} m, γ = {g:.5g}", "Bending radius {r:.4g} m, γ = {g:.5g}"), "ls_flux": ("{w:.4g} keV'de {f} foton/(s·mrad·%0,1)", "At {w:.4g} keV {f} photons/(s·mrad·0.1 %)"),
    "ls_open": ("Düşey açılma {a:.3g} mrad (1/γ = {b:.3g} mrad)", "Vertical opening {a:.3g} mrad (1/γ = {b:.3g} mrad)"), "ls_loss": ("Bütün dipoller böyleyse: tur başına kayıp {u:.4g} MeV, güç {p:.4g} kW", "With all dipoles like this: loss {u:.4g} MeV per turn, power {p:.4g} kW"),
    "ls_bend_note": ("Elektronlar dönerken teğet boyunca, far gibi dar bir koniye ışır.", "Turning electrons shine along the tangent, in a narrow cone like a headlamp."), "ls_dark": ("Bu enerjide ışık yok denecek kadar az (kritik enerji {e:.3g} keV).", "Practically no light at this energy (critical energy {e:.3g} keV)."),
    "ls_cap_bend": ("Dipolde dönen demet: ışık teğet boyunca gider", "A beam turning in a dipole: the light leaves along the tangent"),
    # undulator
    "ls_odd": ("Harmonik tek sayı olmalı: eksende çift harmonik yoktur.", "The harmonic must be odd: even ones are absent on the axis."), "ls_e1": ("Temel çizgi {e:.4g} keV; {h}. harmonik {k:.4g} keV ({l:.3g} nm)", "Fundamental {e:.4g} keV; harmonic {h}: {k:.4g} keV ({l:.3g} nm)"),
    "ls_field": ("Alan {b:.3g} T", "Field {b:.3g} T"), "ls_gap": ("; mıknatıs aralığı yaklaşık {g:.3g} mm", "; magnet gap about {g:.3g} mm"), "ls_cone": ("Merkezi konide {f} foton/(s·%0,1); çizgi genişliği %{w:.2g}", "Central cone {f} photons/(s·0.1 %); line width {w:.2g} %"),
    "ls_bril": ("Parlaklık {b} foton/(s·mm²·mrad²·%0,1)", "Brilliance {b} photons/(s·mm²·mrad²·0.1 %)"), "ls_size": ("Kaynak {a:.3g} × {b:.3g} µm, açılma {c:.3g} × {d:.3g} µrad", "Source {a:.3g} × {b:.3g} µm, divergence {c:.3g} × {d:.3g} µrad"), "ls_coh": ("Eşevreli pay %{c:.3g}", "Coherent part {c:.3g} %"),
    "ls_pow": ("Işıma gücü {p:.3g} kW ({l:.3g} m)", "Radiated power {p:.3g} kW ({l:.3g} m)"), "ls_wig": ("K büyük: harmonikler birbirine karışır, düzenek zikzak (wiggler) gibi ışır.", "Large K: the harmonics merge, the device shines like a wiggler."),
    "ls_und_note": ("Uzak alan, kusursuz mıknatıslar, düzlemsel ondülatör.", "Far field, perfect magnets, planar undulator."), "ls_cap_und": ("Her periyotta ışık elektronlardan bir dalga boyu öne geçer", "In every period the light gains one wavelength on the electrons"), "ls_cap_und2": ("geçilen periyot: {n}", "periods passed: {n}"),
    # ring
    "ls_room": ("Dipol bu hücreye sığmıyor (en çok {d:.3g} m).", "The dipole does not fit into this cell (at most {d:.3g} m)."), "ls_circ": ("Çevre en az {c:.4g} m olmalı.", "The circumference must be at least {c:.4g} m."), "ls_unstable": ("Bu faz ilerlemeleri bu hücreyle elde edilemiyor.", "This cell cannot give these phase advances."),
    "ls_emit": ("Hesaplanan yatay emitans {e:.4g} pm·rad", "Calculated horizontal emittance {e:.4g} pm·rad"), "ls_known": ("{n} için yayımlanan değer {e:g} pm·rad", "Published value for {n}: {e:g} pm·rad"), "ls_tme": ("Bu dipol açısının kuramsal alt sınırı {e:.3g} pm (hesaplanan {k:.2g} katı)", "Theoretical minimum for this dipole angle {e:.3g} pm (calculated: {k:.2g} times)"),
    "ls_limit": ("{w:g} keV ışığın kırınım sınırı λ/4π = {l:.3g} pm", "Diffraction limit at {w:g} keV: λ/4π = {l:.3g} pm"), "ls_part": ("Eşevreli pay %{c:.3g}", "Coherent part {c:.3g} %"), "ls_grad": ("Dipol {b:.3g} T, gradyan {g:.3g} T/m; kuadrupol {q:.3g} T/m", "Dipole {b:.3g} T, gradient {g:.3g} T/m; quadrupole {q:.3g} T/m"),
    "ls_ring": ("Jx {j:.3g}, tur kaybı {u:.4g} keV, enerji yayılımı %{s:.2g}, momentum sıkışması {a}", "Jx {j:.3g}, loss {u:.4g} keV per turn, energy spread {s:.2g} %, momentum compaction {a}"),
    "ls_mba_note": ("Birim hücre tam, akromatın iki ucu ideal sayılır; gerçek halkada emitans biraz büyüktür. Hibrit örgüler (ESRF-EBS, APS-U) bu hücreyle kurulamaz; grafikte yayımlanan değerleriyle durur.",
                    "The unit cell is exact, the ends of the achromat ideal; a real ring has a somewhat larger emittance. Hybrid lattices (ESRF-EBS, APS-U) cannot be built from this cell; the graph shows their published values."),
    "ls_cap_mba": ("{n} dipol: açı küçüldükçe emitans küpüyle azalır", "{n} dipoles: the emittance falls with the cube of their angle"),
    # laser
    "ls_nogain": ("Bu demetle kazanç yok: emitansı ya da enerji yayılımını küçültün, akımı artırın.", "No gain with this beam: smaller emittance or energy spread, or more current."), "ls_lam": ("Işık {l:.4g} Å ({e:.4g} keV)", "Light {l:.4g} Å ({e:.4g} keV)"),
    "ls_rho": ("Pierce parametresi ρ = {r:.3g}; tek boyutta kazanç uzunluğu {a:.3g} m", "Pierce parameter ρ = {r:.3g}; gain length in one dimension {a:.3g} m"), "ls_gain": ("Üç boyutta kazanç uzunluğu {g:.3g} m ({k:.3g} katı)", "Gain length in three dimensions {g:.3g} m ({k:.3g} times)"),
    "ls_sat": ("Doyum: {p:.3g} GW, {z:.3g} m ondülatör (Ming Xie)", "Saturation: {p:.3g} GW after {z:.3g} m of undulator (Ming Xie)"), "ls_sim": ("Denklemlerin çözümünde ilk doruk {z:.3g} m'de", "First maximum in the solution of the equations: {z:.3g} m"), "ls_start": ("Başlangıç gürültüsü {p:.3g} kW, demetin gücü {b:.3g} TW", "Starting noise {p:.3g} kW, power of the beam {b:.3g} TW"),
    "ls_bw": ("Bant genişliği yaklaşık ρ = %{w:.2g}; demet yarıçapı {s:.3g} µm", "Bandwidth about ρ = {w:.2g} %; beam size {s:.3g} µm"), "ls_hot": ("Enerji yayılımı %{s:.2g}, ρ'nun (%{r:.2g}) yarısından büyük: kazanç düşer.", "Energy spread {s:.2g} % exceeds half of ρ ({r:.2g} %): less gain."),
    "ls_wide": ("Emitans {e:.3g} pm, λ/4π = {l:.3g} pm'den büyük: kazanç düşer.", "Emittance {e:.3g} pm exceeds λ/4π = {l:.3g} pm: less gain."), "ls_fel_note": ("Tek frekanslı 1B denklemler, 3B kazanç uzunluğuyla ölçeklenir; darbe içindeki dikenler ve mıknatıs ayarlaması (taper) yok.", "1D equations of one frequency, scaled with the 3D gain length; no spikes inside the pulse, no taper."),
    "ls_cap_fel": ("z = {z:.3g} m   güç {p} W", "z = {z:.3g} m   power {p} W"), "ls_cap_fel2": ("dört dalga boyluk dilim ({l:.3g} Å arayla): elektronlar tabakalara toplanır", "a slice of four wavelengths ({l:.3g} Å apart): the electrons gather in sheets"),
    # plasma
    "ls_opaque": ("Bu yoğunlukta lazer plazmaya giremez (kritik yoğunluk {n:.3g}·10¹⁸/cm³).", "The laser cannot enter at this density (critical density {n:.3g}·10¹⁸/cm³)."), "ls_long": ("Darbe plazma dalgasına göre çok uzun (dalga {f:.3g} fs); kısaltın.", "The pulse is too long for the plasma wave ({f:.3g} fs); shorten it."),
    "ls_plasma": ("Plazma dalga boyu {l:.3g} µm; dalganın γ'sı {g:.3g}", "Plasma wavelength {l:.3g} µm; γ of the wave {g:.3g}"), "ls_wave": ("En büyük alan {e:.3g} GV/m ({k:.2g} × {f:.3g} GV/m)", "Largest field {e:.3g} GV/m ({k:.2g} × {f:.3g} GV/m)"), "ls_int": ("Lazer şiddeti {i} W/cm²", "Laser intensity {i} W/cm²"),
    "ls_ride": ("1B dalgada elektron {l:.3g} cm'de {e:.3g} GeV'e çıkar", "In the 1D wave the electron reaches {e:.3g} GeV after {l:.3g} cm"), "ls_lost": ("Elektron dalgaya yetişemedi: daha hızlı elektron ya da güçlü lazer gerekir.", "The electron was left behind: it must be faster, or the laser stronger."),
    "ls_lu": ("3B ölçekleme (Lu 2007), bu a₀ için {p:.3g} TW ve {w:.3g} µm odak: {l:.3g} cm'de {e:.3g} GeV", "3D scaling (Lu 2007), for this a₀ {p:.3g} TW and a {w:.3g} µm spot: {e:.3g} GeV after {l:.3g} cm"), "ls_dep": ("Lazer yaklaşık {l:.3g} cm'de tükenir", "The laser is used up after about {l:.3g} cm"),
    "ls_plasma_note": ("1B dalga, tek elektron; lazer zayıflamaz, demet dalgayı etkilemez. “5. nesil” için kabul edilmiş bir tanım yoktur: çoğunlukla plazma hızlandırıcıyla beslenen küçük FEL kastedilir.",
                       "1D wave, one electron; the laser does not weaken and the beam does not act on the wave. There is no agreed definition of a “5th generation”: it mostly means a small FEL fed by a plasma accelerator."),
    "ls_cap_plasma": ("yol {s:.3g} cm   enerji {e:.3g} GeV", "way {s:.3g} cm   energy {e:.3g} GeV"), "ls_cap_plasma2": ("lazerle birlikte giden pencere", "the window moves with the laser"),
}
HELP_COMMANDS = ("  ondülatör başlat        FEL başlat        plazma        MBA halkası 6 GeV\n", "  undulator start        FEL start        plasma        MBA ring 6 GeV\n")
HELP_FACTS = ("""• Işık kaynakları: dipol ve ondülatör ışıması tam formüllerle; MBA halkasında birim hücrenin optiği ve ışıma
  integralleri; FEL'de tek frekanslı 1B denklemler ve Ming Xie'nin 3B düzeltmesi; plazmada 1B doğrusal olmayan dalga.
""", """• Light sources: exact formulas for dipole and undulator; optics and radiation integrals of the unit cell for the MBA
  ring; for the FEL the 1D equations of one frequency with Ming Xie's 3D correction; for the plasma a 1D nonlinear wave.
""")
