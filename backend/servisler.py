# SERVİSLER: uçların kullandığı parçalar. main.py gerçeklerini, testler sahtelerini verir.

from dataclasses import dataclass
from typing import Any


@dataclass
class Servisler:
    vt: Any                 # veri tabanı (veritabani modülü ya da aynı fonksiyonları olan bir nesne)
    goruntu: Any            # goruntu.GoruntuIstemcisi
    kamera: Any             # goruntu_sureci.GoruntuSureci
    hazirlik: Any           # hazirlik.HazirlikIzleyici
    oturumlar: Any          # oturum_servisi.OturumServisi
    kart_testleri: Any      # kart_testi.yonetici.KartTestiYoneticisi
