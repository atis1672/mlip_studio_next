"""MLIP Active Learning Studio - Tkinter window.

One screen, one question: "what do I do now?". The big button always runs the next step; the
tabs show details. Long jobs run in a thread and report through a queue, so the window never
freezes. All logic lives in engine.ALSession; this file only draws and calls it.
"""
from __future__ import annotations

import os
import queue
import re
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from active_learning import demo, dft_runner
from active_learning.backends import Cancelled, ModelBackend
from active_learning.engine import ALSession, SessionError
from active_learning.labeled import load_labeled, split_roles
from active_learning.mc import MCParams, mc_lines
from active_learning.lang import save_language, shared_language
from ui import icons as _icons, theme as _theme
from active_learning.finetune import DemoFineTuner, FineTuneConfig, MaceFineTuner
from active_learning.pool import load_structures, rattle_variants, strain_variants
from active_learning.profile import DFTProfile
from core.project_dialogs import ask_new_project, ask_open_project
from active_learning.project import (ALProject, ProjectError, create_named, default_projects_root, folder_name_for,
                                     list_projects, resolve_project_folder)
from active_learning.report import conservation_lines, statistics_lines, symmetry_lines, tune_summary_lines
from active_learning.selection import SelectionParams, suggest_thresholds
import json
import time
from services.i18n.decimals import shown
from ui.textsize import fnt

