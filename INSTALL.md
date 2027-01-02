# MLIP Active Learning Studio — Kurulum / Installation

<!-- TR -->
## Türkçe

### 1. Hangi yolu seçmeliyim?

| Sistem | Önerilen yol | Süre |
|---|---|---|
| **Windows 10/11** | Kurulum sihirbazı `MLIP_Studio_Next_Setup_<sürüm>.exe` ([Releases](https://github.com/atis1672/mlip_studio_next/releases)) | 2 dk (+ model motorları 15–45 dk) |
| Windows (kaynak kod) | `Install.bat` | 15–45 dk |
| **Linux** | `bash installer/install.sh` | 15–45 dk |
| **macOS** (Intel ve Apple Silicon) | `bash installer/install.sh` | 15–45 dk |

Program iki parçadır: **arayüz** (hafif) ve **model motorları** (MACE, ORB, SevenNet, CHGNet, isteğe bağlı MatterSim). Motorlar PyTorch içerdiği için ayrı Python ortamlarında durur (toplam 6–8 GB) ve ilk kurulumda internetten indirilir. Model ağırlıkları ilk hesapta indirilir.

### 2. Gereksinimler

- 64 bit işlemci, **8 GB boş disk**, en az 8 GB RAM (büyük MD için daha fazlası), internet bağlantısı (yalnızca kurulum ve ilk model indirme).
- Varsayılan hesap CPU'dur; GPU gerekmez.
- Windows 10/11. Linux: glibc tabanlı 64 bit dağıtım (Ubuntu 22.04+, Debian 12+, Fedora 38+). macOS 12+.
- Kaynak koddan kurulumda **Python 3.12** ve Tk desteği gerekir (Windows'ta kurulum betiği Python'u kendisi kurar).

### 3. Windows — kurulum sihirbazı (.exe)

1. [Releases](https://github.com/atis1672/mlip_studio_next/releases) sayfasından `MLIP_Studio_Next_Setup_<sürüm>.exe` dosyasını indirin.
2. Çift tıklayın. Dosya imzasız olduğundan Windows SmartScreen uyarı verebilir: **"Daha fazla bilgi" → "Yine de çalıştır"**. İsterseniz sürüm sayfasındaki `.sha256` dosyasıyla bütünlüğü doğrulayın (`certutil -hashfile <dosya> SHA256`).
3. Sihirbaz yönetici izni istemez; kullanıcı hesabınıza kurar (`%LOCALAPPDATA%\Programs\MLIP Active Learning Studio`).
4. Son sayfada **"Model motorlarını şimdi kur"** kutusu işaretliyse bir konsol penceresi açılır ve motorları indirir (Visual C++ Redistributable ve isteğe bağlı MatterSim için Microsoft'un kendi pencereleri açılır; lisanslarını orada onaylarsınız). Sonra da Başlat menüsünden **"Model motorlarını kur / onar"** ile yapabilirsiniz.
5. Masaüstündeki **MLIP Start** kısayoluyla (başlangıç ekranı) ya da Başlat menüsündeki **MLIP Workbench** veya **MLIP Active Learning Studio** ile açın. Motorlar kurulana kadar program açılır ama hesap çalıştırılamaz.
6. Kaldırma: *Ayarlar → Uygulamalar* ya da Başlat menüsü → **Kaldır**. Python ortamları için ayrıca Başlat menüsündeki **"Model motorlarını kaldır"**.

Projeleriniz `Belgeler` değil `~\MLIP Studio Next\projects` klasöründe durur; kaldırma bu klasöre dokunmaz.

**Yönetici izni olmayan bilgisayar (üniversite, kurum).** Program, Python ortamları ve projeler kullanıcı klasörünüze kurulur; bunlar için yönetici izni gerekmez. İzin isteyebilecek iki şey vardır: (1) **Visual C++ Redistributable** bilgisayarda yoksa Microsoft'un kurulumu yönetici ister; çoğu bilgisayarda zaten vardır. Yoksa bilgi işlemden kurmasını isteyin (`https://aka.ms/vc14/vc_redist.x64.exe`), sonra **"Model motorlarını kur / onar"** ile devam edin. (2) İsteğe bağlı **MatterSim** derleme araçları; atlayabilirsiniz, öbür modeller etkilenmez. Kurum, `%LOCALAPPDATA%` altındaki programların çalışmasını engelliyorsa (AppLocker) program açılmaz; bunu yalnız bilgi işlem açabilir. Bu kurulum henüz yönetilen bir kurum bilgisayarında denenmedi; denerseniz sonucu bildirmeniz yeterli.

### 4. Windows — kaynak koddan

`Install.bat` dosyasına çift tıklayın (Python 3.12, Visual C++ Redistributable ve ortamlar kurulur; masaüstü kısayolu eklenir). Başlatmak için `MLIP_Studio_Next.bat`, hata ayıklamak için `MLIP_Studio_Next.bat console`. Kaldırmak için `Uninstall.bat`. Ayrıntılar `README.md` içindedir.

### 5. Linux

```bash
# Ubuntu / Debian (Ubuntu 24.04 Python 3.12 ile gelir; 22.04 için deadsnakes PPA gerekir)
sudo apt update
sudo apt install -y git python3.12 python3.12-venv python3-tk
# Fedora
sudo dnf install -y git python3.12 python3-tkinter

git clone https://github.com/atis1672/mlip_studio_next.git
cd mlip_studio_next
bash installer/install.sh          # ortamları kurur, uygulama menüsüne kısayol ekler
./MLIP_Studio_Next.sh              # programı başlatır
```

**Süper bilgisayar / küme (yalnız komut satırı).** Kümede pencere ve model gerekmez; Aktif Öğrenme'nin HPC paketini açmak, durumunu görmek ve sonuçları içe almak için yalnız komut satırı kurulur (Tkinter yok, model yok, yönetici izni yok, yaklaşık 350 MB):

```bash
git clone https://github.com/atis1672/mlip_studio_next.git
cd mlip_studio_next
bash installer/install.sh --cli-only
~/.local/share/mlip_studio_next/envs/cli/bin/mlip-al status /proje/klasoru
~/.local/share/mlip_studio_next/envs/cli/bin/mlip-al import /proje/klasoru sonuclar.zip
```

Python 3.12 yoksa 3.10 veya daha yenisi de olur (paketler o zaman sabit sürümsüz kurulur). Komutlar: `pack`, `status`, `import`, `goon`, `limits`; ayrıntı `ACTIVE_LEARNING.md` → "VASP, süper bilgisayar paketi ve büyük yapılar".

Başka bir Python 3.12 yolunu `PYTHON=/yol/python3.12 bash installer/install.sh` ile verebilirsiniz. Ortamlar `~/.local/share/mlip_studio_next/envs` altına kurulur. Kurulum betiği çalışması bitince `~/.local/share/applications/mlip-studio-next.desktop` dosyasını oluşturur (uygulama menüsünde görünür).

### 6. macOS (Intel ve Apple Silicon)

```bash
# Homebrew (https://brew.sh) kuruluysa
brew install git python@3.12 python-tk@3.12
git clone https://github.com/atis1672/mlip_studio_next.git
cd mlip_studio_next
bash installer/install.sh
./MLIP_Studio_Next.command         # Finder'dan çift tıklayarak da açılır
```

python.org'daki "macOS 64-bit universal2 installer" Python 3.12 de Tk ile birlikte gelir ve çalışır. İlk açılışta "doğrulanamadı" uyarısı çıkarsa dosyaya **sağ tık → Aç**. MatterSim için Xcode Command Line Tools gerekir: `xcode-select --install`.

### 7. İsteğe bağlı ayarlar

| Değişken | Anlamı |
|---|---|
| `MLIP_STUDIO_ENVS` | Python ortamlarının klasörü |
| `MLIP_WITH_MATTERSIM=1` | Linux/macOS'ta MatterSim'i de kur (derleyici gerekir) |
| `MLIP_LOOSE=1` | Sabit sürüm listesi kurulamazsa sürüm kısıtı olmadan kur (Linux/macOS) |
| `MLIP_<AİLE>_PYTHON` | Bir model ailesi için kendi Python yolunuz (ör. `MLIP_MACE_PYTHON`) |
| `MLIP_STUDIO_ROOT` | Projelerin ve durum dosyalarının kök klasörü |
| `MLIP_DEMO_DATA=1` | Örnek (yapay) verileri göster |
| `HTTPS_PROXY` | Kurumsal ağ vekili |

### 8. Doğrulama

Kurulum sonunda her ortam için bir içe aktarma denemesi yapılır ve özet tablo yazılır. El ile: `python installer/check_env.py gui .` ve `<ortam>/bin/python installer/check_env.py mace`. Programda **Yardım → Hakkında → Sistem bilgisini kopyala** ortamların durumunu gösterir.

### 8b. İsteğe bağlı: icet (küme açılımı)

Workbench'teki "Küme açılımı + MC" adımı için icet ayrı bir ortama kurulur. Install.bat kurulum sırasında sorar (Enter = Hayır); `MLIP_WITH_ICET=1` ile sormadan kurar. icet yalnız kaynak olarak dağıtıldığı için derlenir: Windows'ta Microsoft C++ Build Tools gerekir (MatterSim ile aynı araç; kurulum betiği gerekirse Microsoft'un penceresini açar ve lisansı siz onaylarsınız). Kurulan paketler `installer/requirements/icet.txt` dosyasındadır: icet 4.0 (MPL-2.0), trainstation, numba, pandas, scikit-learn, spglib, ase. Model ortamlarına dokunulmaz; icet yoksa yalnız bu adım çalışmaz ve ne yapılacağını söyler. Başka bir icet kurulumunu `MLIP_ICET_PYTHON` ile gösterebilirsiniz.

### 9. Güncelleme

- Program ilk açılışta bir kez, açılışta güncelleme denetlemeye izin verip vermediğinizi sorar (sonra **Yardım → Hakkında** bölümünden değiştirilir). Denetim GitHub'a yalnız sürüm bilgisini sorar; sizden bilgi gönderilmez. **Help → Güncellemeleri denetle…** her zaman çalışır.
- **.exe sürümü:** güncelleme penceresinde **Güncelle** kurulum dosyasını indirir, SHA-256 değerini sürümle yayımlananla karşılaştırır, aynıysa sessiz kurar ve programı yeniden açar. Projeleriniz korunur. El ile: yeni `Setup.exe` dosyasını çalıştırın.
- **Kaynak kod (git):** pencere GitHub'daki yeni commit'leri gösterir, **Güncelle** `git pull --ff-only` yapar (yerel değişikliğiniz varsa durur). Paket listesi değiştiyse program söyler; o zaman `Install.bat` / `installer/install.sh` komutunu yeniden çalıştırın (güncel ortamlar atlanır).

- Sorun bildirmek: **Yardım → Sorun bildir…** ya da hata kutusundaki **Hata raporu hazırla…**. Rapor kişisel bilgiler çıkarılmış olarak gösterilir; isterseniz GitHub'da sorun olarak açarsınız (GitHub hesabı gerekir). Program hiçbir şeyi kendiliğinden göndermez. Ayrıntı: [`docs/RELEASING.md`](docs/RELEASING.md).

### 10. Kaldırma

Windows: yukarıya bakın. Linux/macOS: `bash installer/uninstall.sh` ortamları ve kısayolu siler; program klasörü, projeleriniz ve `~/.mlip_studio` ayarları silinmez.

### 11. Sorunlar

Yardım → **SSS** sekmesine ya da `install_log.txt` dosyasına bakın. Sık görülenler: `_tkinter` yok (Tk paketini kurun), `WinError 126` (Visual C++ Redistributable), MatterSim derlenemedi (derleyici eksik).

<!-- EN -->
## English

### 1. Which route should I take?

| System | Recommended route | Time |
|---|---|---|
| **Windows 10/11** | Setup wizard `MLIP_Studio_Next_Setup_<version>.exe` ([Releases](https://github.com/atis1672/mlip_studio_next/releases)) | 2 min (+ model engines 15–45 min) |
| Windows (source) | `Install.bat` | 15–45 min |
| **Linux** | `bash installer/install.sh` | 15–45 min |
| **macOS** (Intel and Apple Silicon) | `bash installer/install.sh` | 15–45 min |

The program has two parts: the **interface** (light) and the **model engines** (MACE, ORB, SevenNet, CHGNet, optional MatterSim). The engines contain PyTorch, so they live in separate Python environments (6–8 GB in total) that are downloaded during installation. Model weights are downloaded on the first calculation.

### 2. Requirements

- 64-bit CPU, **8 GB free disk**, at least 8 GB RAM (more for large MD), internet (installation and first model download only).
- Calculations run on CPU by default; no GPU needed.
- Windows 10/11. Linux: a 64-bit glibc distribution (Ubuntu 22.04+, Debian 12+, Fedora 38+). macOS 12+.
- Installing from source needs **Python 3.12** with Tk support (on Windows the installer script installs Python itself).

### 3. Windows — setup wizard (.exe)

1. Download `MLIP_Studio_Next_Setup_<version>.exe` from the [Releases](https://github.com/atis1672/mlip_studio_next/releases) page.
2. Double-click it. The file is unsigned, so Windows SmartScreen may warn: **"More info" → "Run anyway"**. You can verify integrity with the `.sha256` file on the release page (`certutil -hashfile <file> SHA256`).
3. The wizard needs no administrator rights; it installs for your user (`%LOCALAPPDATA%\Programs\MLIP Active Learning Studio`).
4. If **"Install model engines now"** is ticked on the last page, a console window opens and downloads the engines (Microsoft's own windows open for the Visual C++ Redistributable and optional MatterSim build tools; you accept their licences there). You can also do it later from the Start menu: **"Install / repair model engines"**.
5. Start with the desktop shortcut **MLIP Start** (start screen), or with **MLIP Workbench** or **MLIP Active Learning Studio** in the Start menu. Until the engines are installed the program opens but cannot run calculations.
6. Uninstall: *Settings → Apps*, or Start menu → **Uninstall**. For the Python environments use **"Remove model engines"** in the Start menu.

Your projects live in `~\MLIP Studio Next\projects` (not in Documents); uninstalling does not touch that folder.

**A computer without administrator rights (university, institution).** The program, the Python environments and the projects are installed in your user folder; none of that needs administrator rights. Two things may ask for them: (1) the **Visual C++ Redistributable**, if missing, is installed by Microsoft's own setup, which needs an administrator; most computers already have it. If not, ask IT to install it (`https://aka.ms/vc14/vc_redist.x64.exe`), then continue with **"Install / repair model engines"**. (2) The optional **MatterSim** build tools; you can skip them, the other models are unaffected. If the institution blocks programs under `%LOCALAPPDATA%` (AppLocker), the program does not start; only IT can allow it. This installation has not yet been tried on a managed institutional computer; please report the result if you try it.

### 4. Windows — from source

Double-click `Install.bat` (installs Python 3.12, the Visual C++ Redistributable and the environments; adds a desktop shortcut). Start with `MLIP_Studio_Next.bat`, debug with `MLIP_Studio_Next.bat console`. Uninstall with `Uninstall.bat`. See `README.md` for details.

### 5. Linux

```bash
# Ubuntu / Debian (Ubuntu 24.04 ships Python 3.12; 22.04 needs the deadsnakes PPA)
sudo apt update
sudo apt install -y git python3.12 python3.12-venv python3-tk
# Fedora
sudo dnf install -y git python3.12 python3-tkinter

git clone https://github.com/atis1672/mlip_studio_next.git
cd mlip_studio_next
bash installer/install.sh          # installs the environments, adds an application-menu entry
./MLIP_Studio_Next.sh              # starts the program
```

**Supercomputer / cluster (command line only).** On a cluster you need no window and no models; to open Active Learning's HPC package, see its status and import the results only the command line is installed (no Tkinter, no models, no administrator rights, about 350 MB):

```bash
git clone https://github.com/atis1672/mlip_studio_next.git
cd mlip_studio_next
bash installer/install.sh --cli-only
~/.local/share/mlip_studio_next/envs/cli/bin/mlip-al status /path/to/project
~/.local/share/mlip_studio_next/envs/cli/bin/mlip-al import /path/to/project results.zip
```

Without Python 3.12, 3.10 or newer works too (the packages are then installed without fixed versions). Commands: `pack`, `status`, `import`, `goon`, `limits`; details in `ACTIVE_LEARNING.md` → "VASP, the supercomputer package and large structures".

Point to another Python 3.12 with `PYTHON=/path/python3.12 bash installer/install.sh`. The environments go to `~/.local/share/mlip_studio_next/envs`. When it finishes the script creates `~/.local/share/applications/mlip-studio-next.desktop` (shows up in the application menu).

### 6. macOS (Intel and Apple Silicon)

```bash
# with Homebrew (https://brew.sh)
brew install git python@3.12 python-tk@3.12
git clone https://github.com/atis1672/mlip_studio_next.git
cd mlip_studio_next
bash installer/install.sh
./MLIP_Studio_Next.command         # can also be double-clicked in Finder
```

The "macOS 64-bit universal2 installer" Python 3.12 from python.org includes Tk and works too. If a "cannot be verified" warning appears on first start, **right-click → Open**. MatterSim needs the Xcode Command Line Tools: `xcode-select --install`.

### 7. Optional settings

| Variable | Meaning |
|---|---|
| `MLIP_STUDIO_ENVS` | Folder of the Python environments |
| `MLIP_WITH_MATTERSIM=1` | Also install MatterSim on Linux/macOS (needs a compiler) |
| `MLIP_LOOSE=1` | If the pinned list cannot be installed, install without version pins (Linux/macOS) |
| `MLIP_<FAMILY>_PYTHON` | Your own Python for a model family (e.g. `MLIP_MACE_PYTHON`) |
| `MLIP_STUDIO_ROOT` | Root folder for projects and state files |
| `MLIP_DEMO_DATA=1` | Show sample (made-up) data |
| `HTTPS_PROXY` | Proxy on corporate networks |

### 8. Verification

At the end each environment gets an import test and a summary table is printed. By hand: `python installer/check_env.py gui .` and `<env>/bin/python installer/check_env.py mace`. In the program **Help → About → Copy system info** shows the state of the environments.

### 8b. Optional: icet (cluster expansion)

For the Workbench step "Cluster expansion + MC", icet goes into its own environment. Install.bat asks during the install (Enter = No); `MLIP_WITH_ICET=1` installs it without asking. icet is distributed only as source and is compiled: on Windows this needs the Microsoft C++ Build Tools (the same tool as MatterSim; the script opens Microsoft's installer if needed and you accept its licence). The packages are listed in `installer/requirements/icet.txt`: icet 4.0 (MPL-2.0), trainstation, numba, pandas, scikit-learn, spglib, ase. The model environments are not touched; without icet only this step does not run and says what to do. Another icet installation can be named with `MLIP_ICET_PYTHON`.

### 9. Updating

- At the first start the program asks once whether it may check for updates at start-up (change it later in **Help → About**). The check only reads release information from GitHub and sends nothing about you. **Help → Check for Updates…** always works.
- **.exe build:** **Update** in the update window downloads the installer, compares its SHA-256 with the published one and, if equal, installs it silently and reopens the program; your projects are kept. By hand: run the new `Setup.exe`.
- **Source (git):** the window lists new commits on GitHub and **Update** runs `git pull --ff-only` (it stops if you have local changes). If the package lists changed the program says so; then run `Install.bat` / `installer/install.sh` again (up-to-date environments are skipped).

- Reporting a problem: **Help → Report a Problem…** or **Prepare a report…** in the error box. The report is shown with personal details removed; you can open it as a GitHub issue (needs a GitHub account). The program sends nothing by itself. Details: [`docs/RELEASING.md`](docs/RELEASING.md).

### 10. Uninstalling

Windows: see above. Linux/macOS: `bash installer/uninstall.sh` removes the environments and the menu entry; the program folder, your projects and the `~/.mlip_studio` settings stay.

### 11. Problems

See the Help → **FAQ** tab or `install_log.txt`. Common ones: no `_tkinter` (install the Tk package), `WinError 126` (Visual C++ Redistributable), MatterSim failed to build (compiler missing).
