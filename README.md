# MLIP Active Learning Studio — Materials AI Workbench

<p align="center"><img src="assets/logo_512.png" alt="MLIP Active Learning Studio logo" width="180"></p>

*Türkçe:* Eski adı MLIP Studio Next. İki pencere: **MLIP Workbench** ve **MLIP Active Learning Studio**. Parçacık ve Optik laboratuvarları artık ayrı bir program: [Physics Campus](https://github.com/atis1672/physics-campus). / *English:* Formerly MLIP Studio Next. Two windows: **MLIP Workbench** and **MLIP Active Learning Studio**. The Particle and Optics laboratories are now a program of their own: [Physics Campus](https://github.com/atis1672/physics-campus).

`mlip_studio_next` is a desktop simulation and visualization workbench for computational materials science with Machine Learning Interatomic Potentials (MLIPs): MACE, SevenNet, ORB, MatterSim and CHGNet.

*Türkçe kurulum talimatı aşağıdadır.*

<p align="center"><img src="docs/images/workbench-main.png" alt="MLIP Workbench: main window with anatase TiO2 in the 3D view" width="820"></p>

| | |
|:---:|:---:|
| <img src="docs/images/workbench-phonons.png" alt="Phonon bands and density of states of copper"> | <img src="docs/images/workbench-neb.png" alt="Transition state of oxygen on Cu(111)"> |
| Fonon bantları ve durum yoğunluğu, Cu / Phonon bands and density of states, Cu | Geçiş durumu (NEB), Cu(111) üzerinde O / Transition state (NEB), O on Cu(111) |

*Hesaplar MACE-MPA-0 (medium) ile yapıldı. / Calculated with MACE-MPA-0 (medium).*

### Sonuçlar deneyden ne kadar sapıyor? / How far are the results from experiment?

*Türkçe:* MACE-MPA-0 ile programda hesaplanan değerin yayımlanmış ölçümden farkı. Farkın bir bölümü modelin öğrendiği PBE yönteminden, kalanı modelin kendisinden gelir. Bu model optik ve bölge sınırındaki fonon frekanslarını düşük verir.

<!-- accuracy:short-tr -->

| Malzeme | Örgü sabiti | Hacim modülü | C₁₁ | C₄₄ | Fonon |
|---|---:|---:|---:|---:|---:|
| bakır | +%1,2 | −%8 | −%11 | −%4 | −%4 |
| alüminyum | +%0,5 | +%2 | %0 | −%7 | −%19 |
| silisyum | +%0,8 | −%13 | −%24 | −%16 | −%19 |
| MgO | +%1,6 | −%9 | −%11 | −%13 | −%17 |
| NaCl | +%2,7 | −%22 | −%25 | −%7 | −%18 |
| SrTiO₃ (kübik) | +%1,0 | %0 | −%1 | −%9 | −%8 |
| TiO₂ (anataz) | +%1,1 | −%5 | – | – | −%14 |

<!-- /accuracy:short-tr -->

*English:* the difference between the value calculated in the program with MACE-MPA-0 and the published measurement. Part of it comes from PBE, the method the model learned from, the rest from the model itself. This model gives optical and zone-boundary phonon frequencies too low.

<!-- accuracy:short-en -->

| Material | Lattice constant | Bulk modulus | C₁₁ | C₄₄ | Phonon |
|---|---:|---:|---:|---:|---:|
| copper | +1.2% | −8% | −11% | −4% | −4% |
| aluminium | +0.5% | +2% | 0% | −7% | −19% |
| silicon | +0.8% | −13% | −24% | −16% | −19% |
| MgO | +1.6% | −9% | −11% | −13% | −17% |
| NaCl | +2.7% | −22% | −25% | −7% | −18% |
| SrTiO₃ (cubic) | +1.0% | 0% | −1% | −9% | −8% |
| TiO₂ (anatase) | +1.1% | −5% | – | – | −14% |

<!-- /accuracy:short-en -->

*Türkçe:* Fonon sütunu: Cu ve Al'de X noktasındaki boyuna kip, Si'de Γ'daki optik kip, MgO, NaCl ve SrTiO₃'te Γ'daki en yüksek enine optik kip, anatazda en yüksek Eg Raman çizgisi. Değerler, PBE sonuçları, sıcaklıklar, kaynaklar ve yeniden çalıştırma: [`docs/ACCURACY.md`](docs/ACCURACY.md).

*English:* Phonon column: the longitudinal mode at X for Cu and Al, the optical mode at Γ for Si, the highest transverse optical mode at Γ for MgO, NaCl and SrTiO₃, the highest Eg Raman line for anatase. Values, PBE results, temperatures, sources and how to run it again: [`docs/ACCURACY.md`](docs/ACCURACY.md).

## Hızlı kurulum / Quick install

| Sistem / System | Yol / Route |
|---|---|
| **Windows 10/11** | Kurulum sihirbazı / setup wizard `MLIP_Studio_Next_Setup_<version>.exe` from [Releases](https://github.com/atis1672/mlip_studio_next/releases) — or `Install.bat` (source) |
| **Linux** | `bash installer/install.sh`, then `./MLIP_Studio_Next.sh` |
| **macOS** | `bash installer/install.sh`, then `./MLIP_Studio_Next.command` |
| **Küme / cluster** (Active Learning command line only, no window) | `bash installer/install.sh --cli-only` |

Tam rehber / full guide: [`INSTALL.md`](INSTALL.md) (also in the program: Help → Installation). In the program, **Help** has the user guide, physics & mathematics background, FAQ, licences and **Check for Updates**.

## Kurulum (Windows, tek tıkla)

1. Program klasörünü bilgisayarınızda kalıcı bir yere koyun (ör. `Belgeler\MLIP_Studio_Next`). Klasörü sonradan taşırsanız `Install.bat`'ı yeniden çalıştırın.
2. **`Install.bat`** dosyasına çift tıklayın ve ekrandaki adımları izleyin.
3. Kurulum bitince masaüstündeki **MLIP Start** kısayoluyla (başlangıç ekranı) programı açın; **MLIP Workbench** ve **MLIP Active Learning Studio** Başlat menüsünde ayrıca durur.

Kurulum betiği gereken her şeyi kendisi indirir:

| Bileşen | Ne zaman | Not |
|---|---|---|
| Python 3.12 | Bilgisayarda yoksa | python.org'dan, kullanıcı hesabına kurulur (yönetici izni gerekmez) |
| Microsoft Visual C++ Redistributable | Yoksa veya eskiyse | PyTorch için gerekli. Microsoft'un penceresinde lisansı onaylayıp "Yükle"ye tıklarsınız |
| Microsoft C++ Build Tools | Yalnızca MatterSim isterseniz | Yaklaşık 6–8 GB. Kurulum penceresinde lisansı onaylarsınız |
| PyTorch (CPU), MACE, ORB, SevenNet, CHGNet, [MatterSim] | Her zaman | Sabit, test edilmiş sürümlerle ayrı ortamlara kurulur |

- Gereken alan yaklaşık 6–8 GB (MatterSim için Build Tools ile birlikte daha fazla); süre internet hızına göre 15–45 dakika.
- Ortamlar `%LOCALAPPDATA%\MLIPStudioNext\envs` altına kurulur; program klasörüne ve başka Python kurulumlarınıza dokunulmaz.
- `Install.bat`'ı yeniden çalıştırmak güvenlidir: güncel ortamlar atlanır, eksikler tamamlanır. Onarım ve güncelleme için de aynı dosya kullanılır.
- Her şey `install_log.txt` dosyasına kaydedilir. Sorun olursa bu dosyayı paylaşın.
- Kaldırmak için **`Uninstall.bat`**: ortamları ve kısayolları siler, program klasörünü silmez.
- Model ağırlıkları ilk hesapta internetten indirilir.

**Sık karşılaşılan sorunlar**

- *"PyTorch DLL hatası" / `WinError 126`*: Visual C++ Redistributable eksik veya yeniden başlatma bekliyor. Bilgisayarı yeniden başlatıp `Install.bat`'ı tekrar çalıştırın.
- *MatterSim kurulamadı*: MatterSim Windows için hazır paket sunmuyor; Microsoft C++ Build Tools gerekir. Diğer modeller bundan etkilenmez.
- *Program açılmıyor*: `MLIP_Studio_Next.bat console` komutuyla açıp hata mesajını görün.

## Installation (Windows, one click)

Double-click **`Install.bat`**. It installs Python 3.12 (if missing), the Microsoft Visual C++ Redistributable (if missing; you accept Microsoft's licence in its own window), optionally Microsoft C++ Build Tools for MatterSim and icet, and pinned environments for each model (plus the optional icet environment for the cluster expansion) under `%LOCALAPPDATA%\MLIPStudioNext\envs`. It then checks every environment and creates the desktop shortcut **MLIP Start** (start screen); MLIP Workbench and MLIP Active Learning Studio are in the Start menu. Re-running it repairs or updates the installation; `Uninstall.bat` removes it.

Linux/macOS: run `bash installer/install.sh` (creates the same Python 3.12 environments under `~/.local/share/mlip_studio_next/envs`); see [`INSTALL.md`](INSTALL.md).

## Özellikler

- **Bütün modeller:** MACE (25), SevenNet (9), ORB (15), MatterSim (2), CHGNet (3) ve kendi model dosyanız.
- **Çoklu hesap ve iş akışı:** birden çok hesap seçilir; program sırayı ve gereken ön adımları kurar, adımları birbirine bağlar. Her hesap seçili model ve yapı için Var / Dikkat / Yok olarak işaretlenir; başlatmadan önce bir kontrol listesi çıkar.
- **Hesaplar:** tek nokta, optimizasyon, hücre gevşetme, EOS, elastik sabitler (3B / 2B), NVE / NVT / NPT MD, MSD, RDF, titreşim / ZPE, fonon, ısıl genleşme (yarı harmonik yaklaşım: α, C_p, B(T)), örgü ısıl iletkenliği (üçüncü mertebe kuvvet sabitleri, fonon Boltzmann denklemi; phono3py), IR, NEB / CI-NEB, dimer TS arama, adsorpsiyon, yüzey ve boşluk enerjisi, manyetik moment, dipol, belirsizlik.
- **Pencereler:** ayrı hesap kurulumu penceresi (model · hesaplar · iş akışı), model kataloğu, uyumluluk tablosu; her hesabın kendi giriş ekranı (NEB yapı karşılaştırması, adsorpsiyonda site seçme, fonon süper hücresi, MD süresi) ve kendi sonuç sayfası (grafik + tablo, CSV / PNG / SVG kaydı).
- **Yapı kurma:** Kristal kurucu (uzay grubu, hücre, asimetrik birim), Molekül çizici (çizim ya da SMILES; boş kutuya, yüzeye ya da kristal boşluğuna yerleştirme), yüzey ve kusur kurucu, arayüzey kurucu (iki yüzeyi örgü uyumuyla birleştirir; alttaş üstünde film ya da periyodik yığın), internette yapı bulma; Materials Studio .xsd ve .car dosyaları.
- **Dil:** Türkçe / İngilizce, Görünüm menüsünden.

## Key Features
- **All models:** every pretrained checkpoint of the installed packages (55) plus your own model file; model-specific options (SevenNet fidelity, MACE-MH head, charge and spin) appear when needed.
- **Multi-calculation workflows:** select several calculations; the program orders them, adds required steps (e.g. cell relaxation before EOS, elastic constants or phonons) and chains structures from step to step. Each calculation is marked Yes / Caution / No for the selected model and structure type (bulk, slab / 2D layer, molecule, detected automatically). A pre-run check blocks missing inputs and asks you to confirm cautions. Batch runs over all project structures.
- **Calculations:** single point, geometry optimisation, cell relaxation (in-plane for slabs), EOS, elastic constants (3D Cij along the crystal's axes with VRH moduli, sound velocities, Debye temperature and approximate hardness, Materials Project values beside them; 2D in N/m), NVE / NVT / NPT MD, MSD, RDF, vibrations / ZPE / thermal corrections, phonon bands + DOS + thermal properties, thermal expansion (quasi-harmonic: α, C_p, B(T)), lattice thermal conductivity (third-order force constants, phonon Boltzmann equation; phono3py), IR (MACE-POLAR), NEB / CI-NEB with TS frequency check, dimer TS search, adsorption energies with site search and gas references, surface energy, vacancy formation energy, CHGNet magnetic moments, MACE-POLAR dipoles / Fukui, MACE committee and Orb-v3 uncertainty, an experimental Monte Carlo step (whole-water moves, atom swaps, optional parallel tempering, heat capacity and g(r) with block error bars, a second model watching the forces) and a cluster expansion fitted to the model's energies with fast canonical / semi-grand-canonical Monte Carlo (alloy, dopant and vacancy ordering; needs the optional icet environment), an experimental grand-canonical Monte Carlo step (GCMC: inserts and removes rigid molecules such as water at a given pressure or fugacity; isotherm, mixtures of up to four gases with selectivity, density map). Fine-tuning is done in the second program, MLIP Active Learning Studio.
- **Windows:** a separate compute setup window (model · calculations · workflow), a model catalogue and a compatibility table; every calculation has its own input screen (NEB structure check, adsorption site picking, phonon supercell, MD duration) and its own results page (key numbers, plots, tables; CSV / PNG / SVG export). `summary.md` and `results.json` are written to the job folder.
- **Building structures:** Crystal Builder (space group, cell, asymmetric unit), Molecule Sketcher (drawing or SMILES; into an empty box, onto a surface or into the void of a crystal), slab and defect builder, interface builder (joins two surfaces by lattice matching; a film on a substrate or a periodic stack), online structure search; Materials Studio .xsd and .car files.
- **Language:** Turkish / English from the View menu.
- **AI assistant (optional, off by default):** in AI Settings choose Off, Claude (Anthropic API with your own key) or a local or institutional OpenAI-compatible server (Ollama, LM Studio). Before every question a window shows exactly what will be sent; nothing goes without a click on Send. The key stays in your settings folder and is never written to logs; local paths are shortened. **Interpret Result** checks finished calculations offline (failed jobs, loose fmax, volume change, volume spread across models, EOS, NVE drift) without any AI.

## Structure and trajectory analysis

*Türkçe:* Analiz > Yapı ve yörünge analizi: kendi MD koşularınız ya da başka programların yörüngeleri için 18 analiz ve konuya göre on hazır takım (sıvı, MOF, perovskit, pil, alaşım, yüzey, cam, molekül, kusur, genel). Rapor, CSV ve grafikler proje klasörüne yazılır.

*English:* Analysis > Structure and Trajectory Analysis: 18 analyses and ten ready sets by topic (liquid, MOF, perovskite, battery, alloy, surface, glass, molecule, defect, general) for your own MD runs or trajectories of other programs. Report, CSV and plots go to the project folder.

## Fizik laboratuvarları / Physics laboratories

*Türkçe:* Parçacık Laboratuvarı ile Optik ve Lazer Laboratuvarı 2.4.0'dan başlayarak bu programda değil; ayrı ve ücretsiz bir program olarak sürüyor: **[Physics Campus](https://github.com/atis1672/physics-campus)** (MIT). Bütün sayfalar orada; rehberli deneyler, deney dosyası, katalog, rapor ve olay okuma da var. Windows kurulum dosyası [sürüm sayfasında](https://github.com/atis1672/physics-campus/releases/latest). Workbench projeleri bundan etkilenmez.

*English:* From 2.4.0 the Particle Lab and the Optics & Laser Lab are not in this program; they go on as a separate, free program: **[Physics Campus](https://github.com/atis1672/physics-campus)** (MIT). Every page is there, with guided experiments, experiment files, a catalogue, reports and event reading besides. The Windows installer is on its [release page](https://github.com/atis1672/physics-campus/releases/latest). Workbench projects are not affected.

## MLIP Active Learning Studio (v2.0)

*Türkçe:* Aynı kurulumla gelen ikinci program. Potansiyelinizi **az sayıda DFT hesabıyla** geliştirir: aday yapılar arasında modelin en çok yanıldığı ve birbirine en az benzeyenleri seçer, CASTEP girdilerini hazırlar, "Yap" düğmesiyle bilgisayarınızda kurulu CASTEP'i çalıştırır (ya da **Materials Studio'da yaptığınız** hesabın `.castep` çıktısını okur), MACE'i (ya da SevenNet-0'ı) ince ayarlar ve yeni turu açar. Her seçimin gerekçesi ve makale için yöntem metni taslağı (TR/EN) otomatik yazılır. Başlatmak için `MLIP_Active_Learning.bat` (Linux/macOS: `MLIP_Active_Learning.sh`) ya da MLIP Workbench'te *Aktif Öğrenme > Aktif Öğrenme (ayrı pencerede)*. CASTEP gerekmeden denemek için "Örnekle dene" düğmesi vardır. Kılavuz: [`ACTIVE_LEARNING.md`](ACTIVE_LEARNING.md) (programda **Yardım**).

*English:* A second program in the same installation. It improves your potential with **as few DFT calculations as possible**: it picks the structures where the model is least certain and which differ most from each other, prepares the CASTEP inputs, runs the CASTEP installed on your computer with the "Do it" button (or reads the `.castep` output of the calculation **you run in Materials Studio**), fine-tunes MACE (or SevenNet-0) and opens the next round. Each pick comes with its reason, and a draft methods text (TR/EN) is written for your paper. Start it with `MLIP_Active_Learning.bat` (Linux/macOS: `MLIP_Active_Learning.sh`) or from MLIP Workbench via *Active Learning > Active Learning in Its Own Window*. "Try the example" runs the whole loop without CASTEP. Guide: [`ACTIVE_LEARNING.md`](ACTIVE_LEARNING.md) (in the program: **Help**).

- It **runs your own installed CASTEP** ("Do it" / "Run CASTEP" on the DFT tab; tried with Materials Studio 17.1 on Windows) and still reads results you computed by hand. It does not connect to a cluster. Fine-tuning: MACE, or SevenNet-0 with SevenNet's own trainer.
- **DMol³ (experimental):** DMol3 inputs and `.outmol` reading as a separate DFT engine; checked with real DMol³ 2017 outputs (a molecule, anatase with k-points), not yet with spin-polarised runs.
- **Quantum ESPRESSO:** pw.x inputs with SSSP pseudopotentials (set name and checksums recorded), `.pwo` reading and an HPC package with the pseudopotential files; the program does not run pw.x itself (on Windows use the HPC package). The reader was checked on the official QE 7.3.1 test-suite outputs; the inputs have not yet been run with a real pw.x.
- **VASP and supercomputers:** it can also write VASP inputs (without POTCARs, which you add) and read `vasprun.xml` / `OUTCAR`, one DFT code per project. "Prepare HPC package" puts a round's inputs, a SHA-256 list and an example Slurm script into one zip; results come back partially or all at once, from the window or with `python -m active_learning.cli` (no window needed).
- By default the Active Learning pool takes structures of **at most 300 atoms**, because every pick goes to DFT (a box accepts larger ones as "external only" for a supercomputer); larger structures are refused and a box lists each file with its reason (Turkish or English). The **Workbench has no atom limit**: a 500-atom MOF can be relaxed, run in MD or compared with a reference structure there (*Analysis > Geometry Comparison Report*). *Calculation > Kinetic Monte Carlo (NEB barriers)* turns NEB barriers into a diffusion coefficient and an Arrhenius fit (one tracer, dilute limit).
- Start-to-paper walkthrough: [`docs/WORKFLOW.md`](docs/WORKFLOW.md).
- Honest limits (committee from one foundation model, small validation sets, ASL licences) are listed in the guide.

## Model licences

Licences differ **per checkpoint**. The app shows the licence of the selected checkpoint and asks for your explicit acceptance before the first use of a restricted (ASL) model.

| Family / checkpoint | Licence | Commercial use |
|---|---|---|
| MACE-MP-0 (`small`, `medium`, `large`), `0b`, `0b2`, `0b3`, `medium-mpa-0` | MIT | Yes |
| MACE `small/medium-omat-0`, `mace-matpes-pbe-0`, `mace-matpes-r2scan-0`, `mh-0`, `mh-1` | ASL | **No (academic, non-commercial only)** |
| MACE-OFF23, MACE-POLAR-1, MACE-OMOL-0, MACE-MDP | ASL | **No (academic, non-commercial only)** |
| MACE-ANICC | MIT (per the package docstring) | Yes |
| SevenNet (all 9 checkpoints) | MIT | Yes |
| ORB (Orb-v3 and Orb-v2 families) | Apache-2.0 | Yes |
| MatterSim (`1M`, `5M`) | MIT | Yes |
| CHGNet (`0.3.0`, `r2scan`, `0.2.0`) | BSD-3-Clause (LBNL Modified BSD) | Yes |
| Your own model file | depends on the base model and training data | — |

**Commercial users:** MLIP Active Learning Studio is free for academic use and does not redistribute any model checkpoint. Anyone who needs commercial use must download the models directly from their owners' pages (MACE: github.com/ACEsuit/mace, SevenNet, ORB, MatterSim, CHGNet repositories) under the licence that applies to them, and should prefer MIT / Apache / BSD checkpoints. The ASL checkpoints stay academic-only.

See `THIRD_PARTY_LICENSES.md` for sources and the software licences of the dependencies.

## Environment Variables (Optional)
- `MLIP_STUDIO_ROOT`: Override project root path.
- `MLIP_STUDIO_ENVS`: Folder that contains the model environments (default `%LOCALAPPDATA%\MLIPStudioNext\envs`).
- `MLIP_MACE_PYTHON`, `MLIP_ORB_PYTHON`, `MLIP_SEVENN_PYTHON`, `MLIP_MATTERSIM_PYTHON`, `MLIP_CHGNET_PYTHON`: Explicit Python executables for each MLIP environment.
- `MLIP_SAMPLE_CIF`: Path to a sample `.cif` file opened at start-up.
- `OBSIDIAN_VAULT_DIR`: Target folder for the Markdown/Obsidian export.

## License & Citation
- MLIP Active Learning Studio is licensed under the **MIT License** (`LICENSE`). Model checkpoints keep their own licences (see above).
- Academic citation metadata is available in `CITATION.cff` (GitHub shows it as "Cite this repository").

### Nasıl atıf yapılır / How to cite

*Türkçe:* Programı bir çalışmada kullandıysanız kullandığınız sürümü belirterek atıf yapın. Programda *Yardım > Hakkında > Atıf metnini kopyala* aynı metni verir. Kullandığınız MLIP modellerinin (MACE, ORB, SevenNet, CHGNet, MatterSim) ve DFT programının kendi makalelerine de atıf yapın; Aktif Öğrenme'nin makale paketindeki `references.txt` bunları listeler.

*English:* If you used the program in your work, cite the version you used. In the program, *Help > About > Copy citation* gives the same text. Please also cite the papers of the MLIP models (MACE, ORB, SevenNet, CHGNet, MatterSim) and of the DFT code you used; `references.txt` in the Active Learning paper package lists them.

> Onen, S., Genc, E. (2027). MLIP Active Learning Studio — Materials AI Workbench (version 2.5.0) [Computer software]. https://doi.org/10.5281/zenodo.25628025

```bibtex
@software{onen_genc_mlip_studio_2027,
  author  = {Onen, Serdar and Genc, Emre},
  title   = {{MLIP Active Learning Studio --- Materials AI Workbench}},
  version = {2.5.0},
  year    = {2027},
  doi     = {10.5281/zenodo.25628025},
  url     = {https://github.com/atis1672/mlip_studio_next},
  license = {MIT}
}
```

*Türkçe:* DOI (Zenodo), bütün sürümler, hep en yenisine gider: [10.5281/zenodo.25628025](https://doi.org/10.5281/zenodo.25628025); yalnız v2.4.0: [10.5281/zenodo.25628026](https://doi.org/10.5281/zenodo.25628026). Belirli bir sürüme atıf yaparken o sürümün DOI'sini yazabilirsiniz. 2.3.0 ve öncesinin DOI'si yoktur.

*English:* DOI (Zenodo), all versions, always leads to the newest: [10.5281/zenodo.25628025](https://doi.org/10.5281/zenodo.25628025); v2.4.0 only: [10.5281/zenodo.25628026](https://doi.org/10.5281/zenodo.25628026). To cite one particular version you can give its own DOI. 2.3.0 and earlier have no DOI.

## Yazar mührü / Seal of the authors

`bccf7d09cd0cebdfd0035e91b701fa9aba30803d8672672aa6f4c4a2dc5e4fd4`

*Türkçe:* Bu, yalnız yazarların bildiği bir cümlenin SHA-256 özetidir (UTF-8). Programda hiçbir işlevi yoktur, bilgi toplamaz ve bir yere bağlanmaz. Yazarlık tartışılırsa cümle açıklanır ve herkes aynı özeti verdiğini sınayabilir: `python -c "import hashlib; print(hashlib.sha256(input().encode('utf-8')).hexdigest())"`.

*English:* The SHA-256 (UTF-8) of a sentence kept private by the authors. It has no function in the program, collects nothing and connects to nothing. If the authorship is ever disputed the sentence is disclosed, and anyone can check with the command above that it gives this value.
