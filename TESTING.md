# Testler / Testing

Amaç: "kaynaktan çalışıyor ama kurulu programda bozuk" türü hataları kullanıcıdan önce yakalamak. / *Goal: catch "works from source, broken in the installed program" bugs before a user does.*

| Katman / Layer | Ne sınar / What it checks | Nerede çalışır / Where |
|---|---|---|
| Birim testleri / Unit tests | `tests/test_workflow.py`, `test_release.py`, `test_active_learning.py` (tam demo turu dahil / incl. a whole demo round), `test_stats.py`, `test_physics.py`, `test_selection_dopt.py`, `test_mc.py`, `test_worker_e2e.py` | Her push: Ubuntu, Windows; macOS elle (Actions > macos > Run workflow) / every push: Ubuntu, Windows; macOS by hand |
| Pencere testi / Window test | `tests/test_active_learning_gui.py` → `active_learning/guicheck.py`: düğmelerle tam tur + dar pencerede satır sarma / a whole round through the buttons + wrapping in a narrow window | Her push: Ubuntu (xvfb) |
| İmla ve basit gramer / Spelling and simple grammar | `tests/test_language.py`, `tests/langcheck.py`; terimler / terms: `tests/language/words_*.txt`. Bilinmeyen doğru bir sözcük listeye eklenir / a right word that is not known is added to a list. hunspell yalnız sınamada (GPL/LGPL/MPL), pakete girmez / used in the test only, not in the package | Her push: Ubuntu / every push: Ubuntu |
| Koruyucu kurallar / Guards | `sys.executable` yalnızca gözden geçirilmiş dosyalarda; iş akışı ve betik bağlantıları / only in reviewed files; workflow wiring (`tests/test_release.py`) | Her push |
| Paket içeriği / Bundle contents | `packaging/check_bundle.py`: ASE biçim modülleri, worker betikleri, AL modülleri paketin içinde mi / ASE format modules, worker scripts, AL modules inside the package | Tag veya elle çalıştırma: Windows |
| Paketlenmiş program / Built program | `"MLIP Active Learning Studio (console).exe" --selftest`: havuz → committee → seçim → DFT girdileri → sahte CASTEP → ince ayar → tur sonu → rapor → CIF | Tag veya elle çalıştırma: Windows |
| Kurulu program / Installed program | Sessiz kurulum, sonra `--version`, `--selftest`, `--guitest` (gerçek pencere) / silent install, then the same on the installed program | Tag veya elle çalıştırma: Windows |
| Yayın / Release | Hepsi geçerse release; `.exe`, `.sha256` ve SHA-256 satırı otomatik eklenir / only if all pass; installer, checksum and SHA line are attached automatically | `v*` tag |

**Kendi bilgisayarında / On your computer:** `python tests/local_check.py` — tüm testler, tam tur (penceresiz ve pencereli) ve beş model ortamının import denetimi / all tests, a whole round (with and without a window) and an import check of the five model environments. Gerçek modeller CI için çok büyük olduğundan yalnızca burada sınanır. / *Real models are too large for CI, so only this script covers them.*

**Yayın akışı / Release flow:** `main`'e push → testler yeşil → `git tag vX.Y.Z` → `git push origin vX.Y.Z`. Gerisini CI yapar. Önce denemek için: Actions > release > Run workflow (paketi derler ve sınar, indirilebilir artifact bırakır). / *Push to `main`, wait for green, tag and push the tag; CI does the rest. To try first: Actions > release > Run workflow.*
