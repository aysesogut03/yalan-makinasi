# Yalan Makinesi: Yazılım Mimarisi

Bu belge yazılımın hangi katmanlardan oluştuğunu, her katmanı kimin yaptığını ve katmanların birbirine ne verdiğini anlatır. Projenin amacı, donanımı ve test yöntemi için *Yalan Makinesi Proje Planı*'na, parçalar için *Yalan Makinesi Sensör Listesi*'ne bakın.

- Durum: taslak, ekip onayı bekliyor
- Hazırlayan: C grubu, veri hattı
- Son güncelleme: 22 Ekim 2026

## 1. Ekip

| Grup | Kişi | Görev |
|---|---|---|
| Elektrik | 2 | Sensör devreleri, kablolama, güç beslemesi, kutu |
| A | 2 | Sinyal işleme ve arayüz |
| B | 1 | Test akışı ve puanlama, veri tabanı |
| C | 2 | Veri hattı ve görüntü işleme |

## 2. Katmanlar

```
┌──────────────────────── 7. Arayüz ─────────────────────────┐  gösterir, testi yönetir
├──────────────── 5. Test akışı ve puanlama ─────────────────┤  karar verir
├───── 4. Sinyal işleme ─────┬──── 3. Görüntü işleme ────────┤  anlamlı değer çıkarır
├───── 2. Veri hattı ────────┤                               │  veriyi alır, çevirir
├───── 1. ESP32 ve sensörler ┴──── Kamera ───────────────────┤  ölçer
└────────────────────────────────────────────────────────────┘
  6. Veri tabanı: yan katman, herkesin ürettiğini kaydeder
  sozlesme/: bütün katmanların bağlandığı ortak kayıt tipleri ve kurallar
```

| # | Katman | Sorumlu | Ne yapar |
|---|---|---|---|
| 1 | ESP32 ve sensörler | Elektrik + veri hattı | Sensörleri okur, ölçümleri satır satır bilgisayara gönderir |
| 2 | Veri hattı | C | ESP32 satırlarını, diğer katmanların kullanacağı zaman damgalı kayıtlara çevirir |
| 3 | Görüntü işleme | C | Kameradan göz kırpma, bakış, baş hareketi ve mimik değerlerini çıkarır |
| 4 | Sinyal işleme | A | Ham kayıtlardan terleme tepkisi ve nabız hesaplar (solunum ölçülmez) |
| 5 | Test akışı ve puanlama | B | Kalibrasyonu ve kart testini yürütür, tepkileri karşılaştırır, tahmini üretir |
| 6 | Veri tabanı | B | Her testi kaydeder, önceki testleri geri verir |
| 7 | Arayüz | A | Canlı grafikler, test yönetimi, "soru soruldu" işareti, sonuç ekranı |

**Katman kişi değil, sorumluluktur.** B iki katmana (5 ve 6), A da iki katmana (4 ve 7) bakar. Yine de her katmanın kodu ayrı durur: puanlama değişince veri tabanı kodu bozulmamalıdır.

### Test akışı ve puanlama (5. katman) ne yapar?

Testi yöneten ve "kişi hangi kartı seçti" kararını veren katmandır; projenin beyni. Üç işi vardır:

1. **Testi yönetir.** Başta kişinin sakin haldeki normal değerlerini kaydeder (kalibrasyon). Sonra kart testini yürütür: kartları karışık sırayla sorar, her birini en az 3 kez tekrarlar, sorular arasında 20–25 saniye bekler (Proje Planı, 5. bölüm).
2. **Puanlar.** Her sorudan sonraki birkaç saniyede değerlerin kişinin normalinden ne kadar saptığını hesaplar ve sinyalleri (terleme, nabız, görüntü işleme) tek bir puanda birleştirir.
3. **Sonucu üretir.** Her kartın tekrarlarının ortalamasını alır ve en yüksek puanlı kartı tahmin olarak verir. Kişinin gerçekte seçtiği kart da kaydedilir; böylece cihazın isabet oranı ölçülür.

Ham sinyalle uğraşmaz: tepkiyi hesaplamak sinyal işlemenin işidir, puanlama yalnızca karşılaştırır ve karar verir. Sorudan sonraki birkaç saniyeye doğru bakabilmesi için soru anı ile ölçümlerin aynı saatte olması gerekir (4. bölüm, ortak saat). Kimden ne aldığı ve kime ne verdiği 3. bölümde.

