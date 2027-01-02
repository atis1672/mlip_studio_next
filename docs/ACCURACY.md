# Doğruluk tablosu / Accuracy table

*[Türkçe](#türkçe) · [English](#english) · [Kaynaklar / Sources](#kaynaklar--sources)*

## Türkçe

Yedi iyi bilinen kristalde MLIP Workbench'in hesapladığı değerler, yayımlanmış ölçümlerin yanında. Zayıf çıkan sonuçlar da tablodadır.

**Model:** MACE-MPA-0 (medium), D3 düzeltmesi yok, 64 bit. Program bu modeli yalnızca çalıştırır; tablodaki farkların çoğu modelin kendisindendir. Başka bir model başka sayılar verir.

**Üç sayıyı ayırın:**

- **Deney:** Hesapta sıcaklık ve sıfır noktası titreşimi yoktur. Bu yüzden elde varsa 0 K'ye uzatılmış ya da düşük sıcaklıkta ölçülmüş değer yazıldı; her satırda ölçümün sıcaklığı durur. Bulunamayan yerde oda sıcaklığı değeri vardır.
- **PBE (yayımlanmış):** Model, PBE ve PBE+U ile hesaplanmış yapılardan öğrendi [25]. Materials Project verisinde U yalnızca bazı geçiş metallerine uygulanır, bu tablodaki elementlerin hiçbirine uygulanmaz [26]; karşılaştırma bu yüzden U'suz PBE iledir. PBE'nin deneyden farkı modele de geçer ve programın hatası değildir.
- **Modelin PBE'den farkı:** Modelin öğrendiği yöntemden ne kadar saptığını gösterir.

### Örgü sabitleri

<!-- accuracy:lattice-tr -->

| Malzeme | Büyüklük | Hesap | Deney | Fark | PBE (yayımlanmış) | Modelin PBE'den farkı | Deneyin sıcaklığı | Kaynak |
|---|---|---:|---:|---:|---:|---:|---|---|
| bakır | a (Å) | 3,640 | 3,595 | +%1,2 | 3,628 | +%0,3 | 0 K (hareketsiz örgü) | [1], [2] |
| alüminyum | a (Å) | 4,039 | 4,019 | +%0,5 | 4,037 | %0,0 | 0 K (hareketsiz örgü) | [1], [2] |
| silisyum | a (Å) | 5,467 | 5,422 | +%0,8 | 5,466 | %0,0 | 0 K (hareketsiz örgü) | [1], [2] |
| MgO | a (Å) | 4,256 | 4,188 | +%1,6 | 4,255 | %0,0 | 0 K (hareketsiz örgü) | [1], [2] |
| NaCl | a (Å) | 5,713 | 5,565 | +%2,7 | 5,700 | +%0,2 | 0 K (hareketsiz örgü) | [1], [2] |
| SrTiO₃ (kübik) | a (Å) | 3,943 | 3,905 | +%1,0 | 3,942 | %0,0 | oda sıcaklığı | [5], [19] |
| TiO₂ (anataz) | a (Å) | 3,823 | 3,782 | +%1,1 | 3,805 | +%0,5 | 15 K | [3], [4] |
| TiO₂ (anataz) | c (Å) | 9,696 | 9,502 | +%2,0 | 9,716 | −%0,2 | 15 K | [3], [4] |

<!-- /accuracy:lattice-tr -->

### Hacim modülü ve elastik sabitler

<!-- accuracy:elastic-tr -->

| Malzeme | Büyüklük | Hesap | Deney | Fark | PBE (yayımlanmış) | Modelin PBE'den farkı | Deneyin sıcaklığı | Kaynak |
|---|---|---:|---:|---:|---:|---:|---|---|
| bakır | B (GPa) | 130,6 | 142,0 | −%8,0 | 141,7 | −%7,9 | 0 K'ye uzatılmış | [6] |
| bakır | C₁₁ (GPa) | 156,8 | 176,2 | −%11,0 | 177,5 | −%11,7 | 0 K'ye uzatılmış | [6] |
| bakır | C₁₂ (GPa) | 117,5 | 124,9 | −%5,9 | 123,8 | −%5,1 | 0 K'ye uzatılmış | [6] |
| bakır | C₄₄ (GPa) | 78,5 | 81,8 | −%4,1 | 79,3 | −%1,0 | 0 K'ye uzatılmış | [6] |
| alüminyum | B (GPa) | 81,4 | 79,4 | +%2,5 | 78,0 | +%4,3 | 0 K'ye uzatılmış | [7], [2] |
| alüminyum | C₁₁ (GPa) | 114,6 | 114,3 | +%0,3 | 109,3 | +%4,9 | 0 K'ye uzatılmış | [7] |
| alüminyum | C₁₂ (GPa) | 64,7 | 61,9 | +%4,6 | 57,5 | +%12,6 | 0 K'ye uzatılmış | [7] |
| alüminyum | C₄₄ (GPa) | 29,2 | 31,6 | −%7,5 | 30,1 | −%2,9 | 0 K'ye uzatılmış | [7] |
| silisyum | B (GPa) | 86,3 | 99,2 | −%13,0 | 89,2 | −%3,3 | 77 K | [7], [2] |
| silisyum | C₁₁ (GPa) | 127,1 | 167,5 | −%24,1 | 153,0 | −%16,9 | 77 K | [7], [8] |
| silisyum | C₁₂ (GPa) | 65,8 | 65,0 | +%1,3 | 57,0 | +%15,5 | 77 K | [7], [8] |
| silisyum | C₄₄ (GPa) | 67,3 | 80,1 | −%16,0 | 74,0 | −%9,1 | 77 K | [7], [8] |
| MgO | B (GPa) | 147,7 | 162,5 | −%9,1 | 149,0 | −%0,9 | 300 K | [9], [2] |
| MgO | C₁₁ (GPa) | 265,4 | 297,0 | −%10,7 | 279,0 | −%4,9 | 300 K | [9], [8] |
| MgO | C₁₂ (GPa) | 88,9 | 95,2 | −%6,6 | 92,0 | −%3,4 | 300 K | [9], [8] |
| MgO | C₄₄ (GPa) | 135,9 | 155,7 | −%12,7 | 145,0 | −%6,3 | 300 K | [9], [8] |
| NaCl | B (GPa) | 20,7 | 26,6 | −%22,1 | 23,6 | −%12,2 | 4,2 K | [10], [2] |
| NaCl | C₁₁ (GPa) | 42,8 | 57,3 | −%25,4 | 47,4 | −%9,7 | 4,2 K | [10] |
| NaCl | C₁₂ (GPa) | 9,7 | 11,2 | −%13,7 | 11,8 | −%18,1 | 4,2 K | [10] |
| NaCl | C₄₄ (GPa) | 12,4 | 13,3 | −%6,7 | 12,2 | +%1,5 | 4,2 K | [10] |
| SrTiO₃ (kübik) | B (GPa) | 173,9 | 173,7 | +%0,1 | 170,7 | +%1,9 | 25 °C | [11], [5] |
| SrTiO₃ (kübik) | C₁₁ (GPa) | 313,7 | 315,6 | −%0,6 | 314,0 | −%0,1 | 25 °C | [11], [5] |
| SrTiO₃ (kübik) | C₁₂ (GPa) | 104,0 | 102,7 | +%1,2 | 99,0 | +%5,0 | 25 °C | [11], [5] |
| SrTiO₃ (kübik) | C₄₄ (GPa) | 110,5 | 121,5 | −%9,1 | 111,0 | −%0,5 | 25 °C | [11], [5] |
| TiO₂ (anataz) | B (GPa) | 170,0 | 179,0 | −%5,0 | 188,0 | −%9,6 | 298 K | [12], [4] |

<!-- /accuracy:elastic-tr -->

Anatazın hacim modülü Reuss değeridir (basınç altındaki deneyin ölçtüğü). Tek kristal elastik sabitleri için doğrulanabilen bir ölçüm bulunamadı, bu yüzden tabloda yoktur.

### Fonon frekansları

<!-- accuracy:phonon-tr -->

| Malzeme | Büyüklük | Hesap | Deney | Fark | PBE (yayımlanmış) | Modelin PBE'den farkı | Deneyin sıcaklığı | Kaynak |
|---|---|---:|---:|---:|---:|---:|---|---|
| bakır | X noktası, boyuna (THz) | 6,96 | 7,25 | −%4,0 | – | – | kaynakta yazmıyor | [13], [22] |
| bakır | X noktası, enine (THz) | 4,87 | 5,13 | −%5,1 | – | – | kaynakta yazmıyor | [13], [22] |
| alüminyum | X noktası, boyuna (THz) | 7,86 | 9,68 | −%18,8 | 9,35 | −%16,0 | 80 K | [14], [15], [13] |
| alüminyum | X noktası, enine (THz) | 5,46 | 5,81 | −%5,9 | 5,72 | −%4,5 | 80 K | [14], [15], [13] |
| silisyum | Γ, optik (THz) | 12,68 | 15,60 | −%18,7 | 15,05 | −%15,8 | 300 K | [16], [17] |
| MgO | Γ, enine optik (THz) | 9,87 | 11,96 | −%17,5 | 11,18 | −%11,8 | 6 K | [18], [17] |
| NaCl | Γ, enine optik (THz) | 4,37 | 5,34 | −%18,2 | – | – | 2 K (aşağıdaki nota bakın) | [10], [23] |
| SrTiO₃ (kübik) | Γ, TO2 (THz) | 4,37 | 5,25 | −%16,8 | 4,38 | −%0,3 | 297 K | [19] |
| SrTiO₃ (kübik) | Γ, en yüksek TO (THz) | 15,01 | 16,34 | −%8,1 | 15,23 | −%1,5 | 297 K | [19] |
| TiO₂ (anataz) | Raman Eg (THz) | 2,88 | 4,29 | −%32,8 | 3,45 | −%16,6 | oda sıcaklığı | [20], [21] |
| TiO₂ (anataz) | Raman Eg (THz) | 5,59 | 5,94 | −%5,9 | 5,27 | +%5,9 | oda sıcaklığı | [20], [21] |
| TiO₂ (anataz) | Raman B₁g (THz) | 10,15 | 11,84 | −%14,3 | 10,85 | −%6,4 | oda sıcaklığı | [20], [21] |
| TiO₂ (anataz) | Raman B₁g (THz) | 12,72 | 15,35 | −%17,1 | 14,32 | −%11,2 | oda sıcaklığı | [20], [21] |
| TiO₂ (anataz) | Raman A₁g (THz) | 13,08 | 15,53 | −%15,8 | 14,82 | −%11,8 | oda sıcaklığı | [20], [21] |
| TiO₂ (anataz) | Raman Eg (THz) | 16,47 | 19,16 | −%14,0 | 17,98 | −%8,4 | oda sıcaklığı | [20], [21] |

<!-- /accuracy:phonon-tr -->

- **Bakır:** Kaynak ölçümün sıcaklığını yazmıyor. Ayrı bir çalışmaya göre yüksek frekanslar 49 K ile 298 K arasında yaklaşık %1 ya da daha az değişir [22].
- **NaCl:** Ölçüm 2 K ve 290 K'de yapıldı; alıntılayan kaynak 5,34 THz'in hangisine ait olduğunu yazmıyor. 80 K'de ölçülen 5,17 THz'den [23] yüksek olduğu için 2 K değeri olarak alındı.
- **SrTiO₃:** Kübik yapı 0 K'de kararlı değildir. Hesapta Γ'daki en düşük enine optik kip sanaldır (3,75i THz); yayımlanmış PBE sonucu da sanaldır (4,0i THz) [19]. Oda sıcaklığında kristali titreşimlerin kendisi kararlı tutar; bu etki harmonik hesapta yoktur.
- **Polar kristaller:** Model uzun erimli dipol etkileşimini vermez, bu yüzden boyuna optik frekanslar (LO) tabloya alınmadı.

### Büyük farkların nedeni

- **Örgü sabitleri** deneyden en çok %2,7 büyüktür. PBE'nin değerleri de neredeyse aynı ölçüde büyüktür; model PBE'den en çok %0,5 sapar.
- **Optik ve bölge sınırındaki fononlar** belirgin biçimde düşüktür: silisyum, MgO, NaCl ve alüminyumda (boyuna) %17-19. Silisyum, MgO ve alüminyumda yayımlanmış PBE değeri deneyin yalnızca %3-7 altındadır, dolayısıyla farkın çoğu modeldendir. Anatazın en düşük Raman çizgisi %33 düşüktür; bunun yarıdan fazlası PBE'de de vardır. Genel amaçlı MLIP modellerinde bu yumuşama bilinir [24]: öğrenme verisi çoğunlukla dengeye yakın yapılardan oluşur.
- **C₁₁ sabiti** silisyum ve NaCl'de yaklaşık dörtte bir, bakırda %11 düşüktür. Bakırda PBE deneyle uyuşur, fark modeldendir. Silisyumda farkın çoğu modelden, NaCl'de çoğu PBE'den gelir.
- **Program sınandı:** Aynı modelle fononlar programdan bağımsız olarak phonopy ile (Al, Cu, Si, MgO, SrTiO₃, anataz), elastik sabitler enerji-gerinim eğrilerinden (Al, Si, MgO) yeniden hesaplandı. Sonuçlar 0,01 THz ve 0,2 GPa içinde aynıdır.

Fonon ya da elastik sabit sizin için önemliyse sonucu birkaç DFT hesabıyla karşılaştırın ya da modeli kendi malzemeniz için ince ayarlayın (MLIP Active Learning Studio).

### Hesabın ayarları

Hücre gevşetme `fmax` 0,0005 eV/Å; elastik sabitler ±%0,5 gerinim ve 4 nokta; fonon yer değiştirmesi 0,01 Å. Süper hücre ilkel hücrenin 4×4×4 katı (Cu, Al, Si, MgO, NaCl), 2×2×2 katı (SrTiO₃) ve 3×3×3 katıdır (anataz).

Yakınsama: gerinimi %0,25 ile %1 arasında değiştirmek kübik kristallerin Cᵢⱼ değerlerini en çok 0,5 GPa oynatır. Cu, Al, Si, MgO ve NaCl'de 6×6×6, SrTiO₃'te 3×3×3 süper hücre tablodaki frekansları 0,001 THz içinde değiştirmez.

### Kendi sonucunuzu karşılaştırırken

- **Elastik sabitler kristalin geleneksel hücresinin eksenlerinde yazılır** (x ∥ a, z ∥ c); sonuç sayfası eksenleri ve hücreyi söyler. İlkel hücreli bir CIF dosyası da aynı sabitleri verir: anatazın ilkel hücresiyle C₁₁ 287,0 GPa, geleneksel hücresiyle 286,9 GPa. Yayımlanmış değerin aynı eksenlerde verildiğine bakın; trigonal kristalde C₁₄'ün işareti a ekseninin seçimine bağlıdır. `2.4.0` ve öncesi sabitleri yüklenen hücrenin eksenlerinde yazıyordu: ilkel hücreyle alınmış eski C₁₁, C₁₂, C₄₄ sayılarını yeniden hesaplayın. Hacim ve kayma modülleri bundan etkilenmez.
- **EOS adımı kübik olmayan kristalde her hacimde hücrenin biçimini de gevşetir** ("Hücre biçimi: otomatik"). Bulduğu hacim modülü böylece basınç deneyiyle karşılaştırılabilir: anatazda 170,9 GPa, elastik sabitlerden gelen Reuss değeri 170,0 GPa. `2.4.0` ve öncesi biçimi sabit tutuyordu ve 181,5 GPa buluyordu; "sabit" seçilirse aynı sayı çıkar. Kübik kristallerde sonuç değişmedi.

### Yeniden çalıştırma

İşler `docs/accuracy/jobs.json`, yapılar `docs/accuracy/structures`, sayılar `results.json` ve `published.json` içindedir. MACE ortamının Python'u ile:

```
python docs/accuracy/accuracy.py run
python docs/accuracy/accuracy.py table
```

İlk komut hesapları programın kendi işleyicisiyle yineler, ikincisi tabloları yeniden yazar. Aynı ayarlar programda *Hesap kurulumu* penceresinden de girilebilir. Bu tablo: 31 Aralık 2026, Linux, işlemci (CPU); `mace-torch 0.3.17`, `torch 2.15.0`, `ase 3.30.0`. Model dosyasının SHA-256 özeti `results.json` içindedir.

## English

What MLIP Workbench calculates for seven well-known crystals, beside published measurements. The results that come out poorly are in the table too.

**Model:** MACE-MPA-0 (medium), no D3 correction, 64 bit. The program only runs this model; most of the differences in the tables belong to the model itself. Another model gives other numbers.

**Three numbers to keep apart:**

- **Experiment:** the calculation has no temperature and no zero-point motion. Where there is one, the value extrapolated to 0 K or measured at low temperature is given; every line shows the temperature of the measurement. Elsewhere it is the room temperature value.
- **PBE (published):** the model learned from structures calculated with PBE and PBE+U [25]. In the Materials Project data only some transition metals get a U, none of the elements of this table [26]; so the comparison is with PBE without U. The error of PBE against experiment passes to the model and is no error of the program.
- **Model against PBE:** how far the model is from the method it learned from.

### Lattice constants

<!-- accuracy:lattice-en -->

| Material | Quantity | Calculated | Experiment | Difference | PBE (published) | Model against PBE | Temperature of the experiment | Source |
|---|---|---:|---:|---:|---:|---:|---|---|
| copper | a (Å) | 3.640 | 3.595 | +1.2% | 3.628 | +0.3% | 0 K (static lattice) | [1], [2] |
| aluminium | a (Å) | 4.039 | 4.019 | +0.5% | 4.037 | 0.0% | 0 K (static lattice) | [1], [2] |
| silicon | a (Å) | 5.467 | 5.422 | +0.8% | 5.466 | 0.0% | 0 K (static lattice) | [1], [2] |
| MgO | a (Å) | 4.256 | 4.188 | +1.6% | 4.255 | 0.0% | 0 K (static lattice) | [1], [2] |
| NaCl | a (Å) | 5.713 | 5.565 | +2.7% | 5.700 | +0.2% | 0 K (static lattice) | [1], [2] |
| SrTiO₃ (cubic) | a (Å) | 3.943 | 3.905 | +1.0% | 3.942 | 0.0% | room temperature | [5], [19] |
| TiO₂ (anatase) | a (Å) | 3.823 | 3.782 | +1.1% | 3.805 | +0.5% | 15 K | [3], [4] |
| TiO₂ (anatase) | c (Å) | 9.696 | 9.502 | +2.0% | 9.716 | −0.2% | 15 K | [3], [4] |

<!-- /accuracy:lattice-en -->

### Bulk modulus and elastic constants

<!-- accuracy:elastic-en -->

| Material | Quantity | Calculated | Experiment | Difference | PBE (published) | Model against PBE | Temperature of the experiment | Source |
|---|---|---:|---:|---:|---:|---:|---|---|
| copper | B (GPa) | 130.6 | 142.0 | −8.0% | 141.7 | −7.9% | extrapolated to 0 K | [6] |
| copper | C₁₁ (GPa) | 156.8 | 176.2 | −11.0% | 177.5 | −11.7% | extrapolated to 0 K | [6] |
| copper | C₁₂ (GPa) | 117.5 | 124.9 | −5.9% | 123.8 | −5.1% | extrapolated to 0 K | [6] |
| copper | C₄₄ (GPa) | 78.5 | 81.8 | −4.1% | 79.3 | −1.0% | extrapolated to 0 K | [6] |
| aluminium | B (GPa) | 81.4 | 79.4 | +2.5% | 78.0 | +4.3% | extrapolated to 0 K | [7], [2] |
| aluminium | C₁₁ (GPa) | 114.6 | 114.3 | +0.3% | 109.3 | +4.9% | extrapolated to 0 K | [7] |
| aluminium | C₁₂ (GPa) | 64.7 | 61.9 | +4.6% | 57.5 | +12.6% | extrapolated to 0 K | [7] |
| aluminium | C₄₄ (GPa) | 29.2 | 31.6 | −7.5% | 30.1 | −2.9% | extrapolated to 0 K | [7] |
| silicon | B (GPa) | 86.3 | 99.2 | −13.0% | 89.2 | −3.3% | 77 K | [7], [2] |
| silicon | C₁₁ (GPa) | 127.1 | 167.5 | −24.1% | 153.0 | −16.9% | 77 K | [7], [8] |
| silicon | C₁₂ (GPa) | 65.8 | 65.0 | +1.3% | 57.0 | +15.5% | 77 K | [7], [8] |
| silicon | C₄₄ (GPa) | 67.3 | 80.1 | −16.0% | 74.0 | −9.1% | 77 K | [7], [8] |
| MgO | B (GPa) | 147.7 | 162.5 | −9.1% | 149.0 | −0.9% | 300 K | [9], [2] |
| MgO | C₁₁ (GPa) | 265.4 | 297.0 | −10.7% | 279.0 | −4.9% | 300 K | [9], [8] |
| MgO | C₁₂ (GPa) | 88.9 | 95.2 | −6.6% | 92.0 | −3.4% | 300 K | [9], [8] |
| MgO | C₄₄ (GPa) | 135.9 | 155.7 | −12.7% | 145.0 | −6.3% | 300 K | [9], [8] |
| NaCl | B (GPa) | 20.7 | 26.6 | −22.1% | 23.6 | −12.2% | 4.2 K | [10], [2] |
| NaCl | C₁₁ (GPa) | 42.8 | 57.3 | −25.4% | 47.4 | −9.7% | 4.2 K | [10] |
| NaCl | C₁₂ (GPa) | 9.7 | 11.2 | −13.7% | 11.8 | −18.1% | 4.2 K | [10] |
| NaCl | C₄₄ (GPa) | 12.4 | 13.3 | −6.7% | 12.2 | +1.5% | 4.2 K | [10] |
| SrTiO₃ (cubic) | B (GPa) | 173.9 | 173.7 | +0.1% | 170.7 | +1.9% | 25 °C | [11], [5] |
| SrTiO₃ (cubic) | C₁₁ (GPa) | 313.7 | 315.6 | −0.6% | 314.0 | −0.1% | 25 °C | [11], [5] |
| SrTiO₃ (cubic) | C₁₂ (GPa) | 104.0 | 102.7 | +1.2% | 99.0 | +5.0% | 25 °C | [11], [5] |
| SrTiO₃ (cubic) | C₄₄ (GPa) | 110.5 | 121.5 | −9.1% | 111.0 | −0.5% | 25 °C | [11], [5] |
| TiO₂ (anatase) | B (GPa) | 170.0 | 179.0 | −5.0% | 188.0 | −9.6% | 298 K | [12], [4] |

<!-- /accuracy:elastic-en -->

The bulk modulus of anatase is the Reuss value (what an experiment under pressure measures). No measurement of its single-crystal elastic constants could be confirmed, so they are not in the table.

### Phonon frequencies

<!-- accuracy:phonon-en -->

| Material | Quantity | Calculated | Experiment | Difference | PBE (published) | Model against PBE | Temperature of the experiment | Source |
|---|---|---:|---:|---:|---:|---:|---|---|
| copper | X point, longitudinal (THz) | 6.96 | 7.25 | −4.0% | – | – | not stated in the source | [13], [22] |
| copper | X point, transverse (THz) | 4.87 | 5.13 | −5.1% | – | – | not stated in the source | [13], [22] |
| aluminium | X point, longitudinal (THz) | 7.86 | 9.68 | −18.8% | 9.35 | −16.0% | 80 K | [14], [15], [13] |
| aluminium | X point, transverse (THz) | 5.46 | 5.81 | −5.9% | 5.72 | −4.5% | 80 K | [14], [15], [13] |
| silicon | Γ, optical (THz) | 12.68 | 15.60 | −18.7% | 15.05 | −15.8% | 300 K | [16], [17] |
| MgO | Γ, transverse optical (THz) | 9.87 | 11.96 | −17.5% | 11.18 | −11.8% | 6 K | [18], [17] |
| NaCl | Γ, transverse optical (THz) | 4.37 | 5.34 | −18.2% | – | – | 2 K (see the note below) | [10], [23] |
| SrTiO₃ (cubic) | Γ, TO2 (THz) | 4.37 | 5.25 | −16.8% | 4.38 | −0.3% | 297 K | [19] |
| SrTiO₃ (cubic) | Γ, highest TO (THz) | 15.01 | 16.34 | −8.1% | 15.23 | −1.5% | 297 K | [19] |
| TiO₂ (anatase) | Raman Eg (THz) | 2.88 | 4.29 | −32.8% | 3.45 | −16.6% | room temperature | [20], [21] |
| TiO₂ (anatase) | Raman Eg (THz) | 5.59 | 5.94 | −5.9% | 5.27 | +5.9% | room temperature | [20], [21] |
| TiO₂ (anatase) | Raman B₁g (THz) | 10.15 | 11.84 | −14.3% | 10.85 | −6.4% | room temperature | [20], [21] |
| TiO₂ (anatase) | Raman B₁g (THz) | 12.72 | 15.35 | −17.1% | 14.32 | −11.2% | room temperature | [20], [21] |
| TiO₂ (anatase) | Raman A₁g (THz) | 13.08 | 15.53 | −15.8% | 14.82 | −11.8% | room temperature | [20], [21] |
| TiO₂ (anatase) | Raman Eg (THz) | 16.47 | 19.16 | −14.0% | 17.98 | −8.4% | room temperature | [20], [21] |

<!-- /accuracy:phonon-en -->

- **Copper:** the source does not state the temperature of the measurement. According to a separate study the high frequencies change by about 1% or less between 49 K and 298 K [22].
- **NaCl:** it was measured at 2 K and 290 K; the source that quotes it does not say which of the two 5.34 THz belongs to. It is taken as the 2 K value because it lies above the 5.17 THz measured at 80 K [23].
- **SrTiO₃:** the cubic structure is not stable at 0 K. The lowest transverse optical mode at Γ is imaginary in the calculation (3.75i THz), and so it is in published PBE work (4.0i THz) [19]. At room temperature the vibrations themselves keep the crystal cubic; a harmonic calculation does not have this effect.
- **Polar crystals:** the model gives no long-range dipole interaction, so longitudinal optical (LO) frequencies are not in the table.

### Where the large differences come from

- **Lattice constants** are at most 2.7% too large. The PBE values are too large by almost the same amount; the model is within 0.5% of PBE.
- **Optical and zone-boundary phonons** are clearly too low: 17-19% in silicon, MgO, NaCl and aluminium (longitudinal). In silicon, MgO and aluminium the published PBE value is only 3-7% below experiment, so most of the difference comes from the model. The lowest Raman line of anatase is 33% too low; more than half of that is in PBE too. The softening is known for general-purpose MLIP models [24]: their training data is mostly made of structures close to equilibrium.
- **C₁₁** is about a quarter too low in silicon and NaCl and 11% too low in copper. In copper PBE agrees with experiment, so the difference is the model's. In silicon most of it comes from the model, in NaCl most of it from PBE.
- **The program was checked:** with the same model, phonons were calculated again without the program using phonopy (Al, Cu, Si, MgO, SrTiO₃, anatase), and elastic constants from energy-strain curves (Al, Si, MgO). The results agree within 0.01 THz and 0.2 GPa.

If phonons or elastic constants matter to you, compare the result with a few DFT calculations or fine-tune the model for your material (MLIP Active Learning Studio).

### Settings of the calculation

Cell relaxation with `fmax` 0.0005 eV/Å; elastic constants with ±0.5% strain and 4 points; phonon displacement 0.01 Å. The supercell is 4×4×4 primitive cells (Cu, Al, Si, MgO, NaCl), 2×2×2 (SrTiO₃) and 3×3×3 (anatase).

Convergence: changing the strain between 0.25% and 1% moves Cᵢⱼ of the cubic crystals by at most 0.5 GPa. A 6×6×6 supercell for Cu, Al, Si, MgO and NaCl, and 3×3×3 for SrTiO₃, leaves the frequencies of the table the same within 0.001 THz.

### When you compare your own result

- **Elastic constants are written along the axes of the conventional cell of the crystal** (x ∥ a, z ∥ c); the result page names the axes and the cell. A CIF file with a primitive cell gives the same constants: C₁₁ of anatase is 287.0 GPa with the primitive and 286.9 GPa with the conventional cell. Check that the published value stands along the same axes; in a trigonal crystal the sign of C₁₄ depends on the choice of the a axis. Up to 2.4.0 the constants were written along the axes of the loaded cell: calculate old C₁₁, C₁₂, C₄₄ values from a primitive cell again. The bulk and shear moduli are not affected.
- **In a crystal that is not cubic the EOS step also relaxes the shape of the cell at each volume** ("Cell shape: automatic"). Its bulk modulus can then be compared with an experiment under pressure: 170.9 GPa in anatase, against 170.0 GPa for the Reuss value from the elastic constants. Up to 2.4.0 the shape was kept and the result was 181.5 GPa; "fixed" still gives that number. For cubic crystals nothing has changed.

### Running it again

The jobs are in `docs/accuracy/jobs.json`, the structures in `docs/accuracy/structures`, the numbers in `results.json` and `published.json`. With the Python of the MACE environment:

```
python docs/accuracy/accuracy.py run
python docs/accuracy/accuracy.py table
```

The first command repeats the calculations with the program's own worker, the second writes the tables again. The same settings can be entered in the *Compute setup* window of the program. This table: 31 December 2026, Linux, CPU; `mace-torch 0.3.17`, `torch 2.15.0`, `ase 3.30.0`. The SHA-256 of the model file is in `results.json`.

## Kaynaklar / Sources

Her yayımlanmış değer aşağıdaki kaynaklarda okundu. "Quotes" yazan yerde değer özgün ölçümden değil, onu alıntılayan makaleden okundu. / *Every published value was read in the sources below. Where it says "quotes", the value was read in the paper that quotes the measurement, not in the original one.*

<!-- accuracy:sources -->

- **[1]** P. Hao, Y. Fang, J. Sun, G. I. Csonka, P. H. T. Philipsen, J. P. Perdew, *Phys. Rev. B* **85**, 014111 (2012), Table III. Experimental lattice constants of Haas, Tran, Blaha (*Phys. Rev. B* **79**, 085104, 2009), with the zero-point expansion calculated from phonons and taken out. [doi](https://doi.org/10.1103/PhysRevB.85.014111)
- **[2]** G. I. Csonka, J. P. Perdew, A. Ruzsinszky, P. H. T. Philipsen, S. Lebègue, J. Paier, O. A. Vydrov, J. G. Ángyán, *Phys. Rev. B* **79**, 155107 (2009), Tables II and V: PBE values, and a second set of corrected experimental values. [arXiv:0903.4037](https://arxiv.org/abs/0903.4037)
- **[3]** T. Zhu, S.-P. Gao, *J. Phys. Chem. C* **118**, 11385 (2014), Table II; quotes the neutron diffraction of Burdett et al., *J. Am. Chem. Soc.* **109**, 3639 (1987), at 15 K and 295 K, and gives PBE values (3.797 and 9.720 Å). [arXiv:1312.2297](https://arxiv.org/abs/1312.2297)
- **[4]** J. Pohlmann, M. Raman, L. Bonds, K. Park, *Molecules* **30**, 560 (2025), Table 1: PBE without U. [doi](https://doi.org/10.3390/molecules30030560)
- **[5]** C. M. Frostenson, E. Jedvik Granhed, V. Shukla, P. A. T. Olsson, E. Schröder, P. Hyldgaard (2021), Table I: PBE; quotes the X-ray diffraction of Schmidbauer, Kwasniewski, Schwarzkopf (2012) at room temperature. [arXiv:2109.07393](https://arxiv.org/abs/2109.07393)
- **[6]** C. Malica, A. Dal Corso, *J. Phys.: Condens. Matter* (2021), Table 1: PBE of copper; quotes Overton and Gaffney, *Phys. Rev.* **98**, 969 (1955), extrapolated to 0 K. [arXiv:2109.00459](https://arxiv.org/abs/2109.00459)
- **[7]** C. Malica, A. Dal Corso, *J. Phys.: Condens. Matter* (2020), Table 2; quotes for aluminium Kamm and Alers, *J. Appl. Phys.* **35**, 327 (1964), extrapolated to 0 K, for silicon McSkimin, *J. Appl. Phys.* **24**, 988 (1953), at 77 K; PBE of aluminium after Golesorkhtabar et al., *Comput. Phys. Commun.* **184**, 1861 (2013). [arXiv:2109.13551](https://arxiv.org/abs/2109.13551)
- **[8]** M. Råsander, M. A. Moram, *J. Chem. Phys.* **143**, 144104 (2015), Tables II–VI: PBE of silicon and MgO. [arXiv:1505.02379](https://arxiv.org/abs/1505.02379)
- **[9]** C.-S. Zha, H.-K. Mao, R. J. Hemley, *Proc. Natl. Acad. Sci.* **97**, 13494 (2000): MgO at 300 K; agrees with two other measurements quoted there. [doi](https://doi.org/10.1073/pnas.240466697)
- **[10]** J. Abou Haibeh, S. Huberman (2023), Tables 1 and 2: PBE of NaCl; quotes Lewis, Lehoczky, Briscoe, *Phys. Rev.* **161**, 877 (1967), "Elastic Constants of the Alkali Halides at 4.2 K", and for the TO frequency Lowndes and Martin, *Proc. R. Soc. A* **308**, 473 (1969). [arXiv:2311.05107](https://arxiv.org/abs/2311.05107)
- **[11]** J. B. Wachtman, M. L. Wheat, S. Marzullo, *J. Res. Natl. Bur. Stand.* **67A**, 193 (1963): SrTiO₃ at 25 °C. [doi](https://doi.org/10.6028/jres.067A.018)
- **[12]** T. Arlt, M. Bermejo, M. A. Blanco, L. Gerward, J. Z. Jiang, J. Staun Olsen, J. M. Recio, *Phys. Rev. B* **61**, 14414 (2000): anatase single crystal, X-ray diffraction under pressure, 298 K, 179(2) GPa. [doi](https://doi.org/10.1103/PhysRevB.61.14414)
- **[13]** S. Y. Savrasov, D. Y. Savrasov, *Phys. Rev. B* **54**, 16487 (1996), Table I; quotes neutron data from Landolt-Börnstein III/13a (1981). [arXiv:cond-mat/9604124](https://arxiv.org/abs/cond-mat/9604124)
- **[14]** F. Ercolessi, J. B. Adams, *Europhys. Lett.* **26**, 583 (1994); quotes the neutron data of Stedman and Nilsson, *Phys. Rev.* **145**, 492 (1966), at 80 K. [arXiv:cond-mat/9306054](https://arxiv.org/abs/cond-mat/9306054)
- **[15]** A. Linda (2026): PBE of aluminium, 125-atom cell. [arXiv:2611.12218](https://arxiv.org/abs/2611.12218)
- **[16]** J. H. Parker, D. W. Feldman, M. Ashkin, *Phys. Rev.* **155**, 712 (1967): Raman line of silicon at 300 K, 520.2 ± 0.5 cm⁻¹. [doi](https://doi.org/10.1103/PhysRev.155.712)
- **[17]** L. He, F. Liu, G. Hautier, M. J. T. Oliveira, M. A. L. Marques, F. D. Vila, J. J. Rehr, G.-M. Rignanese, A. Zhou, *Phys. Rev. B* **89**, 064305 (2014): PBE at Γ, silicon 502 cm⁻¹, MgO 373 cm⁻¹. [arXiv:1309.4805](https://arxiv.org/abs/1309.4805)
- **[18]** T. Sun, P. B. Allen, D. G. Stahnke, S. D. Jacobsen, C. C. Homes, *Phys. Rev. B* **77**, 134303 (2008): infrared, MgO, 398.9 cm⁻¹ at 6 K and 396.5 cm⁻¹ at 295 K. [arXiv:0704.2267](https://arxiv.org/abs/0704.2267)
- **[19]** R. A. Evarestov, E. Blokhin, D. Gryaznov, E. A. Kotomin, J. Maier, *Phys. Rev. B* **83**, 134108 (2011), Table 4: PBE with plane waves (133i, 146 and 508 cm⁻¹); quotes the infrared data of Servoin, Luspin, Gervais, *Phys. Rev. B* **22**, 5501 (1980), at 297 K: 175 and 545 cm⁻¹. [arXiv:1008.4003](https://arxiv.org/abs/1008.4003)
- **[20]** M. Giarola, A. Sanson, F. Monti, G. Mariotto, M. Bettinelli, A. Speghini, G. Salviulo, *Phys. Rev. B* **81**, 174305 (2010): Raman lines of anatase at room temperature, 143, 198, 395, 512, 518 and 639 cm⁻¹. [doi](https://doi.org/10.1103/PhysRevB.81.174305)
- **[21]** P. R. Varadwaj, V. A. Dinh, Y. Morikawa, R. Asahi, *ACS Omega* **8**, 22003 (2023), Table 6: PBE of anatase (Ti_sv potential: 115.2, 175.9, 361.8, 477.6, 494.4, 599.7 cm⁻¹). [doi](https://doi.org/10.1021/acsomega.3c02038)
- **[22]** R. M. Nicklow, G. Gilat, H. G. Smith, L. J. Raubenheimer, M. K. Wilkinson, *Phys. Rev.* **164**, 922 (1967), abstract: in copper the higher frequencies change by about 1 % or less between 49 and 298 K. [doi](https://doi.org/10.1103/PhysRev.164.922)
- **[23]** G. Raunio, L. Almqvist, R. Stedman, *Phys. Rev.* **178**, 1496 (1969): neutron data of NaCl, mainly at 80 K; the TO value, 5.17 THz, is quoted in [10]. [doi](https://doi.org/10.1103/PhysRev.178.1496)
- **[24]** B. Deng, Y. Choi, P. Zhong, J. Riebesell, S. Anand, Z. Li, K. Jun, K. A. Persson, G. Ceder (2024), "Overcoming systematic softening in universal machine learning interatomic potentials by fine-tuning". [arXiv:2405.07105](https://arxiv.org/abs/2405.07105)
- **[25]** MACE foundation models, model list: MACE-MPA-0, trained on MPtrj and sAlex, PBE+U, MIT licence. [github.com/ACEsuit/mace-foundations](https://github.com/ACEsuit/mace-foundations)
- **[26]** Materials Project documentation, Hubbard U values: Co, Cr, Fe, Mn, Mo, Ni, V and W only. [docs.materialsproject.org](https://docs.materialsproject.org/methodology/materials-methodology/calculation-details/gga+u-calculations/hubbard-u-values)

<!-- /accuracy:sources -->
