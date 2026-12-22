"""Texts of the nucleus page (Turkish, English); merged into texts.T."""
T = {
    "nuclear": ("Çekirdek", "Nucleus"), "topic": ("Konu", "Topic"),
    "nuclear_d": ("Ölçülen nüklidler, bozunma, reaksiyonlar, fisyon ve kabuk yapısı.", "Measured nuclides, decay, reactions, fission and shell structure."),
    "t_chart": ("Nüklid haritası ve kararlılık vadisi", "Nuclide chart, valley of stability"), "t_chain": ("Bozunma zinciri", "Decay chain"),
    "t_reaction": ("Reaksiyon ve füzyon", "Reactions and fusion"), "t_fission": ("Fisyon ve reaktör kinetiği", "Fission and reactor kinetics"),
    "t_rutherford": ("Rutherford saçılması", "Rutherford scattering"), "t_shell": ("Kabuk modeli ve yoğunluk", "Shell model and density"),
    "news": ("Son gelişmeler…", "Latest developments…"), "nuclide": ("Nüklid (örn. U-238)", "Nuclide (e.g. U-238)"),
    "color_by": ("Renk", "Colour"), "cb_mode": ("bozunma türü", "decay mode"), "cb_half": ("yarı ömür", "half-life"), "cb_shell": ("kabuk etkisi", "shell effect"),
    "n_atoms": ("Atom sayısı", "Number of atoms"), "react": ("Reaksiyon", "Reaction"), "temp_kev": ("Plazma sıcaklığı (keV)", "Plasma temperature (keV)"),
    "react_hint": ("örnek: t(d,n)4He · 7Li(p,a)4He · 14N(a,p)17O · He-3+d · 11B(p,3a)", "examples: t(d,n)4He · 7Li(p,a)4He · 14N(a,p)17O · He-3+d · 11B(p,3a)"),
    "fis_nuc": ("Bölünen çekirdek", "Fissioning nucleus"), "n_fis": ("Bölünme sayısı", "Number of fissions"), "pcm": ("Reaktivite adımı (pcm)", "Reactivity step (pcm)"),
    "proj": ("Mermi", "Projectile"), "target": ("Hedef", "Target"), "e_lab": ("Enerji (MeV)", "Energy (MeV)"),
    "bad_nuc": ("Bu nüklid tabloda yok ya da burada kullanılamıyor: {t}", "This nuclide is not in the table or cannot be used here: {t}"),
    "bad_react": ("Reaksiyon anlaşılmadı ya da nükleon sayısı tutmuyor: {t}", "Reaction not understood, or the nucleons do not add up: {t}"),
    "prompt": ("Reaktivite çok yüksek: yalnız gecikmiş nötronların belirlediği bölge gösterilir (585 pcm'den az).", "Too much reactivity: only the range ruled by delayed neutrons is shown (below 585 pcm)."),
    "u_unseen": ("2020 tablosuna göre gözlenmemiş", "not observed as of the 2020 table"),
    "k_found": ("2026'da bulunan ({n})", "found in 2026 ({n})"),
    "k_stable": ("kararlı", "stable"),
    "u_mass": ("Bağlanma: {b:.4f} MeV/nükleon (toplam {t:.1f} MeV)", "Binding: {b:.4f} MeV per nucleon ({t:.1f} MeV in all)"), "u_syst": (", tahmin", ", estimate"),
    "u_half": ("Yarı ömür: {h}", "Half-life: {h}"), "u_stable": ("Kararlı; doğadaki payı %{a:g}", "Stable; {a:g} % of the element on Earth"), "u_unbound": ("bağlı değil", "not bound"),
    "u_modes": ("Bozunma: {m}", "Decay: {m}"), "u_spin": ("Spin ve parite: {s}, bulunuşu: {y}", "Spin and parity: {s}, discovered: {y}"),
    "u_sep": ("Ayırma enerjisi: nötron {n}, proton {p} MeV", "Separation energy: neutron {n}, proton {p} MeV"), "u_drop": ("Sıvı damla modelinden fark: {d:+.2f} MeV", "Difference from the liquid drop: {d:+.2f} MeV"),
    "u_alpha": ("Alfa yarı ömrü, Royer formülü: {h}", "Alpha half-life by Royer's formula: {h}"), "u_rad": ("Yaklaşık yarıçap: {r:.2f} fm", "Radius, about: {r:.2f} fm"),
    "u_new": ("Yeni ölçüm: {r}", "New measurement: {r}"), "u_pick": ("Bir noktaya tıklayın ya da adını yazın.", "Click a point or type a name."),
    "g_be": ("Nükleon başına bağlanma (MeV)", "Binding per nucleon (MeV)"), "g_shell": ("Ölçülen − sıvı damla (MeV)", "Measured − liquid drop (MeV)"),
    "g_isobar": ("A = {a}: kütle fazlalığı (MeV)", "A = {a}: mass excess (MeV)"), "g_drop": ("sıvı damla", "liquid drop"),
    "g_act": ("Aktiflik (Bq)", "Activity (Bq)"), "g_num": ("Atom sayısı", "Atoms"), "g_q": ("Adım başına enerji (MeV)", "Energy per step (MeV)"), "time_y": ("zaman (yıl)", "time (years)"), "time_s": ("zaman (s)", "time (s)"),
    "d_path": ("Zincir: {p}", "Chain: {p}"), "d_total": ("Toplam enerji: {q:.2f} MeV/atom", "Total energy: {q:.2f} MeV per atom"), "d_first": ("Başlangıç aktifliği: {a} Bq ({n} atom)", "Activity at the start: {a} Bq ({n} atoms)"),
    "d_iso": ("Tablo izomerlere giden dalları ayrı vermez (örn. ⁹⁹Mo → ⁹⁹ᵐTc).", "The table does not list branches to isomers (e.g. ⁹⁹Mo → ⁹⁹ᵐTc)."),
    "d_stable": ("{n} kararlı ya da yarı ömrü bilinmiyor.", "{n} is stable or its half-life is unknown."), "d_time": ("geçen süre: {t}", "elapsed: {t}"),
    "x_q": ("Q = {q:+.3f} MeV ({k})", "Q = {q:+.3f} MeV ({k})"), "x_exo": ("enerji verir", "gives energy"), "x_endo": ("enerji ister", "needs energy"),
    "x_thr": ("Eşik (laboratuvar): {e:.3f} MeV", "Threshold (laboratory): {e:.3f} MeV"), "x_vc": ("Coulomb engeli: {v:.2f} MeV", "Coulomb barrier: {v:.2f} MeV"),
    "x_gam": ("Gamow tepesi, {t:g} keV'de: {e:.1f} keV", "Gamow peak at {t:g} keV: {e:.1f} keV"), "x_share": ("Enerji paylaşımı: {s}", "Energy shared: {s}"),
    "x_ign": ("D-T tutuşması için en az nTτ = {v:.2g} keV·s/m³ ({t:.0f} keV'de)", "D-T ignition needs at least nTτ = {v:.2g} keV·s/m³ (at {t:.0f} keV)"),
    "x_note": ("Çarpışma, izlenebilsin diye yavaşlatılmıştır.", "The collision is slowed down so that it can be followed."),
    "g_sv": ("Füzyon hızı ⟨σv⟩ (cm³/s)", "Fusion reactivity ⟨σv⟩ (cm³/s)"), "g_gam": ("Gamow penceresi", "Gamow window"), "g_law": ("Tutuşma için nTτ (keV·s/m³)", "nTτ for ignition (keV·s/m³)"),
    "maxw": ("Maxwell", "Maxwell"), "tunnel": ("tünelleme", "tunnelling"), "prod_": ("çarpım", "product"),
    "f_ev": ("Bölünme {n}: {a} + {b} + {k} nötron", "Fission {n}: {a} + {b} + {k} neutrons"), "f_count": ("{a} / {b} bölünme", "{a} / {b} fissions"),
    "f_mean": ("Ortalama: parçalar {t:.1f} MeV, anlık toplam {q:.1f} MeV, {k:.2f} nötron", "Mean: fragments {t:.1f} MeV, prompt total {q:.1f} MeV, {k:.2f} neutrons"),
    "f_note": ("Kütle dağılımı beş Gauss'lu bir modeldir; enerjiler ölçülen kütlelerden gelir.", "The mass distribution is a model of five Gaussians; the energies come from measured masses."),
    "f_per": ("Reaktör: {p} pcm adımında periyot {t}", "Reactor: a step of {p} pcm gives a period of {t}"), "g_yield": ("Parça kütlesi verimi (%)", "Fragment mass yield (%)"),
    "g_nspec": ("Nötron enerjisi", "Neutron energy"), "g_pow": ("Reaktör gücü (bağıl)", "Reactor power (relative)"),
    "s_d": ("Kafa kafaya en yakın uzaklık: {d:.1f} fm", "Closest approach head-on: {d:.1f} fm"), "s_c": ("Çekirdek kuvveti {c:.1f} fm'de başlar", "The nuclear force starts at {c:.1f} fm"),
    "s_touch": ("{a:.0f}°'den büyük açılarda çekirdeğe değer; Rutherford formülü orada geçmez.", "It touches the nucleus beyond {a:.0f}°; Rutherford's formula fails there."),
    "s_pure": ("Bu enerjide saçılma saf Coulomb'dur.", "At this energy the scattering is pure Coulomb."),
    "s_back": ("Çizilen demette (b < {b:.0f} fm) 90°'den geriye saçılan: %{p:.2g}", "Of the beam drawn (b < {b:.0f} fm), scattered beyond 90°: {p:.2g} %"),
    "g_close": ("En yakın uzaklık (fm)", "Closest approach (fm)"), "g_xs": ("dσ/dΩ (barn/sr)", "dσ/dΩ (barn/sr)"), "formula": ("Rutherford", "Rutherford"), "simul": ("simülasyon", "simulation"), "angle": ("açı (°)", "angle (°)"),
    "l_rms": ("Yarıçap (rms): proton {p:.2f} fm, nötron {n:.2f} fm", "Radius (rms): protons {p:.2f} fm, neutrons {n:.2f} fm"), "l_skin": ("Nötron derisi, bu modelde: {s:+.2f} fm", "Neutron skin in this model: {s:+.2f} fm"),
    "l_last": ("Son dolu düzey: proton {p}, nötron {n}", "Last filled level: proton {p}, neutron {n}"), "l_magic": ("Nötronlarda büyük boşluklar: {m}", "Large gaps for neutrons at: {m}"),
    "l_note": ("Küresel Woods-Saxon modeli; şekli bozuk çekirdeklerde kabadır.", "Spherical Woods-Saxon model; rough for deformed nuclei."),
    "g_lev": ("Tek parçacık düzeyleri (MeV)", "Single-particle levels (MeV)"), "g_rho": ("Yoğunluk (1/fm³)", "Density (1/fm³)"), "g_gap": ("Kabuk boşlukları (MeV)", "Shell gaps (MeV)"),
    "protons": ("proton", "protons"), "neutrons": ("nötron", "neutrons"),
}
HELP_COMMANDS = ("""  uranyum 238 zinciri başlat        Th-232        fisyon başlat        füzyon        kabuk modeli kurşun 208
  Rutherford başlat        izotop haritası        son gelişmeler
""", """  uranium 238 chain start        Th-232        fission start        fusion        shell model lead 208
  Rutherford start        isotope chart        latest
""")
HELP_FACTS = ("""• Çekirdek: kütle, yarı ömür, spin ve bozunma dalları NUBASE2020 değerleridir; ölçüm değil tahmin olanlar belirtilir.
  Sıvı damla, kabuk modeli ve fisyon parça dağılımı birer modeldir. Kritik kütle hesaplanmaz.
""", """• Nucleus: masses, half-lives, spins and decay branches are the values of NUBASE2020; estimates are marked as such.
  Liquid drop, shell model and the fission fragment distribution are models. Critical masses are not calculated.
""")
