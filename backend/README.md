# Backend ve Veri Tabanı

Arayüzün konuştuğu REST API (FastAPI) ve testlerin kaydedildiği veri tabanı.
[Projenin ana README'si](../README.md)

## Veri tabanı nerede?

Ekibin **ortak PostgreSQL veri tabanı Supabase'te** (bölge: Frankfurt). Bütün ekip aynı
veri tabanına bağlanır; kim hangi bilgisayarda test yaparsa yapsın kayıtlar tek yerde toplanır.

- Tabloları görmek: [supabase.com](https://supabase.com) → projeye gir → soldaki **Table Editor**.
  Erişim için proje sahibinden davet iste (**Project Settings → Team**).
- Bağlantı adresi gizlidir ve **git'e girmez**. Her geliştirici kendi `backend/.env` dosyasına koyar.
- `backend/.env` yoksa backend bu bilgisayardaki SQLite dosyasını (`backend/yalan_makinesi.db`)
  kullanır. İnternet yokken deneme yapmak için; bu kayıtlar ekiple paylaşılmaz.

Backend açılırken hangisine bağlandığını yazar:

```
Veritabanı: PostgreSQL (aws-1-eu-central-1.pooler.supabase.com:5432)
```

## Kurulum (ilk kez)

1. Proje sahibinden bağlantı adresini **özel mesajla** iste (gruba yazılmaz, git'e konmaz).
2. `backend/.env` dosyasını oluştur, içine tek satır yaz:
   ```
   DATABASE_URL=postgresql://postgres.<proje>:<şifre>@aws-1-eu-central-1.pooler.supabase.com:5432/postgres
   ```
   Supabase'te adres **Connect → Session pooler** altındadır. "Direct connection" adresi
   (`db.<proje>.supabase.co`) yalnızca IPv6 ile çalışır; çoğu ev internetinde bağlanmaz.
3. Python ortamını kur ve çalıştır:
   ```
   cd backend
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   .venv/bin/uvicorn main:app --port 8000
   ```

Tablolar yoksa backend açılışta kendisi oluşturur.

## Tablolar

| Tablo | İçerik |
|---|---|
| `katilimcilar` | ad, soyad, yaş, cinsiyet, notlar |
| `oturumlar` | katılımcı, başlangıç/bitiş, süre, ortalama nabız ve GSR, normal (kalibrasyon) değerleri, yalan oranı, yalan skoru, ham verinin CSV klasörü (`klasor_adi`) |
| `sorular` | oturum, sıra, metin, tür (`notr` / `kontrol` / `asil`), sorulduğu an (`t`), cevap, GSR ve nabız tepkisi, skor, tepki var mı |
| `veri_seti` | biten her ölçüm için tek satır (`veri_seti.py`, analizden sonra yazılır): yaş, cinsiyet, kalibrasyon süresi ve ortalama GSR / nabız (± sapma), soru sayıları (nötr / kontrol / asıl), kaç soruya DOĞRU / ŞÜPHELİ / YALAN damgası vuruldu ve kaçı ölçülemedi (asıl sorular ayrıca), evet / hayır cevap sayıları, yalan oranı ve skoru, analiz yapılamadıysa nedeni. Excel için: `GET /api/veri-seti.csv` |
| `goruntu_olcumleri` | oturum boyunca saniyede bir görüntü işleme değeri: yüz var mı, ifade skoru, göz kırpma, bakış kaçırma, mikro ifade, yüze dokunma, baş jesti, hareket |

Şema `veritabani.py` içinde tanımlıdır. Zamanlar Unix saniyesidir ve veri hattının CSV'lerindeki
`t` sütunuyla aynı saattir.

**Ham sinyaller** (saniyede 50 GSR ölçümü, ivme/jiroskop, kalp atımları) önce ölçümün yapıldığı
bilgisayarda `veri_hatti/kayitlar/<tarih-saat>/` klasörüne CSV olarak yazılır. Oturum bitince oturum
aralığındaki satırlar sıkıştırılıp `oturum_sinyalleri` tablosuna da yüklenir (`sinyal_arsivi.py`).
Ekipten biri başka bilgisayarda ölçülmüş bir oturumu açtığında grafik ve analiz bu kopyayı indirip
`backend/sinyal_onbellek/` altında kullanır. Bu özellikten önce yapılmış ya da yüklemesi başarısız
olmuş oturumlar, ölçümün yapıldığı bilgisayarda backend bir sonraki açılışında kendiliğinden yüklenir.

| Tablo | İçerik |
|---|---|
| `oturum_sinyalleri` | oturum başına bir satır: `olcumler.csv`, `atimlar.csv`, `olaylar.csv` (oturum ±30 sn) ve `oturum.json`, gzip'li JSON |

## Güvenlik

- Tablolarda RLS açıktır: Supabase'in herkese açık web API'si tablolara erişemez. Backend tablo
  sahibi olarak doğrudan bağlandığı için etkilenmez. Supabase panelinde RLS'yi **kapatmayın**.
- Tablolarda kişisel veri (ad, soyad, fizyolojik ölçümler) var. Supabase projesine yalnızca ekip
  üyelerini davet edin; bağlantı adresini paylaşmayın.

## Yerel kayıtları Supabase'e taşıma

`.env` olmadan yapılan testler o bilgisayardaki SQLite dosyasına yazılır ve ekip onları göremez.
Bu kayıtları ortak veri tabanına **eklemek** için (önce `backend/.env` kurulu olmalı):

```
.venv/bin/python sqlite_aktar.py --dene        # önce neyin ekleneceğine bak, hiçbir şey yazmaz
.venv/bin/python sqlite_aktar.py               # ekle
.venv/bin/python sqlite_aktar.py baska.db      # başka birinin gönderdiği SQLite dosyasını ekle
```

Ortaktaki kayıtlar silinmez, ezilmez. Aynı ad + soyadlı katılımcı varsa o kişiye bağlanır;
zaten aktarılmış oturumlar (`kayit_id` aynı) atlanır, yani iki kez çalıştırmak kayıt çoğaltmaz.
Kimlik numaraları ortakta yeniden verilir. SQLite dosyası yedek olarak yerinde kalır.

## Görüntü işleme

Backend, görüntü işleme sunucusunu (`goruntu_isleme/server.py`, kapı 8001) saniyede bir okur
(`goruntu.py`). Sunucu kapalıysa backend normal çalışır, yalnızca görüntü değerleri boş kalır.
Adres değişecekse `backend/.env`'ye `GORUNTU_URL=http://127.0.0.1:8001` yazılır.

**Kamera kendiliğinden açılır:** Canlı Ölçüm'de "Ölçümü Başlat"a basılınca (`POST
/api/oturumlar/kayit/{kayit_id}/baslat`) sunucu çalışmıyorsa backend onu `goruntu_isleme/.venv`
ile önizleme penceresi olmadan başlatır (`goruntu_sureci.py`), kamera hazır olunca görüntü
kalibrasyonunu Ayarlar'daki kalibrasyon süresiyle başlatır (sunucu açılışta kendiliğinden kalibre olmaz;
sayfa yenilenip aynı oturuma dönülürse yeniden kalibre edilmez). Ölçüm bitince yalnızca kendi açtığı sunucuyu kapatır; `baslat.py
--goruntu` ile açılmış sunucuya dokunmaz. Kamera numarası `.env`'de `GORUNTU_KAMERA` (varsayılan 0);
sunucunun çıktısı `backend/goruntu_sunucusu.log`'a yazılır. Kurulum: `python3 baslat.py --kur --goruntu`.

## Giriş

`/api/login` dışındaki bütün `/api/*` uçları ve websocket'ler giriş anahtarı (JWT, 12 saat) ister:
`Authorization: Bearer <anahtar>` başlığı ya da `?token=<anahtar>` (websocket ve indirme bağlantıları için).
İmza anahtarı ortam değişkeni `YALAN_MAKINESI_GIZLI_ANAHTAR`'dan okunur; yoksa ilk açılışta
`backend/.gizli_anahtar` dosyasına üretilir (git'e girmez). CORS yalnızca bu bilgisayardaki sayfalara
(`localhost` / `127.0.0.1`) açıktır.

## Kart testi

`kart_testi_akisi.py` kart testini yürütür (Kart Testi sayfası, `/api/kart-testi/*`, `WS /ws/kart-testi`).
Ayarlar ve puanlama `veri_hatti/kart_testi_kararlari.txt`'e uyar; skor yalnızca veri hattının
`kart_degerlendir`'i ile hesaplanır, bu yüzden arayüzdeki skor terminal aracıyla birebir aynıdır.
Kayıtlar `backend/kart_testleri/<kayit_id>/` altına yazılır (kişisel sağlık verisi, git'e girmez).
Sinyal kesilmesi backend'de anlaşılır (ESP32 yalnızca veri gönderir): GSR elektrot eşiğinin altı,
2 sn'den uzun atımsızlık ya da canlı klasörün durması. Görüntü test başlarken kaydedilmeye
başlar; kart testinde görüntünün kendi kalibrasyonu yoktur (ifade skoru boş kalır, pencereler
yalnız olaylara ve baş hareketine bakar). Tahmine katılmaz (ağırlık 0).

## Kalibrasyon

Canlı Ölçüm'de kalibrasyon süresi (Ayarlar → Kalibrasyon, varsayılan 60 sn) yalnızca sinyal temizken
işler: veri geliyor, GSR elektrotları parmakta (`elektrot`, canlı akışta) ve nabız alınıyor. Elektrot
takıldıktan sonra GSR'ın oturması için 5 sn beklenir; sinyal birkaç saniyeden uzun kesilirse sayım baştan
başlar. Nabız sensörü çalışmıyorsa operatör "Nabız olmadan devam et" diyebilir. Süre dolunca aralık
`POST /api/oturumlar/kayit/{kayit_id}/kalibrasyon` ile `oturumlar.kalibrasyon_bas/son`'a yazılır ve
`analiz.py` kişinin normal değerlerini yalnızca bu aralıktan hesaplar. İlk soru kalibrasyon bitince açılır.

Oturum veri tabanına "Ölçüme geç"te değil "Ölçümü Başlat"ta yazılır. Eskiden kalan sorusuz yarım
oturumlar için: `.venv/bin/python yarim_oturumlar.py` (listeler), `--sil` (siler).

| Uç | Ne yapar |
|---|---|
| `GET /api/goruntu/durum` | bağlı mı, hangi oturuma kaydediyor, son değerler |
| `POST /api/goruntu/kalibre` | kişinin baz çizgisini yeniden alır (Ayarlar'daki kalibrasyon süresi) |
| `WS /ws/goruntu` | arayüz için saniyede bir aynı durum |
| `GET /api/oturumlar/{id}/goruntu` | oturumun görüntü zaman serisi ve soru soru görüntü tepkisi |

Görüntü tepkisi: sorudan 1-10 sn sonraki ortalama ifade skorunun ya da sorudan sonraki 10 sn'deki
göz kaçırma sayısının, ilk asıl sorudan önceki normal değere göre z-skoru (hangisi büyükse). Bu
yüzden canlı soru sonucu soru sorulduktan 11 sn sonra çıkar. Görüntü z'si tek başına eşiği
(`tepki_esigi`) geçerse soru en az ŞÜPHELİ damgası alır. Bu z-skoru `analiz.py`'deki soru skoruna katılır:
`0.55 × GSR z + 0.25 × nabız z + 0.20 × görüntü z`. Ölçülemeyen sinyal çıkarılır ve kalan
ağırlıklar yeniden ölçeklenir (görüntü kapalıysa eskisi gibi yalnızca GSR ve nabız). Görüntü,
GSR ve nabız ikisi de yoksa tek başına karar vermez.
