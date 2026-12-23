# YOLLAR: backend'in kullandığı klasörler ve değerlendirme katmanının içe aktarılması.
#
# Değerlendirme katmanı (degerlendirme/) proje kökündedir, backend ise kendi klasöründen çalışır.
# Kök klasör yalnızca burada Python'un arama yoluna eklenir; onu kullanan dosyalar önce yollar'ı
# içe aktarır.

import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
KOK = BACKEND.parent
KAYIT_DIZINI = KOK / "veri_hatti" / "kayitlar"          # veri hattının canlı kayıtları
KART_TESTI_DIZINI = BACKEND / "kart_testleri"           # biten kart testleri (kişisel veri, git'e girmez)
SERTIFIKA_MODULU = KOK / "goruntu_isleme" / "yerel_sertifika.py"

if str(KOK) not in sys.path:
    sys.path.append(str(KOK))
