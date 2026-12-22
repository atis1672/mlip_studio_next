"""Texts of the Particle Lab window, Turkish and English (the language is shared with the other two windows)."""
from __future__ import annotations

from particle_lab import texts_nuclear as _N

T = {
    **_N.T,
    "title": ("Parçacık Laboratuvarı", "Particle Lab"),
    "matter": ("Maddeden geçiş", "Through matter"), "events": ("Çarpışma ve bozunum", "Collisions and decays"),
    "ring": ("Hızlandırıcı", "Accelerator"), "crystal": ("Kristale çarpma", "Crystal hit"),
    "matter_d": ("Parçacıklar maddeden geçerken ne olur?", "What happens to particles inside matter?"),
    "events_d": ("Kütle tepesi olay olay belirir.", "A mass peak appears event by event."),
    "ring_d": ("Demet FODO halkasında döner.", "A beam goes round a FODO ring."),
    "crystal_d": ("Bir atom yerinden çıkar mı?", "Does an atom leave its site?"),
    "run": ("▶ Başlat", "▶ Start"), "stop": ("■ Durdur", "■ Stop"), "replay": ("↺ Tekrar", "↺ Replay"), "fit": ("Sığdır", "Fit"),
    "glow": ("ışıma", "glow"), "spin": ("döndür", "spin"), "sound": ("ses", "sound"), "speed": ("Hız", "Speed"),
    "save_picture": ("Resim…", "Picture…"), "save_animation": ("Animasyon…", "Animation…"), "save_data": ("Veri…", "Data…"), "help": ("Yardım", "Help"),
    "cmd": ("Komut:", "Command:"), "cmd_go": ("Uygula", "Do it"), "mic": ("🎤 Konuş", "🎤 Speak"), "mic_on": ("● Dinliyorum…", "● Listening…"),
    "cmd_hint": ("örnek: kurşuna 5 GeV elektron gönder", "example: send 5 GeV electrons into lead"),
    "preset": ("Hazır deney", "Ready experiment"), "beam": ("Parçacık", "Particle"), "energy": ("Kinetik enerji", "Kinetic energy"),
    "material": ("Malzeme", "Material"), "thickness": ("Kalınlık (cm)", "Thickness (cm)"), "second": ("İkinci katman", "Second layer"), "none": ("yok", "none"),
    "repeat": ("Katman tekrarı", "Repeat layers"), "field": ("Manyetik alan (T)", "Magnetic field (T)"), "n_show": ("Çizilen parçacık", "Particles drawn"),
    "n_total": ("İstatistik için toplam", "Total for statistics"), "process": ("Olay türü", "Process"), "n_events": ("Çarpışma sayısı", "Collisions"),
    "metal": ("Metal", "Metal"), "direction": ("Çarpma yönü", "Direction"), "energy_ev": ("Atoma verilen enerji (eV)", "Energy given to the atom (eV)"),
    "size": ("Kristal kenarı (hücre)", "Crystal edge (cells)"), "temperature": ("Sıcaklık (K)", "Temperature (K)"), "time_ps": ("Süre (ps)", "Time (ps)"),
    "threshold": ("Eşik enerjisini ara", "Search the threshold energy"), "random": ("rastgele", "random"),
    "knock": ("{e:g} MeV {p} bu atoma en çok {v} verebilir.", "A {e:g} MeV {p} can give this atom at most {v}."),
    "cells": ("Hücre sayısı", "Number of cells"), "cell_m": ("Hücre boyu (m)", "Cell length (m)"), "focal": ("Odak uzaklığı (m)", "Focal length (m)"),
    "momentum": ("Momentum (GeV/c)", "Momentum (GeV/c)"), "emit": ("Emitans (mm·mrad)", "Emittance (mm·mrad)"), "dp": ("Momentum yayılımı (%)", "Momentum spread (%)"),
    "sext": ("Sekstupol, QF (1/m²)", "Sextupole, QF (1/m²)"), "sext_d": ("Sekstupol, QD (1/m²)", "Sextupole, QD (1/m²)"),
    "accel": ("Tur başına kazanç (MeV)", "Energy gain per turn (MeV)"), "radiate": ("Sinkrotron ışıması", "Synchrotron radiation"), "on": ("Açık", "On"), "off": ("Kapalı", "Off"),
    "cells2": ("Hücre: sayı, boy (m)", "Cells: number, length (m)"), "beam2": ("Emitans (µm), Δp/p (%)", "Emittance (µm), Δp/p (%)"),
    "volt2": ("Kavite (MV), kazanç (MeV)", "Cavity (MV), gain (MeV)"), "sext2": ("Sekstupol QF, QD (1/m²)", "Sextupole QF, QD (1/m²)"), "volt": ("Kavite gerilimi (MV)", "Cavity voltage (MV)"), "offset": ("Başlangıç sapması (mm)", "Starting offset (mm)"),
    "m_vacuum": ("boşluk", "vacuum"), "m_air": ("hava", "air"), "m_water": ("su", "water"), "m_plastic": ("plastik (polistiren)", "plastic (polystyrene)"),
    "m_al": ("alüminyum", "aluminium"), "m_si": ("silisyum", "silicon"), "m_fe": ("demir", "iron"), "m_pb": ("kurşun", "lead"),
    "b_p": ("proton", "proton"), "b_e-": ("elektron", "electron"), "b_e+": ("pozitron", "positron"), "b_gamma": ("gama (foton)", "gamma (photon)"),
    "b_mu-": ("müon −", "muon −"), "b_mu+": ("müon +", "muon +"), "b_pi+": ("pion +", "pion +"), "b_pi-": ("pion −", "pion −"), "b_alpha": ("alfa", "alpha"), "b_C12": ("karbon iyonu", "carbon ion"),
    "ps_bragg": ("Bragg tepesi: suda 150 MeV proton", "Bragg peak: 150 MeV protons in water"), "ps_carbon": ("Suda karbon iyonu", "Carbon ions in water"),
    "ps_shower": ("Kurşunda elektromanyetik duş", "Electromagnetic shower in lead"), "ps_calorimeter": ("Katmanlı kalorimetre", "Sandwich calorimeter"),
    "ps_cloud": ("Sis odası: havada alfa", "Cloud chamber: alphas in air"), "ps_muon": ("Müon durur ve bozunur", "A muon stops and decays"),
    "ps_curl": ("Manyetik alanda elektron", "Electrons in a magnetic field"), "ps_gammas": ("Kurşunda ¹³⁷Cs gaması", "¹³⁷Cs gammas in lead"),
    "ps_pions": ("Demirde hadron duşu", "Hadron shower in iron"),
    "ready": ("Hazır. Bir deney seçip Başlat'a basın ya da komut yazın.", "Ready. Pick an experiment and press Start, or type a command."),
    "computing": ("Hesaplanıyor…", "Computing…"), "running": ("Çalışıyor", "Running"), "stopped": ("Durduruldu.", "Stopped."), "done": ("Bitti.", "Done."),
    "bad": ("Geçersiz değer: {f}", "Not a valid value: {f}"), "bad_cmd": ("Anlaşılmadı: “{t}”. Örnekler için Yardım'a basın.", "Not understood: “{t}”. Press Help for examples."),
    "did": ("Anlaşılan: {t}", "Understood: {t}"), "error": ("Hata: {e}", "Error: {e}"), "saved": ("Kaydedildi: {f}", "Saved: {f}"), "nothing": ("Kaydedilecek sonuç yok.", "There is no result to save."),
    "p_depth": ("Derinliğe göre bırakılan enerji", "Energy left at each depth"), "p_loss": ("Enerji kaybı", "Energy loss"), "p_atten": ("Foton zayıflaması", "Photon attenuation"),
    "p_layers": ("Çıkan parçacıklar / ikinciller", "Particles leaving / made"), "depth": ("derinlik (cm)", "depth (cm)"), "per": ("MeV/cm, parçacık başına", "MeV/cm per particle"),
    "total": ("toplam", "total"), "pe": ("fotoelektrik", "photoelectric"), "compton": ("Compton", "Compton"), "pair": ("çift oluşumu", "pair"), "ion": ("iyonlaşma", "ionisation"), "rad": ("ışıma", "radiation"),
    "made": ("içeride oluşan", "made inside"), "left": ("arkadan çıkan", "left behind"),
    "i_range": ("Menzil (ortalama kayıptan): {a:.4g} cm", "Range (from the mean loss): {a:.4g} cm"),
    "i_stop": ("Simülasyonda duran: ortalama {m:.4g} cm, saçılma {s:.2g} cm", "Stopped in the simulation: mean {m:.4g} cm, spread {s:.2g} cm"),
    "i_x0": ("Radyasyon uzunluğu: {a:.4g} cm", "Radiation length: {a:.4g} cm"), "i_max": ("Duş doruğu: {a:.3g} cm ({b:.3g} X₀)", "Shower maximum: {a:.3g} cm ({b:.3g} X₀)"),
    "i_through": ("Demetten arkaya geçen: %{a:.3g}", "Beam particles that got through: {a:.3g} %"),
    "i_narrow": ("Hiç etkileşmeden geçme olasılığı: %{a:.3g}", "Chance to pass without any interaction: {a:.3g} %"),
    "i_energy": ("Enerji: %{d:.1f} malzemede, %{e:.1f} dışarı, %{l:.1f} nötrino ve nötronla", "Energy: {d:.1f} % in the target, {e:.1f} % out, {l:.1f} % with neutrinos and neutrons"),
    "i_balance": ("Enerji hesabı kapanışı: {a:.1e} MeV", "Energy balance closes to {a:.1e} MeV"),
    "i_cher": ("Çerenkov: eşik {t:.4g} MeV", "Cherenkov: threshold {t:.4g} MeV"), "i_cher_on": (", açı {a:.1f}°, {n:.0f} foton/cm (300–600 nm)", ", angle {a:.1f}°, {n:.0f} photons/cm (300–600 nm)"),
    "i_radius": ("Alanda eğrilik yarıçapı: {a:.4g} cm", "Bending radius in the field: {a:.4g} cm"),
    "i_cut": ("Çok fazla parçacık oluştu; bir bölümü izlenmedi.", "Too many particles were made; some were not followed."),
    "clock": ("saat: {t} ns", "clock: {t} ns"), "n_of": ("{a} / {b} parçacık sayıldı", "{a} / {b} particles counted"),
    "p_mass": ("Ölçülen kütle", "Measured mass"), "p_conv": ("Kütle ölçümü zamanla", "Mass measurement so far"), "p_pt": ("Enine momentum", "Transverse momentum"),
    "events_ax": ("olay", "events"), "true": ("PDG değeri", "PDG value"), "fit_l": ("uydurma", "fit"),
    "e_fit": ("Ölçülen kütle: {m:.5g} ± {e:.1g} GeV   (PDG: {p:.6g})", "Measured mass: {m:.5g} ± {e:.1g} GeV   (PDG: {p:.6g})"),
    "e_sig": ("Tepedeki olay: {s:.0f} ± {e:.0f}", "Events in the peak: {s:.0f} ± {e:.0f}"), "e_wait": ("Tepe için henüz yeterli olay yok.", "Not enough events for a peak yet."),
    "e_n": ("{a} çarpışma, {b} olay detektörde görüldü", "{a} collisions, {b} events seen in the detector"), "e_cap": ("Olay {n}: {k}, ölçülen kütle {m:.4g} GeV", "Event {n}: {k}, measured mass {m:.4g} GeV"),
    "sig": ("aranan bozunum", "the decay we look for"), "bkg": ("arka plan", "background"),
    "e_note": ("Kinematik kesin, üretim oranları temsilidir.", "Exact kinematics, illustrative production rates."),
    "p_phase": ("Enine faz uzayı", "Transverse phase space"), "p_long": ("Boyuna faz uzayı", "Longitudinal phase space"), "p_beta": ("Bir hücrede β ve dağılım D (m)", "β and dispersion D along a cell (m)"),
    "r_unstable": ("Kararsız: odak uzaklığı hücre boyunun dörtte birinden büyük olmalı.", "Unstable: the focal length must be above a quarter of the cell length."),
    "r_tune": ("Betatron ayarı {a:.3f} (ölçülen {b})", "Betatron tune {a:.3f} (measured {b})"), "r_chrom": ("Kromatiklik: doğal {a:.2f}; sekstupollerle {x:.2f} (x), {y:.2f} (y)", "Chromaticity: natural {a:.2f}; with sextupoles {x:.2f} (x), {y:.2f} (y)"),
    "r_correct": ("Kromatikliği düzelt", "Correct the chromaticity"), "r_corrected": ("Sekstupoller ayarlandı: iki düzlemde de kromatiklik sıfır.", "Sextupoles set: the chromaticity is zero in both planes."),
    "r_disp": ("Dağılım D: {a:.3g} m (QF), {b:.3g} m (QD)", "Dispersion D: {a:.3g} m (QF), {b:.3g} m (QD)"), "r_trans": ("Geçiş γt = {a:.3g}, demet γ = {b:.4g}", "Transition γt = {a:.3g}, beam γ = {b:.4g}"),
    "r_damp": ("Sönümleme {a:.0f} tur; denge: ε = {e:.3g} mm·mrad, Δp/p = %{d:.3g}", "Damping {a:.0f} turns; then ε = {e:.3g} mm·mrad, Δp/p = {d:.3g}%"),
    "r_weak": ("Kavite zayıf: tur başına {a:.3g} MeV gerekiyor, gerilim {v:.3g} MV. Gerilimi artırın.", "Cavity too weak: {a:.3g} MeV needed per turn, voltage {v:.3g} MV. Raise the voltage."),
    "r_bend": ("Momentum {p:.4g} GeV/c, ρ = {r:.1f} m, dipol alanı {b:.3g} T", "Momentum {p:.4g} GeV/c, ρ = {r:.1f} m, dipole field {b:.3g} T"), "r_loss": ("Işıma kaybı: tur başına {a:.3g} MeV", "Radiated: {a:.3g} MeV per turn"),
    "r_long": ("Sinkrotron ayarı {q:.4g}, kova yüksekliği ±%{h:.3g}, eşzamanlı faz {f:.1f}°", "Synchrotron tune {q:.4g}, bucket height ±{h:.3g} %, synchronous phase {f:.1f}°"), "r_alive": ("Tur {t}: demetin %{a:.1f} kadarı duruyor, emitans {e:.3g} mm·mrad", "Turn {t}: {a:.1f} % of the beam left, emittance {e:.3g} mm·mrad"),
    "r_scale": ("Enine hareket {k:.0f} kat büyütüldü", "Transverse motion enlarged {k:.0f} times"),
    "p_def": ("Boş örgü noktası sayısı", "Empty lattice sites"), "p_kin": ("En hızlı atomun enerjisi (eV)", "Energy of the fastest atom (eV)"), "p_scan": ("Eşik araması", "Threshold search"), "time_fs": ("zaman (fs)", "time (fs)"),
    "pairs": ("kalan boşluk", "vacancies left"),
    "c_live": ("{t:.0f} fs   boşluk {v}   en hızlı atom {k:.3g} eV", "{t:.0f} fs   vacancies {v}   fastest atom {k:.3g} eV"),
    "c_done": ("Kalan boşluk–ara yer çifti: {p} (en çok {m} oldu)", "Vacancy–interstitial pairs left: {p} (at most {m} on the way)"), "c_repl": ("Başka atomun yerine geçen atom: {r}", "Atoms that took another atom's site: {r}"),
    "c_drift": ("Enerji korunumu: sapma {d:.2g} eV", "Energy conservation: off by {d:.2g} eV"), "c_wrap": ("Dikkat: çarpışma zinciri kristalin kenarından geri döndü; kristali büyütün.", "Note: the chain of knocks came back through the crystal edge; use a larger crystal."),
    "c_hot": ("Dikkat: bu enerji bu kristal için çok; büyütün.", "Note: this energy is too much for this crystal; use a larger one."),
    "c_thr": ("Bulunan eşik: {e} eV ({m} <{d}>, adım 5 eV, tek deneme)", "Threshold found: {e} eV ({m} <{d}>, step 5 eV, one try each)"), "c_thr_none": ("120 eV'a kadar kalıcı kusur oluşmadı.", "No lasting defect up to 120 eV."), "c_try": ("{e:.0f} eV deneniyor…", "trying {e:.0f} eV…"),
    "c_nrt": ("NRT kestirimi: {n:.2g} çift (E_d = {d} eV)", "NRT estimate: {n:.2g} pairs (E_d = {d} eV)"), "c_atoms": ("{n} atom", "{n} atoms"),
    "l_hot": ("hızlı atom", "fast atom"), "l_vac": ("boş örgü noktası", "empty site"), "l_int": ("ara yerdeki atom", "atom sharing a site"),
    "voice_off": ("Sesli komut kapalı. Workbench'te Araçlar > Voice Commands penceresinden bir kez açın.", "Voice commands are off. Turn them on once in the Workbench: Tools > Voice Commands."),
    "voice_missing": ("Ses tanıma için eksik: {p}. Workbench'te Araçlar > Voice Commands penceresine bakın.", "Missing for speech recognition: {p}. See Tools > Voice Commands in the Workbench."),
    "voice_none": ("Bir şey duyulmadı.", "Nothing was heard."), "voice_heard": ("Duyulan: “{t}”", "Heard: “{t}”"),
}
HELP = ("""KOMUTLAR (yazın ya da 🎤 / Ctrl+Boşluk ile söyleyin)

@C  kurşuna 5 GeV elektron gönder
  suya 150 MeV proton gönder          "yüz elli mega" da olur
  demir 20 cm        manyetik alan 2 tesla        2000 parçacık
  Higgs çarpışması başlat        J/psi        lambda        kaon
  hızlandırıcı başlat
  bakıra 110 yönünde 40 eV çalıştır        eşik
  durdur, tekrar, yavaş, hızlan, yakınlaş, uzaklaş, sola dön, sağa dön, sığdır
  resim kaydet, animasyon kaydet, veri kaydet, ses aç, ses kapat

FARE: sol tuş döndürür, sağ tuş kaydırır, tekerlek yakınlaştırır, çift tık sığdırır.

NE GERÇEK, NE YALINLAŞTIRILMIŞ?
@F• Maddeden geçiş: Bethe formülü, çoklu saçılma, frenleme ışıması, fotoelektrik, Compton, çift oluşumu ve bozunumlar
  adım adım hesaplanır. Zayıflama katsayıları NIST, malzeme değerleri PDG tablosundandır. Çekirdek tepkimeleri
  yalınlaştırılmıştır ve nötronlar izlenmez. Işınlama dozu ya da zırh hesabı için Geant4 ya da FLUKA kullanın.
• Çarpışma ve bozunum: enerji-momentum, kütle dağılımı ve manyetik alandaki sarmallar kesindir; olay oranları temsilidir.
• Hızlandırıcı: ince mercekli FODO halkası; dağılım, kromatiklik ve sekstupoller, RF kovası, hızlandırma, sinkrotron
  ışıması ve sönümlemesi izlenen demete uygulanır. Uzay yükü, iz alanları ve mıknatıs hataları yoktur.
• Kristale çarpma: EMT potansiyeli, çok yakın atomlarda ZBL itmesi. Elektronlara giden enerji yoktur; eşik değeri
  kabaca 10 eV içinde güvenilirdir.
• Saat gerçek laboratuvar zamanını gösterir; oynatma hızı ise boş aralıklarda kendiliğinden artar.
""", """COMMANDS (type them, or say them with 🎤 / Ctrl+Space)

@C  send 5 GeV electrons into lead
  150 MeV protons into water, start          "one hundred fifty mega" works too
  iron 20 cm        2 tesla        2000 particles
  Higgs collision start        J/psi        lambda        kaon
  accelerator start
  copper 110 40 eV run        threshold
  stop, replay, slower, faster, zoom in, zoom out, turn left, turn right, fit
  save picture, save animation, save data, sound on, sound off

MOUSE: left button turns, right button moves, wheel zooms, double click fits.

WHAT IS REAL AND WHAT IS SIMPLIFIED?
@F• Through matter: Bethe formula, multiple scattering, bremsstrahlung, photoelectric effect, Compton scattering, pair
  production and decays, step by step. Attenuation coefficients come from NIST, material data from the PDG tables.
  Nuclear reactions are simplified and neutrons are not followed. Use Geant4 or FLUKA for dose or shielding work.
• Collisions and decays: energy-momentum, mass distribution and helices in the field are exact; the rates are illustrative.
• Accelerator: a FODO ring of thin lenses; dispersion, chromaticity and sextupoles, the RF bucket, acceleration,
  synchrotron radiation and damping act on the tracked beam. No space charge, no wake fields, no magnet errors.
• Crystal hit: EMT potential with ZBL repulsion for atoms pressed together. Energy lost to electrons is left out; a
  threshold is good to roughly 10 eV.
• The clock shows real laboratory time; the playback speeds up by itself where nothing happens.
""")
HELP = tuple(h.replace("@C", c).replace("@F", f) for h, c, f in zip(HELP, _N.HELP_COMMANDS, _N.HELP_FACTS))


def text(lang: str, key: str, **kw) -> str:
    s = T[key][0 if lang == "tr" else 1]
    return s.format(**kw) if kw else s
