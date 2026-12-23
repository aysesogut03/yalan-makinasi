# BAŞLANGIÇ: backend'in parçaları yalnızca burada oluşturulur ve birbirine bağlanır.
# Çalıştıran: baslat.py (uvicorn main:app).

import goruntu
import goruntu_sureci
import veritabani as vt
from hazirlik import HazirlikIzleyici
from kart_testi.telefon import telefon_ekrani_ac
from kart_testi.yonetici import KartTestiYoneticisi
from kayit_okuyucu import canli_klasor
from oturum_servisi import OturumServisi
from servisler import Servisler
from uygulama import uygulama_olustur
from yollar import KART_TESTI_DIZINI, KAYIT_DIZINI


def servisleri_kur() -> Servisler:
    # Tablolar yoksa oluşturulur. backend/.env'de DATABASE_URL varsa ekibin ortak
    # PostgreSQL'i (Supabase), yoksa bu bilgisayardaki SQLite dosyası kullanılır.
    vt.kur()
    print("Veritabanı:", vt.nerede())
    # Görüntü sunucusu (goruntu_isleme/server.py) arka planda okunur; kapalıysa sorun değil.
    # Kamera "Ölçümü Başlat"ta ve kart testinde açılır; yalnızca kendi açtığı kapatılır.
    istemci = goruntu.GoruntuIstemcisi(vt)
    kamera = goruntu_sureci.GoruntuSureci(istemci.adres)
    return Servisler(
        vt=vt, goruntu=istemci, kamera=kamera, hazirlik=HazirlikIzleyici(),
        oturumlar=OturumServisi(vt, goruntu=istemci, kamera=kamera, kayit_dizini=KAYIT_DIZINI),
        kart_testleri=KartTestiYoneticisi(vt, dizin=KART_TESTI_DIZINI, ekran_ac=telefon_ekrani_ac,
                                          canli_klasor=canli_klasor, goruntu=istemci, kamera=kamera),
    )


app = uygulama_olustur(servisleri_kur())
