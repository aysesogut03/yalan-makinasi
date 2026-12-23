# Backend

FastAPI sunucusu: soru-cevap oturumunun sinyal işlemesi (4. katmanın bir parçası; kart testininki `degerlendirme/` klasöründedir), kart testinin arayüze bağlanması ve 6. katman (veri tabanı). Genel belge: [ana README](../README.md), [ayrıntı 9. bölümde](../README.md#9-backend-ve-veri-tabanı).

| Dosya | Ne yapar |
|---|---|
| `main.py`, `servisler.py` | Başlangıç: parçalar yalnız burada oluşturulur ve bağlanır |
| `uygulama.py`, `giris.py`, `schemas.py` | Sunucu, giriş denetimi, istek biçimleri |
| `uclar/` | REST ve websocket uçları, konu başına bir dosya |
| `kart_testi/` | Kart testini yürütür; tahmini `degerlendirme/` katmanından alır |
| `oturum_servisi.py`, `analiz.py` | Soru-cevap oturumu ve analizi (kart testinde kullanılmaz) |
| `kayit_okuyucu.py`, `hazirlik.py` | Canlı kayıt, "Hazır mı?" kutusu |
| `goruntu.py`, `goruntu_sureci.py` | Görüntü işlemeye bağlantı |
| `veritabani.py`, `sinyal_arsivi.py`, `veri_seti.py` | Tablolar, sıkıştırılmış ölçümler, veri seti özeti |
| `sqlite_aktar.py`, `kart_testi_aktar.py`, `yarim_oturumlar.py` | Elle çalıştırılan araçlar |
| `ayarlar.py`, `yollar.py` | Ayarlar, klasör yolları |
| `tests/` | Otomatik testler; sahte ekran, kamera ve geçici veri tabanı kullanır |

`python3 baslat.py` (proje kökünden) açar; uçların listesi http://localhost:8000/docs adresindedir. Testler (proje kökünden):

```
backend/.venv/bin/python -m unittest discover -s backend -t backend
```

`.env`, `kart_testleri/` ve veri tabanı dosyaları git'e girmez.
