# -*- coding: utf-8 -*-
"""Texts of the start screen and of the Workbench guide (Turkish / English)."""
from __future__ import annotations


def _s(tr: str, en: str) -> dict[str, str]:
    return {"tr": tr, "en": en}


GUIDE_STRINGS: dict[str, dict[str, str]] = {
    # ---- start screen -----------------------------------------------------------------------------
    "start_title": _s("MLIP Active Learning Studio", "MLIP Active Learning Studio"),
    "start_tagline": _s("Makine öğrenmeli atomlar arası potansiyellerle (MLIP) malzeme hesapları. Ne yapmak istiyorsunuz?",
                        "Materials calculations with machine-learning interatomic potentials (MLIP). What would you like to do?"),
    "start_example": _s("Örnekle dene", "Try the example"),
    "start_example_d": _s("Kurulu model ya da CASTEP gerekmez. Aktif öğrenme döngüsünü örnek anataz yapılarıyla birkaç dakikada gösterir.",
                          "No installed model or CASTEP needed. Shows the active learning loop on sample anatase structures in a few minutes."),
    "start_wb": _s("Bir yapıyı hesapla", "Calculate a structure"),
    "start_wb_d": _s("MLIP Workbench: yapı dosyasını yükleyin, gevşetin; MD, EOS, elastik sabitler, fonon, g(r), MSD. Makale için sayılar ve grafikler.",
                     "MLIP Workbench: load a structure file and relax it; MD, EOS, elastic constants, phonons, g(r), MSD. Numbers and plots for a paper."),
    "start_al": _s("Modeli DFT ile iyileştir", "Improve a model with DFT"),
    "start_al_d": _s("MLIP Active Learning Studio: yapı havuzu, model komitesi, seçim, CASTEP (ya da Materials Studio sonuçları), ince ayar.",
                     "MLIP Active Learning Studio: structure pool, model committee, selection, CASTEP (or Materials Studio results), fine-tuning."),
    "start_lab": _s("Parçacık ve çekirdek fiziği", "Particle and nuclear physics"),
    "start_lab_d": _s("Çekirdekler ve bozunma, maddeden geçiş, çarpışmalar, hızlandırıcı, kristalde atoma çarpma: canlı 3B, yazılı ve sesli komutla.",
                      "Nuclei and decay, particles through matter, collisions, an accelerator, a hit on a crystal atom: live in 3D, with typed or spoken commands."),
    "start_paper": _s("Makaleye giden yol", "Path to a paper"),
    "start_paper_d": _s("Baştan sona hangi pencerede ne yapılacağını adım adım gösterir.",
                        "Shows step by step what to do in which window, from start to finish."),
    "start_continue": _s("Son çalışmaya devam", "Continue recent work"),
    "start_cont_wb": _s("Workbench: {n}", "Workbench: {n}"),
    "start_cont_al": _s("Aktif Öğrenme: {n} (tur {r})", "Active Learning: {n} (round {r})"),
    "start_none": _s("Henüz kayıtlı bir çalışma yok.", "No saved work yet."),
    "start_lang": _s("Dil", "Language"),
    "start_err": _s("Pencere açılamadı:\n{msg}", "The window could not be opened:\n{msg}"),
    "start_close": _s("Kapat", "Close"),
    # ---- path to a paper --------------------------------------------------------------------------
    "start_paper_intro": _s("Önerilen yol. Her adımın başında hangi pencerede yapıldığı yazar; gerekmeyen adımı atlayabilirsiniz.",
                            "Suggested path. Each step starts with the window it is done in; skip any step you do not need."),
    "start_paper_wb_relax": _s("Workbench: Yapınızı yükleyin ve iki üç modelle gevşetin. Hücre parametrelerini deney ya da DFT değerleriyle karşılaştırın, en yakın modeli seçin.",
                               "Workbench: Load your structure and relax it with two or three models. Compare the cell parameters with experiment or DFT and pick the closest model."),
    "start_paper_wb_md": _s("Workbench: Seçtiğiniz modelle kısa bir MD (NVT, 300 K) çalıştırın. Yapı dağılmıyorsa model bu sıcaklıkta kararlıdır.",
                            "Workbench: Run a short MD (NVT, 300 K) with the chosen model. If the structure holds together, the model is stable at this temperature."),
    "start_paper_al_send": _s("Model yetmiyorsa: Workbench sonuç penceresinde \"MD karelerini Aktif Öğrenme'ye gönder\" düğmesine basın; kareler Workbench'teki Aktif Öğrenme sekmesinde açılır.",
                              "If the model is not good enough: press \"Send MD frames to Active Learning\" in the Workbench results window; the frames open in the Workbench's Active Learning tab."),
    "start_paper_al_round": _s("Aktif Öğrenme: Komite, seçim, CASTEP (ya da Materials Studio sonuçlarını içe alın) ve ince ayar. Çoğu zaman 1–3 tur yeter; \"Şu an ne yapmalıyım?\" kutusu sıradaki işi söyler.",
                               "Active Learning: committee, selection, CASTEP (or import Materials Studio results) and fine-tuning. One to three rounds are usually enough; the \"What should I do now?\" box names the next job."),
    "start_paper_wb_model": _s("Aktif Öğrenme: \"İnce ayarlı modeli Workbench'te kullan\" düğmesiyle yeni modeli Workbench'e geçirin.",
                               "Active Learning: press \"Use the fine-tuned model in Workbench\" to take the new model to the Workbench."),
    "start_paper_wb_paper": _s("Workbench: Makale hesaplarını yapın (EOS, elastik sabitler, fonon, MD ile g(r) ve MSD). Yayına girecek sayıları birkaç DFT hesabıyla kontrol edin.",
                               "Workbench: Run the calculations for the paper (EOS, elastic constants, phonons, g(r) and MSD from MD). Spot-check the numbers that go into the paper with a few DFT calculations."),
    "start_paper_al_package": _s("Aktif Öğrenme: \"Makale paketi hazırla\" yöntem metnini, tur özetini ve atıfları bir klasöre yazar. Yöntem metnini göndermeden önce kendiniz okuyun.",
                                 "Active Learning: \"Prepare paper package\" writes the method text, the round summary and the citations into a folder. Read the method text yourself before submitting."),
    # ---- Workbench guide --------------------------------------------------------------------------
    "guide_box": _s("Şu an ne yapmalıyım?", "What should I do now?"),
    "guide_do": _s("Yap", "Do it"),
    "guide_hide": _s("Rehberi gizle", "Hide guide"),
    "guide_hidden": _s("Rehber gizlendi. Geri açmak için: Yardım → Rehberi göster.", "Guide hidden. To show it again: Help → Show Guide."),
    "guide_sample": _s("Örnek yapıyı yükle", "Load the sample structure"),
    "guide_skip": _s("Bu adımı atla", "Skip this step"),
    "guide_step_load": _s("1 Yapı yükle", "1 Load structure"),
    "guide_step_relax": _s("2 Gevşet", "2 Relax"),
    "guide_step_md": _s("3 Kısa MD", "3 Short MD"),
    "guide_step_send": _s("4 Aktif Öğrenme'ye gönder", "4 Send to Active Learning"),
    "guide_step_paper": _s("5 Makale hesapları", "5 Paper calculations"),
    "guide_load": _s("Hoş geldiniz. İlk adım bir yapı dosyası yüklemek (CIF, xyz, POSCAR). İlk kez mi kullanıyorsunuz? \"Örnek yapıyı yükle\" ile 12 atomluk anataz TiO₂ ile başlayın. Kendi dosyanız için \"Yap\" düğmesine basın.",
                     "Welcome. The first step is to load a structure file (CIF, xyz, POSCAR). First time? Start with the 12-atom anatase TiO₂ through \"Load the sample structure\". For your own file press \"Do it\"."),
    "guide_relax": _s("Yapıyı gevşetin. \"Yap\" Hesap kurulumunu açar ve \"{calc}\" hesabını seçer. Modeli kontrol edin (seçili model çoğu kristal için iyi bir başlangıçtır) ve Çalıştır'a basın.",
                      "Relax the structure. \"Do it\" opens Compute Setup with \"{calc}\" selected. Check the model (the selected one is a good start for most crystals) and press Run."),
    "guide_md": _s("Kısa bir MD çalıştırın. \"Yap\" Hesap kurulumunda MD · NVT hesabını seçer (varsayılan 300 K, 2000 adım). Çalıştır'a basın. MD, yapının bu sıcaklıkta kararlı olup olmadığını gösterir ve Aktif Öğrenme için kareler üretir.",
                   "Run a short MD. \"Do it\" selects MD · NVT in Compute Setup (default 300 K, 2000 steps). Press Run. The MD shows whether the structure is stable at this temperature and makes frames for Active Learning."),
    "guide_send": _s("MD bitti; sonuç penceresinde sıcaklık ve enerjiye bakın. Model yetmiyorsa \"Yap\" MD karelerini Aktif Öğrenme'ye gönderir; Workbench'teki Aktif Öğrenme sekmesi açılır ve model orada DFT ile iyileştirilir. Gerekmiyorsa \"Bu adımı atla\".",
                     "The MD is done; check temperature and energy in the results window. If the model is not good enough, \"Do it\" sends the MD frames to Active Learning; the Active Learning tab of the Workbench opens and the model is improved there with DFT. Otherwise press \"Skip this step\"."),
    "guide_paper": _s("Temel yol tamam. \"Yap\" Hesap kurulumunu açar: makale için EOS, elastik sabitler, fonon ya da daha uzun MD ile g(r) ve MSD seçin. Baştan sona yol: Yardım → Makaleye giden yol.",
                      "The basic path is done. \"Do it\" opens Compute Setup: for a paper choose EOS, elastic constants, phonons, or a longer MD for g(r) and MSD. The whole path: Help → Path to a Paper."),
    "guide_running": _s("Hesap sürüyor. Bitince bu kutu sıradaki adımı söyler.", "A calculation is running. When it ends, this box names the next step."),
    "guide_sample_err": _s("Örnek yapı yazılamadı:\n{msg}", "The sample structure could not be written:\n{msg}"),
}

# Menu entries are English literals translated through UI_PAIRS.
GUIDE_UI_PAIRS: list[tuple[str, str]] = [
    ("Show Guide", "Rehberi göster"),
    ("Path to a Paper...", "Makaleye giden yol..."),
]
