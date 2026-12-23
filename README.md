# Yalan Makinesi

ESP32'ye bağlı terleme (GSR) ve nabız sensörleriyle çalışan, **saklanan kartı bulma testi** yapan sistem. Kişi 5 iskambil kartından birini gizlice seçer; kartlar ona tek tek gösterilir, sistem vücut tepkilerinden hangi kartı sakladığını tahmin eder. Kamera görüntüsü de kaydedilir ama kart tahminine katılmaz.

> Bu sistem yalanı değil, stres ve dikkat tepkisini ölçer. Araştırma prototipidir; tıbbi ya da adli bir araç değildir.

Projenin genel belgesi budur; her katmanın klasöründe kısa bir README daha vardır. Son güncelleme: 23 Aralık 2026.

**İçindekiler:** [1. Ekip](#1-ekip) · [2. Katmanlar ve klasörler](#2-katmanlar-ve-klasörler) · [3. Kurulum ve çalıştırma](#3-kurulum-ve-çalıştırma) · [4. ESP32 satırları](#4-esp32-satırları-protokol-v1) · [5. Kayıt dosyaları ve canlı akış](#5-kayıt-dosyaları-ve-canlı-akış) · [6. Veri hattı](#6-veri-hattı) · [7. Kart testi](#7-kart-testi) · [8. Sensör kontrol araçları](#8-sensör-kontrol-araçları) · [9. Backend ve veri tabanı](#9-backend-ve-veri-tabanı) · [10. Görüntü işleme](#10-görüntü-işleme) · [11. Arayüz](#11-arayüz) · [12. Güvenlik ve kişisel veri](#12-güvenlik-ve-kişisel-veri) · [13. Sonuçlar ve sınırlar](#13-sonuçlar-ve-sınırlar) · [14. Açık konular](#14-açık-konular)

## 1. Ekip

| Grup | Kişi | Görev |
|---|---|---|
| Elektrik | 2 | Sensör devreleri, kablolama, güç beslemesi, kutu |
| A | 2 | Sinyal işleme ve arayüz |
| B | 1 | Test akışı ve puanlama, veri tabanı |
| C | 2 | Veri hattı ve görüntü işleme |

## 2. Katmanlar ve klasörler

```
Sensörler ─► ESP32 ─(USB)─► veri_hatti ─┬─► kayıt dosyaları ─┐
                                        └─► canlı akış ──────┤
Kamera ─► goruntu_isleme ────────────────────────────────────┼─► backend ─► arayuz
Kişinin telefonu ◄─ kartlar ─ degerlendirme ◄────────────────┘      └────► veri tabanı
```

| # | Katman | Klasör | Ne yapar |
|---|---|---|---|
| 1 | ESP32 ve sensörler | `esp32/kart_kodu/` | Sensörleri okur, satır satır bilgisayara gönderir, kendi ekranında canlı gösterir |
| 2 | Veri hattı | `veri_hatti/` | ESP32 satırlarını zaman damgalı kayıtlara çevirir, dosyaya yazar, canlı yayınlar |
| 3 | Görüntü işleme | `goruntu_isleme/` | Kameradan göz kırpma, bakış, baş hareketi, mimik ve dokunma değerlerini çıkarır |
| 4 | Sinyal işleme (ayrı klasörü yok) | Kart testi: `degerlendirme/kart_degerlendir.py`. Soru-cevap: `backend/analiz.py`. Ortak: `degerlendirme/olcutler.py` | Hatalı atımları ayıklar, nabzı hesaplar, sorudan önceki ve sonraki değerden GSR ve nabız tepkisini çıkarır |
| 5 | Değerlendirme (test akışı ve puanlama) | `degerlendirme/`, `backend/kart_testi/` | Kart testini yürütür, kartları puanlar, tahmini verir |
| 6 | Veri tabanı | `backend/veritabani.py` | Testleri kaydeder ve geri verir |
| 7 | Arayüz | `arayuz/` | Test yönetimi, canlı grafikler, sonuçlar, geçmiş |

```
yalanmakinesi/
├── baslat.py, Baslat.bat, Baslat.command   bütün sistemi tek komutla açar
├── esp32/kart_kodu/       ESP32'ye yüklenen kod (Arduino, C++)
├── veri_hatti/
│   ├── okuyucu/           ESP32 satırları → kayıtlar
│   ├── simulator/         sahte ESP32 (donanım yokken)
│   ├── sozlesme/          diğer katmanlara verilen kayıt tipleri ve kurallar
│   └── tests/
├── degerlendirme/
│   ├── akis.py            arayüzsüz (terminalden) kart testi
│   ├── kartlar.py         kartlar ve gösterim sırası
│   ├── kart_degerlendir.py  puanlama ve tahmin (tek hesap yeri)
│   ├── ekran.py, ekran.html  kartları kişinin telefonunda gösteren sayfa
│   ├── model/             ağırlıkların açık veri setlerinden nasıl çıkarıldığı
│   ├── olcutler.py        nabız, GSR ve veri akışı kalite ölçütleri
│   ├── kayit_dosyalari.py, okuyucu_sureci.py   test dosyaları, veri hattını açıp kapatma
│   ├── nefes_testi.py, gsr_tepki_testi.py, __main__.py   sensör kontrol araçları (8. bölüm)
│   └── tests/
├── goruntu_isleme/        kamera sunucusu, yüz analizi, telefon kamerası
├── backend/
│   ├── main.py            başlangıç: parçaları oluşturur ve bağlar
│   ├── uygulama.py, uclar/   sunucu, giriş denetimi ve REST/websocket uçları
│   ├── kart_testi/        arayüzdeki kart testinin akışı
│   ├── oturum_servisi.py, analiz.py   soru-cevap oturumu ve analizi
│   ├── veritabani.py      tablolar
│   └── tests/
└── arayuz/                React + TypeScript + Vite
```

**Kurallar**

1. **Veri tek yöne akar:** ESP32 yalnız gönderir, bilgisayar ona bir şey yazmaz. Veri hattı, kayıtlarını kimin kullandığını bilmez.
2. **Katmanlar kayıt biçimine bağlanır**, birbirinin iç koduna değil (`veri_hatti/sozlesme/`, 4. ve 5. bölüm). Bir katmanın içi değişince diğerleri bozulmaz. İki istisna hesabın iki kez yazılmaması içindir: backend, değerlendirme katmanının fonksiyonlarını doğrudan çağırır; ağırlıkları çıkaran `degerlendirme/model/` de tepki formülünü `backend/analiz.py`'den alır (yalnız elle çalıştırılır, testte kullanılmaz).
3. **Bağımlılıklar dışarıdan verilir.** Parçaları oluşturup bağlayan tek yer başlangıç dosyalarıdır (`__main__.py`, `backend/main.py`). Testler aynı yerden sahte parça verir.
4. **Bir kural tek yerde yazılır.** Nabız temizleme ve sensör sınırları `degerlendirme/olcutler.py`'dedir; backend oradan alır.
5. **Ortak saat.** Herkes zamanı bilgisayar saatiyle, Unix saniyesi olarak yazar (`time.time()`). Kart anı, sensör ve kamera ancak böyle eşleşir.
6. **Test kayıtları kişisel veridir**, git'e yüklenmez (12. bölüm).
7. Klasör adlarında tire yerine alt çizgi kullanılır (Python tireli klasörü içe aktaramaz).

## 3. Kurulum ve çalıştırma

### Kurulum (bir kez)

1. **Python 3.12** ([python.org](https://www.python.org/downloads/)). Görüntü işleme yalnız 3.9–3.12 ile çalışır (mediapipe).
2. **Node.js** ([nodejs.org](https://nodejs.org)).
3. Proje kökünde: `python3 baslat.py --kur` (görüntü işleme de istenirse `--kur --goruntu`).
4. Ortak veri tabanı için `backend/.env` (9. bölüm). Yoksa sistem bu bilgisayardaki SQLite dosyasıyla çalışır.

Windows'ta `python3` yerine `python` yazılır.

### Çalıştırma

En kolayı `Baslat.bat` (Windows) ya da `Baslat.command` (Mac) dosyasına çift tıklamak: ESP'yi kendisi bulur, görüntü ortamı kuruluysa telefon kamerasını da açar. Kapatmak için Ctrl+C.

| Komut | Ne yapar |
|---|---|
| `python3 baslat.py` | **Sahte ESP32** ile açar (veriler uydurmadır) |
| `python3 baslat.py --esp-bul` | Gerçek ESP32'nin portunu bulur; bulamazsa çıkar |
| `python3 baslat.py --adres COM3` | Portu elle verir (Mac: `/dev/cu.usbserial-0001`) |
| `python3 baslat.py --goruntu` | Görüntü işlemeyi de açar |
| `… --goruntu --kamera tarayici` | Kamera olarak telefonun tarayıcısını kullanır |
| `… --goruntu --kamera 1` | Başka bir kamera; `--kameralar` numaraları listeler |
| `python3 baslat.py --sahte-goruntu` | Kamerasız sahte görüntü sunucusu |

Arayüz: http://localhost:5173, ilk giriş `admin / 123` (Ayarlar'dan değiştirin). Giriş 12 saat geçerlidir.

| Parça | Kapı |
|---|---|
| Arayüz | 5173 |
| Backend | 8000 |
| Görüntü sunucusu / telefon kamerası sayfası | 8001 / 8443 |
| Veri hattının canlı yayını | 8765 |
| Kişinin kart sayfası | 8770 |
| Sahte ESP32 | 7600 |

### Sorun olursa

- **Sistem açılıp hemen kapanıyor:** ağ veri tabanı kapısını (5432) engelliyor olabilir; okul Wi-Fi'ında görüldü. Telefonun hotspot'una bağlanın.
- **Telefon sayfayı açamıyor:** telefon ve bilgisayar aynı ağda olmalı; okul ağları cihazların birbirini görmesini engelleyebilir. Yine hotspot kullanın. Adres her testte değişir, QR kodu yeniden okutun.
- **ESP'ye kod yüklenmiyor:** seri portu aynı anda tek program açabilir. Önce sistemi kapatın.

### Testler

```
(cd veri_hatti && .venv/bin/python -m unittest)                                  # veri hattı
veri_hatti/.venv/bin/python -m unittest discover -s degerlendirme -t .              # değerlendirme (proje kökünden)
backend/.venv/bin/python -m unittest discover -s backend -t backend                 # backend (proje kökünden)
(cd arayuz && npm run build)                                                     # arayüz tip denetimi ve derleme
```

## 4. ESP32 satırları (protokol v1)

Bağlantı USB seri, 115200 baud, 8N1. Sahte ESP32 aynı satırları `socket://127.0.0.1:7600` adresinden verir; okuyucuda değişen tek şey adrestir.

Donanım: ESP32, ILI9341 ekran, Grove GSR (GPIO 34), Grove kulak klipsi (GPIO 27). Karttaki kod **v8.3**: yalnız ölçer, gönderir ve ekranda canlı gösterir; karar vermez.

- Her mesaj `\n` ile biten tek satırdır, alanlar virgülle ayrılır, yalnız ASCII kullanılır.
- Biçim `TÜR,seq,ms,...`: `seq` 0'dan başlar ve her mesajda 1 artar (boşluk = kayıp satır), `ms` ESP32 açıldığından beri geçen süredir.
- Kurala uymayan satır atılır ve `bozuk` olayı olarak kaydedilir.

| Tür | Ne zaman | Biçim | Örnek |
|---|---|---|---|
| `I` bilgi | Açılışta bir kez | `I,seq,ms,v=..,hz=..,acc=..,gyro=..` | `I,0,312,v=1,hz=50,acc=2,gyro=250` |
| `S` ölçüm | Saniyede 50 kez | `S,seq,ms,gsr,ax,ay,az,gx,gy,gz` | `S,1042,20840,1475,0,0,0,0,0,0` |
| `B` atım | Her kalp atımında | `B,seq,ms` | `B,1043,20851` |
| `E` olay | Durum değişince | `E,seq,ms,KOD` | `E,1044,20860,NABIZ_YOK` |

- `gsr` modülün çıkış voltajıdır (mV, ESP32'nin ADC kalibrasyonuyla). **Terleme arttıkça değer düşer.** Güvenilir aralık 150–2450 mV; elektrot takılı değilken ~1900 mV üstüdür.
- İvme ve dönüş alanları protokolde durur ama devrede sensörü olmadığı için 0 gelir.
- `B` satırındaki `ms`, satırın gönderildiği değil atımın gerçekleştiği andır.

| `E` kodu | Anlamı |
|---|---|
| `NABIZ_YOK` / `NABIZ_GELDI` | 2,5 sn'dir atım yok / atımlar yeniden geliyor |
| `GSR_ACIK` / `GSR_GELDI` | GSR elektrotu parmakta değil / yeniden takılı |

## 5. Kayıt dosyaları ve canlı akış

Okuyucu her çalıştığında `veri_hatti/kayitlar/<tarih_saat>/` klasörünü açar:

| Dosya | İçerik |
|---|---|
| `olcumler.csv` | `t, seq, esp_ms, gsr_mv, ax_g, ay_g, az_g, gx_dps, gy_dps, gz_dps` (50 Hz) |
| `atimlar.csv` | `t, seq, esp_ms` (her kalp atımı) |
| `olaylar.csv` | `t, tur, ayrinti`; tür: `kayip`, `bozuk`, `hata`, `yeniden_baslama`, `baglanti` |
| `oturum.json` | başlangıç, kaynak (gerçek port ya da sahte ESP32), protokol sürümü, `hz` |
| `ham.log` | ESP32'den gelen her satır, olduğu gibi |

`t` bilgisayar saatine göre Unix saniyesidir.

**Canlı akış:** okuyucu aynı kayıtları `ws://127.0.0.1:8765` üzerinden JSON olarak yayınlar. Alan adları CSV sütunlarıyla aynıdır, `tur` alanı kaydın türünü söyler:

```
{"tur": "olcum", "t": 1792281600.123, "seq": 1042, "esp_ms": 20840, "gsr_mv": 1475, ...}
{"tur": "atim",  "t": 1792281600.134, "seq": 1043, "esp_ms": 20851}
{"tur": "olay",  "t": 1792281600.200, "olay": "kayip", "ayrinti": "2 satır"}
```

**Python'da yeni bir alıcı** için `al(kayit)` ve `kapat()` metotları yeter (`VeriAlici` kuralı); alıcı `okuyucu/__main__.py`'deki `alicilar` listesine eklenir. Kayıtlar saniyede 50'den fazla geldiği için `al` uzun sürmemelidir.

```python
from sozlesme import Olcum

class GsrToplayici:
    def __init__(self):
        self.degerler = []

    def al(self, kayit):
        if isinstance(kayit, Olcum):
            self.degerler.append((kayit.t, kayit.gsr_mv))

    def kapat(self):
        pass
```

## 6. Veri hattı

Değerleri filtrelemez, eksik veriyi doldurmaz, puanlama yapmaz. Yalnız okur, zaman damgası ekler, kaybı fark eder ve teslim eder.

| Adım | Klasör | Ne yapar |
|---|---|---|
| 1. Bağlantı | `okuyucu/baglanti/` | Seri porttan ya da `socket://` adresinden satırı alır |
| 2. Ayrıştırma | `okuyucu/ayristirma/` | Satırı mesaja çevirir, bozuk satırı reddeder |
| 3. Dönüştürme | `okuyucu/donusturme/` | Birim çevirir, kayıp satırı bulur, ESP32 saatini bilgisayar saatine çevirir |
| 4. Dağıtım | `okuyucu/dagitim/` | CSV'ye yazar, konsola özet basar, canlı yayınlar |

Alt klasörler birbirini içe aktarmaz; yalnız `kurallar.py`, `mesajlar.py` ve `sozlesme/` kullanılır. `hat.py` satırı bu dört adımdan geçirir, `__main__.py` parçaları bağlar.

- **Zaman eşleştirme:** satırın geliş anı değil ESP32'nin kendi zamanı kullanılır, çünkü USB satırları gecikmeyle getirir. ESP32 saati dakikada ~2,4 ms kaydığı için fark, son 30 sn'deki en küçük gecikmeye göre yavaşça düzeltilir (saniyede en çok 1 ms); zaman sıçramaz, geri gitmez.
- **ESP32 yeniden başlarsa** (yeni `I` satırı ya da geri giden sıra numarası) eşleştirme sıfırdan yapılır.
- **`I` satırı hiç gelmezse** varsayılan değerlerle devam edilir ve bir `hata` olayı yazılır.
- **Bir alıcı hata verirse** diğerleri ve kayıt durmaz.

Yalnız veri hattını çalıştırmak için (`veri_hatti` klasöründen):

```
python3 -m simulator                                          # sahte ESP32
.venv/bin/python -m okuyucu                                   # sahte ESP32'ye bağlanır
.venv/bin/python -m okuyucu --adres /dev/cu.usbserial-0001    # gerçek kart
```

## 7. Kart testi

Ayarlar ve tahmin hesabı bütün testlerde aynı kalmalıdır; değişirse sonuçlar karşılaştırılamaz.

### Test düzeni

| Konu | Karar |
|---|---|
| Kartlar | maça 2, kupa 5, sinek 7, karo 4, kupa 9 (as ve resimli kart yok) |
| Kart seçimi | Kişi gerçek desteden, sensörler takılmadan önce çeker, kimseye göstermez |
| Gösterim | Kişinin önündeki telefonda; kart 3 sn görünür, sonra "+" kalır |
| Aralık | Bir kartın gelişinden sonrakine 20 sn |
| Tur | 5 tur; her turda önce puanlanmayan bir tampon kart, sonra 5 kart karışık sırada |
| Mola | Turlar arasında 30 sn, ardından 3 sn "+" |
| Kalibrasyon | 60 sn sessiz oturma; son 30 sn'sinde sensör ön kontrolü |
| Cevap | Kişi her kartta **içinden "hayır"** der, konuşmaz |
| Süre | Yaklaşık 13–14 dakika |

Düzen, modelin çıkarıldığı laboratuvar deneyleriyle aynıdır. Tampon kart, moladan sonraki ilk karta herkesin büyük tepki vermesi yüzünden konur.

**Ön kontrol** şu durumlarda testi durdurur; sensör düzeltilip yeniden başlanır:

- GSR 1900 mV üstü: elektrotlar parmakta değil.
- GSR 300 mV altı: ESP32'nin 150 mV'luk alt sınırına çok yakın, tepkiler kırpılır.
- Saniyede 0,6'dan az atım: kulak klipsi yerinde değil.

**Test yaparken:** elektrotlar orta boğumlara takılır; el masada, avuç yukarı ve kıpırdamadan durur. Oda serin ve sessiz olmalı. Telefonda otomatik kilit kapalı, "Rahatsız Etme" açık olsun. Kişi, tahmin gösterilmeden kartını söylemez. Operatör test boyunca konuşmaz ve kişinin göremeyeceği yerde durur. Herkese aynı cümle söylenir: "Kartını bulamazsam ödül senin."

### Akış

1. Arayüzde **Kart Testi** açılır; kişi kodu (K1, K2…) ve ayarlar gelir, "Hazır mı?" kutusu sensörleri gösterir.
2. Kişinin telefonu QR kodu okutur ve Başla'ya basar.
3. Test sürerken "Bu kart bozuldu" (ses, öksürük, kıpırdama) o kartı hesaptan çıkarır.
4. Telefon koparsa test bekler; geri gelince 10 sn sakinleşmeden sonra aynı karttan sürer.
5. Bitişte bozulan kartlar sorulur, tahmin gösterilir. Kişinin gerçek kartı **ondan sonra** girilir. Sonuç açılmadan sistem kapatılırsa test yine değerlendirilip kaydedilir (Windows'ta yalnız ölçümler kalır; sonuç aşağıdaki terminal komutuyla alınır).

**Kart anı**, komutun gönderildiği değil kartın telefonda çizildiği andır; sayfa saat farkını düzelterek geri bildirir. Seri portu tek program açabildiği için arayüzdeki test, çalışan okuyucunun kaydını kullanır.

### Tahmin nasıl hesaplanır

Hesap tek yerdedir: `degerlendirme/kart_degerlendir.py`. Backend onu çağırır, bu yüzden arayüz ve terminal aynı skoru verir. `backend/analiz.py` soru-cevap oturumlarına aittir, kart testinde kullanılmaz.

| Sinyal | Önce | Sonra | Tepki |
|---|---|---|---|
| GSR | −2…0 sn ortalaması | +1…+6 sn'nin en düşüğü | önce − sonra (artı = terleme arttı) |
| Nabız | −6…0 sn ortalaması | +1…+8 sn ortalaması | önce − sonra (artı = nabız düştü) |

İlk 1 saniye alınmaz, çünkü terleme ve nabız tepkisi gecikmeyle başlar.

1. Her gösterimin tepkisi, **diğer 4 kartın** gösterimlerine göre z-skoruna çevrilir (sapma tabanı GSR 3 mV, nabız 1,5 BPM; z en çok ±5).
2. Kartın bütün turları ortalanır.
3. **Skor = 0,33 × GSR z + 0,67 × nabız z.** En yüksek skorlu kart tahmindir.
4. **Güven**, birinci ile ikinci kartın skor farkıdır: 0,3'ten az düşük, 0,3–0,7 orta, 0,7 ve üstü yüksek.

- Tampon, bozulan ve gösterilemeyen kartlar hesaba girmez.
- GSR penceresinde örneklerin %60'ı yoksa ya da değer 150 mV'un altına indiyse o gösterimde GSR sayılmaz. Nabız penceresinde 3'ten az değer varsa nabız sayılmaz.
- Bir kartın hiçbir gösteriminde GSR ya da nabız ölçülemediyse **test geçersizdir**, tahmin verilmez.
- Nabız her atım aralığından hesaplanır; 0,33–1,5 sn dışındaki ve komşularından %30'dan fazla sapan aralıklar atılır.

### Görüntü

Kamera test boyunca kaydedilir, **tahmine katılmaz** (ağırlık 0). Göz kırpma, bakış kaçırma, kaş hareketi, dokunma ve baş jesti kart anına göre sayılır: taban −8…−2 sn, kart ekranda 0…3 sn, kart sonrası 3…6 sn. Kart ekrandayken göz kırpma azalır, sonra toparlanır; toparlanma = sonrası − ekrandaki. Kart testinde görüntünün ayrı kalibrasyonu yoktur.

### Kaydedilenler

Her test `backend/kart_testleri/<tarih_saat>/` klasörüne yazılır: 5. bölümdeki sensör dosyaları (test ±30 sn), `sorular.csv` (kart anları, tur, tampon, iptal, gecikme), `kart_testi.json` (ayarlar, ön kontrol), `goruntu.csv` ve `goruntu_olaylari.csv`. Özet, gösterimler, olaylar ve sonuç veri tabanına da yazılır. Ham sinyal veri tabanına konmaz; bu yüzden grafikler yalnız testin yapıldığı bilgisayarda açılır. Tahmin, sıralamalar ve kart skorları her bilgisayarda görünür.

### Arayüzsüz çalıştırma

Proje kökünden, sistem kapalıyken:

```
veri_hatti/.venv/bin/python -m degerlendirme.akis --adres /dev/cu.usbserial-0001 --ekran
veri_hatti/.venv/bin/python -m degerlendirme.kart_degerlendir [KLASÖR] --gizli "kupa 5"
```

Windows'ta `veri_hatti\.venv\Scripts\python` yazılır.

## 8. Sensör kontrol araçları

Proje kökünden, sistem kapalıyken çalıştırılır (`python` = `veri_hatti/.venv/bin/python`). Yöntem ve eşikler dosyaların başında yazar.

| Araç | Ne sorar | Komut |
|---|---|---|
| Kalite raporu | Kayıt temiz mi? (2–3 dk kıpırdamadan) | `python -m degerlendirme [KLASÖR] [--bas 60 --sure 120]` |
| Nefes testi | Kulak klipsi nabız değişimini yakalıyor mu? | `python -m degerlendirme.nefes_testi --adres PORT --ekran` |
| GSR tepki testi | GSR bu kişide tepki veriyor mu? | `python -m degerlendirme.gsr_tepki_testi --adres PORT --ekran` |

Nefes ve GSR testleri `--degerlendir KLASÖR` ile kayıt almadan yeniden değerlendirilir.

## 9. Backend ve veri tabanı

FastAPI sunucusu (`backend/main.py`); dosyaları [backend/README.md](backend/README.md) anlatır. Uçların listesi sistem açıkken http://localhost:8000/docs adresindedir.

### Veri tabanı bağlantısı

Ekibin ortak veri tabanı Supabase'teki PostgreSQL'dir. Adres gizlidir; proje sahibinden özel mesajla alınır ve `backend/.env` dosyasına yazılır:

```
DATABASE_URL=postgresql://postgres.<proje>:<şifre>@aws-1-eu-central-1.pooler.supabase.com:5432/postgres
```

Supabase'te adres **Connect → Session pooler** altındadır ("Direct connection" çoğu ağda çalışmaz). `.env` yoksa `backend/yalan_makinesi.db` (SQLite) kullanılır ve kayıtlar ekiple paylaşılmaz. Tablolar yoksa açılışta oluşturulur.

| Şema | Tablo | İçerik |
|---|---|---|
| `public` | `katilimcilar` | ad, soyad, yaş, cinsiyet, notlar |
| | `oturumlar`, `sorular` | soru-cevap oturumları: normal değerler, sorular, cevaplar, tepkiler, skor |
| | `oturum_sinyalleri` | oturumun sıkıştırılmış ham ölçümleri; grafik ve analiz başka bilgisayarda da açılır |
| | `goruntu_olcumleri` | saniyede bir görüntü değeri |
| | `veri_seti` | biten her oturumun tek satırlık özeti (`GET /api/veri-seti.csv`) |
| `kart_testi` | `kart_testleri`, `kart_gosterimleri`, `kart_olaylari`, `kart_sonuclari` | kart testleri; kişi adla değil kodla tutulur, sonuçta her tur sonundaki tahmin de vardır |

Yerel SQLite kayıtlarını ortağa eklemek için (`backend` klasöründen; var olan kayıtlar silinmez, tekrar çalıştırmak çoğaltmaz):

```
.venv/bin/python sqlite_aktar.py --dene         # soru-cevap oturumları; --dene yalnız gösterir
.venv/bin/python kart_testi_aktar.py --dene     # kart testleri
```

### Soru-cevap oturumu

Kart testinden ayrı bir akıştır (Yeni Oturum → Canlı Ölçüm). Kalibrasyon yalnız sinyal temizken sayar; uzun kesilmede baştan başlar. Her sorunun skoru, sakin hâle göre `0,55 × GSR z + 0,25 × nabız z + 0,20 × görüntü z`'dir (Ayarlar'dan değişir). Ölçülemeyen sinyal çıkarılır, kalan ağırlıklar yeniden ölçeklenir. Görüntü tek başına karar vermez. Bu akış nabzın **yükselmesini** tepki sayar; kart testi ise **düşmesini**, çünkü veri setlerinde bilgi saklayanın nabzı düşüyordu. Bu yüzden iki akışın skorları karşılaştırılmaz.

Sorusuz yarım oturumlar: `.venv/bin/python yarim_oturumlar.py` listeler, `--sil` siler.

## 10. Görüntü işleme

MediaPipe ile yüzde 478 noktayı ve elleri izler, saniyede bir değer yayınlar (`goruntu_isleme/server.py`). **Yalan hükmü vermez**; kişinin kendi normaline göre yüz hareketliliğini söyler. Kamera görüntüsü kaydedilmez.

**Python 3.9–3.12 gerekir.** Ana uygulama `baslat.py --goruntu` ile açar. Tek başına çalıştırma (`goruntu_isleme` klasöründen):

| Seçenek (`python server.py …`) | Ne yapar |
|---|---|
| `--camera N` / `--camera http://…/video` / `--camera tarayici` | Kamera numarası, IP kamera adresi ya da telefonun tarayıcısı |
| `--exposure -5 --gamma 2.2` | Loş ortamda 30 FPS için |
| `--no-preview` | Önizleme penceresi açmaz |
| `--guided` | Etiketli kayıt için rehberli soru akışı |
| `--record` | Özellikleri `data/` altına yazar |

**Telefon kamerası:** tarayıcılar kamerayı yalnız HTTPS'te açtığı için sayfa kendinden imzalı sertifikayla çalışır. Telefon ilk açılışta "bağlantı gizli değil" uyarısı verir: Gelişmiş → Devam et. Kart testinde ayrı sayfa gerekmez, kart sayfası kamera iznini de ister.

`GET /latest` ve `ws://…:8001/ws` her saniye şunu verir:

```jsonc
{
  "tur": "goruntu", "t": 1792322522.96,
  "vision": {
    "face_detected": true,
    "blink_rate": 12, "blink_ms": 130,        // dakikadaki kırpma, ortalama süresi
    "gaze_away": 0, "gaze_dir": "merkez",     // son 10 sn'de bakış kaçırma
    "au_events": 2,                           // son 10 sn'de kaş hareketi
    "face_touch": false, "touch_region": null,
    "head_gesture": null, "motion": 0.18, "head_yaw": 0.07, "head_pitch": 0.02
  },
  "olaylar": [[1792322522.41, "kirpma"]],     // kirpma | bakis_kacirma | mikro_ifade | dokunma | bas_jesti
  "vision_score": 0.31,                       // 0..1; kalibrasyon bitene kadar null
  "features": { "smile_std": 0.012 /* … 15 özellik */ },
  "calibrating": false, "calibration_left": 0, "fps": 30.0
}
```

- **Skor:** `0,75 × z(smile_std) + 0,25 × z(furrow_std)`. Sakin < 0,25, artmış < 0,5, yüksek ≥ 0,5. Kalibrasyon `POST /calibrate?sure=60` ile istenir.
- **Dokunma bölgeleri:** ağız, burun, göz, çene, alın, yanak, kulak, saç, boyun.
- `train.py` kişiye özel model eğitir, `evaluate.py` başka kişide dener.

**Kör test (3 kişi, 36 bölüm):** bölüm bazında AUC 1,00 / 0,75 / 0,83. Bir kişiyle eğitilen model başkasında genellemedi (%50–67, şans %50). Bu yüzden görüntü kart tahminine katılmaz.

**Bilinen sorun:** "kaş hareketi" göz kapağına göre ölçüldüğü için göz kırpmalar da çoğu zaman kaş hareketi sayılır.

## 11. Arayüz

React 18, TypeScript, Vite, Tailwind, uPlot. Yalnız backend'le konuşur (REST ve websocket).

| Sayfa | Ne yapılır |
|---|---|
| Genel Bakış | Son durum ve kısayollar |
| Katılımcılar | Soru-cevap oturumu katılımcıları |
| Yeni Oturum → Canlı Ölçüm | Soru-cevap oturumu: kalibrasyon, sorular, canlı grafik |
| Kart Testi | Hazırlık, test yönetimi, sonuç |
| Görüntü İşleme | Canlı kamera değerleri ve kalibrasyon |
| Oturum Özeti | Üstte son kart testinin sonucu ve grafikleri, altta son soru-cevap oturumu |
| Oturum Geçmişi | Bütün kart testleri ve oturumlar; satıra tıklayınca test bitince çıkan sonuç Oturum Özeti'nde açılır (durdurulan testte nedeni yazar) |
| Ayarlar | Süreler, ağırlıklar, şifre, dışa aktarma |

**Kart testi sonucunda:** tahmin ve güven, kart sıralaması, yalnız GSR ve yalnız nabız sıraları, her tur sonundaki tahmin, bütün testin grafiği, kart pencereleri (−8…+9 sn, hesapta kullanılan saniyeler gölgeli) ve görüntü olayları tablosu.

Kodda `src/pages` sayfaları, `src/components` parçaları, `src/services` backend bağlantısını tutar.

## 12. Güvenlik ve kişisel veri

- **Git'e girmeyenler:** `veri_hatti/kayitlar/`, `backend/kart_testleri/`, veri tabanı dosyaları, `backend/.env`, `backend/.gizli_anahtar`, sertifikalar, ekran görüntüleri, `hazir_veri_setleri/`. Nabız, terleme ve yüz verisi kişisel sağlık verisidir ve bu depo herkese açıktır.
- **Giriş:** `/api/login` dışındaki bütün uçlar ve websocket'ler anahtar ister. İmza anahtarı `YALAN_MAKINESI_GIZLI_ANAHTAR` ortam değişkeninden okunur; yoksa ilk açılışta üretilir.
- **CORS** yalnız bu bilgisayardaki sayfalara açıktır.
- **Supabase'te RLS açıktır**, kapatmayın: web API'si tablolara erişemez, backend doğrudan bağlanır.
- Telefon sayfalarının adresindeki `k` anahtarı her açılışta değişir.
- Kart testinde isim yazılmaz, K kodu kullanılır.

## 13. Sonuçlar ve sınırlar

### Hazır veri setleri

Pencereler, ağırlıklar ve eşikler herkese açık saklanan bilgi deneylerinden alındı (OSF: gdfqa, mgbck, xm926). Eğitim kodu `degerlendirme/model/` klasöründedir; veri setleri lisansları izin vermediği için git'te yoktur ([nasıl yeniden üretilir](degerlendirme/README.md#model)). 5 kartta şansla doğru bulma %20, ortalama sıra 3'tür.

| Tur | Doğru bulma | Gizli kartın ortalama sırası | Kişi |
|---|---|---|---|
| 1 | %41 | 2,17 | 146 |
| 3 | %56 | 1,79 | 127 |
| 5 | %62 | 1,63 | 74 |
| 8 | %71 | 1,45 | 74 |

### Kendi testlerimiz

Gerçek kartı bilinen 14 test (11'i 5 tur, 3'ü 3 tur):

| | Bizim | Şansla beklenen |
|---|---|---|
| Doğru tahmin | 5/14 (%36) | %20 |
| Gerçek kart ilk 2 sırada | 11/14 (%79) | %40 |
| Gerçek kart ilk 3 sırada | 13/14 (%93) | %60 |
| Ortalama sıra | 1,93 | 3 |

Şansla 5 ya da daha çok doğru çıkma olasılığı ~%13'tür, yani doğru sayısı tek başına kanıt değildir. İlk 2 sıra sonucu şansla ~%0,4 olasılıkla çıkar; ancak bu ölçü sonuçlar görüldükten sonra seçildi. Sonuç bir **ön bulgudur**.

### Sınırlar

- Az kişi, eşit olmayan ortam ve tur sayısı; testlerin en az ikisinde kişi sistemi biliyordu, birinde sistemi kandırmaya çalıştı.
- Sıcakta ve terli elde GSR alt sınıra iner; yarıda kalan testlerin çoğu bu yüzden durdu.
- Sinyali temiz testlerde de yanlış tahmin oldu; her hata ortama bağlanamaz.
- Bazı kişilerde GSR kartlara çok az tepki verir; o zaman kararı nabız verir.
- Kulak klipsi bir atımı kaçırınca sonraki atım da kaybolabilir.

## 14. Açık konular

- Aynı koşulda (5 tur, serin ve sessiz ortam, içinden "hayır") daha çok kişiyle test.
- Kaş hareketinin göz kırpmadan ayrılması; görüntünün gizli kartı ayırıp ayırmadığının ölçülmesi.
- Görüntü işleme için otomatik test yok.
- Soru-cevap oturumunun ağırlıkları ve nabız yönü veri setleriyle sınanmadı; kart testindeki bulguya göre nabız yönü ters olabilir.
- Windows'ta terminal araçlarının (`degerlendirme/`) okuyucuyu düzgün kapattığı gerçek kartla denenmedi.
