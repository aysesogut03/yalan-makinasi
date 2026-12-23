# Veri hattı

2. katman. ESP32'den gelen satırları zaman damgalı kayıtlara çevirir, dosyaya yazar ve canlı yayınlar. Puanlama, tahmin ve model burada **yoktur**; onlar [degerlendirme/](../degerlendirme/README.md) klasöründedir. Genel belge: [ana README](../README.md), [ayrıntı 4., 5. ve 6. bölümlerde](../README.md#6-veri-hattı).

| Klasör | Ne yapar |
|---|---|
| `okuyucu/` | ESP32 satırlarını okur: bağlantı → ayrıştırma → dönüştürme → dağıtım |
| `simulator/` | Sahte ESP32; donanım yokken aynı satırları üretir |
| `sozlesme/` | Diğer katmanlara verilen kayıt tipleri ve kurallar |
| `tests/` | Otomatik testler |
| `kayitlar/` | Kayıtlar (kişisel veri, git'e girmez) |

Bu klasörden:

```
python3 -m simulator                                          # sahte ESP32
.venv/bin/python -m okuyucu                                   # sahte ESP32'ye bağlanır
.venv/bin/python -m okuyucu --adres /dev/cu.usbserial-0001    # gerçek kart
.venv/bin/python -m unittest                                  # testler
```
