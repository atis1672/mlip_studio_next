# Optik ve Lazer Laboratuvarı / Optics & Laser Lab

*Türkçe:* `Optics_Lab.bat` (Linux/macOS: `bash Optics_Lab.sh`), başlangıç ekranındaki **Fizik laboratuvarları** kartı ya da Workbench'te *Araçlar > Optik ve Lazer Laboratuvarı*. / *English:* `Optics_Lab.bat` (Linux/macOS: `bash Optics_Lab.sh`), the **Physics laboratories** card of the start screen, or *Tools > Optics & Laser Lab* in the Workbench.

## Türkçe

| Sekme | Ne hesaplanır | Neyle sınandı (`tests/test_optics_lab.py`) |
|---|---|---|
| **Işın** | ABCD elemanları (boşluk, mercek, ayna, plaka, GRIN çubuğu), Gauss demeti, M², Gouy fazı; iki aynalı rezonatörün modu, kararlılığı, mod aralıkları | Rezonatör formülleri; mercek odağı; kırınım hesabıyla yayılan aynı demet |
| **Polarizasyon** | Dalga plakası, Pockels, Kerr, Faraday, Mach–Zehnder kipleyicisi, yüzeyde yansıma; dalga ya da Poincaré küresi | Malus yasası; Jones ve Mueller aynı sonuç; KDP'nin ölçülen r₆₃'ü; ticari KD\*P hücresinin 6,6 kV'u; TGG'nin Verdet sabiti |
| **Kırınım ve girişim** | Delik, yarık, çift yarık, ağ, kare, Gauss demeti; uzaklaşan ekran ya da mercek odağı; Michelson, Fabry–Pérot | Eksen üzeri kapalı formül; Airy, sinc² ve ağ formülleri; enerji korunumu; incelik ve foton ömrü |
| **İnce film** | R, T, A tayfı; açı; s ve p; soğuran katman ve metal; içerideki alan; kendi n, k dosyanız | Elle yazılmış karakteristik matris; R + T + A = 1; her katmanın soğurması; tek yüzeyde Fresnel |
| **Lazer** | 3 ve 4 düzeyli ortam: eşik, sürekli çıkış, açılış salınımları; etkin ve edilgen Q-anahtar; mod kilitleme | Dev darbenin kapalı formülleri; çıkan foton = harcanan terslenme; gevşeme frekansı; en iyi çıkış aynası |
| **İkinci harmonik** | Tek ve iki eksenli kristalde tip I/II faz eşleme, tükenmeli dönüşüm, açı toleransı, ışın kayması | Satılan kristallerin kesim açıları: KDP 41,2° / 59,1°, KD\*P 36,6° / 53,7°, KTP 23,5°; tanh² ve sinc² |
| **Fotonik** | Fiber (modlar, dağılım, ek kaybı), dalga kılavuzu, yönlü bağlaştırıcı, halka rezonatör, LED ve diyot lazer, fotodiyot (gürültü, göz diyagramı, bit hatası), 1B ve 2B fotonik kristal | Corning SMF-28 veri sayfası; bağımsız sonlu fark çözümü; MIT MPB'nin bant aralıkları; kuantum sınırı; hata sayımı |

