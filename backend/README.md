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

Şema `veritabani.py` içinde tanımlıdır. Zamanlar Unix saniyesidir ve veri hattının CSV'lerindeki
`t` sütunuyla aynı saattir.

**Ham sinyaller** (saniyede 50 GSR ölçümü, kalp atımları) veri tabanında değil, ölçümün yapıldığı
bilgisayarda `veri_hatti/kayitlar/<tarih-saat>/` klasöründe CSV olarak durur.

## Güvenlik

- Tablolarda RLS açıktır: Supabase'in herkese açık web API'si tablolara erişemez. Backend tablo
  sahibi olarak doğrudan bağlandığı için etkilenmez. Supabase panelinde RLS'yi **kapatmayın**.
- Tablolarda kişisel veri (ad, soyad, fizyolojik ölçümler) var. Supabase projesine yalnızca ekip
  üyelerini davet edin; bağlantı adresini paylaşmayın.

## Yerel kayıtları Supabase'e taşıma

SQLite'ta biriken kayıtları ortak veri tabanına aktarmak için (yalnızca Supabase tarafı boşken çalışır):

```
.venv/bin/python sqlite_aktar.py
```
