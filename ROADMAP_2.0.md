# MLIP Active Learning Studio 2.0 yol haritası (taslak) / Roadmap (draft)

Durum: taslak, tarihsiz. Sürüm 2.0.0'da madde 2, 3 ve 4'ün çekirdeği tamamlandı; kalanlar 2.x sürümlerinde; 1.5.0'ın sağlam çalışma temeli korunur.
*Status: draft, no dates. Builds on 1.5.2 and keeps the stable base of 1.5.0.*

Yayınlanmamış 2.1 adayında (14 Aralık 2026) yapılanlar: madde 5'e katkı olarak conformal hata sınırı ve bootstrap güven aralığı; madde 8'den Monte Carlo çekirdeği ve AL sekmesi (yalnız Demo modelle sınandı); madde 9'dan D-optimal seçim (deneysel); ayrıca simetri ve enerji korunumu sınamaları. Madde 1'in küçük arayüz maddelerinden "Tur N tamamlandı" başlığı ve iş kuyruğu kalıcılığı hâlâ açık. / *In the unreleased 2.1 candidate: conformal error bound and bootstrap interval (item 5), Monte Carlo core and AL tab (item 8, Demo model only), D-optimal selection (item 9, experimental), symmetry and energy-conservation checks. Still open from item 1: the "Round N finished" title and job-queue persistence.*

## İlke
Aktif öğrenme döngüsünü **tekrarlanabilir, izlenebilir ve ölçeklenebilir** bir hatta taşımak: tek bir belirsizlik ölçütüne güvenmek yerine aday üretimi, çeşitlilik, referans hesap doğrulaması ve model güncellemesi birlikte ele alınır. Kümeye doğrudan otomasyon yoktur; akış dosya tabanlıdır.

## Önce (temel)
1. **Sağlamlaştırma devamı:** v1.5.1'de yapıldı: atomik dosya yazma, geçici klasör temizliği, yarım kalan içe aktarmanın onarımı, ince ayar modellerinin korunması. v1.5.2'de yapıldı: kurulum paketindeki ASE modülleri, paketlenmiş programda worker, görünür hata kutuları, otomatik test sistemi (`TESTING.md`). Kaldı: **iş kuyruğu kalıcılığı** (nereye kaydedileceği, kapanışta "Çalışıyor" işin durumu ve iş tanımındaki yapı verisinin boyutu kararlaştırılmalı; arayüz denemesi gerekir), CUDA/CPU uyuşmazlığı uyarısı, havuz varyantı penceresi, "+ Yeni" ile yüklü yapıların temizlenmesi.
   Küçük arayüz maddeleri (v1.5.2 denemesinden): turu bitirince başlıkta "Tur N tamamlandı" gösterilmesi; DFT girdileri hazırlanınca açılan klasör için kısa açıklama ("bu dosyaları Materials Studio'ya götürün; örnekte yapılacak bir şey yok"); ince ayar ve DFT sekmelerindeki kontrol satırlarının dar pencerede alt alta inmesi; yardım ve rapor ekranında "Tur" sayacının anlamının açıklanması.
2. **Tur manifesti:** girdi dosyası SHA-256 değerleri, model ve paket sürümleri, tohumlar, DFT profili, eşikler; yöntem metni buradan üretilir.
3. **Doğrulama kümesi politikası:** sabit, eğitime hiç girmeyen; aynı MD yörüngesi eğitim ve doğrulama arasında bölünmez; yeterli büyüklük ve içerik uyarısı.
4. **Etiket tutarlılığı denetimi:** tüm etiketler aynı DFT profilinden; karışık profil uyarısı; enerji referansı (E0) belirsizliği notu.

