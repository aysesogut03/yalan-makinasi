# Kişinin telefonundaki kart sayfasını açar. Sayfa HTTPS olsun diye (telefonun kamerası yalnız
# HTTPS'te açılır) görüntü işlemenin sertifikasını kullanır.

import importlib.util

from degerlendirme.ekran import VARSAYILAN_KAPI, Ekran
from yollar import SERTIFIKA_MODULU


def _sertifika():
    """Kart sayfası HTTPS olsun diye (telefonun kamerası yalnız HTTPS'te açılır) görüntü işlemenin
    sertifikası; telefon iki sayfa için aynı sertifikayı bir kez onaylar. Üretilemezse None (HTTP)."""
    try:
        tanim = importlib.util.spec_from_file_location("yerel_sertifika", SERTIFIKA_MODULU)
        modul = importlib.util.module_from_spec(tanim)
        tanim.loader.exec_module(modul)
        return modul.ensure_cert(modul.lan_ip())
    except Exception as hata:          # cryptography yoksa: kartlar yine gösterilir, kamera açılmaz
        print(f"Kart sayfası HTTP açılıyor (sertifika üretilemedi: {hata})", flush=True)
        return None


def telefon_ekrani_ac(bildir, kare=None, kamera_istenir=None) -> Ekran:
    """bildir(mesaj): ekranın uyarıları; kare(jpeg): telefon kamerasının kareleri;
    kamera_istenir(): sayfa Başla'da kamerayı açsın mı."""
    return Ekran(VARSAYILAN_KAPI, bildir=bildir, sertifika=_sertifika(), kare=kare, kamera_istenir=kamera_istenir)
