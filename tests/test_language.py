"""Spelling and simple grammar of every text the program shows, Turkish and English, and Russian once there are Russian texts.

    python tests/test_language.py             all checks; prints the file, the line and the text of each finding
    python tests/test_language.py --unknown   only the words that no dictionary knows, ready for tests/language/words_*.txt

A new word of physics or a name that is right: add it to words_tr.txt, words_en.txt or words_common.txt in tests/language.
The rules run everywhere. The dictionaries need hunspell (Ubuntu: sudo apt install hunspell hunspell-tr hunspell-en-gb hunspell-ru);
without it, on Windows for example, the spelling part is skipped. On GitHub's Linux machine it must be there. No window is opened.
What the check can and cannot see is written in tests/langcheck.py.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import langcheck as L  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")          # a Windows console (cp1254) cannot show every letter
# word lists for the search and the voice commands (typed without accents on purpose) and self-tests without texts for people
SKIP = ("commands.py", "words.py", "find_command.py", "selfcheck.py", "guicheck.py", "project_memory.py")
results = []


def check(name, cond, found=()):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)
    for line in list(found)[:40]:
        print("     " + line.replace(L.HOLE, "{}"))


texts = L.program_texts(skip=SKIP)
unknown = L.unknown_words(texts)
if "--unknown" in sys.argv:
    for (w, lang), places in (unknown or {}).items():
        print(f"{lang}  {w}    {places[0]}")
    sys.exit(0 if unknown is not None else 1)

# ---------------------------------------------------------------------------------- the check itself finds errors put in on purpose
WRONG = {
    "tr": ["Herşey kaydedildi, pencere kapanabilir.", "Dosya yada klasör seçin.", "Bir kaç dakika sürebilir.", "Hesap durdurulsunmu?",
           "Önce bir yapı seçin, sonra çalıştırabilirsin.", "Yapıyı seçin , sonra çalıştırın.", "Dosya bulunamadı.Yeniden deneyin.",
           "Ölçüm hatası %5'den küçüktür.", "Sıcaklığı 300 K'a çıkarın.", "Yapı yüklendi ve ve kaydedildi.", "Lazerin dalgaboyu 632 nm olsun.",
           "Spektrum 1 keV'a kadar uzanır.", "Zincirin özilişki süresi uzun çıktı.", "Yüzeyin salımlılığı düşüktür.", "Film altlığa oturur.", "Alt tabaka etkisi yok.",
           "İki ara yer atomu var.", "Ara yerdeki atom yer değiştirir.", "Olay detektörde görüldü.", "Noktalara bir doğru uydurun.", "Tepe uydurulamadı.",
           "Oran 0.5 olunca eğri düzleşir.", "Kayma 0.2–0.5 Å arasındadır.", "Değeri 2.5'e çıkarın.", "Hacim oranı {a:.4g}'ten büyük olmalı."],
    "en": ["The the pressure list is empty.", "A adsorbate sits on the surface.", "Choose an slab from the list.", "Open the file , then run it.",
           "The run ended.Start again.", "The energy is lower then the barrier."],
    "ru": ["Файл файл уже существует.", "Сравните с значением программы.", "Расчёт завершён.Запустите снова.", "Об температуре см. справку.", "Отношение равно 0.5 при нуле."],
}
RIGHT = {
    "tr": ["Tek tek bakın; adım adım ilerler. 6'da, 5'ten, 100'e, 0,80'dir, 10 000'e.", "1 eV'ta ya da 300 K'de, 2,5 GeV'de; Install.bat'ı çalıştırın.",
           "COD'de de vardır; dalga boyu %15 artar.", "Özilinti süresi kısadır, yüzeyin yayıcılığı düşüktür; merkezî limit teoremi 1 keV'e kadar geçerlidir.",
           "Oran 0,5'tir (Python 3.12, sürüm 2.5, tablo 2.3, § 4.1); değerler 0,5; 1,0 ve 2'dir.", "Her element için değer yazın, ör. O=-4.9, Ti=-7.8; 0,25 · 0.25 · 1/4 olur.",
           "Alttaşın üstünde ince film; dalganın alt tarafı.", "Arayer atomu komşusunun yerini alır; arayerdeki atom dedektörde görünür, grafik ara yerleşimde kalır.", "Noktalara bir doğru uyarlayın; uyarlama yakınsadı, buna uydu.", "Hacim oranı {a:.4g} değerinden büyük olmalı; {t} K'de ve {r} m'ye kadar.", "Ayrıntı doi.org/10.5281/zenodo.123 adresinde ve kosu_0.5.csv dosyasında."],
    "en": ["An MLIP cannot give it; an hour, a one-off, a unit, that that is.", "The angle between the a edges of the two cells.", "The ratio is 0.5 for every size."],
    "ru": ["Со значением 5; о температуре; во втором столбце; отношение равно 0,5."],
}
missed = [s for lang, S in WRONG.items() for s in S if not L.broken_rules(s, lang)]
false = [f"{s}  {L.broken_rules(s, lang)}" for lang, S in RIGHT.items() for s in S if L.broken_rules(s, lang)]
check("the rules find every planted error and leave right sentences alone", not missed and not false, missed + false)
check("the language of a text is told apart", [L.language_of(t) for t in ("Hücre boyutu ve enerji", "The size of the cell", "Размер ячейки")] == ["tr", "en", "ru"])
check("enough texts are read", len(texts) > 5000, [str(len(texts))])

# --------------------------------------------------------------------------------------------------------- the texts of the program
broken = [f"{place}: {rule}: ...{found}..." for place, t, lang in texts for rule, found in L.broken_rules(t, lang)]
check("rules: words together or apart, siz, endings, doubled words, spaces, decimal comma", not broken, broken)
boy = L.size_written_boy(skip=SKIP)
check('"size" is "boyut" in Turkish, not "boy"', not boy, boy)

if unknown is None:
    need = bool(os.environ.get("GITHUB_ACTIONS")) and sys.platform.startswith("linux")
    print("SKIP spelling: hunspell or a dictionary is not installed")
    if need:
        check("hunspell and its Turkish, English and Russian dictionaries are installed on GitHub", False)
else:
    planted = [("x", "Hesaplama tamamlandıgında fononlerin kuvetleri", "tr"), ("x", "The structre and its temprature", "en"), ("x", "Структуру не удалсоь прочитать", "ru")]
    bad = {w for w, _ in L.unknown_words(planted)}
    check("spelling: planted errors are found in three languages",
          {"tamamlandıgında", "fononlerin", "kuvetleri", "structre", "temprature", "удалсоь"} == bad, [str(sorted(bad))])
    good = [("x", "Fononların saçılması Boltzmann'ın denklemiyle, ENSDF'den ve DFT'ye göredir", "tr"), ("x", "The undulator's phonons and Bessel's zeros", "en")]
    bad = L.unknown_words(good)
    check("spelling: terms of the lists are taken with their endings", not bad, [str(dict(bad))])
    found = [f"{places[0]}: «{w}» ({lang}{', ' + str(len(places)) + ' places' if len(places) > 1 else ''})" for (w, lang), places in unknown.items()]
    check("spelling: every word is in a dictionary or in tests/language", not found, found)

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} passed ({len(texts)} texts)")
sys.exit(1 if failed else 0)
