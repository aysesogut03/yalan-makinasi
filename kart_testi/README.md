# Kart testi

5. katman. Saklanan kartı bulma testinin adımları, puanlama ve tahmin. Arayüzdeki test de bu kodu kullanır (`backend/kart_testi_akisi.py` çağırır). Genel belge: [ana README](../README.md), [test düzeni ve hesap 7. bölümde](../README.md#7-kart-testi).

| Dosya | Ne yapar |
|---|---|
| `kart_degerlendir.py` | Puanlama ve tahmin; hesabın yapıldığı tek yer |
| `akis.py` | Testin adımları ve arayüzsüz kart testi |
| `ekran.py`, `ekran.html` | Kartları kişinin telefonunda gösteren sayfa |
| `olcutler.py` | Nabız, GSR ve veri akışı kalite ölçütleri, sensör ön kontrolü |
| `__main__.py` | Kalite raporu |
| `nefes_testi.py`, `gsr_tepki_testi.py` | Sensör kontrol araçları |
| `tests/` | Otomatik testler |

Komutlar proje kökünden, veri hattının Python ortamıyla çalışır:

```
veri_hatti/.venv/bin/python -m kart_testi.akis --adres /dev/cu.usbserial-0001 --ekran
veri_hatti/.venv/bin/python -m kart_testi.kart_degerlendir [KLASÖR] --gizli "kupa 5"
veri_hatti/.venv/bin/python -m unittest discover -s kart_testi -t .
```

Pencereler, ağırlıklar ve sınırlar kendi testlerimize göre değiştirilmez; değişirse sonuçlar karşılaştırılamaz.

Ağırlıklar herkese açık veri setlerinden çıkarıldı. Bu çalışmanın dosyaları (`hazir_veri_setleri/`) yalnız yereldedir, git'te yoktur; sonuçları ana README'nin [13. bölümündedir](../README.md#13-sonuçlar-ve-sınırlar).
