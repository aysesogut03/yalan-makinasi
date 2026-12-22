# Backend

FastAPI sunucusu: 4. katman (sinyal işleme), kart testinin arayüze bağlanması ve 6. katman (veri tabanı). Genel belge: [ana README](../README.md), [ayrıntı 9. bölümde](../README.md#9-backend-ve-veri-tabanı).

| Dosya | Ne yapar |
|---|---|
| `main.py`, `schemas.py`, `auth.py` | Uçlar, istek biçimleri, giriş |
| `kart_testi_akisi.py` | Kart testini yürütür; tahmini `kart_testi/` klasöründen alır |
| `analiz.py` | Soru-cevap oturumunun analizi (kart testinde kullanılmaz) |
| `kayit_okuyucu.py`, `kart.py`, `hazirlik.py` | Canlı kayıt, ESP32'ye giden satırlar, "Hazır mı?" kutusu |
| `goruntu.py`, `goruntu_sureci.py` | Görüntü işlemeye bağlantı |
| `veritabani.py`, `sinyal_arsivi.py`, `veri_seti.py` | Tablolar, sıkıştırılmış ölçümler, veri seti özeti |
| `sqlite_aktar.py`, `kart_testi_aktar.py`, `yarim_oturumlar.py` | Elle çalıştırılan araçlar |
| `ayarlar.py`, `database.py` | Ayarlar, sunucu durumu |

`python3 baslat.py` (proje kökünden) açar; uçların listesi http://localhost:8000/docs adresindedir. `.env`, `kart_testleri/` ve veri tabanı dosyaları git'e girmez.