## 3. Kim kimden ne alır, kime ne verir

| Katman | Alır | Verir |
|---|---|---|
| 1. ESP32 ve sensörler | Veri hattından: küçük ekran komutları | Veri hattına: protokol satırları |
| 2. Veri hattı | ESP32'den: protokol satırları. Puanlamadan: ekranda gösterilecek sonuç | Sinyal işlemeye ve veri tabanına: ölçüm, atım ve olay kayıtları. ESP32'ye: ekran komutları |
| 3. Görüntü işleme | Kameradan: görüntü | Puanlamaya ve veri tabanına (istenirse arayüze): zaman damgalı yüz değerleri |
| 4. Sinyal işleme | Veri hattından: ham kayıtlar | Puanlamaya, arayüze ve veri tabanına: işlenmiş değerler |
| 5. Test akışı ve puanlama | Sinyal işlemeden ve görüntü işlemeden: değerler. Arayüzden: soru zamanları, test komutları. Veri tabanından: önceki testler | Arayüze ve veri hattına: sonuç. Veri tabanına: test bilgileri ve sonuç |
| 6. Veri tabanı | Herkesten | Puanlamaya: önceki testler |
| 7. Arayüz | Sinyal işlemeden ve puanlamadan: değerler, sonuç | Puanlamaya: soru zamanları, test komutları |

```
Sensörler ─► ESP32 ─(USB)─► Veri hattı ─┬─► Sinyal işleme ─┬─► Arayüz: canlı grafik
                                        │                  └─► Puanlama ─► Sonuç ─► Arayüz, küçük ekran
                                        └─► Veri tabanı
Kamera ─► Görüntü işleme ─► Puanlama
Arayüz ─► soru zamanları ─► Puanlama
Bütün kayıtlar ve sonuç ─► Veri tabanı
```

## 4. Katmanlar arası kurallar

1. **Veri yukarı akar, komutlar aşağı iner.** Ölçümler sensörden arayüze doğru gider. Test başlatma ya da küçük ekrana yazma gibi komutlar ters yönde iner.
2. **Alt katman üst katmanı tanımaz.** Örneğin veri hattı, kayıtlarını kimin kullandığını bilmez; yalnızca kendisine verilen alıcılara teslim eder.
3. **Katmanlar birbirinin koduna değil, ortak sözleşmeye bağlanır** (5. bölüm). Bir katmanın içi değiştiğinde, sözleşme aynı kaldıkça diğerleri bozulmaz.
4. **Ortak saat.** Herkes zamanı bilgisayar saatine göre, Unix zamanı olarak yazar: 1 Ocak 1970'ten beri geçen saniye, ondalıklı. Python'da bu değeri `time.time()` verir. Kamera kareleri ve soru işaretleri de aynı saati kullanır; puanlama "soru sorulduktan sonraki birkaç saniyede ne oldu" diye ancak böyle bakabilir.
5. **Sözleşmedeki her değişiklik ekip onayıyla yapılır** ve sözleşmenin sürüm numarası artırılır.
6. **Test kayıtları kişisel veridir.** Git'e yüklenmez, ekip dışına çıkarılmaz (Proje Planı, 8. bölüm).

## 5. Ortak sözleşme ve bağımlılık enjeksiyonu

Bütün katmanlar SOLID ilkelerine ve bağımlılık enjeksiyonuna göre yazılır. Amaç, bir yerdeki değişikliğin diğer katmanları bozmamasıdır.

- **Ortak sözleşme (`sozlesme/`):** Katmanlar arasında taşınan kayıtların tipleri (`Olcum`, `Atim`, `Olay`...) ve küçük kurallardan oluşur. Örnek kural: "kayıt alan her nesnenin `al(kayit)` metodu vardır". Hiçbir katman başka bir katmanın sınıflarını doğrudan kullanmaz; yalnızca `sozlesme/`'yi kullanır.
- **Bağımlılık enjeksiyonu:** Bir katman ihtiyaç duyduğu parçayı kendisi oluşturmaz, parça ona dışarıdan verilir. Örnek: sinyal işleme kayıtları bir kural üzerinden alır. Kayıtlar veri hattından canlı da gelse, bir CSV kaydından da okunsa sinyal işlemenin kodu değişmez. Bu sayede A grubu donanım gelmeden, sahte ESP32'nin ürettiği kayıtlarla çalışmaya başlayabilir.
- **Kurulum noktası:** Parçaları oluşturup birbirine bağlayan tek yer, ana uygulamanın başlangıç dosyasıdır. Diğer dosyalar birbirini yalnızca sözleşme üzerinden tanır.