## Sonra
5. **Belirsizlik ve durdurma:** komitede farklı model aileleri; kalibrasyon grafiği; durdurma önerisi doğrulama hatası platosu, belirsizlik düşüşü ve uzun MD kararlılığını birlikte değerlendirir; EOS, g(r), MSD gibi gözlenebilirler küçük DFT referanslarıyla karşılaştırılır.
6. **HPC dosya akışı:** CASTEP girdileri, manifest, sha256 listesi ve örnek Slurm betiği tek pakette; dönen `.castep` çıktıları toplu ve kısmi olarak içe alınır, SCF ve bütünlük denetlenir. *Durum: yapıldı (yayınlanmamış): "HPC paketi hazırla" tek zip (girdiler, manifest, SHA256SUMS, Slurm dizi betiği, README), "Dış sonuçları içe al" ile toplu ve kısmi içe alma, girdi bütünlüğü denetimi, bekleyen tur ve komut satırı. VASP girdisi/çıktısı da aynı paketle.*
7. **Tur bazlı raporlama:** enerji, kuvvet ve gerilme hataları her tur için özetlenir. *Durum: yapıldı (yayınlanmamış): makale paketinde `tables/finetune_by_round.csv` (enerji, kuvvet ve stres RMSE'si, tur başına) ve tur başına RMSE/MAE şekli.*

## En son
8. **Aday üretimi:** model yörüngelerinden MD örneklemesi (yüksek sıcaklık, hacim ve gerilme çeşitleri dahil), hücre germe, atomik titreştirme; Monte Carlo isteğe bağlı. Çakışma ve en küçük mesafe gibi fiziksel filtreler, reddedilen adaylar gerekçeyle.
9. **Seçim:** çeşitlilik tabanlı (öznitelik vektörleri üzerinde) ve tahmini DFT maliyetine duyarlı, bütçeli seçim.
10. **Arşiv paketi:** bir turun manifest, etiket, model ve raporunun tek dosya olarak dışa aktarılması.

## Kabul koşulları
- Gerçek `.castep` çıktılarıyla regresyon testleri ve uçtan uca CI testi.
- Replay ve LoRA en az bir sistemde ölçülmeden "desteklenen" sayılmaz (şu an deneysel). *Durum (14 Aralık 2026): LoRA bir sistemde ölçüldü (TiO₂ anataz, tek oksijen boşluğu; kuvvet hatası 0,164 → 0,063 eV/Å, 3 doğrulama yapısı); naive aynı sistemde kuvvet hatasını düşürmedi; replay ölçülmedi.*
- En az ikinci bir sistemde (örn. perovskit) deneme.

## Kapsam dışı
Uzak kümeye doğrudan otomasyon (akış dosya tabanlı kalır). Ek DFT kodları (VASP, DMol³, Quantum ESPRESSO) "projede tek DFT kaynağı" kuralının arkasında ayrı seçenek olarak eklendi (yayınlanmamış; DMol³ deneysel, spin-polarize hesapla henüz sınanmadı). İnce ayara SevenNet-0 eklendi (yayınlanmamış).
*Kapsamdan çıkarıldı:* "CASTEP'in program tarafından çalıştırılması" artık yapıldı (yayınlanmamış sürüm): DFT sekmesinde "CASTEP'i çalıştır" ve "Yap" düğmesi kurulu CASTEP'i çalıştırır. / *Out of scope: direct automation of a remote cluster (the flow stays file-based). Further DFT codes (VASP, DMol³) were added behind the "one DFT source per project" rule as separate options (unreleased; DMol³ experimental, not yet checked with a spin-polarised run). SevenNet-0 was added to fine-tuning (unreleased). Removed from this list: running CASTEP from the program is now done (unreleased): "Run CASTEP" on the DFT tab and the "Do it" button run the installed CASTEP.*

## Korunacaklar (1.5.0'dan)
Varsayılan CASTEP profili (PBE, 571,4 eV, k-aralığı 0,04 1/Å, stres açık), UTF-8 güvenliği, ayrıntılı hücre uyuşmazlığı mesajı, içe aktarma sayaçları, aynı modelin önce/sonrası karşılaştırması, stres ağırlığı 30, replay sınırı.
