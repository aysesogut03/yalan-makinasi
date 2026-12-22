# KART TESTİ: Gizli kartı bulan testin çekirdeği ve sensörleri test öncesi sınayan araçlar.
#
# BU KLASÖR (kart_testi/): Okuyucunun yazdığı kayıt klasörünü (kayitlar/<tarih>/) okur, nabız ve
#   GSR sinyalinin kalitesini ölçer ve "uygun / zayıf / uygun değil" diye rapor verir.
#
# AYRINTI: Ölçütler hazir_veri_setleri/README.md'deki "Sensör testi kuralı"ndan gelir: 2–3 dk
#   kıpırdamadan alınan kayıtta ardışık atım aralığı farklarının sapması ≤ 110 ms ise nabız
#   modelde tam kullanılır, 110–150 ms zayıf, 150 ms üstü güvenilmez, 20 ms altı atımların
#   gerçek değil üretilmiş olduğunu gösterir. GSR gürültüsü 10 mV'a kadar sorun değildir.
#   Atım temizleme kuralı backend/analiz.py'deki temiz_nabiz ile aynıdır (kod alınmaz, kural
#   aynen uygulanır). Okuyucuya dokunmaz; yalnızca onun yazdığı dosyaları okur.
#     olcutler.py          ölçümler ve kararlar (dosya okumaz, yalnızca sayılarla çalışır)
#     __main__.py          kayıt klasörünü okur, olcutler.py'yi çağırır, raporu yazar
#     akis.py              arayüz olmadan kart testi: kaydı açar, soru anlarını sorular.csv'ye yazar
#     ekran.py, ekran.html kartları kişinin önündeki ekranda (bilgisayar ya da telefon) gösterir
#     kart_degerlendir.py  kart testini modelin kurallarıyla değerlendirir: gizlenen kart ayrılıyor mu
#     nefes_testi.py       yavaş nefes testi: kulak klipsi nabızdaki hızlı değişimi yakalıyor mu
#     gsr_tepki_testi.py   derin nefes testi: GSR bu kişide tepki veriyor mu
#   Kullanım (proje kökünden):
#     veri_hatti/.venv/bin/python -m kart_testi                     en son kayıt
#     veri_hatti/.venv/bin/python -m kart_testi veri_hatti/kayitlar/2026-12-16_14-03-10
#     veri_hatti/.venv/bin/python -m kart_testi --bas 60 --sure 180     yalnızca 60.–240. saniyeler

from pathlib import Path

VERI_HATTI = Path(__file__).resolve().parent.parent / "veri_hatti"
KAYITLAR = VERI_HATTI / "kayitlar"
