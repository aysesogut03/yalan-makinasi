# KART TESTİ: arayüzden yürütülen kart testi (kuralları README.md, 7. bölüm).
#
#   akis.py       testin adımları: telefon → kalibrasyon → ön kontrol → turlar → bitiş
#   yonetici.py   tek etkin testi tutar; biten testleri okur ve yeniden değerlendirir
#   sonuc.py      tahminin arayüze ve veri tabanına giden özeti
#   sinyal.py     grafiklerin verisi
#   goruntu.py    görüntü kaydı ve kart anına göre görüntü tepkisi (tahmine katılmaz)
#   kayit.py      test klasörünün dosyaları
#   telefon.py    kişinin telefonundaki kart sayfasını açar
#
# Soru sırası, telefon ekranı, ön kontrol, dosya biçimi ve tahmin proje kökündeki degerlendirme/
# katmanından gelir, kopyalanmaz; bu yüzden terminal aracı ile arayüz aynı skoru verir.
#
# Terminal aracından farkı: kendi okuyucusunu açmaz. Seri portu aynı anda yalnızca bir program
# açabilir; sistemin çalışan okuyucusunun canlı kaydı kullanılır. Test bitince test aralığındaki
# ölçümler (±30 sn) backend/kart_testleri/<tarih_saat>/ klasörüne kopyalanır (kişisel veri, git'e girmez).

import yollar  # noqa: F401  (degerlendirme katmanını bulur)
