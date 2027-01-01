# -*- coding: utf-8 -*-
"""User manual shown in Help > Workbench Help (Turkish and English)."""

MANUAL = {
    "tr": """=================================================================================
 MLIP WORKBENCH — KULLANIM KILAVUZU (v__VERSION__)
=================================================================================

1. AMAÇ
---------------------------------------------------------------------------------
MLIP Workbench, makine öğrenmeli atomlar arası potansiyellerle (MLIP) malzeme
hesapları yapan bir masaüstü çalışma alanıdır: MACE, SevenNet, ORB, MatterSim,
CHGNet ve kendi model dosyanız. Hesaplar ASE ile yapılır.

2. HIZLI BAŞLANGIÇ
---------------------------------------------------------------------------------
1) "MLIP Start" kısayolu başlangıç ekranını açar. "Bir yapıyı hesapla" kartı
   Workbench'i açar. İlk kez mi? "Örnek yapıyı yükle" düğmesi
   12 atomlu anatazla başlatır.
2) Dosya > Yapı yükle ile bir yapı açın (CIF, XYZ/extxyz, POSCAR, PDB...). Boş
   projede "Şu an ne yapmalıyım?" kutusu yolu gösterir.
3) Üst çubuktaki "Kurulum" düğmesiyle (ya da Hesap menüsünden) kurulum
   penceresini açın. Pencere üç sütundur: solda model ailesi ve model, ortada
   hesaplar, sağda seçili model, iş akışı ve Başlat.
4) Bir ya da daha fazla hesabı işaretleyin veya hazır bir iş akışı seçin. Bir
   adımın "Ayarlar…" düğmesi o hesabın kendi giriş ekranını açar.
5) "Çalıştır" düğmesine (ya da kurulumda "İş akışını başlat") basın;
   kontrol listesini okuyup onaylayın. Çalışan işi yanındaki kırmızı kare durdurur.
6) Bitince sonuç penceresi açılır: her hesap türünün kendi sayfası vardır.
   "Sonucu yorumla" biten hesapları bu bilgisayarda denetler.
"Hesap günlüğü" sekmesinde çalışan işin günlüğü ve ilerlemesi görünür.

3. BAŞLANGIÇ EKRANI
---------------------------------------------------------------------------------
* Üç kart: Bir yapıyı hesapla (MLIP Workbench) · Modeli DFT ile iyileştir
  (MLIP Active Learning Studio) · Makaleye giden yol. Kartın her yeri tıklanır;
  klavyede Tab ile kartlar arasında gezilir, Enter açar.
* Fizik laboratuvarları (Parçacık ve Optik) artık ayrı bir programdır: Physics
  Campus (bölüm 23). Kartların altındaki satır onun sayfasını gösterir.
* "Son çalışmaya devam": son Workbench projesi ve son Aktif Öğrenme projesi (tur
  numarasıyla). Satırın üstünde durunca tam klasör yolu görünür.
* Alttaki "Ayarlar": dil (Türkçe / English) ve tema (Açık / Koyu / Sistem). Seçim
  bütün pencerelerde ortaktır; "Sistem" Windows'un uygulama temasını izler.

4. WORKBENCH EKRANI
---------------------------------------------------------------------------------
* Üst çubuk, soldan sağa: yeni proje, yapı aç (yanındaki ok: proje aç, son projeler
  ve yapılar) ve kaydet simgeleri; geri
  al, ileri al, kes, kopyala, yapıştır; "Kurulum" (Hesap kurulumu penceresi),
  "Çalıştır", "Kuyruk" (sıradaki işleri art arda çalıştırır) ve durdur simgesi
  (çalışan iş varken kırmızı ve yanında "Durdur" yazar, yokken sönük). Sesli komut
  açıksa "Dinle" de buradadır (bölüm 16). Sağda dört adım durur. Bir simgenin üstünde
  durunca adı, tuşu ve sönükse nedeni yazar. Projenin adı Proje gezgininin
  başlığındadır (tam yol ipucunda). Çubuk hep tek satırdır: pencere daralınca yazılar
  sırayla gizlenir (önce "Kuyruk"), simgeler kalır.
* Menüler konuya göredir: Dosya, Düzen, Yapı, Hesap, Analiz, Aktif Öğrenme, Araçlar,
  Görünüm, Yardım (bölüm 5).
* Pencere 3B görünüm içindir; çevresindeki paneller açılıp kapanır. Solda Proje
  gezgini (yapılar, işler, sonuçlar), sağda İnceleyici (Bilgi ve Yapay zekâ
  sekmeleriyle), altta iş tablosu. Yan panel çarpı simgesiyle kapanır,
  kenarda kalan dar şeride tıklayınca geri açılır. Hepsinin anahtarı Görünüm
  menüsündedir. Panellerin arasındaki çizgiler sürüklenerek boyutları değişir.
  Açık paneller ve boyutları hatırlanır; siz seçene kadar küçük ekranda İnceleyici
  ve iş tablosu kapalı başlar.
* Altta tek satır, İş İzleyici: solda süren hesabın adı, sayaçlar, son yapılan
  iş ya da uyarı ve iş tablosunu açıp kapatan ok; sağ uçta dili
  değiştiren TR | EN.
* Geri al, ileri al, kes, kopyala, yapıştır simgeleri "Kaydet"in yanındadır
  (aynıları Düzen menüsünde). İmleç neredeyse orada çalışırlar; yapılacak bir şey
  yoksa soluk dururlar. Üstünde durunca neyi geri alacağı yazar.
    - Yazı kutusunda: yazdığınız.
    - 3B görünümde düzenleme açıkken: atom düzenlemeleri (bölüm 19).
    - Başka yerde: hesap kurulumundaki son seçim (model, hesaplar, aygıt, D3, bir
      adımın ayarları...). Değişen ayara bağlı değerler de birlikte eski haline
      döner. Çalışan ve kuyruktaki işler kendi ayarlarıyla kalır; geri alma hiçbir
      dosyayı ya da sonucu silmez.
  Hesap kurulumu ve her hesabın ayar penceresi aynı simgeleri kendi başlığında
  taşır; ayar penceresinde "Tamam" dedikten sonra o pencere tek adım sayılır.
  Kristal kurucu ve 3B'de atom seçme pencerelerinde geri al / ileri al vardır.
* Adımlar (üst çubuğun sağında): 1 Yapı yükle · 2 Gevşet · 3 Kısa MD · 4 Aktif
  Öğrenme. Biten adımda onay işareti vardır, sıradaki renklidir. Her adım tıklanır
  ve ilgili yere götürür. Diğer hesaplar (EOS, elastik sabitler, fonon...) "Hesap
  kurulumu"ndan seçilir. Sondaki ampul "Şu an ne yapmalıyım?" kutusunu açar:
  sıradaki işi anlatır, "Yap" onu yapar. Adımlar kapatılabilir; Görünüm > Rehber
  ya da Yardım > Rehberi göster ile geri gelir.
* Ortadaki sekmeler: 3B görünüm, Karşılaştırma, Proje özeti, Hesap günlüğü ve
  "Aktif Öğrenme".
* İnceleyici: hiçbir şey seçili değilken "Seçili bir şey yok." ve üç adımlı kart
  (1 yapı yükle, 2 Hesap kurulumunda model ve hesap seç, 3 Çalıştır'a bas;
  ilk ikisi tıklanır). Gezginde bir şey seçince ayrıntıları ve özellikleri gelir
  (bölüm 20). Altındaki düğmeler: Sonucu yorumla, Lisans kontrolü, Yapay zekâya sor,
  Bağlamı kopyala.
* Hesap kurulumunda "Eğitim verisi · düzey" sütunu, Aygıt / Hassasiyet / D3
  dispersiyonu tek satırda, hazır ayar düğmeleri ve her hesap için Var / Dikkat /
  Yok rozetleri vardır. "Birkaç modelle kuyruğa ekle…" aynı hesapları,
  işaretlenen her model için ayrı bir iş olarak kuyruğa ekler; işler "Kuyruk"
  ile sırayla çalışır (çok modelli karşılaştırma için).
* D3 dispersiyonu PBE verisiyle eğitilmiş tüm modellere eklenebilir: MACE-MP,
  SevenNet, ORB, MatterSim, CHGNet ve özel model. Hepsinde aynı Grimme D3 (PBE
  parametreleri, torch-dftd) kullanılır; çok modelli karşılaştırma bu yüzden eşit
  koşullarda yapılır. Eğitim verisi PBE olmayan ya da dağılımı zaten içeren
  modellerde (ORB d3 ve omol, CHGNet r2scan, SevenNet'in molekül kanalları) D3
  eklenmez; nedeni iş günlüğüne ve methods.txt dosyasına yazılır.
* Klavye ve fare kısayollarının tamamı bölüm 6'dadır.
* Açıklama kutuları: fareyi bir simgenin, düğmenin, hesabın ya da ayarın üstünde
  yarım saniye tutun. Ne işe yaradığı, birimi, alışılmış aralığı ve varsa tuşu yazar.
* Komut paleti (Ctrl+K ya da Ctrl+Shift+P, üst çubuğun sağ ucundaki büyüteç): aradığınız
  komutun, hesabın, son projenin ya da yapının adından birkaç harf yazın, Enter'a
  basın. Türkçe, İngilizce ve kısaltma birlikte aranır: "yüzey", "yuzey", "surface",
  "slab", "eos", "rdf", "msd". Yanında menüdeki yeri ve tuşu yazar. Boş açılınca en son
  kullandıklarınız üsttedir. Bir hesap seçince Hesap kurulumu o hesap işaretli olarak
  açılır, iş başlamaz. Şu an yapılamayan komut soluktur, nedeni yanında yazar.
* Yazı boyutu: Ctrl++ büyütür, Ctrl+- küçültür, Ctrl+0 normale döndürür (Görünüm >
  Yazı boyutu). Bütün pencerelerde hemen değişir ve hatırlanır.
* Kapanırken ya da başka yapıya, projeye geçerken: 3B görünümde kaydedilmemiş atom
  değişikliği varsa program kaydetmeyi sorar. "Evet" yeni bir dosya yazar, "Hayır"
  değişiklikleri bırakır, "İptal" sizi yerinizde tutar. Not defteri kendiliğinden
  kaydedilir. Biten bir iş, düzenlemekte olduğunuz yapının yerine geçmez.
* Proje gezgininde sağ tık: yapıyı farklı kaydet, klasörünü aç, yolunu kopyala,
  yeniden adlandır (F2), listeden çıkar (dosya kalır), Çöp klasörüne taşı (Del).
  Çöp klasörü projedeki Trash'tir (bölüm 20): hiçbir şey silinmez, önce sorulur.
  Çalışan ya da kuyruktaki işler ve onların kullandığı dosyalar taşınmaz.
* Pencere son boyutunda ve yerinde açılır; o ekran artık yoksa ilk
  boyutunda.
* Sürükle-bırak: Gezgin'den ana pencereye bırakılan yapı dosyaları ve VASP / QE /
  CASTEP çıktıları yapı olarak yüklenir (çıktının son yapısı), metin ve resimler
  bir pencerede açılır, iş klasörü sonuçlarını açar. Referansla kıyas penceresinde
  referans kutusuna bırakılan dosya referans olur; Aktif Öğrenme penceresine
  bırakılanlar havuza eklenir.
* Model ağırlıkları: modeller ağırlıklarını ilk kullanımda indirir; bu sırada üst
  durum satırında "Model ağırlığı indiriliyor: 34 / 120 MB" görünür. Hesap > Model
  ağırlıkları (çevrimdışı kullanım) penceresi hangi modelin dosyalarının diskte
  olduğunu gösterir; seçilenleri ya da hazır olmayanların hepsini önceden indirir
  (ör. internetin olmayacağı bir sunum ya da laboratuvar öncesi) ve "internetsiz
  çalışıyor mu?" düğmesi modeli ağ kapalıyken kurmayı dener.
* Hata çubukları: Hesap kurulumunda "Belirsizlik" işaretlenince aynı aileden iki
  model daha (ör. MACE-MP medium için small ve large; SevenNet, ORB, MatterSim,
  CHGNet için kendi modelleri) ana modelin bulduğu geometrilerde yeniden hesap
  yapar. Enerji/atom, basınç, V0, B, C11/C12/C44, K, G, E, adsorpsiyon, yüzey ve
  boşluk enerjisi "± komite yayılımı" alır (sonuç penceresinde "Hata çubukları"
  sekmesi). Bu, gerçek hatanın alt sınırıdır (geometri her modelle yeniden
  gevşetilmez). Modeller bir yapıda çok ayrışırsa (kuvvet farkı > 0,15 eV/Å ya
  da enerji farkı > 25 meV/atom) "eğitim verisinin dışında olabilir" uyarısı
  çıkar: sonucu DFT ile doğrulayın ya da Aktif Öğrenme ile modeli iyileştirin.
* İnternette yapı bul (Dosya menüsü): COD (Crystallography Open Database) ölçülmüş
  yüz binlerce kristal yapısını üyelik istemeden verir. Formül (TiO2), element (Ba Ti
  O), mineral ya da bileşik adı ya da COD numarasıyla arayın; hücre, uzay grubu,
  sıcaklık ve yayın bilgisi listelenir; "İndir ve yükle" CIF dosyasını projenin
  Structures klasörüne koyar ve açar. Kaynak Materials Project seçilirse hesaplanmış
  yapılar gelir (kendi API anahtarınızla). AMCSD kayıtlarının çoğu COD'de de vardır;
  düğme AMCSD sitesini açar. Yalnız arama sözcükleri gönderilir. Deney dosyalarında
  kısmen dolu ya da üst üste binen yerler olabilir: program yüklerken ve
  çalıştırmadan önce uyarır, çünkü hesap her yeri tam dolu sayar.
* Yapı ve yörünge analizi (Analiz > Yapı ve yörünge analizi; sonuç penceresinde
  "Analiz et"): yüklü yapı, bir işin MD yörüngesi ya da kendi dosyanız (extxyz, cif,
  traj, XDATCAR...; pencereye sürüklenebilir). Program yapıya bakıp hazır bir takım
  önerir: genel bakış, sıvı, gözenekli yapı ve konuk molekül, perovskit ve oksit, pil
  malzemesi, alaşım, yüzey, cam, molekül ve tepkime, kusurlu kristal. Listede kutuya
  tıklayarak analiz ekler ya da çıkarır, satırı seçerek ayarlarını ve sonucunu
  görürsünüz; işaretlediklerinizi "Takım olarak kaydet" ile kendi takımınız yaparsınız.
  Analizler: bağ uzunlukları, koordinasyon, açılar, g(r), hidrojen bağı ve ömrü,
  moleküller ve tepkime, yoğunluk profili ve 3B harita (.cube), katmanlar, difüzyon
  (hata payıyla), titreşim tayfı, kalma süresi, RMSD/RMSF, kristal türü (fcc, hcp,
  bcc), alaşımda kısa menzil düzeni, nokta kusurları, çokyüzlü bozulması ve eğilme,
  cam ağı (Qⁿ). Yapıya uymayan analiz nedenini yazar, ötekiler sürer.
  Kareler arasındaki süre: yeni MD dosyalarında yazılıdır, eskilerde iş ayarlarından
  okunur, başka programın dosyasında kutuya siz yazarsınız (D ve frekanslar buna
  bağlıdır). Titreşim tayfı için kareler sık olmalıdır (O–H için en çok 4 fs).
  D'ye güvenmek için durum "yayılıyor", α 1'e yakın ve hata payı küçük olmalıdır.
  Rapor, CSV, grafik ve sayılar Reports/analysis_<tarih>/ klasörüne yazılır.
* Toz XRD (Analiz > Toz XRD deseni): yüklü yapının ya da bir işin son yapısının
  deseni pymatgen ile hesaplanır (Cu, Mo, Co, Cr, Fe, Ag Kα ya da kendi dalga
  boyunuz). Deney deseni (.xy, .txt, .dat, .csv ya da PANalytical .xrdml; pencereye
  sürüklenebilir) üst üste çizilir ve pikler eşleştirilir. MLIP hücreleri sık sık
  %0,5–2 büyük çıktığından program önce hücre ölçeğini ve sıfır kaymasını bulur,
  sonra eşleştirir; "hesaplanan hücre deneyden %x büyük" satırı bu farkı söyler.
  Eşleşmeyen deney pikleri başka bir faz ya da safsızlığa işaret edebilir. Rapor,
  CSV ve grafik Reports/xrd_<tarih>/ klasörüne yazılır.
* Gözenek analizi (Analiz > Gözenek analizi (MOF)): en büyük boşluk çapı (LCD),
  gözenek sınırlayan çap (PLD), kanal boyutu (1B/2B/3B), boşluk oranı (geometrik,
  sondanın dolduracağı, sonda merkezi), kapalı cepler, gözenek hacmi (cm³/g),
  erişilebilir yüzey alanı (m²/g, m²/cm³) ve gözenek boyutu dağılımı. Sonda
  yarıçapı listeden seçilir (N₂ 1,86 Å, He 1,30 Å...) ya da yazılır. PLD sondadan
  küçükse sonda kanallardan geçemez ve "erişilebilir" değerler sıfır çıkar.
  Program kendi ızgara kodunu kullanır (ek kurulum yok); Zeo++ ile birkaç yüzde
  fark beklenir. Deneysel BET alanı numuneye bağlıdır. Rapor Reports/pores_<tarih>/.
* Oluşum enerjisi / zarf üstü enerji (hesap adımı): yapı ve bütün referanslar AYNI
  modelle gevşetilir, böylece enerjiler aynı ölçektedir. Elementler hazırdır (gaz
  elementleri H, N, O, F, Cl kutudaki molekülün yarısı); rakip bileşikleri (ör.
  başka oksitler) bir klasöre koyup "referans klasörü" olarak seçin. Sonuç: ΔH_f,
  zarf üstü enerji, ayrışma enerjisi (negatifse verilen fazlardan kararlı) ve
  zarf üzerindeki karışım; iki elementte zarf grafiği. Analiz > Rakip fazlar
  (Materials Project) kendi API anahtarınızla bu klasörü doldurabilir; MP
  enerjileri kullanılmaz (ampirik düzeltme içerirler, MLIP enerjileri içermez).
* Kristal kurucu (Yapı): Materials Studio'daki Build Crystal gibi, dosya açmadan
  kristal kurar. Uzay grubunu yazın (141, I4_1/amd, Pbnm, P2_1/n; ayar seçimi
  "I4_1/amd:1" gibi de yazılabilir), hücreyi ve asimetrik birimdeki atomları girin
  (0,25 · 0.25 · 1/4). Yalnız kristal sisteminin serbest bıraktığı hücre değerleri
  yazılır. Yapı yazdıkça 3B görünümde kurulur; atom sayısı, formül, yoğunluk ve
  spglib'in kurulan atomlarda bulduğu uzay grubu gösterilir. Ayar önemlidir: anatazda
  Ti (0, 0, 0) başlangıç 1'e göredir, başlangıç 2 ile 12 yerine 24 atom çıkar;
  program bunu ve çok yakın atomları söyler. Özel konumun hemen yanına yazılan atom
  (1/3 yerine 0,333) tam yerine alınır. Geleneksel ya da ilkel hücre, süper hücre;
  "Panodan yapıştır" bir tablodaki ya da CIF'teki atom satırlarını alır. Kısmi doluluk
  yoktur: hesaplar bütün atom ister. Kaydet ve yükle yeni bir CIF yazar, var olan
  dosyanın üzerine yazmaz. Yedi örnek yayımlanmış değerlerle gelir.
* Molekül çizici (Yapı): Materials Studio'daki Sketch gibi, dosya açmadan molekül
  çizer. Boş yere tıklayınca atom konur; atoma tıklayınca zincir uzar ya da atom
  seçili elemente döner; atomdan sürükleyince bağ çizilir; bağa tıklayınca tek, çift,
  üçlü olur. COOH, NH2 gibi gruplar ve halkalar seçilip bir atoma, boş yere ya da
  (halkalar) ortak kenar olsun diye bir bağa tıklanır. Sağ tık: yük, hidrojen sayısı
  (radikal için), kama bağ, silme. Klavye: C, N, O... element, 1-4 bağ, Del siler,
  Ctrl+Z geri alır. Listeden hazır molekül (H2BDC, NH2-H2BDC, H3BTC, su, CO2...)
  seçilebilir ya da SMILES yazılabilir. Hidrojenleri program ekler; 3B geometri MMFF94
  kuvvet alanıyla temizlenir, esnek molekülde birkaç biçim denenip en düşük enerjilisi
  alınır. Bu geometri hesap için başlangıçtır, gevşetme yerine geçmez. MMFF94'ün
  tanımadığı bağlarda (B, bazı metaller) UFF kullanılır ve bağ boylarının
  sapabileceği yazılır; CO2, N2, CO, H2 gibi küçük moleküller G2 kümesinden gelir.
  Molekülün yeri: boş kutunun ortası (boşluk ayarlanır); yüklü bir yüzeyin üstü
  (yükseklik, döndürme; 3B görünümde bir, iki ya da üç yüzey atomu seçip "Seçili
  atomun üstüne"; çizimde bir atoma sağ tıklayıp "Yüzeye bu atom baksın"); yüklü bir
  kristalin en geniş boşluğu. En yakın uzaklık gösterilir; değme, sıkışma, komşu
  hücredeki kopyaya yakınlık ve üstte kalan az vakum için uyarı çıkar. Kaydet ve yükle
  yeni bir CIF yazar; pencere kapatılsa da çizim program kapanana kadar durur. Yük ve
  spin CIF'e yazılmaz. RDKit ister: pencere eksik olduğunu söylüyorsa Install.bat'ı
  yeniden çalıştırın.
* Materials Studio dosyaları: .xsd ve .car doğrudan açılır; uzay grubuyla kaydedilmiş
  .xsd dosyasında simetri işlemleri uygulanır ve bütün hücre gelir.
* Yüzey ve kusur kurucu (Yapı): yüklü kristalden (hkl) yüzeyi; bütün
  sonlanmalar listelenir, katman ya da en az kalınlık, vakum, düzlemde tekrar,
  alttan sabit katman. Kurucu stokiyometriyi, üst/alt benzerliğini ve polarlığı
  (biçimsel yük dipolü katmanla büyüyorsa, Tasker III) söyler. Miller indisleri
  yüklü hücreye göredir. 2.3.0 ve 2.4.0 ile kurulmuş eğik istifli slabları (ör. (111),
  anataz (101)) yeniden kurun: katmanları yanlış dizilmişti. Nokta kusuru: boşluk, yer değiştirme, arayer (en büyük
  boşluğa) ya da antisite, en az 10 Å'lık süper hücrede; kusurlu yapı ve ev
  sahibi Structures klasörüne kaydedilir.
* Arayüzey kurucu (Yapı): iki kristalin yüzeylerini ortak bir hücrede birleştirir.
  Alttaş yüklü yapıdır, filmi dosyadan seçin; her biri için (hkl), birleşen katman ve en az
  kalınlık verilir. "Uyumları bul", kurmadan önce ortak hücreleri listeler: atom sayısı,
  alan, gerinim, açı, paralel yönler. Birini seçip "Kur" deyin. Vakum yazılırsa alttaş
  üstünde ince film, 0 yazılırsa periyodik yığın (iki arayüzey) olur. Kayıtta yöntem metni
  de yazılır; istenirse alttaş ve film aynı hücrede ayrı kaydedilir (yapışma işi).
  Sonraki adım: hücre sabit, optimizasyon. Ayrıntı: Fizik ve matematik sekmesi, 25.
* Gözenekleri molekülle doldur (Yapı): yüklü yapının boşluklarına su, CO₂, CH₄, N₂,
  H₂, Ar ya da dosyadan bir molekül yerleştirir: sığanın yüzdesi kadar ya da
  verdiğiniz sayıda. En çok kaç molekülün sığdığını kendisi bulur; mmol/g ve
  gözenekteki yoğunluğu yazar. Dışarıya kapalı boşlukları boş bırakır. Yalnız
  geometridir: gevşetme ya da MD için başlangıç yapısı verir. Belli bir basınçtaki
  yükleme için GCMC izotermi yapın ve onu boş yapıyla başlatın.
* Kusur oluşum enerjisi (hesap adımı): kusurlu yapıyı yükleyip seçin; ev sahibini
  kendisi bulur. E_f = E(kusur) − E(ev sahibi) − Σ nᵢμᵢ; μ, ev sahibinin kararlı
  kaldığı bölgenin uçlarında (her element için zengin/fakir) verilir; rakip
  fazlar klasörden eklenebilir ya da μ elle yazılabilir. Yalnız nötr kusurlar:
  yüklü kusurlar için DFT gerekir.
* Bir elementin yapıları (Toplu tarama penceresinde düğme): sc, bcc, fcc, hcp ve elmas
  yapılarını kurar; hücre gevşetmeyle toplu çalıştırınca en kararlı olan görünür (Pt için
  fcc). Yapılar arasında birkaç meV/atom varsa DFT ile denetleyin.
* Toplu tarama (Hesap): bir klasördeki yapıları (alt klasörler isteğe bağlı)
  hesap kurulumunda seçili hesaplarla tek bir iş olarak ya da birkaç modelle
  ayrı işler olarak kuyruğa ekler. İş bitince sonuç klasöründe screening.csv
  yazılır: yapı başına bir satır, her hesap sonucu bir sütun ("eos.bulk_modulus_gpa",
  "hull.e_above_hull_ev_atom" ...), hata çubukları "±" sütunlarında. Pencerede
  bitmiş bir işi açıp herhangi bir sütuna göre sıralayıp CSV kaydedebilirsiniz.

5. MENÜLER
---------------------------------------------------------------------------------
Menü adları programın diline göre değişir; burada Türkçe adlar, ne yaptıkları ve
anlatıldıkları bölüm verilir.

Dosya
  Yeni proje / Proje aç...          : boş bir proje klasörü kurar ya da var olanı açar
                                      (klasör düzeni bölüm 20; yeni: Ctrl+N).
  Son projeler                      : son açılanlar; yerinde olmayan klasör listelenmez.
  Yapı yükle (CIF/XYZ/POSCAR)...    : yapı dosyası ya da VASP / QE / CASTEP çıktısının
                                      son yapısı (Ctrl+O).
  Son yapılar                       : son yüklenen dosyalar.
  Kaydet                            : kaydedilmemiş her şeyi kaydeder (Ctrl+S).
  Yapıyı farklı kaydet...           : ekrandaki yapıyı, düzenlemeleriyle, seçtiğiniz
                                      ada yazar (Ctrl+Shift+S). Biçimi uzantı
                                      belirler: cif, xyz, vasp, pdb, xsd, cell, gen,
                                      json.
  Defter notunu kaydet              : Bilgi sekmesindeki not defterini
                                      Notes/project_notebook.md dosyasına yazar.
  Rapor > Rapor yazdır...           : proje raporunu (proje ve yapı, İnceleyici, bilgi
                                      notları, defter) Reports klasörüne yazar
                                      (Ctrl+P).
  Rapor > biçim                     : PDF, LaTeX, Markdown ya da JSON.
  Çıkış                             : pencerenin X'i ile aynı: kaydedilmemişleri ve
                                      çalışan işi sorar, sonra kapatır (Ctrl+Q).
Düzen
  Geri al, İleri al, Kes, Kopyala, Yapıştır, Sil, Tümünü seç: üst çubuktaki simgelerle
  aynı (bölüm 4); tuşları yanlarında yazar.
Yapı
  İnternette yapı bul (COD)...      : arama ve CIF indirme (bölüm 4).
  Kristal kurucu... · Molekül çizici... · Yüzey ve kusur kurucu... ·
  Arayüzey kurucu... · Gözenekleri molekülle doldur...
                                    : bölüm 4.
Hesap
  Hesap kurulumu...                 : bölüm 4 ve 12.
  İşi çalıştır / İşi durdur...      : F5 / Esc (durdurmadan önce sorar).
  Toplu tarama...                   : bölüm 4.
  Kinetik Monte Carlo (NEB bariyerleri)...
                                    : bölüm 14.
  Model kataloğu... · Uyumluluk tablosu...
                                    : bölüm 9.
  Model ağırlıkları (çevrimdışı kullanım)...
                                    : bölüm 4.
Analiz
  İş akışı sonuçları...             : son iş akışının sonuç penceresi (bölüm 14).
  MD / EOS / RDF / MSD grafikleri...: Hesap günlüğü sekmesindeki karşılaştırma alanı.
  Yapı ve yörünge analizi... · Toz XRD deseni... · Gözenek analizi (MOF)... ·
  Rakip fazlar (Materials Project)...
                                    : bölüm 4.
  Geometri kıyas raporu... · Modelleri referansla kıyasla...
                                    : bölüm 14.
Aktif Öğrenme
  Aktif Öğrenme Stüdyosu            : ortadaki Aktif Öğrenme sekmesi (bölüm 7).
  Aktif Öğrenme (ayrı pencerede)... : aynı program kendi penceresinde (bölüm 22).
  Yapıları Aktif Öğrenme'ye gönder...
                                    : yüklü yapıları yeni ya da var olan bir Aktif
                                      Öğrenme projesinin havuzuna ekler.
  Aktif Öğrenme görünümleri         : Havuz görünümü, Model görünümü, Belirsizlik
                                      görünümü, Seçim görünümü, DFT görünümü, İnce
                                      ayar görünümü, Rapor görünümü, Kayıt görünümü
                                      (bölüm 7).
  Aktif Öğrenme pencereleri (basamaklı)
                                    : bölüm 7.
Araçlar
  Komut paleti...                   : her komutu adını yazarak bulur (Ctrl+K, bölüm 4).
  Simülasyon ve çalışma alanı ayarları...
                                    : dil, CUDA (ekran kartı) durumu, tema ve
                                      yapay zekâ ayarları düğmesi.
  Yapay zekâ ayarları...            : bölüm 8.
  Sesli komut...                    : bölüm 16.
  Claude masaüstü bağlantısı...     : bölüm 17.
  Bağlamı panoya kopyala            : İnceleyici özetini ve bilgi notlarını kopyalar
                                      (başka bir programa ya da yapay zekâya
                                      vermek için).
  Obsidian / Markdown ile eşitle    : proje özetini bir Markdown notu olarak
                                      Exports klasörüne (ya da OBSIDIAN_VAULT_DIR'deki
                                      kasaya) yazar.
  Fizik laboratuvarları: Physics Campus...
                                    : laboratuvarların yeni yeri (bölüm 23).
Görünüm
  Dil / Language                    : Türkçe / English; bütün pencereler hemen
                                      değişir, seçim saklanır. Alt çubuğun sağ
                                      ucundaki TR | EN de aynısını yapar.
  Tema                              : Açık, Koyu, Sistemle aynı (Windows'un açık/koyu
                                      ayarını izler); seçim saklanır.
  Yazı boyutu                       : Büyüt, Küçült, Normal boyut (bölüm 4).
  Tam ekran                         : pencere bütün ekranı kaplar, yeniden seçince eski
                                      boyutuna döner (F11).
  Proje gezgini, İnceleyici, İş tablosu, Rehber: paneli açar ya da kapatır (✓ açık).
  Pencereleri diz                   : Basamakla, Yatay döşe, Dikey döşe, Tümünü kapat
                                      (bölüm 7).
  Canlı görünüm...                  : çalışan hesabın atomları (bölüm 7).
Yardım
  Workbench yardımı, kısayollar, belgeler (Belgeler), rehber, makaleye giden yol,
  güncelleme, sorun bildirme, hakkında: bölüm 21.

6. KLAVYE VE FARE KISAYOLLARI
---------------------------------------------------------------------------------
Ana pencere
  Ctrl+O        yapı yükle
  Ctrl+S        kaydedilmemişleri kaydet (3B'de düzenlenen yapı yeni dosya olarak,
                proje notu, proje belleği)
  Ctrl+Shift+S  yapıyı farklı kaydet
  Ctrl+N        yeni proje
  Ctrl+P        rapor yazdır
  Ctrl+F        Proje gezgininde ara (Yardım penceresinde: kılavuzda ara)
  Ctrl+Q        çıkış
  Ctrl++ / Ctrl+- / Ctrl+0   yazı boyutu: büyüt / küçült / normal (her pencerede)
  F5            kurulan hesabı çalıştır
  Esc           çalışan işi durdur (önce sorar, bitmiş adımlar korunur)
  F1            Yardım (bu kılavuz)
  Ctrl+K        komut paleti (Ctrl+Shift+P de olur, her pencerede)
  Ctrl+/        kısayol listesi (Yardım > Klavye kısayolları)
  Ctrl+Z / Ctrl+Y          geri al / ileri al
  Ctrl+X / Ctrl+C / Ctrl+V kes / kopyala / yapıştır
                (bu beşi her pencerede, üst çubuktaki simgelerle aynı; bölüm 4)
  Ctrl+Space    basılı tutup konuşun: sesli komut (açıksa; tuş F8, F9, F10 ya
                da F12 de seçilebilir; bölüm 16)
  Bu tuşlar imleç bir yazı kutusundayken de çalışır.
3B görünüm
  sürükle                 döndür
  Shift+sürükle / sağ tuşla sürükle   kaydır
  tekerlek                yakınlaştır / uzaklaştır
  atoma tık               seç (iki atomda mesafe, üçte açı)
  boş yere çift tık       seçimi temizle
  sağ tık                 Projeksiyon ve yarım bağ menüsü ("Görünüm" menüsünde de var)
  Düzenleme açıkken: Ctrl+tık üçten fazla atom seçer, Ctrl+A hepsini; Del sil,
  Ctrl+X / C / V kes, kopyala, yapıştır, Ctrl+Z geri al, Ctrl+Y ileri al (bölüm 19)
Kopyalama (bütün pencerelerde)
  sağ tık                 Kes, Kopyala, Yapıştır, Tümünü seç; tabloda hücreyi, seçili
                          satırları ya da bütün tabloyu kopyala; yazı ve iletilerde Kopyala
  Ctrl+A / Ctrl+C / Ctrl+V   tümünü seç / kopyala / yapıştır. Tablo, başlıklarıyla ve
                          sekmeyle ayrılmış kopyalanır; Excel'e tablo olarak yapışır
Alt pencereler ve tablolar
  F11                     öndeki pencere bütün ekranı kaplar; bir daha: eski boyutu (Windows'ta
                          başlık çubuğundaki □ düğmesi de)
  Ctrl+W                  öndeki alt pencereyi kapat (ana pencereyi kapatmaz)
  başlığa çift tık        Büyüt / Eski boyut
  sütun başlığına tık     o sütuna göre sırala (ikinci tık ters çevirir)
  Proje gezgininde çift tık  iş: sonuç penceresi; dosya: kendi penceresinde açar
  Proje gezgininde sağ tık, F2, Del  menü, yeniden adlandır, Çöp klasörüne taşı
Yardım penceresi
  Enter / F3              sonraki eşleşme (arama boşken sonraki bölüm)
Başlangıç ekranı
  Tab                     kartlar arasında gez
  Enter                   seçili kartı aç
Sürükle-bırak
  Dosya yöneticisinden bırakılan dosyalar: bölüm 4.

7. AKTİF ÖĞRENME SEKMESİ VE ALT PENCERELER
---------------------------------------------------------------------------------
* Aktif Öğrenme, Workbench'in ortasında bir sekmedir (aynı pencere, ayrı program
  değil). Üst çubuktaki "4 Aktif Öğrenme" ve Aktif Öğrenme > Aktif Öğrenme
  Stüdyosu hep bu sekmeyi açar;
  Workbench'ten gönderilen yapılar da burada açılır.
* Sekme ilk gösterildiğinde kurulur; dil ve tema Workbench'ten gelir. Aktif
  Öğrenme işi sürerken proje değiştirilemez.
* Ayrı pencerede çalışmak için: Aktif Öğrenme > Aktif Öğrenme (ayrı pencerede).
* Aktif Öğrenme > Aktif Öğrenme görünümleri: Havuz, Model, Belirsizlik, Seçim, DFT,
  İnce ayar, Rapor ve Kayıt görünümleri ayrı pencerelerde açılır. Salt okunurdur,
  birkaç saniyede bir yenilenir; "Sekmeye git" ilgili sekmeye döner.
* Aktif Öğrenme > Aktif Öğrenme pencereleri (basamaklı): sekmeyi ve dört ana görünümü
  Workbench'in üstüne basamaklı açar.
* Görünüm > Canlı görünüm...: hesap sürerken atomların hareketini gösterir (canlı
  günlüğün altındaki "Canlı görünüm" düğmesi de açar). Gösterilen her kare hesabın
  gerçekten ulaştığı yapıdır; ara kare üretilmez, hareket büyütülmez. Atomlar
  elemente, hıza (yalnız MD), kuvvete ya da başlangıca göre yer değiştirmeye göre
  renklendirilir. Monte Carlo'da kareler kabul edilen durumlardır, sıraları zaman
  değildir. NEB'de yolun en yüksek görüntüsü görünür. "izler" atomun son
  karelerde geçtiği yeri çizer; oklar hızı ya da kuvveti gösterir, ok ölçeği
  üstte yazar. Alttaki grafikler enerjiyi ve sıcaklığı (gevşetmede en büyük
  kuvveti) izler. Kaydırıcı hesap sürerken geri sarar, "Canlıya dön" son kareye
  geçer (son 600 kare tutulur). Bittikten sonra bütün
  kareleri oynatmak için gezginde *_trajectory.extxyz dosyasına çift tıklayın.
* Görünüm > Pencereleri diz > Basamakla, Yatay döşe, Dikey döşe, Tümünü kapat:
  Workbench'in açık bütün alt pencerelerini (sonuç, ayar, görünüm, açılan
  dosyalar) düzenler. Pencereler gezginin sağındaki ve İşler panelinin üstündeki
  çalışma alanında açılır; Basamakla her pencereyi bu alanın yaklaşık %75 × %80'i
  boyutunda dizer. Hiçbir pencere ekran dışına taşmaz; Proje gezgini ve 3B görünüm
  yerinde kalır. Bir pencereyi alanı dolduracak kadar büyütmek için başlığındaki
  "Büyüt" (bölüm 20).

8. YAPAY ZEKÂ YARDIMCISI VE SONUCU YORUMLA
---------------------------------------------------------------------------------
* Yapay zekâ varsayılan olarak KAPALIDIR; kapalıyken hiçbir yere bir şey
  gönderilmez.
* Yapay zekâ ayarları: Araçlar > Yapay zekâ ayarları, Ayarlar penceresi ya da
  Yapay zekâ yardımcısı sekmesindeki düğme. Üç seçenek:
    Kapalı (varsayılan)
    Claude: Anthropic API, kendi API anahtarınızla. Model kutusuna başka bir
            model adı yazılabilir.
    Yerel / kurum sunucusu: OpenAI uyumlu bir sunucu (Ollama, LM Studio ya da
            kurumunuzun sunucusu); adres, model adı ve isteğe bağlı anahtar.
* Her sorudan önce "Gönderilecek metin" penceresi isteğin tamamını gösterir:
  adres, başlıklar ve gövde (anahtar gizli). İstek yalnız "Gönder"e basınca
  gider; pencereyi kapatmak hiçbir şey göndermez.
* Gidecek bağlam: "Etkin proje ve sonuç bağlamını ekle" işaretliyse proje adı,
  etkin yapı ve İnceleyici özeti eklenir; yerel klasör yolları <local>/dosya
  biçiminde kısaltılır. İşaret kaldırılırsa yalnız soru gider.
* Anahtar yalnız bu bilgisayarda, ~/.mlip_studio/ai_settings.json dosyasında
  (mümkünse yalnız sizin okuyabileceğiniz biçimde) saklanır; kayıtlara, hata
  iletilerine ve önizlemeye yazılmaz. "Anahtarı sil" düğmesi siler.
* Gizlilik: verinin kurum dışına çıkmaması gerekiyorsa "Yerel / kurum sunucusu"
  seçin. Adres bu bilgisayarda değilse ayarlar penceresi ve önizleme bunu açıkça
  yazar. Claude seçildiğinde soru ve bağlam Anthropic'e gider ve sağlayıcının
  koşulları geçerlidir.
* Sonucu yorumla (İnceleyici ya da Yapay zekâ sekmesi): projedeki biten hesapları
  (Runs/*/results.json) bu bilgisayarda, yapay zekâ olmadan denetler:
    ✗ başarısız işler ve hataları
    ⚠ yakınsamayan gevşetme; makale geometrisi için gevşek fmax (> 0,01 eV/Å;
      MOF gibi yumuşak çatılarda 0,005 önerilir); hücre gevşetmede %5'ten büyük
      hacim değişimi; aynı yapıda modeller arası %2'den büyük hacim farkı;
      alışılmadık B' (2–8 dışı); NVE'de 1e-3 eV/atom/ps üstü enerji kayması
    ✗ pozitif olmayan hacim modülü (EOS uyarlaması başarısız)
    ✓ sorunsuz hesaplar ve uyuşan modeller
  "Bilgi notlarına ekle" sonucu not defterine yazar. Yapay zekâ açıksa "Yapay
  zekâya da sor..." aynı önizleme penceresinden geçer.
* Yapay zekâ yanıtı bir öneridir; yayına girecek sayıları DFT ya da deneyle
  kontrol edin.

9. MODELLER
---------------------------------------------------------------------------------
* Kurulu paketlerdeki 55 hazır model: MACE 25, SevenNet 9, ORB 15, MatterSim 2,
  CHGNet 3. Tabloda eğitim verisi, DFT düzeyi, kuvvet türü ve lisans görünür.
* "Kuvvet: Doğrudan" modellerde (orb-v2, Orb-v3 direct) kuvvetler enerjinin
  türevi değildir; elastik, NVE, frekans, NEB gibi hesaplarda onay istenir.
* Modele özgü ayarlar: SevenNet veri kaynağı (modal), MACE-MH model başı,
  MACE-POLAR / MACE-OMOL / Orb-v3 OMol için toplam yük ve spin çokluğu.
* Kendi modeliniz: "Kendi modelim" > model türü ve dosya (.model / .pth);
  ya da Model kataloğu > "Kendi modelinizi ekleyin".
* Model kataloğu (Hesap > Model kataloğu): 55 modelde arama, aile / lisans /
  kuvvet türü / sistem süzgeci, ayrıntı kartı, lisans durumu ve "Bu modeli seç".
* Uyumluluk tablosu (Hesap > Uyumluluk tablosu): hangi model grubunun hangi
  hesabı yapabildiği, yapı türüne göre. Başlığa tıklayınca grup modellere açılır;
  hücreye tıklayınca o model ve hesap seçilir.
* ASL lisanslı modeller yalnızca akademik, ticari olmayan kullanım içindir;
  ilk kullanımda lisans onayı istenir.

10. HESAPLARIN UYGUNLUĞU (Var / Dikkat / Yok)
---------------------------------------------------------------------------------
* Yapı türü otomatik algılanır: kristal, yüzey / 2B katman (bir eksende vakum),
  molekül. Gerekirse "Yapı türü" listesinden değiştirilir.
* Yok: seçilemez (ör. molekülde EOS, yüzeyde EOS, CHGNet dışında manyetik moment).
* Dikkat: seçilir, başlatmadan önce onay istenir (ör. yüzeyde hücre yalnızca
  düzlem içinde gevşetilir; doğrudan kuvvetli modelle elastik).
* Bir hesabın üstüne tıklayınca nedeni "Hesap bilgisi" kutusunda yazar.

11. İŞ AKIŞI
---------------------------------------------------------------------------------
* Sıra programca kurulur: hücre → optimizasyon → tek nokta → EOS → elastik →
  fonon → ısıl genleşme → ısıl iletkenlik → adsorpsiyon → yüzey → boşluk → NEB → TS → frekans → IR →
  NPT → NVT → NVE.
* Otomatik ön adımlar: EOS, elastik, fonon, ısıl genleşme, ısıl iletkenlik ve NPT için hücre gevşetme;
  titreşim için optimizasyon; MSD ve RDF için NVT; yalnızca modele özgü çıktı seçilirse
  tek nokta.
* Zincirleme: her adım bir önceki ana yapı adımının (hücre, optimizasyon, MD)
  çıktısını kullanır. Adsorpsiyon ve geçiş durumu yapıları yalnızca frekans, IR
  ve TS aramaya aktarılır. İsterseniz zincirlemeyi kapatın.
* MSD ve RDF ayrı bir MD istemez; son MD adımının yörüngesinden hesaplanır.
  Listede "Yörünge analizi" grubundadırlar ve MD'nin Ayarlar penceresinden de
  açılıp kapanırlar. Monte Carlo, GCMC ve küme açılımında zaman olmadığı için
  oradan MSD alınamaz; seçilirse program ayrıca bir MD ekler.
* Manyetik moment, dipol ve belirsizlik her adımda ek çıktı olarak kaydedilir.
* Yapılar: seçili yapı ya da projedeki tüm yapılar (toplu). Bir yapıya uymayan
  adım o yapıda atlanır ve raporda yazılır.
* Hata politikası: "Dur" ya da "Atla, bağımsız adımlarla devam et".

12. HESAPLAR: GİRDİLER VE ÇIKTILAR
---------------------------------------------------------------------------------
Tek nokta        : -                                 | E, E/atom, fmax, gerilme, basınç
Optimizasyon     : optimizer, fmax, adım, sabit atom | optimize yapı (CIF/XYZ/POSCAR), yakınsama
Hücre gevşetme   : + basınç (GPa)                    | gevşetilmiş hücre, hacim değişimi, uzay grubu
EOS              : EOS türü, gerinim, nokta, biçim   | V0, E0, B, B', E(V) eğrisi
Elastik          : gerinim, nokta, iyon gevşetme     | kristal eksenlerinde Cij, K/G (Voigt-Reuss-Hill),
                                                     | E, ν, Born kararlılığı, ses hızları,
                                                     | Debye sıcaklığı, yaklaşık sertlik;
                                                     | yüzeyde C11, C22, C12, C66 (N/m), 2B Young modülü
MD NVE/NVT/NPT   : T, adım, zaman adımı, süper hücre,| T, Epot, hacim, yoğunluk, basınç, enerji kayması,
                   termostat / barostat              | yörünge (extxyz), son kare
MSD              : uyarlama aralığı, moleküller      | MSD(t), D (cm²/s), element ve molekül başına
RDF              : rmax, aralık, çiftler             | g(r), kısmi g(r)
Frekans / ZPE    : atomlar, yer değiştirme, T        | frekanslar, sanal modlar, ZPE, U/S/F (harmonik)
Fonon            : süper hücre, yer değiştirme, q-ağı| bant yapısı, DOS, en düşük frekans, F/S/Cv(T)
Isıl genleşme    : hacim aralığı, hacim sayısı,      | V(T), α(T) (hacimce ve eksen başına), C_p, B_T, B_S,
  (QHA)            süper hücre, sıcaklıklar          | γ, G(T), seçilen sıcaklıktaki hücre (CIF)
Isıl iletkenlik  : süper hücre, q-ağı, çözüm, izotop,| κ tensörü (T), ağ ve kesme yakınsaması, serbest yol,
  (BTE)            tane boyutu, BORN dosyası, süre   | frekansa göre pay, fonon ömürleri
IR               : atomlar, yer değiştirme, genişlik | IR şiddetleri ve spektrum (MACE-POLAR)
NEB / CI-NEB     : iki uç yapı, ara yapı, görüntü    | enerji profili, ileri/geri bariyer, ΔE, TS yapısı,
                   sayısı, interpolasyon, k, optimizer| TS'de sanal frekans kontrolü
TS arama (dimer) : TS tahmini, fmax                  | TS yapısı, eğrilik, sanal frekans kontrolü
Adsorpsiyon      : adsorbat, yükseklik, site türleri,| site başına E_ads, en kararlı site, referans
                   referans; kristalde hkl, katman   |
Yüzey enerjisi   : kristalde hkl/katman/vakum,       | γ (J/m²)
                   yüzeyde kristal referans dosyası  |
Boşluk oluşumu   : atom no, süper hücre, μ           | E_f, kullanılan μ
Monte Carlo      : yöntem (hibrit MC, Metropolis),   | kabul oranı, etkin örnek sayısı, yakınsama
 (deneysel)        T, adım, bağımsız zincir sayısı,  | R̂, enerji izi, hata çubuklu ortalama enerji,
                   sabit atomlar, sabit hacim ya da  | ısı sığası, g(r); sabit basınçta ortalama
                   basınç, su ve yer değiştirme      | hacim ve hücre; paralel tavlamada sıcaklık
                   hamleleri, paralel tavlama,       | başına E ve ısı sığası,
                   ikinci model, g(r)                | mc_trajectory.extxyz
 arama             benzetimli tavlama ya da havza    | bulunan yapılar enerji sırasıyla, kaç aramada
                   sıçraması; arama adımı            | bulundukları, mc_lowest, mc_minima.extxyz
Küme açılımı +   : yer değiştirmeler (ör. Cu: Cu, Au | CV hatası, ECI tablosu, uyum grafiği;
 MC (icet,          ya da O: O, X), kesme yarıçapları,| sıcaklık başına E, ısı sığası, kısa erim
 isteğe bağlı)      eğitim yapısı sayısı, MC türü,   | düzeni (kanonik) ya da bileşim (yarı-büyük
                   bileşim ya da Δμ, sıcaklıklar     | kanonik), model.ce, en düşük T yapısı
GCMC (deneysel)  : 1-4 gaz (su, CO₂, CH₄, N₂, H₂, Ar | gaz başına yükleme ve izosterik ısı,
                   ya da dosya) ve gazdaki payları,  | karışımda seçicilik; izoterm (mmol/g; CSV,
                   T, basınç listesi (kPa, ';' ile), | PNG, SVG), kabul oranları, yoğunluk haritası
                   en kısa mesafe, ikinci model      | (.cube), gcmc_frames.extxyz, eşik üstü kareler
 gaz karışımı      "Gaz sayısı"nı 2-4 yapın, son gaz dışındakilerin payını (mol %) yazın; son gaz
                   kalandır, girilen basınç toplamdır. Seçicilik S = (x₁/x₂)/(y₁/y₂): x tutunan,
                   y gazdaki pay. Üretim boyunca hiç tutunmayan gaz için değer değil sınır verilir
                   ("> 120"). İzosterik ısı her gaz için ayrıdır (enerji ile molekül sayılarının
                   birlikte dalgalanmasından; tek moleküllerin enerjisi çıkarılarak).
 gerçek gaz        Peng-Robinson'da karışım kuralları van der Waals'tır; k_ij girilmezse 0'dır ve
                   sonuçta yazar. Isı da gerçek gazın entalpisine göre verilir. İdeal gazda ve
                   girilen fugasitede gaz fazı ideal sayılır.
 kendiliğinden     İki molekülün çekimi her hesaptan önce sınanır, yalnız sorun varsa uyarılırsınız.
                   Yerleştirme bölgesi yalnız yüzeyde, "yapıdaki su" ayarı yalnız su varken sorulur.

13. GİRİŞ EKRANLARI
---------------------------------------------------------------------------------
* Her hesabın kendi ekranı vardır: solda numaralı bölümler, sağda özet (hesap
  sayısı, atom sayısı, süre) ve uyarılar; bazılarında önizleme.
* NEB: üstte başlangıç (Initial state), altında bitiş yapısı (Final state).
  Başlangıç dolu gelir: yüklenen yapı ya da önceki adımın sonucu; "Gözat..." ile
  başka dosya seçilir. İki uç karşılaştırılır (atom sayısı, sıra, hücre, en çok
  yer değiştiren atomlar); üstten görünümde hareket oku.
* Sabit atomlar (optimizasyon, NEB, TS, adsorpsiyon, Monte Carlo): "3B'de göster /
  seç..." sabit atomları çarpı işaretiyle gösterir; atoma tıklayınca atom, bütün
  katmanı ya da aynı elementin hepsi sabitlenir veya serbest kalır. Hangisi ne
  zaman: kristalde ve tek molekülde genellikle hiçbiri; yüzeyde alttaki katmanlar
  (kristalin içini temsil eder), üst katmanlar ve molekül serbest; NEB'de iki uçta
  aynı atomlar, yolda yer değiştirenler ve komşuları serbest. Sabit bir atomun yeri
  iki uçta farklıysa program çalıştırmadan önce sorar.
* Adsorpsiyon: "Siteleri bul" yüzeydeki üst / köprü / oyuk sitelerini listeler;
  denenecek siteler tek tek seçilir. Referans formülü yazılır.
* Fonon: otomatik süper hücre, atom ve yer değiştirme sayısı, örgüden bant yolu.
* Isıl genleşme (QHA): birkaç hacimde fonon hesaplar; ekran toplam yer değiştirme
  hesabını yazar. Hacim üst sınırı en yüksek sıcaklıktaki hacmi içine almalıdır; yetmezse
  sonuç hangi sıcaklıktan sonra güvenilmez olduğunu söyler. Kübik olmayan kristalde a, b
  ve c ayrı genleşir. Yöntem, denetim ve sınırlar: Fizik ve matematik sekmesi, 23.
* Isıl iletkenlik (BTE): programın en uzun hesaplarından biridir. Ekran kaç süper hücrenin
  hesaplanacağını yazar; koşu başında ilk hücreler ölçülür ve toplam süre günlüğe yazılır,
  "Süre sınırı" aşılacaksa iş baştan durur. Yarım kalan iş kaldığı yerden sürer. Sonuçta
  önce "Yakınsama" sekmesine bakın: κ, q-ağı ve süper hücreyle yerleşmiş olmalıdır. phono3py
  paketi gerekir; 2.5.0'dan önce kurulmuş ortamlarda Install.bat bir kez daha çalıştırılır
  (model başına yaklaşık 6 MB). Yöntem, denetim ve sınırlar: Fizik ve matematik sekmesi, 24.
* MD: topluluk (NVE / NVT / NPT), toplam süre (ps), kare sayısı, MSD / RDF ayarları.
* Difüzyon (MSD): program molekülleri ve çerçeveyi bağlardan tanır (ör. MOF'ta CO2).
  Her molekül türü için kütle merkezinin MSD'si ve D verilir; molekülün kendi
  çevresinde dönmesi D'ye girmez. Yer değiştirme, çerçeve varsa çerçevenin kütle
  merkezine, yoksa bütün sistemin kütle merkezine göredir; sabit atom varsa hiçbir
  şey çıkarılmaz. Hangisinin çıkarıldığı ve ne kadar kaydığı sonuçta yazar.
  Termostat: MSD seçiliyken NVT Bussi (CSVR) ile gelir, çünkü Langevin ve Andersen
  D'yi küçültür; elle seçtiğiniz termostat değişmez, yalnız uyarılır. NPT'den alınan
  MSD'ye hücre dalgalanması karışır: ortalama hacimde NVT ya da NVE koşun. D, RDF'ten
  çok daha uzun koşu ister; ayar ekranı bu koşuyla görülebilecek en küçük D'yi yazar.
* RDF çiftleri: "Mg-O; O-O" ya da bir molekülün atomu: "Mg-O(H2O)" yalnız suyun
  oksijeni, "O(çerçeve)-O(CO2)" çerçevenin ve CO2'nin oksijeni.
* Elastik: hesap sayısı ve gerinim düzeyleri; yüzeyde 2B notu.

14. SONUÇLAR
---------------------------------------------------------------------------------
* Her adım ayrı bir klasöre yazılır (Runs/JOB_WF_xxx/...). summary.md ve
  results.json iş klasöründedir.
* Sonuç penceresi: solda yapılar ve adımlar, sağda seçili adımın sayfası. Her hesap
  türü kendi düzenine sahiptir: üstte ana sayılar, altta grafik ve tablolar
  (ör. NEB enerji profili ve görüntü tablosu; fonon bant + DOS ve ısıl özellikler;
  Cij tablosu ve VRH modülleri; site tablosu; MD sıcaklık / enerji / hacim, MSD, RDF).
  Üç ve daha çok uyarı iki satıra katlanır; "Hepsini göster" açar. Sığmayan sayfa
  fare tekerleğiyle kayar.
* Elastik sabitlerin "Mühendislik özeti" sekmesi: ses hızları, Debye sıcaklığı, yaklaşık
  sertlik. "Değerleri getir", aynı kristalin Materials Project'teki değerlerini yanlarına
  yazar (kendi API anahtarınızla; formüller ve sınırlar Yardım'ın teknik bölümünde).
* "Modele özgü çıktılar" sekmesi: manyetik momentler, dipol / yükler, belirsizlik.
* Düğmeler: yapıyı 3B görünüme yükle, tabloyu CSV kaydet, grafiği PNG / SVG / PDF
  kaydet, adım klasörünü aç. Analiz > İş akışı sonuçları ile yeniden açılır.
* "Makale paketine ekle": sonucun grafiklerini (PNG 300 dpi, SVG), tablolarını
  (CSV) ve ayarlarını seçtiğiniz Aktif Öğrenme projesinin makale paketine yazar.
* "MD karelerini Aktif Öğrenme'ye gönder": MD ya da Monte Carlo karelerini Aktif
  Öğrenme havuzuna aday olarak ekler (orada 300 atom sınırı geçerlidir).
* Analiz > Geometri kıyas raporu: bir referans yapıyı (ör. VASP'ın CONTCAR,
  OUTCAR ya da vasprun.xml dosyası) MLIP sonucuyla karşılaştırır: hücre, RMSD ve
  aynı bağların uzunlukları. Rapor Markdown ve CSV olarak kaydedilir.
* Analiz > Modelleri referansla kıyasla: bir referansı (VASP: POSCAR,
  CONTCAR, OUTCAR, vasprun.xml; Quantum ESPRESSO: pw.x çıktısı .out/.pwo ya da
  XML; ya da herhangi bir yapı dosyası) projedeki bitmiş işlerin son yapılarıyla
  tek raporda karşılaştırır. Çok kareli dosyalarda son yapı (vc-relax'ın sonu)
  alınır. Pencere işleri listeler; atom sayısı referanstan farklı olanların
  işaretini kaldırır; "Dosya ekle" ile başka yapı dosyaları da eklenir. Tek
  tıkla Reports/reference_compare_<tarih>/ klasörüne Markdown (özet, bağ ve hücre
  tabloları), CSV (model başına bir satır) ve grafik (ΔV ve RMSD) yazılır.
  Atom sırası farklıysa atomlar konumdan eşlenir ve raporda yazılır. Son
  referans hatırlanır.
* Hesap > Kinetik Monte Carlo (NEB bariyerleri): sıçramaları (başlangıç ve
  varış yeri, Ea, ν, yer değiştirme) elle yazın ya da bir Workbench çalışmasının
  results.json dosyasındaki NEB adımlarından alın. Sıcaklık başına difüzyon
  katsayısı D (hata çubuğuyla), yerlerde geçen süre oranı ve Arrhenius doğrusu
  verir; CSV, grafik ve rapor kaydedilir. Seyreltik sınır (tek parçacık); ν
  hesaplanmaz, varsayılan 10 THz.

15. DİL VE TEMA
---------------------------------------------------------------------------------
Görünüm > Dil / Language: Türkçe / English. Görünüm > Tema: Açık / Koyu / Sistemle
aynı. Tema, Araçlar > Simülasyon ve çalışma alanı ayarları penceresinden ve
başlangıç ekranındaki "Ayarlar"dan da seçilir. İkisi de saklanır ve bütün pencerelerde
(Workbench, Aktif Öğrenme) ortaktır.

16. SESLİ KOMUT (İSTEĞE BAĞLI)
---------------------------------------------------------------------------------
* Araçlar > Sesli komut: tanıma motoru Kapalı, Vosk (hızlı, küçük; dil başına
  ~40 MB) ya da Whisper (daha doğru, daha büyük; tiny ~75 MB, base ~145 MB,
  small ~485 MB). Dil arayüz diliyle aynıdır (Türkçe ya da İngilizce).
* Model kurulumla gelmez: "Modeli indir" seçili modeli bir kez indirir (ilerleme
  gösterilir, "Vazgeç" yarım dosya bırakmaz); sonra internetsiz çalışır. Konuşma
  bu bilgisayarda tanınır, ses internete gönderilmez.
* Kullanım: Ctrl+Space'i basılı tutup komutu söyleyin ya da üst çubuktaki
  "Dinle"ye tıklayın (sustuğunuzda kendiliğinden, yeniden tıklayınca hemen
  durur). Basılı tutulacak tuş aynı pencerede seçilir: Ctrl+Space, F8, F9, F10
  ya da F12. Dizüstü bilgisayarlarda F tuşları çoğu zaman ses, parlaklık ya da
  Windows tuşudur (F9 Başlat menüsünü açabilir); öyleyse Ctrl+Space kalsın.
* Duyulan ve yapılan iş durum satırında yazar; bir komut anlaşılmazsa duyulan
  sözcükler gösterilir. Komut listesi aynı pencerededir ("komut listesi" demek
  onu açar); örnekler: "çalıştır", "işi durdur", "basamakla", "sığdır",
  "görüntü atomları", "koyu tema", "kapat" (öndeki alt pencereyi kapatır).
* Komut listesinde olmayan serbest cümleler için yapay zekâ seçeneği bölüm
  17'dedir.
* İşi durdurma ve bütün pencereleri kapatma önce sorar. "Dene" düğmesi duyulanı
  ve her iletiyi (ses gelmedi, mikrofon kapalı ...) gösterir, hiçbir şey yapmaz.
* Mikrofondan hiç ses gelmezse durum satırı bunu söyler: Windows'ta Gizlilik >
  Mikrofon'da masaüstü uygulamalarına izin, sessize alma ve Ses > Giriş'teki
  aygıt denetlenmelidir. Ayrıntılı denetim için SSS'deki konsol komutuna bakın.
* Gereken paketler (vosk, sounddevice, faster-whisper) Install.bat ile arayüz
  ortamına kurulur. Linux'ta mikrofon için ayrıca libportaudio2 gerekir.
* Mikrofon seçimi Windows'un varsayılan kayıt aygıtıdır (Ses ayarları > Giriş).
  Bir şey duyulmuyorsa önce oradan mikrofonu ve izni denetleyin.
* Kurulum sihirbazıyla (setup .exe) gelen sürümde sesli komut yoktur; kaynak
  koddan kurulumda (Install.bat) vardır. Pencere bu durumu kendisi yazar.
* Lisanslar: Vosk ve modelleri Apache-2.0, faster-whisper ve Whisper modelleri MIT
  (ayrıntılar Lisanslar sekmesinde).

17. CLAUDE MASAÜSTÜ VE YAPAY ZEKÂ İLE KOMUT
---------------------------------------------------------------------------------
İki yol vardır; ikisi de isteğe bağlıdır ve varsayılan olarak kapalıdır.

Serbest sesli komut (yapay zekâ ile)
* Araçlar > Sesli komut'ta "Sabit komut olmayan konuşmayı yapay zekâya sor"
  işaretlenirse, komut listesinde olmayan bir cümle (ör. "MACE ile hücre
  gevşetme ve EOS kur, sonra başlat") Araçlar > Yapay zekâ ayarları'nda seçilen
  sağlayıcıya gider: kendi anahtarınızla Claude ya da yerel / kurum sunucusu.
* Yalnız söylenen cümle ile programın komut, model ve hesap adları gönderilir;
  yapı, dosya ya da sonuç gönderilmez.
* Gelen öneri (en çok 5 adım: model seç, hesapları seç, komutlar) bir pencerede
  gösterilir; "Evet" demeden hiçbir şey yapılmaz. Bir işi başlatan ya da
  durduran adımlar ayrıca uyarılır. Uzun cümleleri Whisper daha iyi yazıya
  döker.

Claude masaüstü bağlantısı (Araçlar > Claude masaüstü bağlantısı)
* Claude masaüstü uygulaması programı sizin yerinize kullanır: yapı yükler,
  model ve hesapları seçer, işi başlatır, iş listesini ve sonuçları okuyup
  yorumlar. Örnek: "MIL-125'i dört modelle gevşet, sonra hücreleri karşılaştır".
* Kurulum (bir kez): pencerede "Bağlantıyı aç"ı işaretleyin, "Metni kopyala"ya
  basın. Claude masaüstünde Ayarlar > Geliştirici > Yapılandırmayı düzenle ile
  claude_desktop_config.json dosyasını açın; dosya boşsa metni olduğu gibi
  yapıştırın, içinde "mcpServers" varsa yalnız "mlip-workbench" bölümünü onun
  içine ekleyin. Claude masaüstünü kapatıp yeniden açın. Metin, arayüz
  ortamının python.exe dosyasını ve program klasöründeki mlip_mcp.py'yi
  gösterir.
* Kullanım: program ve bağlantı açıkken Claude'a ne istediğinizi yazın ya da
  söyleyin. Claude'un kullanabildikleri: durum, model ve hesap listeleri, yapı
  yükleme, hesap kurma, hesabı başlatma, kuyruğa ekleme, kuyruğu çalıştırma,
  işi durdurma, iş listesi ve sonuçlar, proje klasöründeki metin dosyalarını
  okuma, sesli komutların hepsi.
* Onay: hesabı başlatma, kuyruğu çalıştırma, işi durdurma ve bütün pencereleri
  kapatma bu programda size sorulur; "Hayır" derseniz yapılmaz.
* Güvenlik: bağlantı yalnız bu bilgisayarda açılır (127.0.0.1) ve her istek
  rastgele bir anahtarla gelir (ayar klasöründe claude_link_port.json). Dosya
  okuma proje klasörüyle ve metin dosyalarıyla sınırlıdır. Bağlantı kapalıyken
  program hiçbir şey dinlemez; program kapanınca bağlantı da kapanır.
* İnternet: Claude masaüstü Anthropic'in sunucularıyla çalışır; Claude'un
  okuduğu sonuçlar oraya gider. Verinin kurum dışına çıkmaması gereken yerlerde
  bağlantıyı kapalı tutun; Vosk / Whisper sabit komutları ve yerel model
  internetsiz çalışır.
* Kurulum sihirbazıyla (setup .exe) gelen sürümde bu bağlantı yoktur; kaynak
  koddan kurulumda (Install.bat) vardır.

18. 3B GÖRÜNÜM
---------------------------------------------------------------------------------
* Toplar ve çubuklar: atomlar gölgeli küreler (Jmol renkleri, boyut kovalent
  yarıçaptan), bağlar iki renkli (her yarı kendi atomunun renginde). Uzaktaki
  atomlar biraz soluk çizilir; derinlik böyle okunur.
* Kristalde hücrenin yüz, kenar ve köşelerindeki atomlar her tarafta gösterilir.
  Oksitlerde metal–metal yakınlıkları (ör. TiO2'de 3 Å'daki Ti–Ti) bağ olarak
  çizilmez.
* Neyin çizileceği üst satırdaki "Görünüm" menüsündedir ve seçim hatırlanır.
  Hücrenin çevresi: "Yalnız hücre" (hücredeki atomlar ve yüz, kenar, köşelerdeki
  kopyaları; 50 atoma kadar hücreler böyle açılır), "Dışarıdaki soluk komşularla"
  (hücreden çıkan bağların ucundaki komşular soluk çizilir; büyük hücreler böyle
  açılır), "Yalnız dosyadaki atomlar"; aynı yerdeki "Hücreden çıkan bağları yarım
  bağ olarak çiz" yalnız hücre konumunda bu bağları yarım çizer.
* Fare: sürükle döndürür; Shift+sürükle ya da sağ tuşla sürükle kaydırır;
  tekerlek yakınlaştırır. Sağ tık (sürüklemeden): Projeksiyon menüsü
  (Ortografik varsayılan; Perspektif derinlik hissi verir).
* Ölçüm: bir atoma tıklayınca seçilir (adı ve numarası yazılır); iki atomda mesafe
  (d = … Å), üç atomda ortadaki atomdaki açı (∠ = …°). Boş yere çift tık seçimi
  temizler.
* Üst satır: "Göster" menüsü, sığdır simgesi (yapı görünümü dolduracak biçimde
  ortalanır, yakınlaştırma sıfırlanır), 30° döndür simgesi, 3D / XY / XZ / YZ hazır
  görünüşler, "Tekrar" (süper hücreyi yalnız göstermek için a × b × c; yapı değişmez;
  en çok 4000 atom gösterilir), resim simgesi: PNG (pencerenin üç katı, 300 dpi;
  yardım yazıları ve görünüm küpü olmadan, makale için) ya da PostScript, ve "Atom
  düzenle". Geniş ekranda bu satır sekmelerin yanında durur.
* 3B görünümün "Göster" menüsündeki işaretler: Eksenler (x kırmızı, y yeşil, z
  mavi), Hücre kutusu, Seçili atomlar, Uzaklık, Açı, Görünüm küpü, Ad ve bakış
  açıları. Altında Hücrenin çevresi, atom etiketleri, Bağ uzunluğu sınırı
  (kovalent yarıçapların toplamının kaç katına kadar bağ çizileceği) ve
  Projeksiyon.
* Görünüm küpü (sağ üst) o anki yönü gösterir; bir yüzüne tıklayınca o eksen
  boyunca bakılır.
* Dar pencerede düğmeler kesilmez, alt satıra geçer; görünümdeki başlık ve ipucu
  satırı sarılır. Arka plan temaya uyar (açık / koyu). ~500 atomluk bir hücre de
  akıcı döner.

19. YAPIYI ELLE DÜZENLEME
---------------------------------------------------------------------------------
* 3B görünümde "Atom düzenle" düzenleme çubuğunu açar. Atomlara tıklayıp seçin, sonra:
    Sil                : seçili atomları siler (klavyede Del de siler).
    Elementi değiştir  : seçili atomları "Element" kutusundaki elemente çevirir
                         (ör. Ti yerine Zr katkısı, O yerine N).
    Atom ekle          : bir atom seçiliyse yeni atom onun yanına, bağ uzunluğunda
                         (kovalent yarıçaplar toplamı) ve komşularından uzak yöne;
                         iki atom seçiliyse ikisinin tam ortasına konur.
    Su ekle            : seçili atomdan 2,6 Å uzağa, komşulardan uzak yöne bir su
                         molekülü (O–H 0,957 Å, H–O–H 104,5°).
    Geri al / İleri al : Ctrl+Z / Ctrl+Y.
* Atom kesip yapıştırma: atomları seçin (Ctrl+tık ile üçten fazla, Ctrl+A ile
  hepsi), Ctrl+X ya da Ctrl+C'ye, sonra Ctrl+V'ye basın; üst çubuktaki simgeler de
  aynı işi yapar. Yapıştırılan parça:
    - kopyaladıktan sonra bir atom seçtiyseniz onun yanına, bağ uzunluğunda konur;
      parçanın ilk seçtiğiniz atomu bağlanır,
    - seçmediyseniz ve eski yeri boşsa tam eski yerine döner,
    - eski yeri doluysa hiçbir atoma bağlanmayacağı en yakın boş yere konur.
  Her kesme ve her yapıştırma tek adımda geri alınır. Kopyalanan atomlar başka bir
  yapıya da yapıştırılabilir.
* Kristalde hücre ve periyodiklik korunur; yeni konumlar hücrenin içine sarılır.
  Hücre kenarındaki bir görüntüye tıklamak o atomun kendisini seçer.
* Bir atom öbürüne çok yaklaşırsa (kovalent yarıçaplar toplamının 0,6 katından
  yakın) durum satırında "⚠ Çok yakın" uyarısı ve mesafe çıkar.
* "Yeni yapı olarak kaydet..." sonucu projenin Structures klasörüne
  <ad>_edit1.cif (sonra _edit2 ...) olarak yazar ve etkin yapı yapar. Asıl dosyanın
  üstüne asla yazılmaz; kaydetmeden başka yapı yüklenirse düzenlemeler kaybolur.
* Düzenlenen yapıyı hesaplamadan önce gevşetin (Hesap kurulumu > optimizasyon).

20. PROJE KLASÖRLERİ VE DOSYALAR
---------------------------------------------------------------------------------
Bir proje klasörü şunları içerir: Structures (yapılar), Jobs (iş kayıtları), Runs
(her hesabın çıktısı: summary.md, results.json, yapı ve yörünge dosyaları), Results,
Reports (PDF / TeX / Markdown raporlar), Models, Notes (not defteri), Exports,
Trash (gezginden atılanlar; geri almak için dosyayı eski klasörüne taşıyın),
project.json, project_memory.json ve workbench_memory.json. Dil ve ayarlar
~/.mlip_studio/settings.json, lisans onayları accepted_licenses.json, yapay zekâ
ayarları ai_settings.json, rehber tercihi guide_settings.json dosyasındadır.
Program varsayılan olarak boş bir projeyle açılır; örnek veriler yalnızca
MLIP_DEMO_DATA=1 ile gösterilir.

İş klasörleri, özellikler ve iş tablosu
* Proje Gezgini'nde "İşler" altında her iş kendi klasörüyle görünür, örneğin
  "001 MACE-MP-0b3 medium · Yapı optimizasyonu (+1)". Baştaki simge
  durumu gösterir: onay (yeşil) tamamlandı, ünlem başarısız adımla tamamlandı, çarpı
  başarısız, üçgen çalışıyor, liste kuyrukta, kare durduruldu, iki çizgi yarıda
  kaldı. Gezgin önce Yapılar ve İşler'i
  gösterir; Modeller kapalı gelir, Sonuçlar ve Raporlar boşken görünmez.
  İşe tıklayınca adımların sonuçları (her adımın ana sayıları) ve altında işin
  ayarları sağdaki İnceleyici'de görünür. Düğümü açınca
  Runs/<iş> klasöründeki dosyalar listelenir: adım klasörleri, giriş ve sonuç
  yapıları, log ve tablo dosyaları, grafikler. Önceki oturumlardan kalan iş
  klasörleri de buraya gelir.
* Her iş klasöründe job_spec.json (işin ayarları) ve job.log (işin günlüğü)
  bulunur; adım klasörlerinde eğriler CSV + PNG olarak durur: convergence
  (gevşetme), eos_curve, md_series, msd, rdf. İşe ya da results.json'a çift
  tıklamak işin sonuç penceresini açar.
* Bir dosyaya çift tıklamak onu kendi alt penceresinde açar: metin dosyaları
  (log, md, json, csv) okunur bir metin penceresinde, grafikler (png) resim
  penceresinde, yapılar (cif, xyz, POSCAR...) 3B pencerede. Markdown dosyaları
  (summary.md) biçimli açılır: başlıklar, maddeler, kalın yazı ve hizalı
  tablolar. CSV dosyaları tablo olarak açılır; sütun başlığına tıklamak o
  sütuna göre sıralar (sayılar sayı olarak), ikinci tık ters çevirir. Çok
  kareli yörüngelerde (xyz, extxyz, traj) altta kaydırıcı, önceki / sonraki ve oynat
  düğmeleri vardır; kareler arasında görünüm açısı ve yakınlık korunur. İşler
  panelindeki sonuç klasörü proje içindeki yoluyla (Runs/İŞ) gösterilir; tam
  yol İnceleyici'dedir. Pencereler diğer alt
  pencerelerle birlikte basamaklanır; Görünüm > Pencereleri diz onları
  da düzenler. "Klasörü aç" dosyanın klasörünü dosya yöneticisinde açar.
* Alt pencereler (iş dosyaları, sonuçlar) gezginin sağındaki ve İşler panelinin
  üstündeki çalışma alanında açılır; gezgin ve işler görünür kalır.
  Pencere başlığındaki "Büyüt" (ya da başlığa çift tık) pencereyi bu alanı
  dolduracak kadar büyütür, örneğin bir yapının atomlarına bakmak için; "Eski
  boyut" geri döndürür. Rapor biçimi (PDF, LaTeX, Markdown, JSON) Dosya >
  Rapor menüsünde, ayarlar Araçlar menüsündedir.
* İnceleyici seçili düğümün özelliklerini gösterir.
  İş: model, hesaplar, cihaz, D3, fmax, süre, son enerji, başlangıç, klasör.
  Yapı: formül, atom sayısı, hücre, açılar, hacim, yoğunluk. Dosya: tür, boyut,
  tarih. "Süz" kutusu yalnız o sözcüğü içeren satırları bırakır; seçilen yazı
  Ctrl+C ile kopyalanır.
* İş İzleyici'deki ok düğmesi alttaki iş tablosunu açar ve kapatır; seçiminiz
  hatırlanır. Sütunlar: Açıklama,
  İş no, Model, Durum, İlerleme, Başlangıç, Sonuç klasörü. Çift tıklama işin
  dosyalarını gezginde gösterir. Sağ tık menüsü: Dosyalarını göster, Klasörü aç,
  Durdur (çalışan işi durdurur; kuyruktaki işi kuyruktan çıkarır, önce sorar),
  Yeniden çalıştır (aynı ayarlarla kuyruğa yeni bir iş ekler; Kuyruk ile
  çalıştırılır).

Yarıda kalan işleri sürdürme
* Kuyruktaki ve çalışan işler projede saklanır (Jobs/queue_state.json). Program
  kapanır ya da çökerse, bir dahaki açılışta bir pencere bu işleri listeler:
  "Şimdi sürdür", "Kuyrukta beklet" (sonra Kuyruk ile çalıştırılır) ya da
  "Bırak".
* Sürdürülen iş aynı iş numarası ve klasörle çalışır. Bitmiş adımlar korunur,
  yeniden hesaplanmaz. Yarıda kalan geometri ya da hücre gevşetmesi son
  kaydedilen adımdan sürer (her 5 adımda ya da 30 saniyede bir kaydedilir);
  öteki adımlar (MD, fonon, EOS, NEB...) baştan başlar.
* Hesap çalışırken pencereyi kapatmak önce sorar; kapatılırsa hesap durur ve
  sonra sürdürülebilir. Durdurulan ya da hata veren bir işin kayıt noktası
  varsa, İşler panelinde sağ tık > "Kaldığı yerden sürdür" görünür.
* Kayıt noktası Runs/<iş>/_resume klasöründedir ve iş bitince silinir.

Yöntem metni (methods.txt)
* Her iş bitince klasörüne methods.txt yazılır. Başta makaleye yapıştırılmaya
  hazır İngilizce bir yöntem paragrafı ve numaralı kaynaklar vardır; altında
  ayrıntılar: model adı ve ailesi, hesap ortamındaki paket sürümleri, okunan
  model ağırlık dosyası ve SHA-256 özeti, D3 (istendi ama model eklemediyse bu
  da yazılır), cihaz ve hassasiyet, her adımın tüm ayarları ve süresi.
* Kaynaklar yalnız denetlenmiş listelerden gelir (model, ASE, D3, program).
  Paragrafı kendi çalışmanıza göre okuyup düzeltin.
* Eski işler için İşler panelinde sağ tık > "Yöntem metni (methods.txt)"
  metni sonuçlardan yeniden yazar ve açar (sürüm ve ağırlık bilgisi o işte
  kaydedilmediyse bu satırlar boş kalır).

21. YARDIM, GÜNCELLEME VE SORUN BİLDİRME
---------------------------------------------------------------------------------
* Yardım menüsü: Rehberi göster, Makaleye giden yol, Çalışma alanı yardımı (F1,
  bu kılavuz), Klavye kısayolları (Ctrl+/), Fizik ve matematik altyapısı, Kurulum
  rehberi, SSS / Sorun giderme, Lisanslar, Güncellemeleri denetle, Sorun bildir ve
  MLIP Workbench hakkında.
* Yardım penceresi: üstte arama kutusu (bulunanlar sarı; Enter ya da F3 sonrakine
  gider, kutu boşken "Sonraki" bir sonraki bölüme geçer), "Bölüm" listesi (seçilen
  bölüme atlar) ve "Dil / Language" (kılavuzu öteki dilde okumak için; programın
  dilini değiştirmez). Sekmeler: Kılavuz, Fizik ve matematik, Kurulum, SSS / Sorun
  giderme, Lisanslar, Hakkında ve güncelleme.
* Makaleye giden yol: bir yapıdan yayına önerilen adımlar ve her adımın hangi
  pencerede yapıldığı: birkaç modelle gevşetip hücreyi deney / DFT ile kıyasla,
  kısa MD, gerekirse MD karelerini Aktif Öğrenme'ye gönder, bir iki tur Aktif
  Öğrenme ve ince ayar, yeni modeli Workbench'te kullan, makale hesapları ve
  birkaç DFT kontrolü, Aktif Öğrenme'nin makale paketi.
* Güncellemeleri denetle: GitHub'daki en yeni sürümü sorar; yeni sürüm varsa
  indirme / sürüm sayfası düğmesi çıkar. Hiçbir şey kendiliğinden indirilmez.
  Açılışta denetim "Hakkında" sekmesindeki kutuyla açılır (varsayılan kapalı).
* Sorun bildir: sürüm, işletim sistemi ve hata günlüğünün son satırlarıyla bir
  rapor hazırlar; okuyup düzeltebilir, kopyalayabilir, kaydedebilir ya da
  GitHub'daki sorun formuna aktarabilirsiniz. Hiçbir şey kendiliğinden gönderilmez.
* Sorun bildirirken Hakkında sekmesindeki "Sistem bilgisini kopyala" çıktısını ve
  install_log.txt dosyasını ekleyin.
* Bilimsel çalışmada atıf için "Atıf metnini kopyala" düğmesini kullanın.

22. MLIP ACTIVE LEARNING STUDIO (AKTİF ÖĞRENME PROGRAMI)
---------------------------------------------------------------------------------
Potansiyeli en az DFT hesabıyla geliştirmek için hangi yapıların DFT ile
hesaplanacağını seçer. Workbench'te ortadaki "Aktif Öğrenme"
sekmesinde açılır (bölüm 7); ayrı pencere için Aktif Öğrenme > Aktif Öğrenme (ayrı
pencerede) ya da başlangıç ekranındaki "Modeli DFT ile iyileştir" kartı.
* Akış: havuz -> komite belirsizliği -> seçim (her satırda gerekçe) -> DFT girdileri
  -> DFT hesabı -> çıktıları yükleme -> ince ayar -> yeni tur.
* DFT kodu projede tektir: CASTEP ("Yap" düğmesi kurulu CASTEP'i çalıştırır ya da
  Materials Studio'daki .castep çıktısı okunur), VASP (girdi yazar, vasprun.xml /
  OUTCAR okur), DMol³ (deneysel; girdi yazar, .outmol okur) ya da Quantum ESPRESSO
  (girdi ve SSSP psödopotansiyelleri yazar, .pwo okur). Süper bilgisayar
  için "HPC paketi" hazırlanır.
* Havuza varsayılan olarak en çok 300 atomlu yapılar alınır; Workbench'te sınır yok.
* İlk kez mi? Programda "Örnekle dene (CASTEP gerekmez)" düğmesi tüm döngüyü
  birkaç dakikada gösterir. Ayrıntılar için o programdaki "Yardım" düğmesine basın.
* İnce ayar MACE ve SevenNet-0 içindir ve yalnızca Active Learning programındadır.

23. FİZİK LABORATUVARLARI: PHYSICS CAMPUS
---------------------------------------------------------------------------------
Parçacık Laboratuvarı ile Optik ve Lazer Laboratuvarı 2.4.0'dan başlayarak bu
programda değildir; ayrı ve ücretsiz bir program olarak sürüyor: Physics Campus
(github.com/atis1672/physics-campus, MIT lisansı). Bütün sayfalar oradadır; ek
olarak rehberli deneyler, deney dosyası, katalog, rapor ve olay okuma vardır.
Windows kurulum dosyası sürüm sayfasındadır; Python ya da yönetici izni
gerekmez. Araçlar menüsündeki "Fizik laboratuvarları: Physics Campus..." ve
başlangıç ekranındaki satır bu sayfayı açar. Workbench projeleri bundan
etkilenmez; laboratuvarlarda kaydettiğiniz resim, animasyon ve CSV dosyaları
olduğu gibi kalır.

24. UYARI
---------------------------------------------------------------------------------
MLIP'in veremedikleri: bir MLIP yalnız enerji, kuvvet ve gerilme verir; elektron
yoktur. Bu yüzden bant yapısı, durum yoğunluğu (DOS), bant aralığı, yüklü
kusurlar ve kusur geçiş düzeyleri, Fermi düzeyine bağlılık, optik ve uyarılmış
durumlar, yük dağılımı, iş fonksiyonu, NMR/XPS gibi elektronik özellikler bu
programdan çıkmaz. Bunlar için DFT paketini kullanın (Aktif Öğrenme → DFT:
CASTEP, VASP, Quantum ESPRESSO, DMol³ girdileri; büyük hücrelerde HPC paketi).
Eğitim verisinin dışındaki kimya, basınç ya da bağ kırılması için hata çubuğu
ve "eğitim verisinin dışında olabilir" uyarısına bakın ve DFT ile doğrulayın.
MLIP sonuçları, özellikle reaksiyon bariyerleri ve adsorpsiyon enerjileri, DFT
ile doğrulanmalıdır. Isıl iletkenlik yalnız örgünün payıdır; metalde elektronların
payı buna girmez. İnce ayar bu çalışma alanında değil, Active Learning programındadır.
Yazılım "olduğu gibi" sunulur; ayrıntılar Lisanslar sekmesindedir.
""",
    "en": """=================================================================================
 MLIP WORKBENCH — USER MANUAL (v__VERSION__)
=================================================================================

1. PURPOSE
---------------------------------------------------------------------------------
MLIP Workbench is a desktop workbench for materials calculations with machine-
learning interatomic potentials (MLIPs): MACE, SevenNet, ORB, MatterSim, CHGNet
and your own model file. Calculations run with ASE.

2. QUICK START
---------------------------------------------------------------------------------
1) The "MLIP Start" shortcut opens the start screen. The "Calculate a structure"
   card opens the Workbench. First time? "Load the sample structure"
   starts you with 12-atom anatase.
2) File > Load Structure (CIF, XYZ/extxyz, POSCAR, PDB...). In an empty project
   the "What should I do now?" box shows the way.
3) Open the setup window with "Setup" in the top bar (or from the
   Calculation menu). It has three columns: model family and model on the left,
   calculations in the middle, selected model, workflow and Start on the right.
4) Tick one or more calculations, or choose a preset workflow. A step's
   "Settings…" button opens that calculation's own input screen.
5) Press "Run" (or "Start workflow" in the setup); read and confirm
   the pre-run check. The red square beside it stops a running job.
6) A results window opens when done: every calculation type has its own page.
   "Interpret Result" checks the finished calculations on this computer.
The "Job Log" tab shows the log and the progress of the running job.

3. START SCREEN
---------------------------------------------------------------------------------
* Three cards: Calculate a structure (MLIP Workbench) · Improve a model with
  DFT (MLIP Active Learning Studio) · Path to a paper. The whole card can be
  clicked; Tab moves between the cards, Enter opens one.
* The physics laboratories (Particle and Optics) are now a program of their own:
  Physics Campus (section 23). The line under the cards shows its page.
* "Continue recent work": the last Workbench project and the last Active Learning
  project (with its round). Hovering over a row shows the full folder.
* "Settings" at the bottom: language (Türkçe / English) and theme (Light / Dark /
  System). The choice is shared by every window; "System" follows the Windows
  app theme.

4. THE WORKBENCH WINDOW
---------------------------------------------------------------------------------
* Top bar, from left to right: the icons new project, open a structure (the arrow beside
  it: open project, recent projects and structures) and save; undo, redo, cut, copy, paste; "Setup" (the Compute Setup window), "Run", "Queue"
  (runs the queued jobs one after another) and the stop icon (red and with the word
  "Stop" while a job runs, pale otherwise). When voice commands are on, "Listen" is
  here too (section 16). The four steps are on the right. Rest the mouse on an icon to
  read its name, its key and, when it is pale, why. The project's name is the title of
  the Project Explorer (full path in a tooltip). The bar is always one row: on a narrow
  window the words hide one after another ("Queue" first) and the icons stay.
* The menus are by subject: File, Edit, Structure, Calculation, Analysis, Active
  Learning, Tools, View, Help (section 5).
* The window is there for the 3D view; the panels around it open and close. Left:
  the Project Explorer (structures, jobs, results). Right: the Inspector (with the
  Knowledge and AI tabs). Below: the jobs table. A side panel is closed with its
  cross; a click on the narrow strip it leaves at the edge opens it again.
  The View menu has a switch for each of them. Drag the lines between the panels
  to change their sizes. What is open and how large is remembered; until you
  choose, the Inspector and the jobs table start closed on a small screen.
* At the bottom one line, the Job Monitor: the running calculation at the left end,
  the counters, the last thing done or a warning, an arrow for the jobs table, and
  TR | EN at the right end to change the language.
* The icons undo, redo, cut, copy and paste are beside "Save" (the same in
  the Edit menu). They act where you are; with nothing to do they are pale. Rest the
  mouse on an icon to read what it would undo.
    - In a text box: what you typed.
    - In the 3D view while editing: the edits of the atoms (section 19).
    - Elsewhere: the last choice in Compute Setup (model, calculations, device, D3,
      the settings of a step...). Values that depend on it come back with it. Running
      and queued jobs keep their own settings; undo never deletes a file or a result.
  Compute Setup and the settings window of every calculation have the same icons in
  their header; once you press "OK" there, that window counts as one step. The
  Crystal Builder and the window for choosing atoms in 3D have undo and redo.
* The steps (right end of the top bar): 1 Load structure · 2 Relax · 3 Short MD ·
  4 Active Learning. A step that is done has a tick, the next one is tinted. Every
  step can be clicked and takes you to the right place. Other calculations (EOS,
  elastic constants, phonons...) are chosen in "Compute Setup". The bulb at the
  end opens the "What should I do now?" box: it explains the next step and "Do it"
  does it. The steps can be hidden; View > Guide or Help > Show Guide brings it
  back.
* The tabs in the middle: 3D View, Comparison, Project Overview, Job Log and
  "Active Learning".
* Inspector: with nothing selected it shows "Nothing selected." and a three-step
  card (1 load a structure, 2 choose a model and calculations in Compute Setup,
  3 press Run; the first two are links). Selecting something in the
  explorer shows its details and properties (section 20). Buttons below: Interpret
  Result, Licence Check, Ask AI, Copy Context.
* Compute Setup has a "Training data · level" column, Device / Precision / D3
  dispersion on one row, preset buttons and Yes / Caution / No badges for every
  calculation. "Queue with several models…" queues the same calculations as one
  job for every model you tick; the jobs run one after another with "Queue"
  (for a multi-model comparison).
* D3 dispersion can be added to every model trained on PBE data: MACE-MP,
  SevenNet, ORB, MatterSim, CHGNet and a custom model. All use the same Grimme D3
  (PBE parameters, torch-dftd), so a multi-model comparison runs under equal
  conditions. Models whose training data are not PBE or already hold dispersion
  (ORB d3 and omol, CHGNet r2scan, SevenNet's molecular fidelities) get no D3; the
  reason is written to the job log and to methods.txt.
* All keyboard and mouse shortcuts are in section 6.
* Explanations: rest the mouse for half a second on an icon, a button, a calculation
  or a setting. It says what it does, the unit, the usual range and the key, if any.
* Command palette (Ctrl+K or Ctrl+Shift+P, the magnifier at the right end of the top
  bar): type a few letters of a command, a calculation, a recent project or
  structure and press Enter. English, Turkish and abbreviations are searched
  together: "surface", "slab", "eos", "rdf", "msd". Its place in the menus and its key
  stand beside it. Opened empty, what you used last is on top. A calculation opens
  Compute Setup with that calculation ticked; no job starts. A command that cannot
  run now is pale, with the reason beside it.
* Text size: Ctrl++ larger, Ctrl+- smaller, Ctrl+0 normal (View > Text Size). It
  changes at once in every window and is remembered.
* On closing, or on going to another structure or project: when the 3D view holds
  changes of atoms not saved yet, the program asks. "Yes" writes a new file, "No"
  drops the changes, "Cancel" keeps you where you are. The notebook is saved by
  itself. A job that finishes does not replace a structure you are editing.
* Right-click in the Project Explorer: save the structure as, open its folder, copy
  its path, rename (F2), remove from the list (the file stays), move to the Trash
  folder (Del). That folder is Trash in the project (section 20): nothing is
  deleted, and the program asks first. Running and queued jobs, and files they use,
  are not moved.
* The window opens at its last size and place, or at its first size if that screen
  is gone.
* Drag and drop: structure files and VASP / QE / CASTEP outputs dropped from
  Explorer onto the main window load as structures (the output's final
  structure), text and pictures open in a window, a job folder opens its results.
  In the reference comparison window a file dropped on the reference box becomes
  the reference; files dropped on the Active Learning window go into the pool.
* Model weights: models download their weights the first time they are used;
  meanwhile the top bar shows "Downloading model weights: 34 / 120 MB". Calculation >
  Model Weights (Offline Use) shows which models have their files on disk,
  downloads the selected ones or all that are not ready ahead of time (for
  example before a talk or a lab without internet), and "Do the selected run
  offline?" tries to build the model with the network blocked.
* Error bars: with "Uncertainty" ticked in Compute Setup, two more models of the
  same family (for MACE-MP medium: small and large; SevenNet, ORB, MatterSim and
  CHGNet use their own models) are evaluated at the geometries the main model
  found. Energy per atom, pressure, V0, B, C11/C12/C44, K, G, E, adsorption,
  surface and vacancy energies get "± committee spread" (the "Error bars" tab of
  the results window). This is a lower bound of the real error (the geometry is
  not relaxed again with each model). When the models disagree strongly on a
  structure (force spread > 0.15 eV/Å or energy spread > 25 meV/atom) a warning
  says it may lie outside the training data: check it with DFT or improve the
  model with Active Learning.
* Find a Structure Online (File menu): COD (Crystallography Open Database) offers
  hundreds of thousands of measured crystal structures without an account. Search by
  formula (TiO2), elements (Ba Ti O), a mineral or compound name, or a COD number; the
  list shows the cell, space group, temperature and publication; "Download and load"
  puts the CIF file into the project's Structures folder and opens it. With Materials
  Project as the source you get calculated structures (your own API key). Most AMCSD
  entries are in COD too; the button opens the AMCSD website. Only the search words are
  sent. Measured files can hold partly filled or overlapping sites: the program warns
  when it loads them and before a run, because a calculation treats every site as full.
* Structure and trajectory analysis (Analysis > Structure and Trajectory Analysis;
  "Analyse" in the results window): the loaded structure, the MD trajectory of a job
  or a file of your own (extxyz, cif, traj, XDATCAR...; it can be dropped on the
  window). The program looks at the structure and suggests a ready set: general
  overview, liquid, porous framework with guests, perovskite and oxide, battery
  material, alloy, surface, glass, molecule and reaction, defective crystal. Click the
  box in the list to add or remove an analysis, select its row to see its settings and
  its result; "Save as a set" keeps what you ticked as your own set. The analyses:
  bond lengths, coordination, angles, g(r), hydrogen bonds and their lifetime,
  molecules and reactions, density profile and 3D map (.cube), layers, diffusion (with
  an error bar), vibrational spectrum, residence time, RMSD/RMSF, crystal type (fcc,
  hcp, bcc), short-range order in an alloy, point defects, polyhedral distortion and
  tilting, glass network (Qⁿ). An analysis that does not suit the structure says why
  and the others go on.
  The time between frames is stored in new MD files, taken from the job settings for
  older ones, and typed in the box for files of other programs (D and the frequencies
  depend on it). A vibrational spectrum needs closely spaced frames (4 fs at most for
  O–H). Trust D when the state is "diffuses", α is close to 1 and the error is small.
  Report, CSV, plots and numbers go to Reports/analysis_<date>/.
* Powder XRD (Analysis > Powder XRD): the pattern of the loaded structure or of a
  job's final structure is calculated with pymatgen (Cu, Mo, Co, Cr, Fe, Ag Kα or
  your own wavelength). A measured pattern (.xy, .txt, .dat, .csv or PANalytical
  .xrdml; it can be dropped on the window) is drawn on top and the peaks are
  matched. MLIP cells are often 0.5–2 % too large, so the program first finds
  the cell scale and zero shift and then matches; the line "calculated cell x %
  larger than measured" gives that difference. Unmatched measured peaks may
  point to another phase or an impurity. Report, CSV and plot go to
  Reports/xrd_<date>/.
* Pore analysis (Analysis > Pore Analysis (MOF)): largest cavity diameter (LCD),
  pore-limiting diameter (PLD), channel dimension (1D/2D/3D), void fraction
  (geometric, probe-occupiable, probe centre), blocked pockets, pore volume
  (cm³/g), accessible surface area (m²/g, m²/cm³) and the pore size
  distribution. Pick the probe radius from the list (N₂ 1.86 Å, He 1.30 Å...) or
  type it. If the PLD is smaller than the probe, the probe cannot pass the
  channels and the "accessible" values are zero. The program uses its own grid
  code (nothing extra to install); a few per cent difference from Zeo++ is
  expected. A measured BET area depends on the sample. Report in
  Reports/pores_<date>/.
* Formation energy / energy above hull (calculation step): the structure and all
  references are relaxed with the SAME model, so the energies share one scale.
  Elements are built in (the gas elements H, N, O, F, Cl as half a molecule in a
  box); put the competing compounds (e.g. other oxides) in a folder and choose
  it as the "reference folder". Result: ΔH_f, energy above hull, decomposition
  energy (negative = more stable than the given phases) and the mixture on the
  hull; for two elements a hull plot. Analysis > Competing Phases (Materials
  Project) can fill that folder with your own API key; MP energies are not used
  (they include empirical corrections, MLIP energies do not).
* Crystal Builder (Structure): builds a crystal without a file, like Build Crystal in
  Materials Studio. Type the space group (141, I4_1/amd, Pbnm, P2_1/n; a setting can
  be added as in "I4_1/amd:1"), the cell and the atoms of the asymmetric unit (0.25,
  0,25 or 1/4). Only the cell values that the crystal system leaves free can be typed.
  The structure is built in the 3D view while you type, with the number of atoms,
  formula, density and the space group that spglib finds in the built atoms. The
  setting matters: for anatase, Ti at (0, 0, 0) belongs to origin choice 1, and origin
  choice 2 gives 24 atoms instead of 12; the program says so, and warns about atoms too
  close to each other. An atom typed right beside a special position (0.333 for 1/3)
  is moved onto it. Conventional or primitive cell, supercell; "Paste from clipboard"
  takes atom lines from a table or a CIF file. No partial occupancy: the calculations
  need whole atoms. Save and load writes a new CIF file and never overwrites one.
  Seven examples come with published values.
* Molecule Sketcher (Structure): draws a molecule without a file, like Sketch in Materials
  Studio. A click on an empty place puts an atom; a click on an atom lets the chain
  grow or changes it to the chosen element; dragging from an atom draws a bond; a click
  on a bond makes it single, double, triple. Groups such as COOH and NH2 and rings are
  chosen and then clicked onto an atom, an empty place or (rings) onto a bond that
  becomes the shared edge. Right click: charge, number of hydrogens (for a radical),
  wedge bonds, delete. Keys: C, N, O... element, 1-4 bond, Del deletes, Ctrl+Z undoes.
  Choose a ready molecule from the list (H2BDC, NH2-H2BDC, H3BTC, water, CO2...) or type
  a SMILES. The program adds the hydrogens; the 3D geometry is cleaned with the MMFF94
  force field, and for a flexible molecule several shapes are tried and the one of
  lowest energy is kept. This geometry is a starting point, it does not replace a
  relaxation. For bonds MMFF94 does not know (B, some metals) UFF is used and the window
  says that bond lengths can be off; small molecules such as CO2, N2, CO and H2 come from
  the G2 set. Where the molecule goes: the middle of an empty box (vacuum as you like);
  on a loaded surface (height, rotation; select one, two or three surface atoms in the 3D
  view and press "Above selected atoms"; right-click an atom of the drawing for "This
  atom faces the surface"); the widest void of a loaded crystal. The shortest distance is
  shown, with warnings for contact, little room, a copy in the next cell that is close and
  little vacuum above. Save and load writes a new CIF; the drawing stays until the program
  is closed, also when the window is closed. Charge and spin are not written to a CIF. It
  needs RDKit: if the window says it is missing, run Install.bat again.
* Materials Studio files: .xsd and .car open directly; for an .xsd saved with a space
  group the symmetry operations are applied, so the whole cell is loaded.
* Slab and Defect Builder (Structure): an (hkl) surface of the loaded crystal with
  every termination listed, layers or a minimum thickness, vacuum, in-plane
  repeat, fixed bottom layers. The builder says whether the slab is
  stoichiometric, whether top and bottom are alike and whether it is polar (the
  formal-charge dipole grows with each layer, Tasker III). Miller indices refer
  to the loaded cell. Slabs with a tilted stacking, (111) or anatase (101) for example,
  that were built with 2.3.0 or 2.4.0 have to be built again: their layers were
  stacked wrongly. Point defects: vacancy, substitution, interstitial (in the
  largest void) or antisite, in a supercell of at least 10 Å; the defect and its
  host are saved in the Structures folder.
* Interface Builder (Structure): joins the surfaces of two crystals in a common cell. The
  substrate is the loaded structure, the film is chosen from a file; give (hkl), the layer
  that meets the other side and a minimum thickness for each. "Find matches" lists the
  common cells before anything is built: atoms, area, strain, angle, parallel directions.
  Choose one and press "Build". With a vacuum the result is a thin film on a substrate,
  with 0 a periodic stack (two interfaces). Saving also writes a methods text and, if you
  like, substrate and film alone in the same cell (work of adhesion). Next step: an
  optimisation at fixed cell. Details: Physics & maths tab, 25.
* Fill the Pores with Molecules (Structure): puts water, CO₂, CH₄, N₂, H₂, Ar or a
  molecule from a file into the free space of the loaded structure: a percentage of
  what fits, or a number. It finds out itself how many fit and gives mmol/g and the
  density in the pores. Pockets closed to the outside stay empty. Geometry only: a
  start structure for a relaxation or an MD. For the loading at a pressure run a GCMC
  isotherm, and start that from the empty structure.
* Defect formation energy (calculation step): load and select the defect
  structure; the step finds its host by itself. E_f = E(defect) − E(host) −
  Σ nᵢμᵢ, given at the ends of the region where the host stays stable (rich and
  poor for every element); competing phases can come from a folder, or μ can be
  typed. Neutral defects only: charged defects need DFT.
* Structures of an element (button in Batch Screening): builds sc, bcc, fcc, hcp and
  diamond; run them together with a cell relaxation to see the most stable one (fcc for
  Pt). If they differ by a few meV/atom only, check with DFT.
* Batch Screening (Calculation): queues the structures of a folder (optionally with
  subfolders) with the calculations chosen in the calculation setup, as one job
  or as one job per model. When the job finishes, screening.csv is written in
  its folder: one row per structure, one column per result
  ("eos.bulk_modulus_gpa", "hull.e_above_hull_ev_atom" ...), error bars in the
  "±" columns. In the window, open a finished job, sort by any column and save
  the CSV.

5. MENUS
---------------------------------------------------------------------------------
Menu names follow the program's language; the English names are given here with
what they do and the section that describes them.

File
  New Project / Open Project...     : sets up an empty project folder or opens one
                                      (folder layout in section 20; new: Ctrl+N).
  Recent Projects                   : the last ones; a folder that is gone is not
                                      listed.
  Load Structure (CIF/XYZ/POSCAR)...: a structure file, or the final structure of a
                                      VASP / QE / CASTEP output (Ctrl+O).
  Recent Structures                 : the files loaded last.
  Save                              : saves everything not saved yet (Ctrl+S).
  Save Structure As...              : writes the structure on the screen, with its
                                      edits, under a name you choose (Ctrl+Shift+S).
                                      The extension sets the format: cif, xyz, vasp,
                                      pdb, xsd, cell, gen, json.
  Save Notebook Note                : writes the notebook on the Knowledge tab to
                                      Notes/project_notebook.md.
  Report > Print Report...          : writes the project report (project and
                                      structure, Inspector, knowledge notes,
                                      notebook) to the Reports folder (Ctrl+P).
  Report > format                   : PDF, LaTeX, Markdown or JSON.
  Exit                              : the same as the X of the window: asks about
                                      unsaved changes and a running job, then closes
                                      (Ctrl+Q).
Edit
  Undo, Redo, Cut, Copy, Paste, Delete, Select All: the same as the icons on the top
  bar (section 4); the keys are written beside them.
Structure
  Find a Structure Online (COD)...  : search and CIF download (section 4).
  Crystal Builder... · Molecule Sketcher... · Slab and Defect Builder... ·
  Interface Builder... · Fill the Pores with Molecules...
                                    : section 4.
Calculation
  Compute Setup...                  : sections 4 and 12.
  Run Job / Stop Job...             : F5 / Esc (stopping asks first).
  Batch Screening...                : section 4.
  Kinetic Monte Carlo (NEB barriers)...
                                    : section 14.
  Model Catalogue... · Compatibility Table...
                                    : section 9.
  Model Weights (Offline Use)...    : section 4.
Analysis
  Workflow Results...               : the last workflow's results window (section 14).
  MD / EOS / RDF / MSD Plots...     : the comparison area on the Job Log tab.
  Structure and Trajectory Analysis... · Powder XRD... · Pore Analysis (MOF)... ·
  Competing Phases (Materials Project)...
                                    : section 4.
  Geometry Comparison Report... · Compare Models with a Reference...
                                    : section 14.
Active Learning
  Active Learning Studio            : the Active Learning tab in the middle
                                      (section 7).
  Active Learning in Its Own Window...
                                    : the same program in its own window
                                      (section 22).
  Send Structures to Active Learning...
                                    : adds the loaded structures to the pool of a
                                      new or existing Active Learning project.
  Active Learning Views             : Pool View, Models View, Uncertainty View,
                                      Selection View, DFT View, Fine-tune View,
                                      Report View, Log View (section 7).
  Active Learning Cascade           : section 7.
Tools
  Command Palette...                : finds every command by its name (Ctrl+K,
                                      section 4).
  Simulation & Workspace Settings...: language, CUDA (graphics card)
                                      status, theme and an AI settings button.
  AI Settings...                    : section 8.
  Voice Commands...                 : section 16.
  Claude Desktop Link...            : section 17.
  Copy Context to Clipboard         : copies the Inspector summary and knowledge
                                      notes (to hand to another program or an AI).
  Sync to Obsidian / Markdown       : writes a project summary as a Markdown note to
                                      the Exports folder (or the vault in
                                      OBSIDIAN_VAULT_DIR).
  Physics Laboratories: Physics Campus...
                                    : where the laboratories went (section 23).
View
  Dil / Language                    : Türkçe / English; every window changes at
                                      once, the choice is saved. TR | EN at the right
                                      end of the bottom bar does the same.
  Theme                             : Light, Dark, Same as the System (follows the
                                      light/dark setting of Windows); it is saved.
  Text Size                         : Larger, Smaller, Normal Size (section 4).
  Full Screen                       : the window fills the whole screen; choose it
                                      again to go back (F11).
  Project Explorer, Inspector, Jobs Table, Guide: opens or closes the panel (✓ open).
  Arrange Windows                   : Cascade, Tile Horizontally, Tile Vertically,
                                      Close All (section 7).
  Live View...                      : the atoms of the running job (section 7).
Help
  Workbench help, shortcuts, the documents (Documents), guide, path to a paper,
  updates, reporting a problem, about: section 21.

6. KEYBOARD AND MOUSE SHORTCUTS
---------------------------------------------------------------------------------
Main window
  Ctrl+O        load a structure
  Ctrl+S        save what is not saved yet (the structure edited in 3D as a new
                file, the project note, the project memory)
  Ctrl+Shift+S  save the structure as
  Ctrl+N        new project
  Ctrl+P        print the report
  Ctrl+F        search in the Project Explorer (in the Help window: in the guide)
  Ctrl+Q        exit
  Ctrl++ / Ctrl+- / Ctrl+0   text size: larger / smaller / normal (in every window)
  F5            run the calculation set up
  Esc           stop the running job (asks first, finished steps are kept)
  F1            Help (this guide)
  Ctrl+K        the command palette (Ctrl+Shift+P too, in every window)
  Ctrl+/        the list of shortcuts (Help > Keyboard Shortcuts)
  Ctrl+Z / Ctrl+Y          undo / redo
  Ctrl+X / Ctrl+C / Ctrl+V cut / copy / paste
                (these five in every window, the same as the icons on the top bar;
                section 4)
  Ctrl+Space    hold and speak: a voice command (when on; F8, F9, F10 or F12
                can be chosen instead; section 16)
  These keys also work while the cursor is in a text box.
3D view
  drag                    rotate
  Shift+drag / right-drag pan
  wheel                   zoom in / out
  click an atom           select (two atoms: distance, three: angle)
  double-click empty space clear the selection
  right-click             Projection and half-bond menu (also in the "View" menu)
  While editing: Ctrl+click selects more than three atoms, Ctrl+A all; Del delete,
  Ctrl+X / C / V cut, copy, paste, Ctrl+Z undo, Ctrl+Y redo (section 19)
Copying (in every window)
  right click             Cut, Copy, Paste, Select all; in a table copy the cell, the
                          selected rows or the whole table; Copy on texts and messages
  Ctrl+A / Ctrl+C / Ctrl+V   select all / copy / paste. A table is copied with its headings,
                          separated by tabs, and pastes into Excel as a table
Child windows and tables
  F11                     the front window fills the whole screen; again: its old size (on
                          Windows also the □ button of the title bar)
  Ctrl+W                  close the child window in front (never the main window)
  double-click the header Enlarge / Restore
  click a column header   sort by that column (a second click reverses)
  double-click in the Project Explorer  a job: its results window; a file: opens
                          it in its own window
  right-click, F2, Del in the Project Explorer  menu, rename, move to the Trash folder
Help window
  Enter / F3              next match (with an empty search: next section)
Start screen
  Tab                     move between the cards
  Enter                   open the selected card
Drag and drop
  Files dropped from the file manager: section 4.

7. THE ACTIVE LEARNING TAB AND CHILD WINDOWS
---------------------------------------------------------------------------------
* Active Learning is a tab in the middle of the Workbench (the same window, not a
  separate program). "4 Active Learning" on the top bar and Active Learning > Active
  Learning Studio open this tab;
  structures sent from the Workbench open here too.
* The tab is built when first shown; language and theme come from the Workbench.
  The project cannot be switched while Active Learning is working.
* To work in a separate window: Active Learning > Active Learning in Its Own Window.
* Active Learning > Active Learning Views: the Pool, Models, Uncertainty, Selection, DFT,
  Fine-tune, Report and Log views open in their own windows. They are read-only,
  refresh every few seconds, and "Go to tab" returns to the matching tab.
* Active Learning > Active Learning Cascade opens the tab and the four main views cascaded
  over the Workbench.
* View > Live View... shows the atoms moving while a calculation runs (also the
  "Live view" button under the live log). Every frame is a geometry the calculation
  has really reached: nothing is interpolated or enlarged. Atoms are coloured by
  element, speed (MD only), force or displacement from the start. In Monte Carlo the
  frames are accepted states and their order is not time. For NEB the highest image
  of the path is shown. "trails" draw where an atom has been in the last frames;
  arrows show velocity or force, with their scale written above. The graphs below
  follow the energy and the temperature (the largest force in a relaxation). The
  slider goes back while the calculation runs and "Back to live" returns to the
  newest frame (the last 600 are kept). To play all frames afterwards double-click the
  *_trajectory.extxyz file in the explorer.
* View > Arrange Windows > Cascade, Tile Horizontally, Tile Vertically, Close All
  arrange every open child window of the Workbench (results, settings, views,
  opened files). Windows open in the work area right of the explorer and above the
  Jobs panel; Cascade sizes each window to about 75 % × 80 % of that area. No
  window goes off the screen; the Project Explorer and the 3D view stay in place.
  To make a window fill the area use "Enlarge" in its header (section 20).

8. AI ASSISTANT AND INTERPRET RESULT
---------------------------------------------------------------------------------
* The AI is OFF by default; while it is off nothing is sent anywhere.
* AI Settings: Tools > AI Settings, the Settings window, or the button on the AI
  Assistant tab. Three choices:
    Off (default)
    Claude: the Anthropic API with your own API key. Another model id can be
            typed in the model box.
    Local or institutional server: any OpenAI-compatible server (Ollama, LM Studio
            or your institution's server); address, model name, optional key.
* Before every question the "What will be sent" window shows the whole request:
  address, headers and body (the key hidden). It goes only when you press "Send";
  closing the window sends nothing.
* Context that goes with it: with "Include active project & result context" ticked,
  the project name, the active structure and the Inspector summary are added; local
  folder paths are shortened to <local>/file. Untick it to send only the question.
* The key is kept only on this computer, in ~/.mlip_studio/ai_settings.json
  (readable only by you where the system allows it); it is never written to logs,
  error messages or the preview. "Remove key" deletes it.
* Privacy: if data must not leave your institution, choose "Local or institutional
  server". When the address is not on this computer, the settings window and the
  preview say so. With Claude the question and context go to Anthropic and the
  provider's terms apply.
* Interpret Result (Inspector or AI tab) checks the finished calculations of the
  project (Runs/*/results.json) on this computer, without any AI:
    ✗ failed jobs and their error
    ⚠ an unconverged relaxation; a loose fmax for paper geometry (> 0.01 eV/Å;
      0.005 suggested for soft frameworks such as MOFs); a volume change over 5 %
      in a cell relaxation; a relaxed-volume spread over 2 % across models for the
      same structure; an unusual B' (outside 2–8); NVE energy drift over
      1e-3 eV/atom/ps
    ✗ a non-positive bulk modulus (failed EOS fit)
    ✓ calculations without problems and models that agree
  "Add to Knowledge" writes the result into the notebook. With an AI set up, "Ask
  the AI too..." goes through the same preview window.
* An AI answer is a suggestion; check the numbers that go into a paper against DFT
  or experiment.

9. MODELS
---------------------------------------------------------------------------------
* All 55 pretrained checkpoints of the installed packages: MACE 25, SevenNet 9,
  ORB 15, MatterSim 2, CHGNet 3, with training data, DFT level, force type, licence.
* "Forces: Direct" models (orb-v2, Orb-v3 direct) do not compute forces as the
  energy derivative; elastic, NVE, frequency and NEB runs ask for confirmation.
* Model-specific options: SevenNet fidelity (modal), MACE-MH head, total charge
  and spin multiplicity for MACE-POLAR / MACE-OMOL / Orb-v3 OMol.
* Your own model: "Custom model" > model type and file (.model / .pth), or
  Model catalogue > "Add your own model".
* Model catalogue (Calculation > Model Catalogue): search the 55 models, filter by family,
  licence, force type and system, see a detail card and licence status, choose.
* Compatibility table (Calculation > Compatibility Table): which model group can do which
  calculation, per structure type. Click a header to expand a group into its models;
  click a cell to select that model and calculation.
* ASL-licensed models are for academic, non-commercial use; acceptance is asked
  on first use.

10. AVAILABILITY (Yes / Caution / No)
---------------------------------------------------------------------------------
* The structure type is detected: bulk crystal, slab / 2D layer (vacuum along one
  axis) or molecule. Override it in "Structure type" if needed.
* No: not selectable (e.g. EOS on a molecule or slab, magnetic moments without CHGNet).
* Caution: selectable, confirmed before the run (e.g. in-plane cell relaxation
  for slabs, elastic constants with a direct-force model).
* Click a calculation to see the reason in "Calculation info".

11. WORKFLOW
---------------------------------------------------------------------------------
* Order is set by the program: cell → optimisation → single point → EOS → elastic
  → phonons → thermal expansion → thermal conductivity → adsorption → surface → vacancy → NEB → TS →
  frequencies → IR → NPT → NVT → NVE.
* Automatic steps: cell relaxation before EOS, elastic, phonons, thermal expansion,
  thermal conductivity and NPT; an optimisation before vibrations; NVT for MSD and RDF; a single point when only
  model outputs are selected.
* Chaining: each step uses the output of the previous main-line step (cell,
  optimisation, MD). Adsorption and transition-state structures feed only
  frequencies, IR and the TS search. Chaining can be switched off.
* MSD and RDF use the last MD trajectory; no extra MD run. In the list they are in
  the group "Trajectory analysis", and the MD step's Settings switches them too.
  Monte Carlo, GCMC and the cluster expansion have no time, so there is no MSD from
  them; if you tick it, the program adds an MD.
* Magnetic moments, dipoles and uncertainty are saved with every step.
* Structures: selected structure or all project structures (batch). Steps that do
  not fit a structure are skipped for it and listed in the report.
* Failure policy: "Stop" or "Skip, continue with independent steps".

12. CALCULATIONS: INPUTS AND OUTPUTS
---------------------------------------------------------------------------------
Single point     : -                                 | E, E/atom, fmax, stress, pressure
Optimisation     : optimizer, fmax, steps, fixed atoms| optimised structure (CIF/XYZ/POSCAR), convergence
Cell relaxation  : + pressure (GPa)                  | relaxed cell, volume change, space group
EOS              : EOS type, strain, points, shape   | V0, E0, B, B', E(V) curve
Elastic          : strain, points, ion relaxation    | Cij along the crystal axes, K/G (Voigt-Reuss-Hill),
                                                     | E, ν, Born stability, sound velocities,
                                                     | Debye temperature, approximate hardness;
                                                     | slabs: C11, C22, C12, C66 (N/m), 2D Young's modulus
MD NVE/NVT/NPT   : T, steps, time step, supercell,   | T, Epot, volume, density, pressure, energy drift,
                   thermostat / barostat             | trajectory (extxyz), last frame
MSD              : fit window, molecules to follow   | MSD(t), D (cm²/s), per element and molecule
RDF              : rmax, bins, pairs                 | g(r), partial g(r)
Frequencies / ZPE: atoms, displacement, T            | frequencies, imaginary modes, ZPE, U/S/F (harmonic)
Phonons          : supercell, displacement, q-mesh   | band structure, DOS, lowest frequency, F/S/Cv(T)
Thermal expansion: volume range, number of volumes,  | V(T), α(T) (volume and per axis), C_p, B_T, B_S, γ,
  (QHA)            supercell, temperatures           | G(T), the cell at a chosen temperature (CIF)
Thermal conduct. : supercell, q-mesh, solution,      | κ tensor (T), convergence with mesh and cutoff, mean
  (BTE)            isotopes, grain, BORN file, time  | free paths, share by frequency, phonon lifetimes
IR               : atoms, displacement, width        | IR intensities and spectrum (MACE-POLAR)
NEB / CI-NEB     : both ends, TS guess, images,      | energy profile, forward/backward barrier, ΔE,
                   interpolation, k, optimizer       | TS structure, imaginary-mode check at the TS
TS search (dimer): TS guess, fmax                    | TS structure, curvature, imaginary-mode check
Adsorption       : adsorbate, height, site types,    | E_ads per site, most stable site, reference
                   reference; for bulk hkl, layers   |
Surface energy   : bulk: hkl/layers/vacuum;          | γ (J/m²)
                   slab: bulk reference file         |
Vacancy          : atom number, supercell, μ         | E_f, μ used
Monte Carlo      : method (hybrid MC, Metropolis),   | acceptance, effective samples, convergence
 (experimental)    T, steps, independent chains,     | R-hat, energy trace, mean energy with error
                   fixed atoms, fixed volume or      | bar, heat capacity, g(r); mean volume and
                   pressure, water and swap moves,   | cell at fixed pressure; E and heat capacity
                   parallel tempering, second model, | per temperature with tempering,
                   g(r)                              | mc_trajectory.extxyz
 search            simulated annealing or basin      | structures found in order of energy, in how
                   hopping; search steps             | many runs, mc_lowest, mc_minima.extxyz
Cluster expansion: substitutions (e.g. Cu: Cu, Au or | CV error, ECI table, parity plot; per
 + MC (icet,        O: O, X), cutoffs, number of      | temperature E, heat capacity, short-range
 optional)          training structures, ensemble,    | order (canonical) or composition (semi-
                   composition or Δμ, temperatures   | grand canonical), model.ce, lowest-T cell
GCMC             : 1-4 gases (water, CO₂, CH₄, N₂,   | loading and isosteric heat of each gas, the
 (experimental)    H₂, Ar or a file) and their shares| selectivity in a mixture; isotherm (mmol/g;
                   T, pressure list (kPa, with ';'), | CSV, PNG, SVG), acceptance rates, density
                   shortest distance, check model    | map (.cube), gcmc_frames.extxyz, flagged frames
 gas mixture       set "Number of gases" to 2-4 and enter the share (mol %) of all but the last gas;
                   the last one is the rest, and the pressure entered is the total. Selectivity
                   S = (x₁/x₂)/(y₁/y₂): x adsorbed, y gas-phase share. A gas that is never adsorbed
                   during production gives a bound ("> 120"), not a value. The isosteric heat is
                   given for each gas (from the joint fluctuations of energy and counts, with the
                   energies of the isolated molecules taken out).
 real gas          Peng-Robinson uses van der Waals mixing rules; k_ij is 0 unless given, and the
                   result says so. The heat is then counted from the enthalpy of the real gas. With
                   the ideal gas and with an entered fugacity the gas phase is taken as ideal.
 on its own        The attraction of two molecules is checked before every run; you hear of it only
                   when something is wrong. The insertion region is asked for surfaces only, "water
                   in the structure" only when there is some.

13. INPUT SCREENS
---------------------------------------------------------------------------------
* Every calculation has its own screen: numbered sections on the left, a summary
  (number of calculations, atoms, duration) and notes on the right; some show a preview.
* NEB: the initial structure (initial state) on top, the final one below. The
  initial row is filled in: the loaded structure or the result of the step before;
  "Browse..." takes another file. The two ends are compared (atom count, order,
  cell, largest displacements), with a top-view arrow.
* Fixed atoms (relaxation, NEB, TS, adsorption, Monte Carlo): "Show / choose in
  3D..." marks the fixed atoms with a cross; a click on an atom fixes or frees it,
  its whole layer or all atoms of the element. What to fix when: usually nothing in
  a crystal or a single molecule; in a slab the bottom layers (they stand for the
  inside of the crystal), with the top layers and the molecule free; for NEB the
  same atoms at both ends, while those that move and their neighbours stay free. If
  a fixed atom sits in different places at the two ends, the program asks before
  the run.
* Adsorption: "Find sites" lists the top / bridge / hollow sites; choose which to
  try one by one. The reference formula is shown.
* Phonons: automatic supercell, number of atoms and displacements, band path from
  the lattice.
* Thermal expansion (QHA): phonons at several volumes; the screen shows the total number
  of displaced calculations. The upper volume limit must enclose the volume at the highest
  temperature; if it does not, the result says above which temperature it cannot be trusted.
  In a crystal that is not cubic a, b and c expand separately. Method, checks and limits:
  Physics & maths tab, 23.
* Thermal conductivity (BTE): one of the longest calculations of the program. The screen
  shows how many supercells it needs; at the start of the run the first cells are timed and
  the total goes to the log, and if the "Time limit" would be passed the job stops at once.
  An interrupted job goes on where it stopped. In the results look at "Convergence" first: κ
  must have settled with the q-mesh and the supercell. It needs the package phono3py: in
  environments installed before 2.5.0 run Install.bat once more (about 6 MB per model).
  Method, checks and limits: Physics & maths tab, 24.
* MD: ensemble (NVE / NVT / NPT), total time (ps), frames, MSD / RDF settings.
* Diffusion (MSD): the program recognises molecules and the framework from the bonds
  (CO2 in a MOF, for example). For each kind of molecule it gives the MSD of the
  centre of mass and D; the molecule turning about itself does not enter D.
  Displacements are relative to the centre of mass of the framework if there is one,
  otherwise to that of the whole system; with fixed atoms nothing is subtracted. The
  results say which was used and how far it drifted. Thermostat: with an MSD the NVT
  comes with Bussi (CSVR), because Langevin and Andersen make D too small; one you
  chose yourself is kept, with a warning. The breathing cell of an NPT run mixes into
  the MSD: run NVT or NVE at the mean volume. D needs a much longer run than an RDF;
  the settings screen shows the smallest D that the run can see.
* RDF pairs: "Mg-O; O-O", or the atom of a molecule: "Mg-O(H2O)" for the oxygen of
  water only, "O(framework)-O(CO2)" for the oxygens of the framework and of CO2.
* Elastic: number of calculations and strain levels; 2D note for slabs.

14. RESULTS
---------------------------------------------------------------------------------
* Every step writes to its own folder (Runs/JOB_WF_xxx/...); summary.md and
  results.json are in the job folder.
* The results window lists structures and steps on the left and the selected
  step's page on the right. Each calculation type has its own layout: key numbers
  on top, plots and tables below (e.g. NEB energy profile and image table; phonon
  bands + DOS and thermal properties; Cij table and VRH moduli; site table; MD
  temperature / energy / volume, MSD, RDF).
* "Engineering summary" tab of the elastic constants: sound velocities, Debye temperature,
  approximate hardness. "Get the values" writes the Materials Project's values for the same
  crystal beside them (with your own API key; formulas and limits are in the technical part of Help).
* "Model-specific outputs" tab: magnetic moments, dipole / charges, uncertainty.
* Buttons: load the structure into the 3D view, save tables as CSV, save the plot
  as PNG / SVG / PDF, open the step folder. Reopen from Analysis > Workflow Results.
  Three or more warnings fold to two lines; "Show all" opens them. A page that does
  not fit scrolls with the mouse wheel.
* "Add to paper package": writes the result's plots (PNG 300 dpi, SVG), tables (CSV)
  and settings into the paper package of an Active Learning project you choose.
* "Send MD frames to Active Learning": adds MD or Monte Carlo frames to the Active
  Learning pool as candidates (the 300-atom limit applies there).
* Analysis > Geometry Comparison Report: compares a reference structure (e.g. a VASP
  CONTCAR, OUTCAR or vasprun.xml) with the MLIP result: cell, RMSD and the lengths
  of the same bonds. The report is saved as Markdown and CSV.
* Analysis > Compare Models with a Reference: compares one reference (VASP: POSCAR,
  CONTCAR, OUTCAR, vasprun.xml; Quantum ESPRESSO: pw.x output .out/.pwo or XML;
  or any structure file) with the final structures of the project's finished
  jobs in one report. Multi-frame files give their last structure (the end of a
  vc-relax). The window lists the jobs and unticks those whose atom count
  differs from the reference; "Add files" adds other structure files. One click
  writes Markdown (summary, bond and cell tables), CSV (one row per model) and a
  plot (ΔV and RMSD) into Reports/reference_compare_<date>/. If the atom order
  differs, atoms are paired by position and the report says so. The last
  reference is remembered.
* Calculation > Kinetic Monte Carlo (NEB barriers): type the hops (from and to site, Ea,
  nu, displacement) or take them from the NEB steps in a Workbench run's
  results.json. Gives the diffusion coefficient D per temperature (with an error
  bar), the time fraction per site and the Arrhenius line; CSV, plot and report
  are saved. Dilute limit (one tracer); nu is not computed, 10 THz by default.

15. LANGUAGE AND THEME
---------------------------------------------------------------------------------
View > Dil / Language: Türkçe / English. View > Theme: Light / Dark / Same as the
System. The theme can also be chosen in Tools > Simulation & Workspace Settings and
under "Settings" on the start screen. Both are saved and shared by every window (Workbench, Active Learning).

16. VOICE COMMANDS (OPTIONAL)
---------------------------------------------------------------------------------
* Tools > Voice Commands: the recogniser is Off, Vosk (quick, small; ~40 MB per
  language) or Whisper (more accurate, larger; tiny ~75 MB, base ~145 MB, small
  ~485 MB). The language is the interface language (Turkish or English).
* Models do not come with the installer: "Download model" downloads the chosen
  one once (with progress; "Cancel" leaves no half file), then it works without
  the internet. Speech is recognised on this computer; no audio is sent out.
* Use: hold Ctrl+Space and say the command, or click "Listen" on the top bar
  (it stops by itself when you fall silent, or at once with a second click). The
  hold-to-talk key is chosen in the same window: Ctrl+Space, F8, F9, F10 or F12.
  On laptops the F keys are often volume, brightness or Windows keys (F9 can open
  the Start menu); then keep Ctrl+Space.
* What was heard and done shows on the status line; when no command is
  recognised, the words heard are shown. The command list is in the same window
  (saying "command list" opens it); for example "run", "stop job", "cascade",
  "fit", "image atoms", "dark theme", "close" (closes the child window in front).
* For free sentences that are not in the command list, see the AI option in
  section 17.
* Stopping a job and closing all windows ask first. "Try" shows what was heard and
  every message (no sound, microphone blocked ...) and does nothing.
* When no sound at all comes from the microphone the status line says so: on
  Windows check Privacy > Microphone (let desktop apps use it), mute, and the
  device in Sound > Input. For a detailed check see the console command in the
  FAQ.
* The packages (vosk, sounddevice, faster-whisper) are installed into the
  interface environment by Install.bat. On Linux the microphone also needs
  libportaudio2.
* The microphone is Windows' default recording device (Sound settings > Input).
  If nothing is heard, check the microphone and its permission there first.
* The version from the setup wizard (setup .exe) has no voice commands; an install
  from source (Install.bat) has them. The window says which case applies.
* Licences: Vosk and its models Apache-2.0, faster-whisper and the Whisper models
  MIT (details on the Licences tab).

17. CLAUDE DESKTOP AND COMMANDS THROUGH AI
---------------------------------------------------------------------------------
There are two ways; both are optional and off by default.

Free-form voice commands (through AI)
* When "Ask the AI about speech that is no fixed command" is ticked in Tools >
  Voice Commands, a sentence that is not in the command list (e.g. "set up a
  cell relaxation and EOS with MACE, then start it") goes to the provider chosen
  in Tools > AI Settings: Claude with your own key, or a local / institutional
  server.
* Only the spoken sentence and the program's command, model and calculation
  names are sent; no structure, file or result.
* The suggestion (at most 5 steps: choose the model, choose the calculations,
  commands) is shown in a window; nothing is done before you say "Yes". Steps
  that start or stop a job are pointed out. Whisper writes long sentences down
  better.

Claude desktop link (Tools > Claude Desktop Link)
* The Claude desktop app uses the program for you: it loads structures,
  chooses the model and calculations, starts jobs, and reads and interprets the
  job list and results. For example: "relax MIL-125 with four models, then
  compare the cells".
* Setup (once): in the window tick "Switch the link on" and press "Copy the
  text". In Claude desktop open Settings > Developer > Edit Config
  (claude_desktop_config.json); if the file is empty paste the text as it is,
  if it already has "mcpServers" add only the "mlip-workbench" part inside it.
  Quit and reopen Claude desktop. The text points at the interface
  environment's python.exe and at mlip_mcp.py in the program folder.
* Use: with the program open and the link on, tell Claude what you want. What
  Claude can use: status, the model and calculation lists, loading a structure,
  setting up a calculation, starting it, queueing, running the queue, stopping a
  job, the job list and results, reading text files in the project folder, all
  the voice commands.
* Confirmation: starting a calculation, running the queue, stopping a job and
  closing all windows are asked in this program; with "No" nothing is done.
* Safety: the link opens on this computer only (127.0.0.1) and every request
  carries a random token (claude_link_port.json in the settings folder).
  Reading files is limited to the project folder and to text files. With the
  link off the program listens to nothing; when the program closes, so does the
  link.
* Internet: Claude desktop works with Anthropic's servers; the results Claude
  reads go there. Where data must stay in-house keep the link off; the Vosk /
  Whisper fixed commands and a local model work without the internet.
* The version from the setup wizard (setup .exe) has no such link; an install
  from source (Install.bat) has it.

18. 3D VIEW
---------------------------------------------------------------------------------
* Ball and stick: atoms are shaded spheres (Jmol colours, size from the covalent
  radius), bonds are two-tone (each half in its own atom's colour). Atoms further
  away are drawn slightly paler, which shows depth.
* In a crystal the atoms on the cell's faces, edges and corners are shown on every
  side. In oxides metal–metal contacts (e.g. Ti–Ti at 3 Å in TiO2) are not drawn
  as bonds.
* What is drawn is chosen in the "View" menu on the top row, and the choice is kept.
  Around the cell: "Cell only" (the atoms in the cell with their copies on the
  faces, edges and corners; cells up to 50 atoms open like this), "With the faded
  neighbours outside" (the neighbours at the end of bonds leaving the cell; large
  cells open like this), "Only the atoms of the file"; "Bonds leaving the cell as
  half bonds" in the same place draws those bonds as half bonds with the cell only.
* Mouse: drag rotates; Shift+drag or right-drag pans; the wheel zooms. A right
  click without dragging opens the Projection menu (Orthographic by default;
  Perspective gives a sense of depth).
* Measuring: click an atom to select it (its name and number are shown); with two
  atoms the distance (d = … Å), with three the angle at the middle atom (∠ = …°).
  A double click on empty space clears the selection.
* Top row: the "Show" menu, the fit icon (the structure is centred to fill the view
  and the zoom is reset), the icon that turns it by 30°, the 3D / XY / XZ / YZ preset
  views, "Repeat" (shows the supercell a × b × c for display only; the structure is
  unchanged; at most 4000 atoms are drawn), the picture icon: PNG (three times the
  window size, 300 dpi, without help texts and the view cube, for a paper) or
  PostScript, and "Edit Atoms". On a wide screen this row is beside the tabs.
* The ticks in the 3D view's "Show" menu: Axes (x red, y green, z blue), Cell box,
  Selected atoms, Distance, Angle, View cube, Name and view angles. Below them:
  Around the cell, atom labels, Bond length limit (bonds are drawn up to this many
  times the sum of the covalent radii) and Projection.
* The view cube (top right) shows the current direction; a click on one of its
  faces looks along that axis.
* In a narrow window the buttons are not cut off but move to a new line; the title
  and hint lines in the view wrap. The background follows the theme (light / dark).
  A cell of ~500 atoms still rotates smoothly.

19. EDITING THE STRUCTURE BY HAND
---------------------------------------------------------------------------------
* "Edit Atoms" in the 3D view opens the edit bar. Click atoms to select them, then:
    Delete             : removes the selected atoms (the Del key does the same).
    Change Element     : turns the selected atoms into the element in the
                         "Element" box (e.g. a Zr dopant for Ti, N for O).
    Add Atom           : with one atom selected the new atom goes next to it at
                         bond length (sum of covalent radii), away from its
                         neighbours; with two selected, exactly halfway between them.
    Add Water          : a water molecule (O–H 0.957 Å, H–O–H 104.5°) 2.6 Å from the
                         selected atom, away from its neighbours.
    Undo / Redo        : Ctrl+Z / Ctrl+Y.
* Cutting and pasting atoms: select them (Ctrl+click for more than three, Ctrl+A for
  all), press Ctrl+X or Ctrl+C, then Ctrl+V; the icons on the top bar do the same.
  The pasted piece
    - goes beside the atom you selected after copying, at bond length; the atom
      of the piece that you selected first makes the bond,
    - returns to its old place when you selected none and that place is free,
    - otherwise goes to the nearest place where it is bonded to nothing.
  Every cut and every paste is one step to undo. Copied atoms can be pasted into
  another structure too.
* In a crystal the cell and periodicity are kept; new positions are wrapped into
  the cell. Clicking an image on the cell edge selects that atom itself.
* When an atom comes too close to another (closer than 0.6 × the sum of covalent
  radii) the status line shows "⚠ Too close" with the distance.
* "Save as New Structure..." writes the result into the project's Structures folder
  as <name>_edit1.cif (then _edit2 ...) and makes it the active structure. The
  original file is never overwritten; loading another structure without saving
  drops the edits.
* Relax an edited structure before calculating with it (Compute Setup >
  optimisation).

20. PROJECT FOLDERS AND FILES
---------------------------------------------------------------------------------
A project folder contains: Structures, Jobs (job records), Runs (output of every
calculation: summary.md, results.json, structure and trajectory files), Results,
Reports (PDF / TeX / Markdown), Models, Notes (notebook), Exports, Trash (what you
threw away in the explorer; move a file back to its folder to restore it), project.json,
project_memory.json and workbench_memory.json. Language and settings are in
~/.mlip_studio/settings.json, licence acceptances in accepted_licenses.json, AI
settings in ai_settings.json, the guide's open/closed choice in guide_settings.json.
By default the program starts with an empty project; sample data is shown only
with MLIP_DEMO_DATA=1.

Job folders, properties and the jobs table
* In the Project Explorer every job under "Jobs" is shown with its own folder,
  for example "001 MACE-MP-0b3 medium · Geometry optimisation (+1)". The icon
  shows the status: tick (green) completed, exclamation mark completed with a failed
  step, cross failed, triangle running, list queued, square stopped, two bars
  interrupted. Structures and Jobs come first; Models is
  folded, Results and Reports appear only when they have something in them.
  Clicking a job shows its results (each step's key numbers) and below them its
  settings in the Inspector on the right.
  Opening the node lists the files in Runs/<job>: step folders, input and result
  structures, logs and tables, plots. Job folders from earlier sessions appear
  here too.
* Every job folder holds job_spec.json (the job's settings) and job.log (its log);
  the step folders keep the curves as CSV + PNG: convergence (relaxation),
  eos_curve, md_series, msd, rdf. Double-clicking a job, or its results.json,
  opens the job's results window.
* Double-clicking a file opens it in its own child window: text files (log, md,
  json, csv) in a read-only text window, plots (png) in a picture window,
  structures (cif, xyz, POSCAR...) in a 3D window. Markdown files (summary.md)
  open formatted: headings, bullets, bold and lined-up tables. CSV files open as a
  table; a click on a column heading sorts by it (numbers as numbers), a second
  click reverses. A trajectory with several frames (xyz, extxyz, traj) has a
  slider and buttons for previous, next and play; the view keeps its angle and
  zoom between frames. The Jobs panel shows the results folder inside the project
  (Runs/JOB); the full path is in the Inspector. They cascade with the other child
  windows, and View > Arrange Windows arranges them as well. "Open folder" shows
  the file's folder in the file manager.
* Child windows (job files, results) open in the work area right of the Project
  Explorer and above the Jobs panel, so the explorer and the jobs stay
  in view. "Enlarge" on a window's header (or a double-click on the header)
  makes it fill that area, for instance to look at a structure's atoms; "Restore"
  puts it back. The report format (PDF, LaTeX, Markdown, JSON) is in File >
  Report, settings in Tools.
* The Inspector lists the properties of the selected node. Job: model,
  calculations, device, D3, fmax, duration, final energy, start, folder.
  Structure: formula, atoms, cell, angles, volume, density. File: kind, size,
  date. The "Filter" box keeps only the lines with that word; selected text is
  copied with Ctrl+C.
* The arrow in the Job Monitor opens and closes the jobs table at the
  bottom; your choice is remembered. Columns:
  Description, Job id, Model, Status, Progress, Start time, Results folder.
  Double-click shows the job's files in the explorer. Right-click menu: Show its
  files, Open folder, Stop (stops the running job; takes a queued job out of the
  queue; asks first), Run again (adds a new job with the same settings to the
  queue; run it with Queue).

Resuming jobs that stopped halfway
* Queued and running jobs are kept in the project (Jobs/queue_state.json). If
  the program is closed or crashes, a window lists them at the next start:
  "Resume now", "Keep in the queue" (run them later with Queue) or "Drop
  them".
* A resumed job runs under the same job id and folder. Finished steps are kept,
  not calculated again. An interrupted geometry or cell relaxation goes on from
  its last saved step (saved every 5 steps or 30 seconds); other steps (MD,
  phonons, EOS, NEB...) start again from their beginning.
* Closing the window while a calculation runs asks first; if you close it, the
  calculation stops and can be resumed later. A stopped or failed job that left
  a resume point shows right-click > "Resume where it stopped" in the Jobs panel.
* The resume point is in Runs/<job>/_resume and is removed when the job finishes.

Methods text (methods.txt)
* When a job finishes, methods.txt is written into its folder. It starts with an
  English methods paragraph, ready to paste into a paper, with numbered
  references; below it are the details: model name and family, package versions
  in the model environment, the model weight file that was read and its SHA-256
  hash, D3 (also when it was asked for but the model did not add it), device
  and precision, every step's settings and its time.
* References come only from checked lists (model, ASE, D3, the program). Read
  the paragraph and adjust it to your own study.
* For older jobs, right-click > "Methods text (methods.txt)" in the Jobs panel
  writes the text again from the results and opens it (versions and weight
  files stay empty if that job did not record them).

21. HELP, UPDATES AND REPORTING PROBLEMS
---------------------------------------------------------------------------------
* Help menu: Show Guide, Path to a Paper, Workbench Help (F1, this guide),
  Keyboard Shortcuts (Ctrl+/), Physics & Mathematics Background, Installation
  Guide, FAQ / Troubleshooting, Licences, Check for Updates, Report a Problem and
  About MLIP Workbench.
* The Help window: a search box at the top (matches in yellow; Enter or F3 goes
  to the next one, with an empty box "Next" jumps to the next section), a
  "Section" list (jumps to the chosen section) and "Dil / Language" (to read the
  guide in the other language; it does not change the program's language). Tabs:
  User guide, Physics & maths, Installation, FAQ / Troubleshooting, Licences,
  About & updates.
* Path to a Paper: the suggested steps from a structure to a publication and the
  window each is done in: relax with a few models and compare the cell with
  experiment / DFT, a short MD, if needed send MD frames to Active Learning, one
  or two Active Learning rounds and fine-tuning, use the new model in the
  Workbench, the paper calculations and a few DFT checks, Active Learning's paper
  package.
* Check for Updates asks GitHub for the newest version; if there is one, a
  download / release-page button appears. Nothing is downloaded automatically.
  The start-up check is switched on with the box on the About tab (off by default).
* Report a Problem prepares a report with the version, the operating system and
  the last lines of the error log; you can read and edit it, copy it, save it or
  put it into GitHub's issue form. Nothing is sent by itself.
* When reporting a problem attach the output of "Copy system info" on the About tab
  and the install_log.txt file.
* For scientific work use the "Copy citation" button.

22. MLIP ACTIVE LEARNING STUDIO
---------------------------------------------------------------------------------
Chooses which structures to compute with DFT so the potential improves with as few
DFT calculations as possible. In the Workbench it opens in the "Active Learning"
tab in the middle (section 7); for a separate window use Active Learning >
Active Learning in Its Own Window or the "Improve a model with DFT" card on the
start screen.
* Flow: pool -> committee uncertainty -> selection (with a reason per row) -> DFT
  inputs -> DFT calculation -> load the outputs -> fine-tuning -> next round.
* One DFT code per project: CASTEP ("Do it" runs the installed CASTEP, or the
  .castep output from Materials Studio is read), VASP (writes inputs, reads
  vasprun.xml / OUTCAR), DMol³ (experimental; writes inputs, reads .outmol) or
  Quantum ESPRESSO (writes inputs with the SSSP pseudopotentials, reads .pwo).
  For a supercomputer an "HPC package" is prepared.
* The pool takes structures of at most 300 atoms by default; the Workbench has no limit.
* First time? "Try the example (no CASTEP)" runs the whole loop in a few minutes.
  See the "Help" button in that program for details.
* Fine-tuning is for MACE and SevenNet-0 and lives only in the Active Learning program.

23. PHYSICS LABORATORIES: PHYSICS CAMPUS
---------------------------------------------------------------------------------
From 2.4.0 the Particle Lab and the Optics & Laser Lab are no longer in this
program; they go on as a separate, free program: Physics Campus
(github.com/atis1672/physics-campus, MIT licence). Every page is there, with
guided experiments, experiment files, a catalogue, reports and event reading
besides. The Windows installer is on its release page; it needs neither Python
nor administrator rights. "Physics Laboratories: Physics Campus..." in the Tools
menu and the line on the start screen open this page. Workbench projects are not
affected; pictures, animations and CSV files saved from the laboratories stay as
they are.

24. NOTE
---------------------------------------------------------------------------------
What an MLIP cannot give: an MLIP gives energies, forces and stresses only; it has
no electrons. So band structures, the density of states (DOS), band gaps, charged
defects and defect transition levels, Fermi-level dependence, optical and excited
states, charge distributions, work functions and electronic properties such as
NMR or XPS do not come out of this program. Use the DFT package for them (Active
Learning → DFT: CASTEP, VASP, Quantum ESPRESSO, DMol³ inputs; the HPC package for
large cells). For chemistry, pressures or bond breaking outside the training data,
look at the error bars and the "may lie outside the training data" warning, and
check with DFT.
MLIP results, especially reaction barriers and adsorption energies, should be
validated with DFT. The thermal conductivity is the part of the lattice only; the
electrons of a metal are not in it. Fine-tuning is
not in this workbench but in the Active Learning program.
The software is provided "as is"; see the Licences tab for details.
""",
}