TXT = {
    "tr": {
        "title": "MLIP Active Learning Studio", "new": "Yeni proje", "open": "Proje aç", "demo": "Örnekle dene (CASTEP gerekmez)",
        "steps": ["Havuz", "Modeller", "Belirsizlik", "Seçim", "DFT", "İnce ayar", "Rapor"],
        "now": "Şu an ne yapmalıyım?", "step_of": "adım {k}/{n}", "go": "Yap", "cancel": "İptal", "ready": "Hazır.",
        "add_files": "Dosya ekle…", "add_var": "Titreştirilmiş/gerilmiş kopyalar ekle", "pool_info": "Havuz",
        "committee": "Komite modelleri (en az 2)", "run_com": "Komiteyi çalıştır",
        "n_select": "Seçilecek yapı sayısı", "n_valid": "Doğrulama yapısı sayısı", "select": "Seçimi yap", "method": "Seçim yöntemi", "m_committee": "Komite sapması (varsayılan)", "m_dopt": "D-optimallik (deneysel)",
        "dft": "DFT profili", "prep": "CASTEP girdilerini hazırla", "load": "CASTEP çıktılarını yükle…",
        "folder": "Klasörü aç", "tune": "İnce ayarı çalıştır", "finish": "Turu bitir", "report": "Rapor yaz",
        "col": ("Yapı", "Durum", "Belirsizlik", "Neden"), "nofiles": "Önce bir proje açın veya oluşturun.",
        "err": "Hata", "err_hint": "Ayrıntı Log sekmesinde. Hata bildirirken Log'u ve ~/.mlip_active_learning_error.log dosyasını ekleyin.", "done": "Bitti.", "need_project": "Önce proje açın.", "project_name": "Proje adı",
        "added": "{a} yapı eklendi, {d} kopya, {r} reddedildi.", "rej_title": "Havuza eklenemeyen yapılar", "dft_code": "DFT kodu", "prep_vasp": "VASP girdilerini hazırla", "load_vasp": "VASP çıktılarını yükle (vasprun.xml / OUTCAR)…", "hpc_pack": "HPC paketi hazırla (süper bilgisayar)…", "hpc_import": "Dış sonuçları içe al (zip / klasör)…", "hpc_done": "HPC paketi hazır: {z}\n{n} iş ({c}). Tur, sonuçlar gelene kadar bekler; program kapatılabilir.\nKümede: sbatch --array=1-{n} submit_slurm.sh (#SBATCH satırlarını düzenleyin).", "hpc_imp": "{ok} sonuç alındı, {bad} reddedildi; eksik {m}.", "hpc_go": "Gelenlerle devam et", "hpc_go_q": "Dış hesapta {m} iş hâlâ eksik. Beklemeyi bırakıp gelen {d} etiketle devam edilsin mi? Eksikler bu turda kullanılmaz.", "hpc_go_none": "Henüz hiç sonuç gelmedi; devam etmek için en az bir etiket gerekir.", "prep_dmol": "DMol3 girdilerini hazırla (deneysel)", "load_dmol": "DMol3 çıktılarını yükle (.outmol)…", "dmol_norun": "DMol3 bu programdan çalıştırılmaz. Girdileri Materials Studio'da ya da kümede çalıştırın, sonra .outmol dosyalarını yükleyin. DMol3 okuma deneyseldir: gerçek optimizasyon çıktılarıyla (kutuda molekül, k-noktalı anataz) sınandı, spin-polarize hesapla henüz sınanmadı.", "prep_qe": "Quantum ESPRESSO girdilerini hazırla", "load_qe": "QE çıktılarını yükle (.pwo)…", "qe_norun": "Quantum ESPRESSO (pw.x) bu programdan çalıştırılmaz. Girdileri Linux makinede ya da kümede çalıştırın (\"HPC paketi hazırla\"; Windows'ta pw.x kurmak zahmetlidir), sonra .pwo dosyalarını yükleyin.", "qe_cut": "QE kesme (Ry): ecutwfc", "qe_rho": "ecutrho", "qe_pp": "Psödopotansiyel klasörü (UPF)", "qe_pp_pick": "Seç…", "qe_pp_note": "Önerilen: SSSP (efficiency). Klasördeki dosyalar girdilerle birlikte pakete kopyalanır; ecutwfc için elementlerinizin SSSP'deki en büyük değerini, ecutrho için 8 katını kullanın.", "vasp_norun": "VASP bu programdan çalıştırılmaz. Girdileri kümede çalıştırın (\"HPC paketi hazırla\") ya da elle çalıştırıp çıktıları yükleyin.", "ext_box": "Büyük yapıları dış hesap (HPC) için havuza al, en çok", "ext_atoms": "atom", "mc_start_max": "MC başlangıç sınırı (atom)", "ext_head": "{n} yapı \"yalnız dış hesap\" olarak havuza alındı: yerel \"Yap\" bunları atlar, HPC paketine girerler.", "ext_tip": "Bu yapıları süper bilgisayarda hesaplayacaksanız Havuz sekmesindeki \"Büyük yapıları dış hesap (HPC) için havuza al\" kutusunu açıp yeniden ekleyin.", "ext_skip": "{n} yapı \"yalnız dış hesap\" olduğu için yerel hesaba alınmadı; HPC paketini kullanın.", "rej_head": "{r} yapı havuza eklenmedi. Nedenleri:", "rej_ok": "Tamam", "rej_wb": "Workbench'i aç", "imp": "{ok} dosya yüklendi, {bad} reddedildi.", "imp_total": "Etiketli yapı sayısı şimdi: {l}.",
        "imp_none": "Hiçbir dosya yüklenmedi, bu yüzden DFT adımında kalındı. Nedenler yukarıdaki REJECTED satırlarında; yanlış tur klasöründen ya da başka bir yapının .castep dosyasını seçmiş olabilirsiniz.",
        "state": "Tur {n} · havuzda toplam {t} yapı · aday {p} · seçili {s} · etiketli {l}",
        "st_names": {"selected": "seçildi", "well_known": "düşük belirsizlik", "flagged": "işaretli", "candidate": "aday", "excluded": "dışarıda", "pool": "havuz", "labeled": "etiketli"},
        "sel_summary": "{sel} yapı seçildi · {wk} düşük belirsizlik (havuz ortancasının altı: alt eşik {lo}) · {fl} işaretli · {ca} aday kaldı. Sıradaki adım: DFT sekmesi.",
        "mc_presets": ("Hızlı deneme", "Normal", "Ayrıntılı"), "mc_preset": "Hazır ayar", "mc_total": "Toplam: {n} × ({eq} + {prod}) = {tot} enerji hesabı",
        "dft_run_box": "DFT'yi bu programdan çalıştır (CASTEP sizde kurulu olmalı)", "dft_script": "CASTEP başlatma dosyası", "dft_browse": "Seç…", "dft_auto": "Otomatik bul",
        "dft_cores": "İşlemci çekirdeği", "dft_run": "CASTEP'i çalıştır", "dft_test": "CASTEP'i sına (2 atomlu Si, birkaç saniye)",
        "dft_found": "Bulundu: {p}", "dft_notfound": "CASTEP başlatma dosyası bulunamadı. \"Seç…\" ile gösterin (Materials Studio: ...\\etc\\CASTEP\\bin\\RunCASTEP.bat).",
        "dft_noscript": "Önce CASTEP başlatma dosyasını seçin.", "dft_noinputs": "Önce \"CASTEP girdilerini hazırla\" düğmesine basın.",
        "dft_warn": "{n} yapı için CASTEP çalışacak (en büyük yapı {atoms} atom, {cores} çekirdek). Süre sistemin boyutuna çok bağlıdır; ilk yapı bitince ölçülen süre gösterilir. Başlatılsın mı?",
        "dft_eta": "İlk yapı {s:.0f} s sürdü; kalan {n} yapı için yaklaşık {m:.0f} dakika (ölçüme dayalı tahmin).",
        "dft_test_ok": "CASTEP çalıştı ({s:.1f} s). Lisans ve başlatma dosyası tamam.", "dft_test_bad": "CASTEP sınaması başarısız: {r}",
        "dft_summary": "CASTEP: {ok} bitti, {sk} atlandı (zaten vardı), {bad} başarısız, {ca} iptal. Başarılı çıktılar içe aktarılıyor.",
        "m_random": "Rastgele (kıyas için)",
        "nval_prev": "Önceki turlardan {v} doğrulama yapısı zaten var ve kullanılacak; bu yüzden yeni doğrulama yapısı sayısı 0. Artırırsanız her biri ek bir DFT hesabıdır.",
        "nval_first": "Doğrulama yapıları ince ayarın gerçekten iyileşip iyileşmediğini ölçer. Her biri ek bir DFT hesabıdır (yaklaşık 5 ile başlayın).",
        "prep_done": "CASTEP girdileri hazır: {n} yapı için (seçilen {s} + doğrulama {v}). Her biri bir DFT hesabıdır.",
        "na_run_castep": "CASTEP'i çalıştırmak için \"Yap\"a basın (DFT sekmesindeki ayarlarla).",
        "use_wb": "İnce ayarlı modeli Workbench'te kullan", "use_wb_none": "Henüz ince ayarlı bir model yok. Önce ince ayarı çalıştırın.",
        "use_wb_missing": "Model dosyası bulunamadı:\n{f}", "use_wb_ok": "Workbench açılıyor. Model, \"Kendi model dosyanız\" olarak seçili gelecek.\n\nKullanılan model: {m}",
        "paper": "Makale paketi hazırla", "paper_figs": "Şekilleri de çiz (PNG + SVG, verisi CSV)", "paper_done": "Makale paketi hazır:\n{f}\n\nZip: {z}\n\nİçindeki yöntem metnini göndermeden önce kendiniz okuyun.",
        "welcome": "Hoş geldiniz.\n\n1. İlk kez mi kullanıyorsunuz? Üstteki \"Örnekle dene\" düğmesine basın. CASTEP gerekmez; tüm döngüyü birkaç dakikada gösterir.\n2. Kendi çalışmanız için \"Yeni proje\": bir ad yazın, sonra Havuz sekmesinden yapı dosyalarınızı (CIF, xyz, MD kareleri) ekleyin.\n3. Önceki çalışmanıza devam etmek için \"Proje aç\" ve listeden projeyi seçin.\n\nHer adımda \"Şu an ne yapmalıyım?\" kutusu bir sonraki işi söyler; \"Yap\" düğmesi onu çalıştırır.",
        "mc_tab": "Monte Carlo", "mc_info": "Seçilen modelle yapıların atomlarını rastgele oynatır (Metropolis kuralı) ve ortaya çıkan yapıları havuza aday olarak ekler. Hangilerinin DFT'ye gideceğine Seçim adımı karar verir. Komiteden ÖNCE çalıştırın. Zincir modele güvenir: model yanlışsa yanlış bölgeleri tarar.",
        "mc_nstart": "Başlangıç yapısı sayısı (havuzun ilk N yapısı)", "mc_model": "Model", "mc_temp": "Sıcaklık (K)", "mc_eq": "Denge adımı (atılır)", "mc_prod": "Üretim adımı",
        "mc_thin": "Her kaç adımda bir kare alınsın", "mc_step": "Başlangıç adım genişliği (Å)", "mc_run": "Monte Carlo'yu çalıştır", "ft_model": "ince ayarlanacak model", "ft_sevenn_note": "SevenNet-0, SevenNet'in kendi ayarlarıyla: yalnız naive, stres ağırlığı kutusu kullanılmaz, öğrenme oranı 0,01 bırakılırsa 0,004", "ft_method": "yöntem", "ft_epochs": "epoch sayısı", "ft_stress": "stres ağırlığı", "ft_lr": "öğrenme oranı", "ft_outputs": "Turun çıktıları",
        "mc_cost": "Enerji hesabı sayısı: başlangıç yapısı × (denge + üretim). Gerçek modelde dakikalar sürebilir; önce küçük sayılarla deneyin.",
        "no_round": "Açık tur yok. Tur, komite çalıştırılınca başlar.",
        "mc_stage": "Monte Carlo yalnızca bir tur başlamadan önce (komite çalışmadan) kullanılabilir. Turu bitirip yeni tura geçince tekrar açılır.",
        "mc_bad": "Ayarlardan biri geçersiz: sayıları ve sınırları (sıcaklık > 0, üretim adımı ≥ seyreltme) kontrol edin.", "mc_added": "Monte Carlo: {a} aday havuza eklendi, {d} kopya, {r} reddedildi.",
        "np_name": "Proje adı", "np_where": "Konum: {p}", "np_change": "Konum değiştir…", "np_create": "Oluştur", "np_cancel": "Vazgeç",
        "np_empty": "Proje adı boş olamaz.", "np_exists": "Bu konumda \"{n}\" adlı bir klasör zaten var. Başka bir ad yazın.",
        "op_where": "Projeler: {p}", "op_hint": "Açmak için bir projeye çift tıklayın.", "op_open": "Aç", "op_other": "Başka klasör…",
        "op_none": "Bu klasörde henüz proje yok. Önce \"Yeni proje\" ile bir proje oluşturun; daha önce başka yerde açtığınız bir projeyi \"Başka klasör…\" ile açabilirsiniz.",
        "op_notproj": "Seçtiğiniz klasörde proje bulunamadı (proje klasöründe project.json dosyası olur).",
        "m_copy": "Kopyala", "m_all": "Tümünü seç", "m_copyall": "Tümünü kopyala", "m_clear": "Temizle", "m_save": "Dosyaya kaydet…",
        "copied": "Panoya kopyalandı.", "m_row": "Satırı kopyala", "m_rows": "Tüm tabloyu kopyala", "sel_empty": "Henüz aday yok: önce yapı havuzunu ve modelleri hazırlayın, sonra seçimi çalıştırın.", "help": "Yardım", "help_missing": "Kılavuz dosyası (ACTIVE_LEARNING.md) bulunamadı. Çevrimiçi: ",
    },
    "en": {
        "title": "MLIP Active Learning Studio", "new": "New project", "open": "Open project", "demo": "Try the example (no CASTEP needed)",
        "steps": ["Pool", "Models", "Uncertainty", "Selection", "DFT", "Fine-tune", "Report"],
        "now": "What should I do now?", "step_of": "step {k} of {n}", "go": "Do it", "cancel": "Cancel", "ready": "Ready.",
        "add_files": "Add files…", "add_var": "Add rattled/strained copies", "pool_info": "Pool",
        "committee": "Committee models (at least 2)", "run_com": "Run committee",
        "n_select": "Structures to select", "n_valid": "Validation structures", "select": "Make the selection", "method": "Selection method", "m_committee": "Committee spread (default)", "m_dopt": "D-optimality (experimental)",
        "dft": "DFT profile", "prep": "Prepare CASTEP inputs", "load": "Load CASTEP outputs…",
        "folder": "Open folder", "tune": "Run fine-tuning", "finish": "Close round", "report": "Write report",
        "col": ("Structure", "Status", "Uncertainty", "Why"), "nofiles": "Open or create a project first.",
        "err": "Error", "err_hint": "Details are in the Log tab. When you report it, attach the Log and the file ~/.mlip_active_learning_error.log.", "done": "Done.", "need_project": "Open a project first.", "project_name": "Project name",
        "added": "{a} added, {d} duplicates, {r} rejected.", "rej_title": "Structures not added to the pool", "dft_code": "DFT code", "prep_vasp": "Prepare VASP inputs", "load_vasp": "Load VASP outputs (vasprun.xml / OUTCAR)…", "hpc_pack": "Prepare HPC package (supercomputer)…", "hpc_import": "Import external results (zip / folder)…", "hpc_done": "HPC package ready: {z}\n{n} jobs ({c}). The round waits for the results; you can close the program.\nOn the cluster: sbatch --array=1-{n} submit_slurm.sh (edit the #SBATCH lines).", "hpc_imp": "{ok} results taken, {bad} refused; {m} missing.", "hpc_go": "Go on with what came back", "hpc_go_q": "{m} external jobs are still missing. Stop waiting and go on with the {d} labels that came back? The missing ones are not used in this round.", "hpc_go_none": "No results have come back yet; at least one label is needed to go on.", "prep_dmol": "Prepare DMol3 inputs (experimental)", "load_dmol": "Load DMol3 outputs (.outmol)…", "dmol_norun": "DMol3 is not run from this program. Run the inputs in Materials Studio or on a cluster, then load the .outmol files. DMol3 reading is experimental: it was checked with real optimisation outputs (a molecule in a box, anatase with k-points), not yet with a spin-polarised run.", "prep_qe": "Prepare Quantum ESPRESSO inputs", "load_qe": "Load QE outputs (.pwo)…", "qe_norun": "Quantum ESPRESSO (pw.x) is not run from this program. Run the inputs on a Linux machine or a cluster (\"Prepare HPC package\"; pw.x is awkward to install on Windows), then load the .pwo files.", "qe_cut": "QE cut-off (Ry): ecutwfc", "qe_rho": "ecutrho", "qe_pp": "Pseudopotential folder (UPF)", "qe_pp_pick": "Choose…", "qe_pp_note": "Recommended: SSSP (efficiency). The folder's files are copied into the package with the inputs; use the largest SSSP value of your elements for ecutwfc and 8 times it for ecutrho.", "vasp_norun": "VASP is not run from this program. Run the inputs on a cluster (\"Prepare HPC package\") or by hand and load the outputs.", "ext_box": "Accept large structures for external (HPC) DFT, up to", "ext_atoms": "atoms", "mc_start_max": "MC start limit (atoms)", "ext_head": "{n} structures were added as \"external only\": the local \"Do it\" skips them, they go into the HPC package.", "ext_tip": "If you will compute these structures on a supercomputer, tick \"Accept large structures for external (HPC) DFT\" on the Pool tab and add them again.", "ext_skip": "{n} structures are \"external only\" and were left out of the local run; use the HPC package.", "rej_head": "{r} structures were not added to the pool. Reasons:", "rej_ok": "OK", "rej_wb": "Open the Workbench", "imp": "{ok} files loaded, {bad} rejected.", "imp_total": "Labelled structures now: {l}.",
        "imp_none": "No file was loaded, so the DFT step stays open. The reasons are in the REJECTED lines above; you may have picked a .castep file from another round or another structure.",
        "state": "Round {n} · {t} structures in the pool · candidates {p} · selected {s} · labelled {l}",
        "st_names": {"selected": "selected", "well_known": "low uncertainty", "flagged": "flagged", "candidate": "candidate", "excluded": "excluded", "pool": "pool", "labeled": "labelled"},
        "sel_summary": "{sel} structures selected · {wk} low uncertainty (below the pool median: lower threshold {lo}) · {fl} flagged · {ca} candidates left. Next: the DFT tab.",
        "mc_presets": ("Quick try", "Normal", "Detailed"), "mc_preset": "Preset", "mc_total": "Total: {n} × ({eq} + {prod}) = {tot} energy evaluations",
        "dft_run_box": "Run DFT from this program (CASTEP must be installed on your computer)", "dft_script": "CASTEP start file", "dft_browse": "Browse…", "dft_auto": "Find automatically",
        "dft_cores": "CPU cores", "dft_run": "Run CASTEP", "dft_test": "Test CASTEP (2-atom Si, a few seconds)",
        "dft_found": "Found: {p}", "dft_notfound": "No CASTEP start file was found. Point to it with \"Browse…\" (Materials Studio: ...\\etc\\CASTEP\\bin\\RunCASTEP.bat).",
        "dft_noscript": "Choose the CASTEP start file first.", "dft_noinputs": "Press \"Prepare CASTEP inputs\" first.",
        "dft_warn": "CASTEP will run for {n} structures (largest {atoms} atoms, {cores} cores). The time depends strongly on system size; the measured time is shown after the first structure. Start?",
        "dft_eta": "The first structure took {s:.0f} s; about {m:.0f} minutes for the remaining {n} (estimate from that measurement).",
        "dft_test_ok": "CASTEP ran ({s:.1f} s). Licence and start file work.", "dft_test_bad": "CASTEP test failed: {r}",
        "dft_summary": "CASTEP: {ok} finished, {sk} skipped (already there), {bad} failed, {ca} cancelled. Successful outputs are being imported.",
        "m_random": "Random (for comparison)",
        "nval_prev": "{v} validation structure(s) from earlier rounds already exist and will be used, so the number of new validation structures is 0. Raising it adds one DFT calculation each.",
        "nval_first": "Validation structures measure whether fine-tuning really improves. Each is an extra DFT calculation (start with about 5).",
        "prep_done": "CASTEP inputs ready: {n} structures (selected {s} + validation {v}). Each is one DFT calculation.",
        "na_run_castep": "Press \"Do it\" to run CASTEP (with the settings on the DFT tab).",
        "use_wb": "Use the fine-tuned model in Workbench", "use_wb_none": "There is no fine-tuned model yet. Run the fine-tuning first.",
        "use_wb_missing": "The model file was not found:\n{f}", "use_wb_ok": "Opening Workbench. The model will be selected as your own model file.\n\nModel used: {m}",
        "paper": "Prepare paper package", "paper_figs": "Also draw the figures (PNG + SVG, data as CSV)", "paper_done": "Paper package ready:\n{f}\n\nZip: {z}\n\nRead the method text inside yourself before submitting.",
        "welcome": "Welcome.\n\n1. First time? Press \"Try the example\" above. No CASTEP needed; it shows the whole loop in a few minutes.\n2. For your own work press \"New project\": type a name, then add your structure files (CIF, xyz, MD frames) on the Pool tab.\n3. To continue earlier work press \"Open project\" and pick the project from the list.\n\nAt every step the \"What should I do now?\" box names the next job and \"Do it\" runs it.",
        "mc_tab": "Monte Carlo", "mc_info": "Moves the atoms of the chosen structures at random with the selected model (Metropolis rule) and adds the resulting structures to the pool as candidates. The Selection step decides which go to DFT. Run it BEFORE the committee. The chain trusts the model: where it is wrong, the chain visits wrong regions.",
        "mc_nstart": "Start structures (first N of the pool)", "mc_model": "Model", "mc_temp": "Temperature (K)", "mc_eq": "Equilibration steps (discarded)", "mc_prod": "Production steps",
        "mc_thin": "Keep one snapshot every N steps", "mc_step": "Starting step width (Å)", "mc_run": "Run Monte Carlo", "ft_model": "model to fine-tune", "ft_sevenn_note": "SevenNet-0 with SevenNet's own settings: naive only, the stress-weight box is not used, a learning rate left at 0.01 becomes 0.004", "ft_method": "method", "ft_epochs": "epochs", "ft_stress": "stress weight", "ft_lr": "learning rate", "ft_outputs": "Results of the round",
        "mc_cost": "Energy evaluations: start structures × (equilibration + production). With a real model this can take minutes; try small numbers first.",
        "no_round": "No round is open. A round starts when the committee is run.",
        "mc_stage": "Monte Carlo can only be used before a round starts (before the committee has run). It opens again when you close the round and start the next one.",
        "mc_bad": "One of the settings is not valid: check the numbers and limits (temperature > 0, production steps ≥ thinning).", "mc_added": "Monte Carlo: {a} candidates added to the pool, {d} duplicates, {r} rejected.",
        "np_name": "Project name", "np_where": "Location: {p}", "np_change": "Change location…", "np_create": "Create", "np_cancel": "Cancel",
        "np_empty": "The project name cannot be empty.", "np_exists": "A folder named \"{n}\" already exists here. Type another name.",
        "op_where": "Projects in: {p}", "op_hint": "Double-click a project to open it.", "op_open": "Open", "op_other": "Other folder…",
        "op_none": "There are no projects in this folder yet. Create one with \"New project\"; a project you made elsewhere can be opened with \"Other folder…\".",
        "op_notproj": "No project was found in the folder you chose (a project folder holds a project.json file).",
        "m_copy": "Copy", "m_all": "Select all", "m_copyall": "Copy all", "m_clear": "Clear", "m_save": "Save to file…",
        "copied": "Copied to clipboard.", "m_row": "Copy row", "m_rows": "Copy whole table", "sel_empty": "No candidates yet: prepare the structure pool and the models, then run the selection.", "help": "Help", "help_missing": "The guide file (ACTIVE_LEARNING.md) was not found. Online: ",
    },
}
# Theme switch (shared with the start screen and the Workbench, ui/theme.py)
TXT["tr"].update({"theme": "Tema", "th_light": "Açık", "th_dark": "Koyu", "th_system": "Sistem"})
TXT["en"].update({"theme": "Theme", "th_light": "Light", "th_dark": "Dark", "th_system": "System"})
PRESETS = [("MACE-MP medium", {"label": "MACE-MP-medium", "family": "MACE_MP", "variant": "medium"}),
           ("MACE-MP small", {"label": "MACE-MP-small", "family": "MACE_MP", "variant": "small"}),
           ("SevenNet 7net-0", {"label": "SevenNet-7net-0", "family": "SevenNet", "variant": "7net-0"}),
           ("ORB v3 conservative (MPA)", {"label": "ORB-v3-conservative-inf-mpa", "family": "ORB", "variant": "orb-v3-conservative-inf-mpa"}),
           ("MatterSim 5M", {"label": "MatterSim-5M", "family": "MatterSim", "variant": "MatterSim-v1.0.0-5M"}),
           ("CHGNet 0.3.0", {"label": "CHGNet-0.3.0", "family": "CHGNet", "variant": "0.3.0"})]