**Bilmeniz gerekenler**
- 3B Maxwell çözümü yoktur. Kırınım skalerdir: açıklık dalga boyundan çok büyük olmalıdır.
- **Lazer güvenlik sınıfı, izin verilen ışınlama ya da güvenli uzaklık hesaplanmaz.** Gözlük seçmek için kullanmayın. Yazılan ışınım şiddeti yalnız fiziksel bir büyüklüktür.
- Kırılma indisi MLIP'ten çıkmaz. Kendi verinizi (ölçüm ya da DFT) İnce film sekmesinde yükleyin: dalga boyu (nm, µm) ya da enerji (eV) ile n ve k; başlıkta `eps1`, `eps2` yazıyorsa dielektrik fonksiyonu sayılır.
- Verinin ölçüldüğü dalga boyu aralığının dışı reddedilir.
- Lazer hesabı noktasaldır (ısınma, uzaysal delik yanması yok); ikinci harmonik düzlem dalgalarladır (odaklama yok).
- Fotonik: fiber basamak indislidir ve kılıfı saf kuvars sayılır (SMF-28'de sıfır dağılım 1297 nm çıkar; veri sayfası 1304–1324 nm). Kılavuz ve bağlaştırıcı düzlemseldir (2B): gerçek bir çipte yanlardan sınırlama etkin indisi düşürür. Bükülme kaybı yoktur. Diyot lazerin kipleme katsayıları tipik değerlerdir.
- Kerr sabiti (nitrobenzen için 2,4·10⁻¹² m/V²), d_eff ve edilgen Q-anahtarın kesit oranları tipik değerlerdir; kendi değerinizi yazın.

**İşaretler:** alan exp[i(kz − ωt)]; soğuran ortam n + ik; (1, i)/√2 sol dairesel (kaynağa bakan için saat yönünün tersi), S₃ = +1. Bazı kitaplarda S₃'ün işareti terstir.

## English

| Tab | What is calculated | Checked against (`tests/test_optics_lab.py`) |
|---|---|---|
| **Beam** | ABCD elements (space, lens, mirror, plate, GRIN rod), Gaussian beam, M², Gouy phase; mode, stability and mode spacings of a two-mirror resonator | Resonator formulas; focus of a lens; the same beam sent through the diffraction code |
| **Polarisation** | Wave plate, Pockels, Kerr, Faraday, Mach–Zehnder modulator, reflection at a surface; as a wave or on the Poincaré sphere | Malus' law; Jones and Mueller agree; measured r₆₃ of KDP; 6.6 kV of a commercial KD\*P cell; Verdet constant of TGG |
| **Diffraction** | Hole, slit, double slit, grating, square, Gaussian beam; a screen moving away or a lens focus; Michelson, Fabry–Pérot | Closed formula on the axis; Airy, sinc² and grating formulas; energy; finesse and photon lifetime |
| **Thin film** | R, T, A spectra; angle; s and p; absorbing layers and metals; the field inside; your own n, k file | A characteristic matrix written by hand; R + T + A = 1; absorption of each layer; Fresnel at one surface |
| **Laser** | Three and four levels: threshold, steady output, start-up spikes; active and passive Q-switch; mode locking | Closed formulas of the giant pulse; photons out = inversion used; relaxation frequency; best output mirror |
| **Second harmonic** | Type I/II phase matching in uniaxial and biaxial crystals, conversion with depletion, angular acceptance, walk-off | Cut angles of crystals on sale: KDP 41.2° / 59.1°, KD\*P 36.6° / 53.7°, KTP 23.5°; tanh² and sinc² |
| **Photonics** | Fibre (modes, dispersion, joint loss), waveguide, directional coupler, ring resonator, LED and laser diode, photodiode (noise, eye diagram, bit errors), 1D and 2D photonic crystals | Corning SMF-28 data sheet; an independent finite-difference solution; band gaps of MIT's MPB; quantum limit; counted errors |

**What to know**
- No 3D Maxwell solver. Diffraction is scalar: the opening must be much larger than the wavelength.
- **No laser safety class, permissible exposure or safe distance is calculated.** Do not choose goggles with it. The irradiance shown is a physical quantity only.
- An MLIP gives no refractive index. Load your own data (measured or DFT) in the Thin film tab: wavelength (nm, µm) or energy (eV) with n and k; with `eps1`, `eps2` in the heading it is read as the dielectric function.
- Wavelengths outside the measured range of the data are refused.
- The laser is a point model (no heating, no spatial hole burning); the second harmonic uses plane waves (no focusing).
- Photonics: the fibre has a step index and a cladding of pure silica (for SMF-28 zero dispersion comes out at 1297 nm; the data sheet says 1304–1324 nm). Guide and coupler are planar (2D): on a real chip the confinement from the sides lowers the effective index. No bending loss. The modulation constants of the laser diode are typical values.
- The Kerr constant (2.4·10⁻¹² m/V² for nitrobenzene), d_eff and the cross-section ratios of the passive Q-switch are typical values; enter your own.

**Signs:** field exp[i(kz − ωt)]; absorbing medium n + ik; (1, i)/√2 is left circular (counter-clockwise for an observer facing the source), S₃ = +1. Some books use the opposite sign of S₃.

## Veri kaynakları / Data

- BK7: Schott. SiO₂: I.H. Malitson, *J. Opt. Soc. Am.* **55**, 1205 (1965). MgF₂: M.J. Dodge, *Appl. Opt.* **23**, 1980 (1984). Al₂O₃: I.H. Malitson, M.J. Dodge (1972). TiO₂ (rutile): J.R. DeVore, *J. Opt. Soc. Am.* **41**, 416 (1951).
- BBO: K. Kato, *IEEE J. Quantum Electron.* **22**, 1013 (1986). KTP: K. Kato, E. Takaoka, *Appl. Opt.* **41**, 5040 (2002). LiNbO₃: D.E. Zelmon et al., *J. Opt. Soc. Am. B* **14**, 3319 (1997); r: *International Tables for Crystallography* D, 1.6. KDP: F. Zernike, *J. Opt. Soc. Am.* **54**, 1215 (1964); r₆₃: *Appl. Opt.* **62**, 4971 (2023). KD\*P: K.W. Kirby, L.G. DeShazer, *J. Opt. Soc. Am. B* **4**, 1072 (1987).
- Ag, Au: P.B. Johnson, R.W. Christy, *Phys. Rev. B* **6**, 4370 (1972).
- TGG: −134 rad/(T·m) at 632.8 nm, −40 at 1064 nm (Northrop Grumman Synoptics); between them a one-resonance curve.
- Fibre: Corning SMF-28 data sheets (core 8.2 µm, NA 0.12, index difference 0.36 %). Photonic crystals: MPB documentation, *Data Analysis Tutorial* (rods, ε = 12, r = 0.2 a); J.D. Joannopoulos et al., *Photonic Crystals* (rods, ε = 8.9).
- Laser media: National Academies, *Laser Sources and Their Fundamental and Engineering Limits*, table C-3; ruby: W. Koechner, *Solid-State Laser Engineering*.