_TOC_TITLE = {"tr": "İÇİNDEKİLER", "en": "CONTENTS"}
_TOC_HINT = {"tr": "(Yardım penceresinde üstteki \"Bölüm\" listesinden bir bölüme atlanır.)",
             "en": "(In the Help window the \"Section\" list at the top jumps to a section.)"}


def section_titles(text: str) -> list[str]:
    """The numbered section headings of a manual text ("1. AMAÇ", ...), in order."""
    import re

    return [m.group(1) for m in re.finditer(r"^(\d+\. \S.*)\n-{20,}$", text, flags=re.M)]


def _with_toc(text: str, lang: str) -> str:
    """A contents list after the title block, built from the headings so it never falls behind the sections."""
    heads = section_titles(text)
    if not heads:
        return text
    rows = [f"  {h[:h.index('.')]:>2}. {h[h.index('.') + 2:]}" for h in heads]
    block = f"{_TOC_TITLE[lang]}\n{'-' * 81}\n" + "\n".join(rows) + f"\n{_TOC_HINT[lang]}\n\n"
    first = text.index(heads[0] + "\n")
    return text[:first] + block + text[first:]


def _with_version(text: str) -> str:
    """The title line shows the running version (core/version.py), so the manual never names an old release."""
    try:
        from core.version import __version__
    except Exception:  # pragma: no cover - the manual must open even without the package metadata
        return text.replace(" (v__VERSION__)", "")
    return text.replace("__VERSION__", __version__)


MANUAL = {lang: _with_toc(_with_version(text), lang) for lang, text in MANUAL.items()}