## 6. Örnek: bir sorunun yolculuğu

Soru: "Seçtiğin kart 7 mi?"

1. Kişinin parmağı terler, GSR sensörünün çıkış voltajı değişir. *(1. ESP32 ve sensörler)*
2. ESP32 voltajı okur, zamanını ekler, `S,...` satırı olarak gönderir. *(1)*
3. Veri hattı satırı `t=1792281600.123, gsr_mv=1475, ...` gibi bir ölçüm kaydına çevirir. *(2. Veri hattı)*
4. Sinyal işleme kaydı temizler ve "terleme tepkisi: +0,8" hesaplar. *(4. Sinyal işleme)*
5. Soru sorulduğu an operatör arayüzde butona basar: `soru=7, t=...`. *(7. Arayüz)*
6. Görüntü işleme aynı anda "iki kez göz kırptı" bilgisini çıkarır. *(3. Görüntü işleme)*
7. Puanlama, 7 sorulduktan sonraki tepkinin diğer kartlardan büyük olduğunu görür ve tahmini "7" olarak verir. *(5. Test akışı ve puanlama)*
8. Her şey veri tabanına kaydedilir; sonuç arayüzde ve küçük ekranda görünür. *(6, 7 ve 2)*

3. adımdaki zaman yanlış olursa 7. adımda tepki yanlış soruya yazılır. Ortak saat kuralı bu yüzden zorunludur.

## 7. Veri tabanına ne kaydedilir

Proje Planı'nın 6. bölümüne göre:

- Test edilen kişi ve kalibrasyon değerleri
- Sorular ve her sorunun sorulduğu an
- Sensörlerden ve kameradan gelen ölçümler
- Yazılımın verdiği sonuç ve kart testinde kişinin gerçekten seçtiği kart

Öneri olarak bunlara sinyal işlemenin hesapladığı değerler de eklenebilir.

Ham ölçümler de saklanır, yalnızca sonuçlar değil. Sinyal işleme yöntemi ileride değişirse eski testler yeni yöntemle yeniden hesaplanıp isabetin artıp artmadığına bakılabilir. İleride yapay zekâ denenirse bu kayıtlar eğitim verisi olur.

## 8. Klasör yapısı (öneri)

Her katman ortak git deposunda kendi klasöründe durur:

```
yalanmakinesi/
  README.md           bu belge
  sozlesme/           ortak kayıt tipleri ve kurallar (herkes)
  veri_hatti/         2. Veri hattı (C)
  goruntu_isleme/     3. Görüntü işleme (C)
  sinyal_isleme/      4. Sinyal işleme (A)
  puanlama/           5. Test akışı ve puanlama (B)
  veri_tabani/        6. Veri tabanı (B)
  arayuz/             7. Arayüz (A)
```

- Her katman klasöründe, o katmanı anlatan bir `README.md` bulunur.
- Klasör adlarında tire yerine alt çizgi kullanılır, çünkü Python tireli klasörleri içe aktaramaz.

## 9. Teknik kararlar

| Konu | Karar | Durum |
|---|---|---|
| Bilgisayar tarafı dili | Python 3.12 (görüntü işleme 3.9–3.12 ister) | Kararlaştırıldı; sürüm `.python-version` dosyasında |
| ESP32 dili | C++ (Arduino); ESP32 yalnızca ölçüp gönderir, işleme bilgisayarda | Kararlaştırıldı (veri hattı) |
| ESP32 ile bilgisayar arası bağlantı | USB seri, 115200 baud, protokol v1 | Kararlaştırıldı: [veri_hatti/README.md](veri_hatti/README.md) |
| Kod paylaşımı | Ortak git deposu | Kararlaştırıldı, açılacak |
| Veri tabanı | PostgreSQL, Supabase'te (Frankfurt); internet yoksa yerel SQLite | Kuruldu: [backend/README.md](backend/README.md) |

## 10. Açık konular

