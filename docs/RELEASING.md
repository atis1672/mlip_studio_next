# Düzeltmeler diğer kopyalara nasıl gider / How fixes reach other copies

<!-- TR -->
## Türkçe

Programın kopyaları kendi kendini düzeltmez. Düzeltme bir kez, bu depoda yapılır ve testlerden geçer; kopyalar onu
GitHub'dan güncelleme olarak alır. Hata raporları da kullanıcının kendi açtığı GitHub sorunlarıyla geri gelir.

### Kopya türleri

| Kopya | Neye bakar | Güncelleme |
|---|---|---|
| Kurulum paketiyle kurulmuş (Windows) | GitHub'daki en yeni **sürüm** (Releases) | Kurulum dosyası indirilir, SHA-256 değeri yayımlananla karşılaştırılır, aynıysa sessiz kurulur, program yeniden açılır |
| `git clone` ile alınmış kaynak kopya | GitHub'da kendi dalındaki **yeni commit'ler** | `git pull --ff-only`; yerel değişiklik ya da gönderilmemiş commit varsa durur, hiçbir şeyin üzerine yazmaz |
| zip ya da başka paket | Releases | Sürüm sayfası açılır |

Açılışta bir kez sorulur: "Program açılışta yeni sürüm olup olmadığını denetlesin mi?". Cevap saklanır, Yardım → Hakkında
bölümünden değiştirilir. Denetim GitHub'a yalnız sürüm bilgisini sorar; kullanıcıdan bilgi gönderilmez. İndirme ve kurma
yalnız kullanıcı "Güncelle" dediğinde olur; "Bu sürümü atla" o sürümü bir daha sormaz.

### Sürüm çıkarmak (kurulum paketi kullananlara ulaşmak için)

`main`'e gönderilen düzeltme git kopyalarına hemen ulaşır. Kurulum paketi kullananlar için yeni sürüm gerekir:

1. `RELEASE_NOTES.md` dosyasının ilk satırına yeni sürümü yazın (`## MLIP Active Learning Studio v2.2.0`) ve
   TR/EN notları yazın. Bu notlar kullanıcının güncelleme penceresinde görünür.
2. `python packaging/bump_version.py 2.2.0` — sürüm numarasını ve tarihi `core/version.py`, `CITATION.cff`,
   `CHANGELOG.md` ve kurulum betiğine yazar.
3. `python tests/test_release.py`, sonra commit, `git tag v2.2.0`, `git push` ve `git push origin v2.2.0`.
4. GitHub Actions kurulum paketini derler, kurar, sınar ve sürümü yayımlar (kurulum dosyası, `.sha256` dosyası,
   notlardaki SHA-256 satırı). Bu adımlardan biri düşerse sürüm yayımlanmaz ve kopyalara hiçbir şey gitmez.
5. Zenodo yeni sürüme kendi DOI'sini verir: README'deki "yalnız v..." satırını onunla güncelleyin. Bütün sürümlerin DOI'si değişmez.

### Hata raporları

Beklenmeyen bir hatada program açık kalır ve "Hata raporu hazırla…" düğmesi çıkar; Yardım → Sorun bildir de aynı
pencereyi açar. Rapor gösterilmeden önce ev klasörü, kullanıcı ve bilgisayar adı ve e-posta adresleri çıkarılır;
kullanıcı metni okur ve düzenler. "GitHub'da sorun aç" doldurulmuş "New issue" formunu tarayıcıda açar; gönderme
kullanıcının GitHub hesabıyla oradaki düğmeye basmasıyla olur. Program hiçbir şeyi kendiliğinden göndermez; sunucu
gerekmez. Raporlar depo sahibinin Issues sayfasında toplanır.

### Sınırlar

- Kurulum paketi güncellemesi yalnız Windows'ta; macOS/Linux kurulum paketi yok.
- Güncelleme model motorlarını (PyTorch, MACE, SevenNet…) yeniden kurmaz. Paket listesi değiştiyse sürüm notları
  "Model motorlarını kur veya onar"ı çalıştırmayı söylemeli; git kopyasında program bunu kendisi söyler.
- Kod imzası (Authenticode) yok: güvence GitHub'ın HTTPS bağlantısı ve yayımlanan SHA-256 değeridir. Windows
  SmartScreen ilk çalıştırmada uyarabilir.
- Hata raporu göndermek GitHub hesabı ister; hesabı olmayan kullanıcı raporu kaydedip e-postayla iletebilir.

<!-- EN -->
## English

Copies of the program do not repair themselves. A fix is made once, in this repository, and passes the tests; the
copies receive it from GitHub as an update. Problem reports come back as GitHub issues that users open themselves.

| Copy | Looks at | Update |
|---|---|---|
| Installed with the setup program (Windows) | the newest **release** on GitHub | the installer is downloaded, its SHA-256 compared with the published one and, if equal, installed silently; the program reopens |
| Source copy from `git clone` | **new commits** on its branch on GitHub | `git pull --ff-only`; stops when there are local changes or unpushed commits, never overwrites |
| zip or other build | Releases | the releases page opens |

At the first start the program asks once whether it may look for updates at start-up; Help > About changes the
answer. The check only reads release information from GitHub and sends nothing about the user. Download and install
happen only when the user presses "Update"; "Skip this version" stops asking about that version.

**Making a release** (to reach installed copies): write `RELEASE_NOTES.md` with the new version on its first line;
run `python packaging/bump_version.py 2.2.0`; run `python tests/test_release.py`; commit, `git tag v2.2.0`, push the
branch and the tag. GitHub Actions builds, installs and tests the installer and publishes the release with its
`.sha256` file; if any step fails nothing is published. Zenodo gives the new version a DOI of its own: update the
"v... only" line in the README; the DOI of all versions stays the same.

**Problem reports:** after an unexpected error the program stays open and offers "Prepare a report…" (also Help >
Report a Problem). The home folder, user and computer names and e-mail addresses are removed before the text is
shown; the user can edit it. "Open a GitHub issue" opens GitHub's filled form; the user submits it. Nothing is sent by
the program and no server is needed.

**Limits:** installer updates are Windows only; the model engines are not reinstalled by an update; there is no code
signature (the safeguard is GitHub's HTTPS and the published SHA-256); sending a report needs a GitHub account.