SETTINGS = Path.home() / ".mlip_active_learning.json"


def _num(text, default: float) -> float:
    """A typed number, with a decimal comma or a point; an empty field gives the default."""
    text = str(text).strip().replace(",", ".")
    return float(text) if text else float(default)


class App:
    def __init__(self, root: tk.Misc, host: tk.Misc | None = None):
        """``root``: the program's own window. With ``host`` (a frame inside MLIP Workbench, the "Active Learning
        Workspace" tab) the same window is built in that frame instead: the Workbench keeps its title, size, language
        and theme switches, and its error handler."""
        self.host = host
        self.embedded = host is not None
        self.root, self.lang = (host.winfo_toplevel() if host is not None else root), shared_language()
        root = self.root
        self.session: ALSession | None = None
        self.q: queue.Queue = queue.Queue()
        self.cancel = threading.Event()
        self.busy = False
        self.demo_mode = False
        self.pal = _theme.palette()
        if not self.embedded:
            root.title(TXT[self.lang]["title"])
            from core.app_icon import apply_app_icon; apply_app_icon(root)
            root.geometry("940x760"); root.minsize(640, 520)
            _theme.apply_ttk(root, self.pal)
        self._build()
        if _theme.effective() == "dark":
            _theme.recolor_tree(self.host or root, self.pal, old=_theme.LIGHT)
        if not self.embedded:
            root.report_callback_exception = self._on_callback_error
        root.after(150, self._poll)
        self._refresh()

    def T(self, k):
        return TXT[self.lang][k]

    # ------------------------------------------------------------------ layout
    def _build(self):
        # The whole window scrolls when it is too short for its header and the tabs (a small screen, or the Workbench
        # tab under the Workbench's own bars), so the tabs are never squeezed to nothing; each tab scrolls as well.
        from ui.widgets import ScrollFrame
        self.outer = ScrollFrame(self.host if self.embedded else self.root, padding=0)
        self.outer.pack(fill="both", expand=True)
        from ui import dnd                       # stage 28: files dropped on the window go into the pool
        dnd.register(self.outer, lambda paths: self.add_files([p for p in paths if Path(p).is_file()]))
        r = self.outer.body
        top = ttk.Frame(r, padding=6); top.pack(fill="x")
        from ui.widgets import FlowFrame
        btns = FlowFrame(top, gap=4, bg=_theme.palette()["bg"])           # wraps onto a second line when narrow
        self.btn_new = btns.add(ttk.Button(btns, command=self.new_project))
        self.btn_open = btns.add(ttk.Button(btns, command=self.open_project))
        self.btn_demo = btns.add(ttk.Button(btns, command=self.demo_project))
        self.btn_help = btns.add(ttk.Button(btns, command=self.open_help))
        self.lang_var = tk.StringVar(value=self.lang.upper())
        lang_cb = ttk.Combobox(top, textvariable=self.lang_var, values=["TR", "EN"], width=4, state="readonly")
        self.lang_var.trace_add("write", lambda *_: self._set_lang())
        self.theme_cb = ttk.Combobox(top, width=8, state="readonly")
        if not self.embedded:              # inside the Workbench its own language and theme switches are used
            lang_cb.pack(side="right")
            self.theme_cb.pack(side="right", padx=(0, 6))
        self.theme_cb.bind("<<ComboboxSelected>>", lambda _e: self.set_theme(_theme.MODES[self.theme_cb.current()]))
        btns.pack(side="left", fill="x", expand=True)
        self.state_lbl = ttk.Label(r, padding=(8, 0), justify="left"); self.state_lbl.pack(fill="x")     # with no project open: empty, the box below says it
        self._autowrap(self.state_lbl, r, margin=24)
        box = ttk.LabelFrame(r, padding=8); box.pack(fill="x", padx=8, pady=4); self.now_box = box
        self.now_lbl = ttk.Label(box, wraplength=900, font=fnt("TkDefaultFont", 11, "bold")); self.now_lbl.pack(side="left", fill="x", expand=True)
        box.bind("<Configure>", lambda e: self.now_lbl.config(wraplength=max(200, e.width - 260)))
        self.go_btn = ttk.Button(box, command=self.do_next, style="Accent.TButton"); self.go_btn.pack(side="right")
        self.cancel_btn = ttk.Button(box, command=self.cancel.set, state="disabled"); self.cancel_btn.pack(side="right", padx=6)
        # the progress bar sits at the bottom and is packed before the notebook, so a short window never pushes it out
        self.prog = ttk.Progressbar(r, mode="indeterminate")                # on the window only while something runs (_busy)
        # height: the tabs keep at least ~340 px to work in; on a short window the whole panel scrolls instead of
        # squeezing them (inside the Workbench the header, steps and guide box above take the rest)
        self.nb = ttk.Notebook(r, height=340); self.nb.pack(fill="both", expand=True, padx=8, pady=4)
        # every tab scrolls when its content is taller than the window (nothing at the bottom is cut off)
        from ui.widgets import ScrollFrame
        self.tabs = [ScrollFrame(self.nb, padding=8) for _ in range(6)]
        for t in self.tabs:
            self.nb.add(t, text="")
        self._tab_pool(self.tabs[0].body); self._tab_models(self.tabs[1].body); self._tab_select(self.tabs[2].body)
        self._tab_dft(self.tabs[3].body); self._tab_tune(self.tabs[4].body); self._tab_log(self.tabs[5].body)
        self.mc_tab = ScrollFrame(self.nb, padding=8)        # shown after "Models"; the other tabs keep their list positions
        self.nb.insert(2, self.mc_tab, text="")
        self._tab_mc(self.mc_tab.body)

    def _tab_pool(self, f):
        from ui.widgets import FlowFrame
        row = FlowFrame(f, gap=6, bg=_theme.palette()["bg"]); row.pack(fill="x", pady=(0, 4))     # one row; a second only when narrow
        self.b_add = row.add(ttk.Button(row, command=self.add_files))
        self.b_var = row.add(ttk.Button(row, command=self.add_variants))
        lr = ttk.Frame(f); lr.pack(anchor="w", pady=(2, 4))
        self.ext_on = tk.BooleanVar(value=False); self.ext_max = tk.IntVar(value=2000)
        self.c_ext = ttk.Checkbutton(lr, variable=self.ext_on, command=self._save_limits); self.c_ext.pack(side="left")
        sp = ttk.Spinbox(lr, from_=301, to=100000, increment=100, textvariable=self.ext_max, width=7, command=self._save_limits); sp.pack(side="left", padx=4)
        sp.bind("<FocusOut>", lambda _e: self._save_limits())
        self.l_ext_atoms = ttk.Label(lr); self.l_ext_atoms.pack(side="left")
        self.pool_lbl = ttk.Label(f, justify="left"); self.pool_lbl.pack(anchor="w", pady=6)
        self._autowrap(self.pool_lbl, f)
        self.welcome_lbl = ttk.Label(f, wraplength=700, justify="left", padding=8); self.welcome_lbl.pack(anchor="w", pady=10)
        f.bind("<Configure>", lambda e: self.welcome_lbl.config(wraplength=max(300, e.width - 40)), add="+")

    def _tab_models(self, f):
        self.l_com = ttk.Label(f); self.l_com.pack(anchor="w")
        self.preset_vars = []
        for name, _m in PRESETS:
            v = tk.BooleanVar(value=name in ("MACE-MP medium", "SevenNet 7net-0")); self.preset_vars.append(v)
            v.trace_add("write", lambda *_a: self._save_committee_choice())
            ttk.Checkbutton(f, text=name, variable=v).pack(anchor="w")
        self.b_runcom = ttk.Button(f, command=self.run_committee); self.b_runcom.pack(anchor="w", pady=8)

    def _tab_mc(self, f):
        self.mc_info = ttk.Label(f, justify="left"); self.mc_info.pack(anchor="w", pady=(0, 6))
        self._autowrap(self.mc_info, f)
        prow = ttk.Frame(f); prow.pack(fill="x", pady=(0, 4))
        self.mc_preset_lbl = ttk.Label(prow); self.mc_preset_lbl.pack(side="left")
        self.mc_preset_btns = []
        for k in range(3):
            b = ttk.Button(prow, command=lambda k=k: self._mc_preset(k)); b.pack(side="left", padx=3); self.mc_preset_btns.append(b)
        grid = ttk.Frame(f); grid.pack(fill="x")
        self.mc_vars, self.mc_lbls = {}, {}
        for r, (key, lab, dflt) in enumerate((("n", "mc_nstart", "1"), ("t", "mc_temp", "300"), ("eq", "mc_eq", "20"), ("prod", "mc_prod", "100"),
                                              ("thin", "mc_thin", "10"), ("step", "mc_step", "0.05"))):
            self.mc_lbls[key] = ttk.Label(grid, wraplength=420, justify="left"); self.mc_lbls[key].grid(row=r, column=0, sticky="w", pady=2)
            self.mc_vars[key] = tk.StringVar(value=dflt)
            ttk.Entry(grid, textvariable=self.mc_vars[key], width=9).grid(row=r, column=1, sticky="w", padx=6, pady=2)
            self.mc_vars[key].trace_add("write", lambda *_a: self._mc_total())
        row = ttk.Frame(f); row.pack(fill="x", pady=4)
        self.mc_lbl_model = ttk.Label(row); self.mc_lbl_model.pack(side="left")
        self.mc_model = ttk.Combobox(row, state="readonly", width=22, values=[n for n, _m in PRESETS]); self.mc_model.pack(side="left", padx=6)
        self.mc_model.current(0)
        self.b_mc = ttk.Button(f, command=self.run_mc); self.b_mc.pack(anchor="w", pady=6)
        self.mc_cost = ttk.Label(f, justify="left"); self.mc_cost.pack(anchor="w")
        self._autowrap(self.mc_cost, f)
        self.mc_total = ttk.Label(f, justify="left", font=fnt("TkDefaultFont", 10, "bold")); self.mc_total.pack(anchor="w", pady=(2, 0))
        self.mc_res = ttk.Label(f, justify="left"); self.mc_res.pack(anchor="w", pady=8)
        self._autowrap(self.mc_res, f)

    MC_PRESETS = (("20", "100", "10"), ("200", "1000", "20"), ("500", "2000", "20"))

    def _mc_preset(self, k):
        eq, prod, thin = self.MC_PRESETS[k]
        for key, val in (("eq", eq), ("prod", prod), ("thin", thin)):
            self.mc_vars[key].set(val)

    def _mc_total(self):
        try:
            v = self.mc_vars
            n, eq, prod = max(1, int(v["n"].get())), int(v["eq"].get()), int(v["prod"].get())
            self.mc_total.config(text=self.T("mc_total").format(n=n, eq=eq, prod=prod, tot=n * (eq + prod)))
        except (ValueError, tk.TclError):
            self.mc_total.config(text="")

    def _tab_select(self, f):
        row = ttk.Frame(f); row.pack(fill="x")
        self.l_nsel = ttk.Label(row); self.l_nsel.pack(side="left")
        self.nsel = tk.IntVar(value=5); ttk.Spinbox(row, from_=1, to=200, textvariable=self.nsel, width=5).pack(side="left", padx=6)
        self.b_sel = ttk.Button(row, command=self.do_select); self.b_sel.pack(side="left", padx=6)
        row2 = ttk.Frame(f); row2.pack(fill="x", pady=(4, 0))
        self.l_meth = ttk.Label(row2); self.l_meth.pack(side="left")
        self.meth = ttk.Combobox(row2, state="readonly", width=30, values=("", "")); self.meth.pack(side="left", padx=6)
        self.meth.current(0)
        wrap = ttk.Frame(f); wrap.pack(fill="both", expand=True, pady=6)
        self.tree = ttk.Treeview(wrap, show="headings", height=14, columns=("id", "st", "u", "why"))
        from ui.widgets import EmptyHint
        self._sel_empty = EmptyHint(self.tree, lambda: self.T("sel_empty"))
        for c, w, st, mw in (("id", 95, False, 90), ("st", 105, False, 100), ("u", 110, False, 105), ("why", 420, True, 200)):
            self.tree.column(c, width=w, anchor="w", stretch=st, minwidth=mw)
        ys = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        xs = ttk.Scrollbar(wrap, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side="right", fill="y"); xs.pack(side="bottom", fill="x")
        self.tree.pack(side="left", fill="both", expand=True)
        self.sel_summary = ttk.Label(f, justify="left"); self.sel_summary.pack(fill="x", pady=(0, 4))
        self._autowrap(self.sel_summary, f)
        self.detail = tk.Text(f, height=3, wrap="word", relief="flat", background=self.pal["surface"], foreground=self.pal["ink"],
                              font="TkDefaultFont")
        self.detail.pack(fill="x")
        self.detail.bind("<Key>", lambda e: None if (e.state & 0x4) else "break")
        self.tree.bind("<<TreeviewSelect>>", self._show_detail)
        self.tree.bind("<Button-3>", self._table_menu); self.tree.bind("<Button-2>", self._table_menu)
        self.tree.bind("<Control-c>", lambda e: self._clip("\n".join("\t".join(str(v) for v in self.tree.item(i, "values")) for i in (self.tree.selection() or self.tree.get_children()))))

    def _tab_dft(self, f):
        self.dft_vars = {}
        d = DFTProfile()
        crow = ttk.Frame(f); crow.pack(fill="x", pady=2)
        self.l_code = ttk.Label(crow, width=22); self.l_code.pack(side="left")
        self.dft_code_var = tk.StringVar(value="CASTEP")
        cb = ttk.Combobox(crow, textvariable=self.dft_code_var, values=["CASTEP", "VASP", "DMol3", "QE"], state="readonly", width=10); cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda _e: self._refresh())
        for key, val in (("xc_functional", d.xc_functional), ("cut_off_energy_ev", d.cut_off_energy_ev), ("kpoints_mp_spacing", d.kpoints_mp_spacing)):
            row = ttk.Frame(f); row.pack(fill="x", pady=2)
            ttk.Label(row, text=key, width=22).pack(side="left")
            v = tk.StringVar(value=str(val)); self.dft_vars[key] = v; ttk.Entry(row, textvariable=v, width=12).pack(side="left")
        self.spin_var = tk.BooleanVar(value=False); ttk.Checkbutton(f, text="spin_polarised", variable=self.spin_var).pack(anchor="w")
        # Quantum ESPRESSO settings (plan stage 7): shown only when QE is the code
        self.qe_frame = ttk.Frame(f)
        qr = ttk.Frame(self.qe_frame); qr.pack(fill="x", pady=2)
        self.l_qe_cut = ttk.Label(qr, width=22); self.l_qe_cut.pack(side="left")
        self.qe_ecut = tk.StringVar(value=str(d.qe_ecutwfc_ry)); ttk.Entry(qr, textvariable=self.qe_ecut, width=8).pack(side="left")
        self.l_qe_rho = ttk.Label(qr); self.l_qe_rho.pack(side="left", padx=(10, 4))
        self.qe_erho = tk.StringVar(value=str(d.qe_ecutrho_ry)); ttk.Entry(qr, textvariable=self.qe_erho, width=8).pack(side="left")
        qp = ttk.Frame(self.qe_frame); qp.pack(fill="x", pady=2)
        self.l_qe_pp = ttk.Label(qp, width=22); self.l_qe_pp.pack(side="left")
        from ui.widgets import PathEntry
        self.qe_ppdir = tk.StringVar(value=""); PathEntry(qp, textvariable=self.qe_ppdir, width=40).pack(side="left", fill="x", expand=True)
        self.b_qe_pp = ttk.Button(qp, command=self._pick_qe_pseudo); self.b_qe_pp.pack(side="left", padx=4)
        self._qe_note_shown = False      # the advice goes to the Log once: a third row here makes the DFT tab taller than the window
        row = ttk.Frame(f); row.pack(fill="x", pady=4)
        self._nval_row = row
        self.l_nval = ttk.Label(row); self.l_nval.pack(side="left")
        self.nval = tk.IntVar(value=5); ttk.Spinbox(row, from_=0, to=50, textvariable=self.nval, width=5).pack(side="left", padx=6)
        self.nval_note = ttk.Label(f, justify="left"); self.nval_note.pack(anchor="w")
        self._autowrap(self.nval_note, f)
        self._nval_key = None
        self.b_prep = ttk.Button(f, command=self.prepare); self.b_prep.pack(anchor="w", pady=4)
        self.b_load = ttk.Button(f, command=self.load_castep); self.b_load.pack(anchor="w", pady=4)
        self.b_folder = ttk.Button(f, command=self.open_folder); self.b_folder.pack(anchor="w")
        from ui.widgets import FlowFrame
        hrow = FlowFrame(f, gap=6); hrow.pack(fill="x", pady=(6, 0))     # wraps on a narrow tab instead of cutting a button
        self.b_hpc = hrow.add(ttk.Button(hrow, command=self.hpc_package))
        self.b_hpc_imp = hrow.add(ttk.Button(hrow, command=self.hpc_import))
        self.b_hpc_go = hrow.add(ttk.Button(hrow, command=self.hpc_go_on))
        self.run_box = ttk.LabelFrame(f, padding=8); self.run_box.pack(fill="x", pady=(10, 0))
        st = self._read_settings()
        self.dft_script = tk.StringVar(value=st.get("castep_script") or dft_runner.find_castep_script() or "")
        self.dft_cores = tk.IntVar(value=int(st.get("castep_cores") or max(1, (os.cpu_count() or 2) // 2)))
        r1 = ttk.Frame(self.run_box); r1.pack(fill="x")
        self.l_script = ttk.Label(r1); self.l_script.pack(side="left")
        from ui.widgets import PathEntry
        PathEntry(r1, textvariable=self.dft_script).pack(side="left", fill="x", expand=True, padx=6)   # middle "…" + tooltip
        self.b_browse = ttk.Button(r1, command=self.browse_castep); self.b_browse.pack(side="left")
        self.b_auto = ttk.Button(r1, command=self.auto_castep); self.b_auto.pack(side="left", padx=4)
        r2 = FlowFrame(self.run_box, gap=6); r2.pack(fill="x", pady=4)
        cores = r2.add(ttk.Frame(r2))
        self.l_cores = ttk.Label(cores); self.l_cores.pack(side="left")
        ttk.Spinbox(cores, from_=1, to=256, textvariable=self.dft_cores, width=5).pack(side="left", padx=(6, 0))
        self.b_runcastep = r2.add(ttk.Button(r2, command=self.run_castep))
        self.b_testcastep = r2.add(ttk.Button(r2, command=self.test_castep))
        self.dft_msg = ttk.Label(self.run_box, justify="left"); self.dft_msg.pack(anchor="w")
        self._autowrap(self.dft_msg, self.run_box)

    @staticmethod
    def _read_settings() -> dict:
        try:
            return json.loads(SETTINGS.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_settings(self, **kw):
        try:
            d = self._read_settings(); d.update(kw)
            SETTINGS.write_text(json.dumps(d, indent=1), encoding="utf-8")
        except Exception:
            pass

    def browse_castep(self):
        p = filedialog.askopenfilename(title=self.T("dft_script"))
        if p:
            self.dft_script.set(p); self._save_settings(castep_script=p)

    def auto_castep(self):
        p = dft_runner.find_castep_script()
        if p:
            self.dft_script.set(p); self._save_settings(castep_script=p)
            self.dft_msg.config(text=self.T("dft_found").format(p=p))
        else:
            self.dft_msg.config(text=self.T("dft_notfound"))

    def _castep_settings(self):
        script = self.dft_script.get().strip().strip('"')
        try:
            cores = max(1, int(self.dft_cores.get()))
        except (ValueError, tk.TclError):
            cores = 1
        if script:
            self._save_settings(castep_script=script, castep_cores=cores)
        return script, cores

    def test_castep(self):
        script, cores = self._castep_settings()
        if not script:
            messagebox.showinfo(self.T("title"), self.T("dft_noscript")); return
        tmpl = self._read_settings().get("castep_template") or dft_runner.DEFAULT_TEMPLATE

        def done(r):
            msg = shown(self.T("dft_test_ok").format(s=r.seconds), self.lang) if r.ok else self.T("dft_test_bad").format(r="; ".join(r.reasons) or r.status)
            self.dft_msg.config(text=msg); self.logf(msg)
        self.run_bg(lambda: dft_runner.selftest(script, cores, tmpl, cancel=self.cancel.is_set), done)

    def run_castep(self):
        if not self._need():
            return
        rec = self.session.project.current()
        if (rec or {}).get("dft_code") in ("vasp", "dmol3", "qe") or self.dft_code_var.get() in ("VASP", "DMol3", "QE"):
            messagebox.showinfo(self.T("title"), self.T({"DMol3": "dmol_norun", "QE": "qe_norun"}.get(self.dft_code_var.get(), "vasp_norun"))); return
        script, cores = self._castep_settings()
        if not script:
            messagebox.showinfo(self.T("title"), self.T("dft_noscript")); return
        ids = list(rec.get("castep_ids", [])) if rec else []
        by_id0 = self.session.pool_by_id()
        ext_ids = [i for i in ids if i in by_id0 and by_id0[i].info.get("al_external_only")]
        if ext_ids:
            ids = [i for i in ids if i not in ext_ids]
            self.logf(self.T("ext_skip").format(n=len(ext_ids)))
        root = self.session.project.round_dir(rec["n"]) / "castep" if rec else None
        if not ids or root is None or not (root / ids[0] / f"{ids[0]}.cell").exists():
            messagebox.showinfo(self.T("title"), self.T("dft_noinputs")); return
        by_id = self.session.pool_by_id()
        atoms = max((len(by_id[i]) for i in ids if i in by_id), default=0)
        if not messagebox.askyesno(self.T("title"), self.T("dft_warn").format(n=len(ids), atoms=atoms, cores=cores)):
            return
        tmpl = self._read_settings().get("castep_template") or dft_runner.DEFAULT_TEMPLATE
        times: list = []

        def on_result(r):
            if r.status == "done":
                times.append(r.seconds)
                if len(times) == 1:
                    est = dft_runner.remaining_estimate(times, max(0, len(ids) - 1))
                    if est:
                        self.logf(self.T("dft_eta").format(s=r.seconds, n=len(ids) - 1, m=est / 60))

        def work():
            res = dft_runner.run_batch(root, ids, script, cores, tmpl, cancel=self.cancel.is_set, log=self.logf, on_result=on_result)
            have = {a.info.get("al_id") for a in load_labeled(self.session.project.labeled_file)}
            good = [root / r.seed / f"{r.seed}.castep" for r in res if r.status in ("done", "skipped") and r.seed not in have]
            imported = self.session.import_castep(good) if good else []
            return res, imported

        def done(out):
            res, imported = out
            cnt = lambda st: sum(1 for r in res if r.status == st)
            msg = self.T("dft_summary").format(ok=cnt("done"), sk=cnt("skipped"), bad=cnt("failed"), ca=cnt("cancelled"))
            self.dft_msg.config(text=msg); self.logf(msg)
            for r in res:
                if r.status == "failed":
                    self.logf(f"FAILED {r.seed}: " + "; ".join(r.reasons))
            self._after_import(imported)
        self.run_bg(work, done)

    def _tab_tune(self, f):
        row0 = ttk.Frame(f); row0.pack(fill="x", pady=(0, 4))
        self.l_ft_model = ttk.Label(row0, text=self.T("ft_model")); self.l_ft_model.pack(side="left")
        self.ft_family = tk.StringVar(value="MACE")
        fcb = ttk.Combobox(row0, textvariable=self.ft_family, values=["MACE", "SevenNet"], width=10, state="readonly"); fcb.pack(side="left", padx=6)
        fcb.bind("<<ComboboxSelected>>", lambda _e: self._ft_family_changed())
        self.l_ft_note = ttk.Label(row0, text=""); self.l_ft_note.pack(side="left", padx=6)
        row = ttk.Frame(f); row.pack(fill="x")
        self.l_ft_method = ttk.Label(row, text=self.T("ft_method")); self.l_ft_method.pack(side="left")
        self.method = tk.StringVar(value="naive")
        self.cb_method = ttk.Combobox(row, textvariable=self.method, values=["naive", "replay", "lora"], width=8, state="readonly"); self.cb_method.pack(side="left", padx=6)
        self.l_ft_epochs = ttk.Label(row, text=self.T("ft_epochs")); self.l_ft_epochs.pack(side="left")
        self.epochs = tk.IntVar(value=40); ttk.Spinbox(row, from_=1, to=500, textvariable=self.epochs, width=5).pack(side="left", padx=6)
        self.l_ft_stress = ttk.Label(row, text=self.T("ft_stress")); self.l_ft_stress.pack(side="left")
        self.stress_w = tk.StringVar(value="30"); ttk.Combobox(row, textvariable=self.stress_w, values=["1", "10", "30", "100"], width=5, state="readonly").pack(side="left", padx=6)
        row2 = ttk.Frame(f); row2.pack(fill="x", pady=(4, 0))
        self.l_ft_lr = ttk.Label(row2, text=self.T("ft_lr")); self.l_ft_lr.pack(side="left")
        self.lr_v = tk.StringVar(value="0.01"); ttk.Combobox(row2, textvariable=self.lr_v, values=["0.01", "0.003", "0.001", "0.0003"], width=7, state="readonly").pack(side="left", padx=6)
        # the main action on its own (green), then what comes out of the round in a two-column group
        self.b_tune = ttk.Button(f, command=self.fine_tune, style="Run.TButton"); self.b_tune.pack(anchor="w", pady=(10, 8))
        self.out_box = ttk.LabelFrame(f, padding=8); self.out_box.pack(fill="x", pady=(0, 4))
        self.out_box.columnconfigure(0, weight=1, uniform="out"); self.out_box.columnconfigure(1, weight=1, uniform="out")
        self.b_fin = ttk.Button(self.out_box, command=self.finish_round); self.b_fin.grid(row=0, column=0, sticky="ew", padx=(0, 4), pady=2)
        self.b_rep = ttk.Button(self.out_box, command=self.write_report); self.b_rep.grid(row=0, column=1, sticky="ew", padx=(4, 0), pady=2)
        self.b_paper = ttk.Button(self.out_box, command=self.make_paper_package); self.b_paper.grid(row=1, column=0, sticky="ew", padx=(0, 4), pady=2)
        self.b_wb = ttk.Button(self.out_box, command=self.use_in_workbench); self.b_wb.grid(row=1, column=1, sticky="ew", padx=(4, 0), pady=2)
        self.paper_figs = tk.BooleanVar(value=True)
        self.c_paper_figs = ttk.Checkbutton(self.out_box, variable=self.paper_figs); self.c_paper_figs.grid(row=2, column=0, columnspan=2, sticky="w", pady=(2, 0))
        self.tune_lbl = ttk.Label(f, wraplength=600, justify="left"); self.tune_lbl.pack(anchor="w", pady=6)
        self._autowrap(self.tune_lbl, f)

    @staticmethod
    def _autowrap(label, container, margin=40, minimum=200):
        """Let a label's text wrap to the width of its container, so narrowing the window never cuts a line."""
        container.bind("<Configure>", lambda e: label.config(wraplength=max(minimum, e.width - margin)), add="+")

    def _tab_log(self, f):
        bar = ttk.Frame(f); bar.pack(fill="x", pady=(0, 4))
        self.b_logcopy = ttk.Button(bar, command=self.copy_log); self.b_logcopy.pack(side="left")
        self.b_logclear = ttk.Button(bar, command=lambda: self.log.delete("1.0", "end")); self.b_logclear.pack(side="left", padx=4)
        self.log = tk.Text(f, height=20, wrap="word", font="TkDefaultFont"); self.log.pack(fill="both", expand=True)
        # read-only but selectable: Ctrl+A / Ctrl+C work, typing does not
        def guard(e):
            if e.state & 0x4 or e.keysym in ("Left", "Right", "Up", "Down", "Prior", "Next", "Home", "End"):
                return None
            return "break"
        self.log.bind("<Key>", guard)
        self.log.bind("<Control-a>", lambda e: (self.log.tag_add("sel", "1.0", "end-1c"), "break")[1])
        self.log.bind("<Control-A>", lambda e: (self.log.tag_add("sel", "1.0", "end-1c"), "break")[1])
        self.log.bind("<Button-3>", self._log_menu)
        self.log.bind("<Button-2>", self._log_menu)       # macOS
        self.log.bind("<Control-Button-1>", self._log_menu)

    def _clip(self, text):
        self.root.clipboard_clear(); self.root.clipboard_append(text); self.root.update_idletasks()

    def copy_log(self):
        self._clip(self.log.get("1.0", "end-1c")); self.state_lbl.config(text=self.T("copied"))

    def _log_menu(self, event):
        T = self.T
        m = tk.Menu(self.root, tearoff=0)
        has_sel = bool(self.log.tag_ranges("sel"))
        m.add_command(label=T("m_copy"), state="normal" if has_sel else "disabled",
                      command=lambda: self._clip(self.log.get("sel.first", "sel.last")))
        m.add_command(label=T("m_all"), command=lambda: self.log.tag_add("sel", "1.0", "end-1c"))
        m.add_command(label=T("m_copyall"), command=self.copy_log)
        m.add_separator()
        m.add_command(label=T("m_save"), command=self.save_log)
        m.add_command(label=T("m_clear"), command=lambda: self.log.delete("1.0", "end"))
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()
        return "break"

    def save_log(self):
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="mlip_al_log.txt")
        if path:
            Path(path).write_text(self.log.get("1.0", "end-1c"), encoding="utf-8")

    def _table_menu(self, event):
        T = self.T
        row = self.tree.identify_row(event.y)
        if row:
            self.tree.selection_set(row)
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label=T("m_row"), state="normal" if row else "disabled",
                      command=lambda: self._clip("\t".join(str(v) for v in self.tree.item(row, "values"))))
        m.add_command(label=T("m_rows"), command=lambda: self._clip("\n".join("\t".join(str(v) for v in self.tree.item(i, "values")) for i in self.tree.get_children())))
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()

    # ------------------------------------------------------------------ language / refresh
    def open_help(self):
        """User guide (ACTIVE_LEARNING.md, both languages) in a window whose text can be selected and copied."""
        from core import platform_utils as pu
        from core import version as ver
        md = pu.read_resource_text("ACTIVE_LEARNING.md")
        if "<!-- EN -->" in md:
            head, en = md.split("<!-- EN -->", 1)
            md = (head.split("<!-- TR -->", 1)[-1] if self.lang == "tr" else en).strip()
        if not md:
            md = self.T("help_missing") + ver.REPO_URL + "/blob/main/ACTIVE_LEARNING.md"
        win = tk.Toplevel(self.root); win.title(self.T("title") + " — " + self.T("help")); win.geometry("760x640"); win.minsize(320, 300)
        frm = ttk.Frame(win); frm.pack(fill="both", expand=True)
        sb = ttk.Scrollbar(frm); sb.pack(side="right", fill="y")
        txt = tk.Text(frm, wrap="word", padx=10, pady=8, yscrollcommand=sb.set); txt.pack(side="left", fill="both", expand=True); sb.config(command=txt.yview)
        try:  # headings, callouts, bold and code; the text wraps to the window width at any size
            from tkinter import font as tkfont
            from active_learning.helptext import parse
            base = tkfont.nametofont("TkDefaultFont").copy(); base.configure(size=max(10, abs(int(base.cget("size")))))
            bold, ital = base.copy(), base.copy(); bold.configure(weight="bold"); ital.configure(slant="italic")
            head = {n: base.copy() for n in ("h1", "h2", "h3")}
            for n, d in (("h1", 6), ("h2", 4), ("h3", 2)):
                head[n].configure(weight="bold", size=base.cget("size") + d)
            txt.config(font=base)
            txt.tag_configure("h1", font=head["h1"], spacing1=6, spacing3=6)
            txt.tag_configure("h2", font=head["h2"], spacing1=10, spacing3=4)
            txt.tag_configure("h3", font=head["h3"], spacing1=14, spacing3=4, foreground=self.pal["sky_ink"])
            txt.tag_configure("warn", background=self.pal["amber_bg"], foreground=self.pal["ink"], lmargin1=12, lmargin2=12, rmargin=10, spacing1=2, spacing3=2)
            txt.tag_configure("li", lmargin1=12, lmargin2=28)
            txt.tag_configure("li2", lmargin1=34, lmargin2=50)
            txt.tag_configure("b", font=bold); txt.tag_configure("i", font=ital)
            txt.tag_configure("code", font=tkfont.nametofont("TkFixedFont"), background=self.pal["hover"])
            for text, tags in parse(md):
                txt.insert("end", text, tags)
            for n in ("b", "i", "code"):
                txt.tag_raise(n)
        except Exception:  # never lose the guide because of styling: show it as plain text
            txt.delete("1.0", "end")
            txt.insert("1.0", "\n".join(l.lstrip("#").lstrip() if l.startswith("#") else l for l in md.replace("**", "").replace("`", "").split("\n")))
        txt.config(state="disabled")
        def menu(e):
            m = tk.Menu(win, tearoff=0)
            m.add_command(label=self.T("m_copy"), command=lambda: self._clip(txt.get("sel.first", "sel.last")) if txt.tag_ranges("sel") else None)
            m.add_command(label=self.T("m_all"), command=lambda: txt.tag_add("sel", "1.0", "end"))
            m.tk_popup(e.x_root, e.y_root)
        txt.bind("<Button-3>", menu)

    def set_theme(self, mode):
        """Light / dark / system, stored for all windows (start screen, Workbench, this one)."""
        old = self.pal
        _theme.set_mode(mode)
        self.pal = _theme.palette()
        _theme.apply_ttk(self.root, self.pal)
        _theme.recolor_tree(self.host or self.root, self.pal, old=old)
        self._refresh()

    def follow_theme(self):
        """Inside the Workbench: the Workbench changed the theme and re-coloured the widgets; take the new palette."""
        self.pal = _theme.palette()
        self._refresh()

    def _set_lang(self):
        self.lang = self.lang_var.get().lower()
        save_language(self.lang)
        if self.session:
            self.session.lang = self.lang
        self._refresh()

    def _refresh(self):
        T = self.T
        try:
            self.theme_cb.config(values=[T(f"th_{m}") for m in _theme.MODES])
            self.theme_cb.current(_theme.MODES.index(_theme.get_mode()))
        except Exception:
            pass
        pname = ""
        if self.session:
            try:
                pname = str(self.session.project.data.get("name", "")).strip()
            except Exception:
                pname = ""
        if not self.embedded:
            self.root.title(f"{pname} — {T('title')}" if pname else T("title"))
        for b, k in ((self.btn_new, "new"), (self.btn_open, "open"), (self.btn_demo, "demo"), (self.btn_help, "help"), (self.go_btn, "go"), (self.cancel_btn, "cancel"),
                     (self.b_add, "add_files"), (self.b_var, "add_var"), (self.b_runcom, "run_com"), (self.b_sel, "select"), (self.b_prep, "prep"),
                     (self.b_mc, "mc_run"), (self.mc_lbl_model, "mc_model"), (self.mc_info, "mc_info"), (self.mc_cost, "mc_cost"),
                     (self.b_load, "load"), (self.b_logcopy, "m_copyall"), (self.b_logclear, "m_clear"), (self.b_folder, "folder"), (self.b_tune, "tune"), (self.b_fin, "finish"), (self.b_rep, "report"), (self.b_paper, "paper"), (self.c_paper_figs, "paper_figs"), (self.b_wb, "use_wb")):
            b.config(text=T(k))
        for b, name in ((self.btn_new, "new"), (self.btn_open, "open"), (self.btn_demo, "play"), (self.btn_help, "help"), (self.go_btn, "play"), (self.cancel_btn, "stop"),
                        (self.b_add, "plus"), (self.b_var, "copy"), (self.b_runcom, "play"), (self.b_mc, "play"), (self.b_sel, "check"), (self.b_prep, "export"),
                        (self.b_load, "load"), (self.b_folder, "folder"), (self.b_tune, "play"), (self.b_rep, "page"), (self.b_paper, "export"), (self.b_wb, "structure"),
                        (self.b_logcopy, "copy"), (self.b_logclear, "close"), (self.b_runcastep, "play"), (self.b_browse, "open")):
            _icons.put(b, name)
        self.now_box.config(text=T("now"))
        self.out_box.config(text=T("ft_outputs"))
        code_now = self.dft_code_var.get()
        vasp = code_now in ("VASP", "DMol3", "QE")       # codes this program does not run itself
        self.b_prep.config(text=T({"VASP": "prep_vasp", "DMol3": "prep_dmol", "QE": "prep_qe"}.get(code_now, "prep")))
        self.b_load.config(text=T({"VASP": "load_vasp", "DMol3": "load_dmol", "QE": "load_qe"}.get(code_now, "load")))
        for w, k in ((self.l_qe_cut, "qe_cut"), (self.l_qe_rho, "qe_rho"), (self.l_qe_pp, "qe_pp"), (self.b_qe_pp, "qe_pp_pick")):
            w.config(text=T(k))
        if code_now == "QE" and not self.qe_frame.winfo_manager():
            self.qe_frame.pack(fill="x", before=self._nval_row)
            if not self._qe_note_shown:
                self._qe_note_shown = True
                self.logf("[INFO] " + T("qe_pp_note") + " " + T("qe_norun"))
        elif code_now != "QE" and self.qe_frame.winfo_manager():
            self.qe_frame.pack_forget()
        self.l_code.config(text=T("dft_code")); self.b_hpc.config(text=T("hpc_pack")); self.b_hpc_imp.config(text=T("hpc_import"))
        try:
            waiting = bool(self.session) and self.session.external_status()["waiting"]
        except Exception:
            waiting = False
        self.b_hpc_go.config(text=T("hpc_go"), state="normal" if waiting else "disabled")
        self.c_ext.config(text=T("ext_box")); self.l_ext_atoms.config(text=T("ext_atoms"))
        self.b_runcastep.config(state="disabled" if vasp else "normal"); self.b_testcastep.config(state="disabled" if vasp else "normal")
        self.run_box.config(text=T("dft_run_box")); self.l_script.config(text=T("dft_script") + ":"); self.l_cores.config(text=T("dft_cores") + ":")
        self.b_browse.config(text=T("dft_browse")); self.b_auto.config(text=T("dft_auto")); self.b_runcastep.config(text=T("dft_run")); self.b_testcastep.config(text=T("dft_test"))
        self.l_ft_model.config(text=T("ft_model")); self.l_ft_note.config(text=T("ft_sevenn_note") if self.ft_family.get() == "SevenNet" else "")
        self.l_ft_method.config(text=T("ft_method")); self.l_ft_epochs.config(text=T("ft_epochs")); self.l_ft_stress.config(text=T("ft_stress")); self.l_ft_lr.config(text=T("ft_lr"))
        i = max(0, self.meth.current())
        self.meth.config(values=(T("m_committee"), T("m_dopt"), T("m_random"))); self.meth.current(i); self.l_meth.config(text=T("method"))
        self.l_com.config(text=T("committee")); self.l_nsel.config(text=T("n_select")); self.l_nval.config(text=T("n_valid"))
        for tab, text in zip(self.tabs, (T("steps")[0], T("steps")[1], T("steps")[3], "DFT", T("steps")[5], "Log")):
            self.nb.tab(tab, text=text)
        self.nb.tab(self.mc_tab, text=T("mc_tab"))
        for key, lab in (("n", "mc_nstart"), ("t", "mc_temp"), ("eq", "mc_eq"), ("prod", "mc_prod"), ("thin", "mc_thin"), ("step", "mc_step")):
            self.mc_lbls[key].config(text=T(lab))
        self.mc_preset_lbl.config(text=T("mc_preset") + ":")
        for b, name in zip(self.mc_preset_btns, T("mc_presets")):
            b.config(text=name)
        self._mc_total()
        for c, name in zip(("id", "st", "u", "why"), T("col")):
            self.tree.heading(c, text=name)
        s = self.session
        self.welcome_lbl.config(text="" if s else T("welcome"))
        if not s:
            self.state_lbl.config(text=""); self.now_lbl.config(text=T("nofiles")); self._mark(-1); return
        c = s.counts(); rec = s.project.current()
        self.state_lbl.config(text=T("state").format(n=s.project.data["current_round"], t=len(s.pool()), p=c.get("pool", 0), s=c.get("selected", 0), l=c.get("labeled", 0)))
        na = s.next_action()
        if na["key"] == "run_castep" and self._can_run_castep():
            na = dict(na, text=T("na_run_castep"))
        self.now_lbl.config(text=na["text"])
        self._sync_nval(s)
        self._mark({"add_pool": 0, "set_committee": 1, "run_committee": 2, "select": 3, "prepare": 4, "run_castep": 4, "external_wait": 4, "finetune": 5, "finish_round": 5, "done": 6}.get(na["key"], 0))
        self.pool_lbl.config(text=f"{T('pool_info')}: {len(s.pool())}")
        busy = "disabled" if self.busy else "normal"
        self.go_btn.config(state=busy)

    STEP_TAB = (0, 1, 2, 2, 3, 4, 4)     # step -> index in self.tabs (uncertainty shows in the selection table)

    def _can_run_castep(self) -> bool:
        try:
            return (not self.demo_mode) and bool(self.dft_script.get().strip())
        except Exception:
            return False

    def _sync_nval(self, s):
        """First round: 5 validation structures. Later rounds (validation labels already exist): 0, with a note. Set once per round."""
        try:
            rec = s.project.current()
            key = (str(s.project.root), rec["n"] if rec else 0)
            prev = len(split_roles(load_labeled(s.project.labeled_file))[1])
            if key != self._nval_key:
                self._nval_key = key
                self.nval.set(0 if prev else 5)
            self.nval_note.config(text=self.T("nval_prev").format(v=prev) if prev else self.T("nval_first"))
        except Exception:
            pass

    def _mark(self, idx):
        """Where the round stands, on the tabs themselves (stage 76, no second row of the same names): a tick on the tabs
        whose steps are done, an arrow on the one with the present step. The box "What should I do now?" names the step."""
        names = self.T("steps"); self.step_now = idx
        self.now_box.config(text=self.T("now") + (f"  ·  {self.T('step_of').format(k=idx + 1, n=len(names))}: {names[idx]}" if idx >= 0 else ""))
        for k, tab in enumerate(self.tabs[:5]):
            steps = [i for i, x in enumerate(self.STEP_TAB) if x == k]
            name, role = ("check", "ok") if idx > max(steps) else ("next", "accent") if idx in steps else ("", "")
            self.nb.tab(tab, image=(name and _icons.photo(self.nb, name, self.pal[role], _icons.size_of(self.nb, 14))) or "", compound="left")

    # ------------------------------------------------------------------ threads
    def run_bg(self, fn, done=None):
        if self.busy:
            return
        self.busy = True; self.cancel.clear(); self._show_busy(True); self._refresh()

        def work():
            try:
                res = fn()
                self.q.put(("ok", res, done))
            except Cancelled:
                self.q.put(("msg", "cancelled", None))
            except Exception as exc:  # shown to the user, details in the log
                self.q.put(("err", f"{exc}", traceback.format_exc()))
        threading.Thread(target=work, daemon=True).start()

    def _on_callback_error(self, exc_type, exc, tb):
        """An error in a button handler used to vanish in the windowed program; show it, log it and keep the window alive."""
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            self.log.insert("end", text + "\n"); self.log.see("end")
        except Exception:
            pass
        try:
            with open(Path.home() / ".mlip_active_learning_error.log", "a", encoding="utf-8") as fh:
                fh.write(text + "\n")
        except Exception:
            pass
        try:
            self._finish()
        except Exception:
            pass
        try:
            from gui.update_dialog import ErrorDialog

            ErrorDialog(self.root, self.lang, str(exc), text, "MLIP Active Learning Studio",
                        str(Path.home() / ".mlip_active_learning_error.log"), hint=self.T("err_hint"))
        except Exception:
            try:
                messagebox.showerror(self.T("err"), f"{exc}\n\n" + self.T("err_hint"))
            except Exception:
                pass

    def startup_update_check(self):
        """Ask once whether to look for updates at start-up; when allowed, show the update window only if there is
        something new (plan stage 9). Called by main(), not in tests."""
        try:
            from gui.update_dialog import startup_check
            startup_check(self.root, lambda: self.lang, "al", can_quit=lambda: not self.busy)
        except Exception:
            pass

    def _poll(self):
        try:
            while True:
                kind, a, b = self.q.get_nowait()
                try:
                    if kind == "log":
                        self.log.insert("end", a + "\n"); self.log.see("end")
                    elif kind == "ok":
                        self._finish(); b and b(a)
                    elif kind == "err":
                        self._finish(); self.log.insert("end", (b or "") + "\n")
                        messagebox.showerror(self.T("err"), a)
                    elif kind == "msg":
                        self._finish(); self.log.insert("end", a + "\n")
                except Exception as exc:  # one failing handler must not stop the message loop
                    self._on_callback_error(type(exc), exc, exc.__traceback__)
        except queue.Empty:
            pass
        finally:
            self.root.after(150, self._poll)

    def _finish(self):
        self.busy = False; self._show_busy(False); self._refresh()

    def _show_busy(self, on: bool) -> None:
        """The moving bar under the tabs, and the Cancel button, only while something runs."""
        if on:
            self.prog.pack(side="bottom", fill="x", padx=8, pady=(0, 6), before=self.nb); self.prog.start(12)
        else:
            self.prog.stop(); self.prog.pack_forget()
        self.cancel_btn.config(state="normal" if on else "disabled")

    def logf(self, line):
        self.q.put(("log", str(line), None))

    # ------------------------------------------------------------------ projects
    def _attach(self, project, demo_mode=False):
        self.demo_mode = demo_mode
        if demo_mode:
            backend, tuner = ModelBackend(python_override=sys.executable), DemoFineTuner()
        else:
            backend, tuner = ModelBackend(), MaceFineTuner()
        self.session = ALSession(project, backend, tuner, lang=self.lang)
        try:  # a project closed in the middle of a step is repaired before anything is shown
            for m in self.session.reconcile():
                self.logf("[INFO] " + m)
        except Exception as exc:
            self.logf(f"[WARN] project check failed: {exc}")
        try:
            code = self.session.dft_code()
            if code:
                self.dft_code_var.set({"dmol3": "DMol3", "qe": "QE"}.get(code, code.upper()))
            if self.session.project.profile_file.exists():       # QE settings of the project (pseudopotential folder, cut-offs)
                saved = DFTProfile.load(self.session.project.profile_file)
                if saved.code == "qe":
                    self.qe_ecut.set(str(saved.qe_ecutwfc_ry)); self.qe_erho.set(str(saved.qe_ecutrho_ry)); self.qe_ppdir.set(saved.qe_pseudo_dir)
            lim = self.session.limits()
            self.ext_on.set(lim["external_max_atoms"] > lim["local_dft_max_atoms"])
            if lim["external_max_atoms"] > lim["local_dft_max_atoms"]:
                self.ext_max.set(lim["external_max_atoms"])
        except Exception:
            pass
        self._refresh()

    def new_project(self):
        T = self.T
        texts = {"title": T("new"), "name": T("np_name"), "where": T("np_where"), "change": T("np_change"), "create": T("np_create"),
                 "cancel": T("np_cancel"), "empty": T("np_empty"), "exists": T("np_exists")}
        res = ask_new_project(self.root, texts, default_projects_root(), folder_name_for)
        if not res:
            return
        name, parent = res
        try:
            Path(parent).mkdir(parents=True, exist_ok=True)
            self._attach(create_named(parent, name))
        except (ProjectError, OSError) as exc:
            messagebox.showerror(T("err"), str(exc))

    def _open_path(self, folder):
        try:
            pj = ALProject.open(folder)
            self._attach(pj, demo_mode=bool(pj.data.get("demo")))
        except ProjectError as exc:
            messagebox.showerror(self.T("err"), str(exc))

    def open_project(self):
        T = self.T
        parent = default_projects_root()
        texts = {"title": T("open"), "where": T("op_where"), "hint": T("op_hint"), "open": T("op_open"), "other": T("op_other"),
                 "cancel": T("np_cancel"), "none": T("op_none"), "notproj": T("op_notproj")}
        path = ask_open_project(self.root, texts, parent, list_projects(parent), resolve_project_folder)
        if path:
            self._open_path(path)

    def demo_project(self):
        root = Path(tempfile.mkdtemp(prefix="mlip_al_demo_")) / "demo"
        pj = ALProject.create(root, "demo")
        pj.data["demo"] = True
        pj.save()
        self._attach(pj, demo_mode=True)
        self.session.add_structures(demo.make_pool(24))
        self.session.set_committee(demo.members_for_round(1))
        self.logf(f"demo project: {root}")
        self._refresh()

    def _need(self) -> bool:
        if not self.session:
            messagebox.showinfo(self.T("title"), self.T("need_project")); return False
        return True

    # ------------------------------------------------------------------ actions
    def add_files(self, paths=None):
        """Structure files into the pool: from the file dialog, or ``paths`` (files dropped on the window, stage 28)."""
        if not self._need():
            return
        if paths is None:
            paths = filedialog.askopenfilenames(title=self.T("add_files"), initialdir=getattr(self, "_last_dir", None) or None)
        if not paths:
            return
        self._last_dir = str(Path(paths[0]).parent)

        def work():
            frames = []
            for p in paths:
                frames += load_structures(p)
            return self.session.add_structures(frames)
        self.run_bg(work, self._after_add)

    def add_variants(self):
        if not self._need() or not self.session.pool():
            return
        base = self.session.pool()[:5]

        def work():
            out = []
            for a in base:
                out += rattle_variants(a, 3, seed=1) + strain_variants(a, 2, seed=2)
            return self.session.add_structures(out)
        self.run_bg(work, self._after_add)

    def _after_add(self, r):
        self.logf(self.T("added").format(a=len(r["added"]), d=r["duplicates"], r=len(r["rejected"])))
        self.show_rejections(r)

    def show_rejections(self, res, wait: bool = False):
        """Box listing every structure that was not added and why (Turkish or English); a structure over the atom limit
        also gets the hint that the Workbench can calculate it. Returns the box (or None when nothing was rejected)."""
        from active_learning.pool import rejection_lines
        details = res.get("rejected_details") or []
        external = res.get("external_only") or []
        if not details and not external:
            return None
        lines = rejection_lines(details, self.lang) if details else []
        if details and any(p.get("code") == "too_many_atoms" for _, ps in details for p in ps):
            lines += ["", self.T("ext_tip")]
        if external:
            lines = ([self.T("ext_head").format(n=len(external))] + [f"• {src}: {n} {self.T('ext_atoms')}" for src, n in external]
                     + ([""] if lines else []) + lines)
        for ln in lines:
            if ln.startswith("•"):
                self.logf("REJECTED " + ln.lstrip("• "))
        win = tk.Toplevel(self.root)
        win.title(self.T("rej_title"))
        win.transient(self.root)
        if details:
            ttk.Label(win, text=self.T("rej_head").format(r=len(details)), font=fnt("Segoe UI", 10, "bold")).pack(anchor="w", padx=14, pady=(12, 4))
        box = tk.Text(win, wrap="word", width=86, height=min(18, 3 + len(lines) + 2), relief="flat")
        box.insert("1.0", "\n".join(lines))
        box.configure(state="disabled")
        box.pack(fill="both", expand=True, padx=14)
        row = ttk.Frame(win)
        row.pack(anchor="e", padx=14, pady=10)
        if any(p.get("code") == "too_many_atoms" for _, ps in details for p in ps):
            def open_wb():
                try:
                    from core.platform_utils import open_workbench
                    open_workbench()
                except Exception as exc:
                    messagebox.showerror(self.T("title"), f"{exc}", parent=win)
                win.destroy()
            ttk.Button(row, text=self.T("rej_wb"), command=open_wb).pack(side="left", padx=4)
        ttk.Button(row, text=self.T("rej_ok"), command=win.destroy).pack(side="left", padx=4)
        win.rej_text = "\n".join(lines)
        self.last_rejection_box = win
        if wait:
            self.root.wait_window(win)
        return win

    def _save_limits(self):
        if not self.session:
            return
        try:
            ext = int(self.ext_max.get()) if self.ext_on.get() else 0
            self.session.set_limits(external_max_atoms=ext)
        except (ValueError, tk.TclError, SessionError) as exc:
            self.logf(f"[WARN] {exc}")

    def hpc_package(self):
        if not self._need():
            return
        from active_learning.hpc import make_package
        def done(r):
            msg = self.T("hpc_done").format(z=r["zip"], n=r["n_jobs"], c=r["code"].upper())
            self.logf(msg); messagebox.showinfo(self.T("title"), msg); self._refresh()
        self.run_bg(lambda: make_package(self.session), done)

    def hpc_import(self, source=None):
        if not self._need():
            return
        if source is None:
            source = filedialog.askopenfilename(title=self.T("hpc_import"), filetypes=[("zip", "*.zip"), ("*", "*")])
            if not source:
                source = filedialog.askdirectory(title=self.T("hpc_import"))
            if not source:
                return
        from active_learning.hpc import import_results
        def done(r):
            for i, why in r["refused"]:
                self.logf(f"REJECTED {i}: {why}")
            for i, w in r["warnings"]:
                self.logf(f"warning {i}: {w}")
            self.logf(self.T("hpc_imp").format(ok=len(r["imported"]), bad=len(r["refused"]), m=len(r["missing"])))
            self._refresh()
        self.run_bg(lambda: import_results(self.session, source), done)

    def hpc_go_on(self, ask=True):
        if not self._need():
            return
        st = self.session.external_status()
        if not st.get("waiting"):
            return
        if st["n_done"] == 0:
            messagebox.showinfo(self.T("title"), self.T("hpc_go_none")); return
        if ask and not messagebox.askyesno(self.T("title"), self.T("hpc_go_q").format(m=len(st["missing"]), d=st["n_done"])):
            return
        self.session.stop_waiting()
        self.logf(self.T("hpc_go"))
        self._refresh()

    def run_mc(self):
        if not self._need():
            return
        if self.session.next_action()["key"] not in ("add_pool", "set_committee", "run_committee"):
            messagebox.showinfo(self.T("title"), self.T("mc_stage")); return
        try:
            v = self.mc_vars
            params = MCParams(temperature_k=float(v["t"].get().replace(",", ".")), n_equil=int(v["eq"].get()), n_prod=int(v["prod"].get()),
                              thin=int(v["thin"].get()), step=float(v["step"].get().replace(",", ".")))
            params.validate()
            n_start = max(1, int(v["n"].get()))
        except ValueError:
            messagebox.showinfo(self.T("title"), self.T("mc_bad")); return
        pool = self.session.pool()
        if not pool:
            messagebox.showinfo(self.T("title"), self.session.next_action()["text"]); return
        if self.demo_mode and self.session.committee_members():
            member = self.session.committee_members()[0]
        else:
            member = PRESETS[max(0, self.mc_model.current())][1]
        ids = [a.info["al_id"] for a in pool[:n_start]]
        self.run_bg(lambda: self.session.monte_carlo(member, ids=ids, params=params, log=self.logf, cancel=self.cancel), self._show_mc)

    def _show_mc(self, res):
        lines = mc_lines(res, self.lang == "tr")
        self.mc_res.config(text="\n".join(lines))
        for ln in lines:
            self.logf(ln)
        self.logf(self.T("mc_added").format(a=len(res["added"]), d=res["duplicates"], r=len(res["rejected"])))
        self._refresh()
        self.show_rejections(res)

    def _save_committee_choice(self):
        """Keep the ticked models as the committee as soon as they are ticked (only before the committee has run)."""
        try:
            if not self.session or self.demo_mode:
                return
            if self.session.next_action()["key"] not in ("set_committee", "run_committee"):
                return
            members = [m for (n, m), v in zip(PRESETS, self.preset_vars) if v.get()]
            if len(members) >= 2:
                self.session.set_committee(members)
                self._refresh()
        except Exception as exc:
            self.logf(f"committee choice not saved: {exc}")

    def run_committee(self):
        if not self._need():
            return
        if not self.demo_mode:
            members = [m for (n, m), v in zip(PRESETS, self.preset_vars) if v.get()]
            if len(members) < 2:
                messagebox.showinfo(self.T("title"), self.T("committee")); return
            self.session.set_committee(members)
        self.run_bg(lambda: self.session.run_committee(log=self.logf, cancel=self.cancel), lambda r: self.logf(self.T("done")))

    def do_select(self):
        if not self._need():
            return
        try:
            rec = self.session.project.current()
            com = json.loads((self.session.project.round_dir(rec["n"]) / "committee.json").read_text(encoding="utf-8"))
            lo, hi = suggest_thresholds(com["uncertainty"])
        except Exception:
            messagebox.showinfo(self.T("title"), self.session.next_action()["text"]); return
        params = SelectionParams(n_select=int(self.nsel.get()), lo=lo, hi=hi, method=("committee", "d_optimal", "random")[max(0, self.meth.current())], seed=int(time.time()) % 100000 if self.meth.current() == 2 else 0)
        self.run_bg(lambda: self.session.select(params), self._show_selection)

    def _show_detail(self, _event=None):
        sel = self.tree.selection()
        text = self.tree.item(sel[0], "values")[3] if sel else ""
        self.detail.delete("1.0", "end"); self.detail.insert("1.0", str(text))

    def _show_selection(self, out):
        self.tree.delete(*self.tree.get_children())
        key = "explain_tr" if self.lang == "tr" else "explain_en"
        for r in sorted(out["rows"], key=lambda r: (0, r["rank"]) if r["status"] == "selected" else (1, -r["uncertainty"])):
            self.tree.insert("", "end", values=(r["id"], self.T("st_names").get(r["status"], r["status"]), shown(f"{r['uncertainty']:.3f}", self.lang), r[key]))
        cnt = out.get("counts", {})
        self.sel_summary.config(text=self.T("sel_summary").format(sel=cnt.get("selected", 0), wk=cnt.get("well_known", 0), fl=cnt.get("flagged", 0),
                                                                    ca=cnt.get("candidate", 0), lo=shown(f"{out.get('lo', 0):.3f}", self.lang)))
        self.nb.select(self.tabs[2])

    def _profile(self) -> DFTProfile:
        p = DFTProfile()
        p.xc_functional = self.dft_vars["xc_functional"].get().strip()
        p.cut_off_energy_ev = float(self.dft_vars["cut_off_energy_ev"].get().replace(",", "."))
        p.kpoints_mp_spacing = float(self.dft_vars["kpoints_mp_spacing"].get().replace(",", "."))
        p.spin_polarised = bool(self.spin_var.get())
        p.code = {"VASP": "vasp", "DMol3": "dmol3", "QE": "qe"}.get(self.dft_code_var.get(), "castep")
        if p.code == "qe":
            p.qe_ecutwfc_ry = float(self.qe_ecut.get().replace(",", "."))
            p.qe_ecutrho_ry = float(self.qe_erho.get().replace(",", "."))
            p.qe_pseudo_dir = self.qe_ppdir.get().strip()
            if self.session and self.session.project.profile_file.exists():
                saved = DFTProfile.load(self.session.project.profile_file)
                if saved.code == "qe" and saved.qe_pseudo_dir == p.qe_pseudo_dir:
                    p.qe_pseudos, p.qe_pseudo_set = dict(saved.qe_pseudos), saved.qe_pseudo_set   # keep the files chosen before
        return p

    def _pick_qe_pseudo(self):
        d = filedialog.askdirectory(title=self.T("qe_pp"))
        if d:
            self.qe_ppdir.set(d)

    def prepare(self):
        if not self._need():
            return
        try:
            prof = self._profile()
        except ValueError:
            messagebox.showerror(self.T("err"), "DFT profile: number expected"); return
        n_valid = int(self.nval.get())      # Tk variables are read here, in the main thread, never inside the background job
        self.run_bg(lambda: self.session.prepare_dft(prof, n_valid=n_valid), self._after_prepare)

    def _after_prepare(self, r):
        rec = self.session.project.current() or {}
        n_sel = len(rec.get("selected_ids", []))
        self.logf(f"DFT ({self.dft_code_var.get()}): {r['folder']}")
        self.logf(self.T("prep_done").format(n=len(r["ids"]), s=n_sel, v=len(r["ids"]) - n_sel))
        if not self._can_run_castep():
            self.open_folder()

    def open_folder(self):
        if not self._need():
            return
        rec = self.session.project.current()
        if not rec:
            return
        folder = self.session.dft_folder()
        import os, subprocess
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(folder))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(folder)])
            else:
                subprocess.Popen(["xdg-open", str(folder)])
        except Exception:
            messagebox.showinfo(self.T("title"), str(folder))

    def load_castep(self):
        if not self._need():
            return
        paths = ()
        if not self.demo_mode:
            if self.dft_code_var.get() == "VASP":
                paths = filedialog.askopenfilenames(title=self.T("load_vasp"), filetypes=[("VASP", "vasprun*.xml *.xml OUTCAR*"), ("*", "*")])
            elif self.dft_code_var.get() == "DMol3":
                paths = filedialog.askopenfilenames(title=self.T("load_dmol"), filetypes=[("DMol3", "*.outmol"), ("*", "*")])
            elif self.dft_code_var.get() == "QE":
                paths = filedialog.askopenfilenames(title=self.T("load_qe"), filetypes=[("Quantum ESPRESSO", "*.pwo *.out"), ("*", "*")])
            else:
                paths = filedialog.askopenfilenames(title=self.T("load"), filetypes=[("CASTEP", "*.castep")])
            if not paths:
                return

        def work():
            if self.demo_mode:      # the example has no CASTEP: write the files a real run would produce
                rec = self.session.project.current()
                root = self.session.project.round_dir(rec["n"]) / "castep"
                by_id = self.session.pool_by_id()
                for al_id in rec.get("castep_ids", []):
                    if not (root / al_id / f"{al_id}.castep").exists():
                        demo.write_fake_castep(by_id[al_id], root / al_id, al_id)
                self.logf("demo: simulated .castep files written")
            res = self.session.import_dft(paths or None)
            for r in res:
                if not r.ok:
                    self.logf(f"REJECTED {r.seed}: " + "; ".join(r.reasons))
                for w in r.warnings:
                    self.logf(f"warning {r.seed}: {w}")
            return res
        self.run_bg(work, self._after_import)

    def _after_import(self, res):
        ok, bad = sum(r.ok for r in res), sum(not r.ok for r in res)
        self.logf(self.T("imp").format(ok=ok, bad=bad))
        c = self.session.counts()
        self.logf(self.T("imp_total").format(l=c.get("labeled", 0)))
        if ok == 0:
            self.logf(self.T("imp_none"))

    def fine_tune(self):
        if not self._need():
            return
        cfg = FineTuneConfig(method=self.method.get(), max_epochs=int(self.epochs.get()), stress_weight=_num(self.stress_w.get(), 1), lr=_num(self.lr_v.get(), 0.01))
        if self.ft_family.get() == "SevenNet":
            cfg.model_family, cfg.method = "SevenNet", "naive"
            if cfg.lr == 0.01:          # the MACE default left in the box: use SevenNet's own fine-tune default
                cfg.lr = 0.004
        self.run_bg(lambda: self.session.fine_tune(cfg, log=self.logf, cancel=self.cancel), self._show_tune)

    def _ft_family_changed(self):
        sev = self.ft_family.get() == "SevenNet"
        if sev:
            self.method.set("naive")
        self.cb_method.config(state="disabled" if sev else "readonly")
        self.l_ft_note.config(text=self.T("ft_sevenn_note") if sev else "")

    def _show_tune(self, ft):
        tr = self.lang == "tr"
        m = ft.get("metrics") or {}
        lines = []
        if m:
            lines.extend(tune_summary_lines(m, tr))
            if m.get("calibration_rho") is not None:
                lines.append((f"Kalibrasyon (Spearman): {m['calibration_rho']:.2f}  (komite belirsizliği gerçek hatayı ne kadar izliyor; 1 = çok iyi)"
                              if tr else f"Calibration (Spearman): {m['calibration_rho']:.2f}  (how well committee spread follows the real error; 1 = very good)"))
            lines.extend(statistics_lines(m, tr))
            if m["n_valid"] < 10:
                lines.append("UYARI: doğrulama kümesi küçük (<10 yapı); bu sayılar yön gösterir, kesin sonuç değildir."
                             if tr else "WARNING: the validation set is small (<10 structures); these numbers are indicative, not conclusive.")
        for s in ft.get("stability") or []:
            k = s.get("index", -1) + 1
            if s.get("ok"):
                lines.append((f"Kararlılık testi (kısa MD, 300 K), doğrulama yapısı {k}: OK" if tr else f"Stability test (short MD, 300 K), validation structure {k}: OK"))
            else:
                lines.append((f"Kararlılık testi, yapı {k}: BAŞARISIZ - {s.get('reason', '')}" if tr else f"Stability test, structure {k}: FAILED - {s.get('reason', '')}"))
        lines.extend(symmetry_lines(ft.get("symmetry"), tr))
        lines.extend(conservation_lines(ft.get("conservation"), tr))
        for n in ft.get("notes", []):
            m_old = re.match(r"(\d+) file\(s\) from an earlier run of (\S+) were moved to (\S+)/ so MACE cannot pick up a stale checkpoint", n) if tr else None
            lines.append(f"{m_old.group(2)}: önceki çalıştırmadan {m_old.group(1)} dosya eski kontrol noktası karışmasın diye {m_old.group(3)}/ klasörüne taşındı" if m_old else n)
        self.tune_lbl.config(text=shown("\n".join(lines), self.lang))
        self.nb.select(self.tabs[4])

    def finish_round(self):
        if self._need():
            rec = self.session.project.current()
            if rec is None or rec["stage"] == "closed":
                messagebox.showinfo(self.T("title"), self.T("no_round")); return
            self.session.finish_round(); self._refresh()

    def write_report(self):
        if not self._need():
            return
        files = self.session.write_report()
        messagebox.showinfo(self.T("title"), "\n".join(str(f) for f in files))

    def tuned_model_file(self):
        """Path of the first fine-tuned model of this project, or None."""
        if not self.session:
            return None
        com = self.session.project.data.get("committee") or {}
        if com.get("origin") != "finetuned":
            return None
        for m in com.get("members", []):
            f = m.get("model_path")
            if f:
                return f
        return None

    def use_in_workbench(self):
        if not self._need():
            return
        f = self.tuned_model_file()
        if not f:
            messagebox.showinfo(self.T("title"), self.T("use_wb_none")); return
        if not Path(f).exists():
            messagebox.showerror(self.T("title"), self.T("use_wb_missing").format(f=f)); return
        try:
            from core.platform_utils import open_workbench
            open_workbench(model=f)
        except Exception as exc:
            messagebox.showerror(self.T("title"), str(exc)); return
        messagebox.showinfo(self.T("title"), self.T("use_wb_ok").format(m=Path(f).name))

    def make_paper_package(self):
        if not self._need():
            return
        from active_learning import paper
        def done(res):
            msg = self.T("paper_done").format(f=res["folder"], z=res["zip"] or "")
            if res.get("notes"):
                msg += "\n\n" + "\n".join(res["notes"])
            self.logf(msg); messagebox.showinfo(self.T("title"), msg)
        figs = bool(self.paper_figs.get())
        self.run_bg(lambda: paper.build(self.session, figures=figs), done)

    def do_next(self):
        if not self._need():
            return
        k = self.session.next_action()["key"]
        if k == "set_committee" and not self.demo_mode and sum(1 for v in self.preset_vars if v.get()) >= 2:
            k = "run_committee"
        {"add_pool": self.add_files, "set_committee": lambda: self.nb.select(self.tabs[1]), "run_committee": self.run_committee,
         "select": self.do_select, "prepare": self.prepare, "run_castep": self.run_castep if self._can_run_castep() else self.load_castep, "finetune": self.fine_tune,
         "finish_round": self.finish_round, "done": self.write_report, "external_wait": self.hpc_import}.get(k, lambda: None)()


def main(project=None, demo: bool = False) -> None:
    root = tk.Tk()
    app = App(root)
    root.after(5000, app.startup_update_check)
    if project:
        app._open_path(project)
    elif demo:  # "--demo": opens with the example project
        root.after(200, app.demo_project)
    root.mainloop()


if __name__ == "__main__":
    main()