- `sozlesme/` paketini kimin yöneteceği.
- Ana uygulamayı, yani kurulum noktasını kimin yazacağı. Arayüz en doğal aday.
- ESP32 kodunu kimin yazacağı: veri hattı mı, elektrikçiler mi, birlikte mi?
- Ham veriyi veri tabanına kimin yazacağı: veri hattı mı, B mi?
- Görüntü işleme değerlerinin kayıt biçimi.

## 11. Katman belgeleri

| Katman | Belge |
|---|---|
| 1. ESP32 ve sensörler, 2. Veri hattı | [veri_hatti/README.md](veri_hatti/README.md) |
| Backend ve veri tabanı | [backend/README.md](backend/README.md) |
| Diğerleri | Her grup kendi klasöründe yazacak |

## 12. Tek komutla çalıştırma

Proje kökündeki `baslat.py` bütün sistemi tek komutla açar: backend, arayüz, ESP32 kaynağı ve veri hattı sırayla başlar, hazır olunca tarayıcı açılır. Ctrl+C hepsini birlikte kapatır. Windows'ta `python3` yerine `python` yazılır.

Önce iki program kurulmalı; `--kur` bunları indirmez:

- **Python 3.12** ([python.org](https://www.python.org/downloads/)). Görüntü işleme yalnızca 3.9–3.12 ile çalışır (mediapipe), 3.13 ve üstüyle çalışmaz. Gereken sürüm kökteki `.python-version` dosyasında yazar.
- **Node.js** ([nodejs.org](https://nodejs.org)), arayüz için.

| Komut | Ne yapar |
|---|---|
| `Baslat.bat` / `Baslat.command` | Çift tıklayarak açma (Windows / Mac): ESP'yi bulur, takılı değilse "ESP'yi takın" der, sahte ESP'ye geçmez. Görüntü ortamı kuruluysa telefon kamerasıyla görüntü işlemeyi de açar |
| `python3 baslat.py --esp-bul` | Gerçek ESP32'nin portunu USB yongasından (CP210x, CH340, FTDI, Espressif) bulur; bulamazsa çıkar |
| `python3 baslat.py --kur` | Yeni bir bilgisayarda bir kez: Python ortamlarını ve npm paketlerini kurar |
| `python3 baslat.py` | Sahte ESP32 ile çalıştırır (donanım gerekmez) |
| `python3 baslat.py --wokwi` | Wokwi simülasyonuyla çalıştırır; önce VS Code'da `Wokwi: Start Simulator` |
| `python3 baslat.py --adres COM3` | Gerçek ESP32 ile çalıştırır (macOS'ta örneğin `/dev/cu.usbserial-0001`). `--adres` verilmezse **sahte ESP32** açılır: veriler uydurmadır |
| `python3 baslat.py --goruntu` | Görüntü işlemeyi de açar (yalnızca Windows, 8001 kapısı; kurulum için `--kur --goruntu`) |
| `python3 baslat.py --sahte-goruntu` | Kamerasız sahte görüntü sunucusu: arayüzün Görüntü İşleme sayfasını macOS/Linux'ta denemek için |

Arayüz: http://localhost:5173, giriş `admin / 123` (ilk açılıştan sonra Ayarlar'dan değiştirin).

Önceki çalıştırmadan açık kalan parçalar yeni açılışta kendiliğinden kapatılır (yalnız `baslat.py`'nin kendi açtıkları; süreç numaraları `.baslat.pid`'de).

## 13. Bu dalda yapılanlar (`son-dokunuşlar`)

Bu dal, `veri-hatti` dalının güncel hali (d756b65) üzerine kuruldu. Veri hattının kodu (`veri_hatti/`) hiç değiştirilmedi; puanlama yalnızca veri hattının `kalite/kart_degerlendir.py`'si ile yapılır. Diğer dallara dokunulmadı.

### Kart testi (yeni)

- **Arayüz:** Kart Testi sayfası (`arayuz/src/pages/KartTesti.tsx`), diğer sayfalarla aynı görünümde.
  - **Hazırlık:** kişi kodu (isim yazılmaz) ve ayarlar. Ayarlar `veri_hatti/kart_testi_kararlari.txt`'teki değerlerle dolu gelir: 5 kart, 5 tur, 3 sn kart, 20 sn aralık, 30 sn mola, 60 sn kalibrasyon.
  - **Telefon:** kişinin telefonu için adres, QR kodu (telefon kamerasıyla okutulur; bu bilgisayarda üretilir) ve kopyala düğmesi.
  - **Yeni kişi:** düğme kişi kodunu sıradakiyle doldurur (kayıtlı testlerdeki en büyük K numarası + 1).
  - **Test sırasında:** aşama, ilerleme, kalan süre, "Bu kart bozuldu" ve Durdur düğmeleri.
  - **Bağlantı rozetleri:** telefon, ESP verisi, GSR elektrotu, nabız, kamera.
  - **Hazır mı? kutusu:** test açılmadan ESP (veri geliyor mu), nabız (klips, BPM, son 30 sn'de kaçan atım), GSR (elektrot, mV, oturdu mu) ve kamera (yüz; şart değil). Karar testin ön kontrolüyle aynıdır. Üstteki "Veri hattı" rozeti bütün sayfalarda aynı kaynaktan (`/api/hazirlik`) beslenir.
  - **Tek telefon sayfası:** kart sayfası HTTPS'tir. Görüntü sunucusu telefon kamerasıyla açıksa (`--goruntu --kamera tarayici`) Başla'da kamera izni sorulur; görüntü kişiye gösterilmez, kareler arka planda görüntü işlemeye gider. Kart 1 sn kala kare gönderimi durur, kart çizilince sürer (kart çizim gecikmesi bozulmasın). Kamera açılmasa ya da kopsa test sürer.
  - **Telefon koparsa:** test bekler, telefon dönünce sakinleşmeden sonra aynı karttan sürer; kart kaybolmaz.
  - **Bitiş:** sonuçtan önce yalnız bozulan kartlar sorulur. Tahmin önce gösterilir; kişi kartını ondan sonra söyler ve gerçek kart sonuç ekranında seçilir.
  - **Grafikler:** tüm test (aşama çizgileri, kart anları, kesilme işaretleri, görüntü olay bandı) ve kart pencereleri. Kart pencereleri tek gösterim ya da beş kartın ortalaması olarak, kart anının −6 ile +9 sn arasını gösterir.
- **Sonuç kartı:**
  - Tahmin ve güven grubu: fark < 0,3 düşük, 0,3–0,7 orta, ≥ 0,7 yüksek.
  - **1. ile 2. kart arası skor farkı** ayrı bir kutuda, güven eşikleri işaretli bir çubukla gösterilir. Sıralamada her kartın bir üstteki karttan farkı yazar.
  - Yalnız GSR, yalnız nabız ve yalnız görüntü sıraları; 3. ve 5. tur sonundaki tahminler.
  - Gerçek kart seçilince tahminin tutup tutmadığı ve gerçek kartın sırası gösterilir.
  - Geçmiş testler listeden açılır.
- **Backend:** `backend/kart_testi_akisi.py`, `/api/kart-testi/*` uçları, `WS /ws/kart-testi`, veritabanında `kart_testleri`, `kart_gosterimleri`, `kart_olaylari` tabloları.
  - Kayıtlar `backend/kart_testleri/<kayit_id>/` altına yazılır. Bunlar kişisel sağlık verisidir ve git'e girmez.
- **Kabul ölçütü sağlandı:** arayüzdeki skorlar, aynı klasörde çalıştırılan terminal aracının (`python -m kalite.kart_degerlendir <klasör>`) skorlarıyla birebir aynıdır.

### Sinyal kesilmesi

ESP32 yalnızca ölçüp gönderir; kesilme bilgisayarda anlaşılır ve arayüzde gösterilir:
- **Elektrot:** GSR, elektrot eşiğinin altına düşerse.
- **Nabız:** 2 sn'den uzun süre atım gelmezse.
- **ESP verisi:** canlı kayıt klasörü durursa.

Kesilmeler test olaylarına yazılır ve grafikte kırmızıyla işaretlenir.

### Görüntü işleme

- **Kart testinde kayıt:** kamera test boyunca kaydedilir (`goruntu.csv`, `goruntu_olaylari.csv`). Olaylar kart anına göre sayılır: önceki pencere −2..0 sn, sonraki pencere 0..5 sn.
  - Bu olaylar ekranda gösterilir ama **tahmine katılmaz** (ağırlık 0); pencereyi görüntü ekibi kesinleştirecek.
- **Kalibrasyon:** görüntü sunucusu açılışta kendiliğinden kalibre olmaz. Kart testinde görüntünün kendi kalibrasyonu yoktur (ifade skoru boş kalır; kart pencereleri yalnız olaylara ve baş hareketine bakar). Canlı Ölçüm'de kalibrasyon ölçümle birlikte, Ayarlar'daki sürede başlar.
- **Telefon kamerası:** `veri-hatti` dalındaki gibidir (telefonun tarayıcısı, `GORUNTU_KAMERA=tarayici`). Telefon bağlanana kadar Kart Testi rozeti "Telefon kamerası bekleniyor" der.

### Güvenlik

- **Giriş zorunlu:** `/api/login` dışındaki bütün API uçları ve websocket'ler giriş anahtarı ister.
- **CORS:** yalnızca bu bilgisayardaki sayfalara (`localhost`, `127.0.0.1`) açıktır.
- **İmza anahtarı:** koddan çıkarıldı. `YALAN_MAKINESI_GIZLI_ANAHTAR` ortam değişkeninden okunur; yoksa ilk açılışta git dışı `backend/.gizli_anahtar` dosyasına üretilir.

### Düzeltmeler

- **Canlı Ölçüm:** sayfa yenilenip aynı oturumda yeniden Başlat'a basılınca kalibrasyon tekrarlanmaz, süre sıfırlanmaz.
- **Nabız aralığı:** oturum özetindeki atım aralığı sınırı diğer yerlerle ve veri hattıyla aynı oldu (0,33–1,5 sn).
- **Veritabanı:** görüntü ölçümleri, kart gösterimleri ve olaylar satır satır değil tek seferde yazılır; uzak veritabanında belirgin olarak hızlıdır.
- **Oturum Geçmişi:** skor, Oturum Özeti'yle aynı ad (Tepki skoru), biçim (N/100) ve renklerle gösterilir; skorsuz oturumda "--" yazar.
- **Katılımcı ekleme:** cinsiyet artık kendiliğinden "Erkek" yazılmaz; seçim zorunludur, "Belirtmek istemiyor" boş kaydedilir.
- **Üst çubuk:** veri hattı rozeti Kart Testi sayfasında da gerçek durumu gösterir.
- **Bağımlılıklar:** kullanılmayan `passlib` ve `python-multipart` çıkarıldı, `websockets` eklendi. Arayüze `tsconfig` eklendi (`npm run build` tip denetimi yapar).
- **Belgeler:** arayüz, backend ve bu README güncel koda göre düzeltildi.

### Denenenler ve denenmeyenler

- **Denendi:** `python baslat.py --sahte-goruntu` ile bütün sistem sahte ESP32 ve sahte görüntüyle uçtan uca çalıştırıldı.
  - Canlı Ölçüm: katılımcı, kalibrasyon, 8 soru, analiz, özet ve geçmiş.
  - Kart testi: telefon sayfası, bozuldu işareti, bitiş soruları, sonuç; terminal aracıyla skor eşitliği.
- **Denenmedi:**
  - Gerçek ESP32.
  - Gerçek kamera (mediapipe) ve telefon kamerası.
  - Supabase.

  Bunlar donanım takılıyken denenmeli.

### Veri hattında bulunan hatalar (düzeltilmedi, veri hattı ekibine bildirilecek)

1. **Windows çökmesi:** `kalite/kart_testi.py`, `nefes_testi.py` ve `gsr_tepki_testi.py` Windows'ta `send_signal(SIGINT)` satırında çöker.
2. **Varsayılan ayarlar:** `kalite/kart_testi.py`'nin varsayılan ayarları `kart_testi_kararlari.txt` ile uyuşmuyor.
3. **Puansız kart:** GSR'ı geçersiz olan bir kart hiç puan almıyor.
4. **ESP32 kodu:** `TESHIS 1` açıkken `#` satırları gönderiliyor, IMU değerleri sahte ve `I` satırı yalnızca ilk açılışta gönderiliyor.
5. **Erken veri kaybı:** pyserial `socket://` bağlantısında `reset_input_buffer` ilk satırları atıyor. `I` satırı kaybolabiliyor ve bu yüzden `test_baglanti`, `test_hatali_veri` ve `test_uctan_uca` arada bir başarısız oluyor.
