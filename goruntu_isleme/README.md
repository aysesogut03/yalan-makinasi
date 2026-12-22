# Görüntü işleme

3. katman. Kameradan göz kırpma, bakış, baş hareketi, mimik ve yüze dokunma değerlerini çıkarır. Yalan hükmü vermez, kart tahminine katılmaz; kamera görüntüsü kaydedilmez. Genel belge: [ana README](../README.md), [ayrıntı 10. bölümde](../README.md#10-görüntü-işleme).

| Dosya | Ne yapar |
|---|---|
| `server.py` | Kamera sunucusu; değerleri saniyede bir yayınlar |
| `vision.py`, `features.py` | Yüz ve el analizi, özellikler |
| `hud.py` | Önizleme penceresi |
| `phone.py`, `phone.html`, `yerel_sertifika.py` | Telefonu kamera olarak kullanma |
| `sahte_sunucu.py` | Kamerasız sahte veri |
| `guided.py`, `train.py`, `evaluate.py` | Etiketli kayıt, kişiye özel model eğitimi ve deneme |

Python 3.9–3.12 gerekir. Proje kökünden `python3 baslat.py --kur --goruntu` kurar, `python3 baslat.py --goruntu` bütün sistemle açar.
