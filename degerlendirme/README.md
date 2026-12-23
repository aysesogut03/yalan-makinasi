# Değerlendirme

5. katman. Testin adımları, puanlama, tahmin ve sinyal kalitesi. Şu an yürüttüğü test, saklanan kartı bulma testidir. Arayüzdeki test de bu kodu kullanır (`backend/kart_testi/` çağırır). Genel belge: [ana README](../README.md), [test düzeni ve hesap 7. bölümde](../README.md#7-kart-testi).

| Dosya | Ne yapar |
|---|---|
| `kart_degerlendir.py` | Puanlama ve tahmin; hesabın yapıldığı tek yer |
| `akis.py` | Arayüzsüz (terminalden) kart testi |
| `kartlar.py` | Kartlar, deste, tampon seçimi ve gösterim sırası |
| `kayit_dosyalari.py` | Testin dosyaları (`sorular.csv`, `kart_testi.json`) |
| `okuyucu_sureci.py` | Terminal araçları için veri hattını açıp kapatır |
| `ekran.py`, `ekran.html` | Kartları kişinin telefonunda gösteren sayfa |
| `olcutler.py` | Nabız, GSR ve veri akışı kalite ölçütleri, sensör ön kontrolü |
| `__main__.py` | Kalite raporu |
| `nefes_testi.py`, `gsr_tepki_testi.py` | Sensör kontrol araçları |
| `model/` | Ağırlıkların nasıl çıkarıldığı (aşağıda) |
| `tests/` | Otomatik testler |

Komutlar proje kökünden, veri hattının Python ortamıyla çalışır:

```
veri_hatti/.venv/bin/python -m degerlendirme.akis --adres /dev/cu.usbserial-0001 --ekran
veri_hatti/.venv/bin/python -m degerlendirme.kart_degerlendir [KLASÖR] --gizli "kupa 5"
veri_hatti/.venv/bin/python -m unittest discover -s degerlendirme -t .
```

Pencereler, ağırlıklar ve sınırlar kendi testlerimize göre değiştirilmez; değişirse sonuçlar karşılaştırılamaz.

## Model

Test sırasında bir model dosyası yüklenmez: öğrenilen iki ağırlık (GSR 0,33, nabız 0,67) ve sınırlar `kart_degerlendir.py`'de sabit yazar. `model/` klasörü bu sayıların nereden geldiğini gösterir ve yeniden üretir.

- **Yöntem:** lojistik regresyon; girdiler kişinin GSR ve nabız z-skorları, etiket "gizlenen kart mı". Tepkiler sistemin kendi formülüyle hesaplanır.
- **Veri:** üç açık deney, 220 kişi, 11.758 soru: [gdfqa](https://osf.io/gdfqa/), [mgbck](https://osf.io/mgbck/), [xm926](https://osf.io/xm926/).
- **Doğrulama:** kişi bazında 5 parçalı; ayrıca her veri seti, hiç kullanılmadan öğrenilen ağırlıklarla denenir (`sizintisiz_sonuc.txt`).

Veri setleri (2,6 GB) git'te **yoktur**: açık lisansları olmadığı için dağıtılamaz. Yeniden üretmek isteyen, OSF'ten şu klasörlere indirir: `hazir_veri_setleri/1_ocular_CIT_gdfqa`, `2_hide_or_seek_mgbck`, `7_orienting_inhibition_xm926`. Sonra bu klasördeki `model/` içinden, `requirements.txt` kurulu bir Python ile (yaklaşık 3 dakika):

```
python cikar.py          # veri setlerinden tepkiler
python egit.py           # yöntem ve pencere karşılaştırması
python sinir.py          # ağırlıklar ve sınırlar → model.json
python tur.py            # tur sayısına göre başarı (ana README'deki tablo)
python guven.py          # güven grupları (0,3 / 0,7)
python sizintisiz.py     # ezber denetimi
```

Başarı tabloları ana README'nin [13. bölümündedir](../README.md#13-sonuçlar-ve-sınırlar).
