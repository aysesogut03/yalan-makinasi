# Teste hazır mı? Test açılmadan önce ESP, nabız, GSR ve kamerayı gösterir (Kart Testi
# sayfasındaki "Hazır mı?" kutusu ve bütün sayfalardaki üst çubuk rozeti).
#
# Veri hattının canlı kayıt klasöründen yalnızca yeni satırlar okunur (dosya baştan okunmaz),
# son 60 sn bellekte tutulur. Hazır kararı testin ön kontrolüyle aynıdır (kart_testi.olcutler.on_kontrol):
# kutu "Teste hazır" diyorsa test başlayınca ön kontrol de geçer.

import statistics as st
import threading
import time
from collections import deque

from kart_testi_akisi import on_kontrol, kt
from kayit_okuyucu import KAYIT_DIZINI, _DosyaTakipci, canli_mi, en_guncel_oturum, sayi
from analiz import ELEKTROT_YOK_MV

TUTMA_SN = 60
VERI_TAZE_SN = 3          # son ölçüm bundan eskiyse veri gelmiyor sayılır
KACAN_PENCERE_SN = 30     # kaçan atım sayısı bu sürede
KACAN_KAT = 1.4           # ortanca aralığın 1,4 katından uzun aralık = kaçan atım
EGIM_PENCERE_SN = 15      # GSR oturdu mu: son 15 sn'deki eğim
OTURDU_MV_SN = 3.0        # eğim bundan küçükse GSR oturmuş sayılır
NABIZ_KESIK_SN = 2.0      # son atımdan bu yana; ESP'nin NABIZ_YOK kuralıyla aynı


class _Izleyici:
    def __init__(self):
        self._kilit = threading.Lock()
        self._klasor = None
        self._olcum = self._atim = None
        self._gsr: deque[tuple[float, float]] = deque()
        self._atimlar: deque[float] = deque()
        self._son_gelis = 0.0

    def _ilerle(self, klasor):
        if klasor != self._klasor:
            self._klasor = klasor
            self._olcum = _DosyaTakipci(klasor / "olcumler.csv")
            self._atim = _DosyaTakipci(klasor / "atimlar.csv")
            self._gsr.clear()
            self._atimlar.clear()
        for r in self._olcum.yeni_satirlar():
            t, g = sayi(r.get("t")), sayi(r.get("gsr_mv"))
            if t is not None and g is not None:
                self._gsr.append((t, g))
                self._son_gelis = time.time()
        for r in self._atim.yeni_satirlar():
            t = sayi(r.get("t"))
            if t is not None:
                self._atimlar.append(t)
        if self._gsr:
            sinir = self._gsr[-1][0] - TUTMA_SN
            while self._gsr and self._gsr[0][0] < sinir:
                self._gsr.popleft()
            while self._atimlar and self._atimlar[0] < sinir:
                self._atimlar.popleft()

    def durum(self, goruntu=None) -> dict:
        with self._kilit:
            klasor = en_guncel_oturum()
            canli = klasor is not None and canli_mi(klasor)
            if canli:
                self._ilerle(klasor)
            veri = canli and time.time() - self._son_gelis < VERI_TAZE_SN and bool(self._gsr)
            return _hesapla(veri, list(self._gsr), list(self._atimlar), _okuyucu_acik(), goruntu)


def _okuyucu_acik() -> bool:
    """Veri hattı (okuyucu) çalışıyor mu: bağlantı dosyası taze ya da canlı klasör yazılıyor."""
    try:
        return time.time() - (KAYIT_DIZINI / "baglanti.json").stat().st_mtime < 10
    except OSError:
        return False


def kacan_atim(atimlar: list[float], son_t: float) -> tuple[int, int]:
    """Son KACAN_PENCERE_SN içindeki (atım sayısı, kaçan atım sayısı)."""
    son = [t for t in atimlar if t >= son_t - KACAN_PENCERE_SN]
    araliklar = [b - a for a, b in zip(son, son[1:]) if b > a]
    if len(araliklar) < 3:
        return len(son), 0
    orta = st.median(araliklar)
    return len(son), sum(1 for d in araliklar if d > KACAN_KAT * orta)


def _hesapla(veri: bool, gsr: list[tuple[float, float]], atimlar: list[float], okuyucu: bool, goruntu) -> dict:
    eksikler: list[str] = []
    # Veri hattı bağlıyken bağlantı dosyasını yenilemez: veri geliyorsa açıktır
    sonuc: dict = {"esp": {"okuyucu": okuyucu or veri, "veri": veri}}
    if not veri:
        eksikler.append("ESP'den veri gelmiyor: ESP takılı ve veri hattı (baslat.py) açık mı?")
        sonuc["nabiz"] = sonuc["gsr"] = None
    else:
        son_t = gsr[-1][0]
        # Nabız
        atim_sayisi, kacan = kacan_atim(atimlar, son_t)
        atimsiz = None if not atimlar else max(0.0, son_t - atimlar[-1])
        klips = atimsiz is not None and atimsiz <= NABIZ_KESIK_SN
        son10 = [t for t in atimlar if t >= son_t - 10]
        ara = [b - a for a, b in zip(son10, son10[1:]) if 0.33 <= b - a <= 1.5]
        bpm = round(60 / st.median(ara)) if klips and len(ara) >= 2 else None
        sonuc["nabiz"] = {"klips": klips, "bpm": bpm, "atim_30sn": atim_sayisi, "kacan_30sn": kacan,
                          "atimsiz_sn": None if atimsiz is None else round(atimsiz, 1)}
        # GSR
        mv = gsr[-1][1]
        elektrot = mv < ELEKTROT_YOK_MV
        pencere = [(t, g) for t, g in gsr if t >= son_t - EGIM_PENCERE_SN]
        egim = _egim(pencere) if elektrot and len(pencere) >= 10 and pencere[-1][0] - pencere[0][0] >= 5 else None
        sonuc["gsr"] = {"elektrot": elektrot, "mv": round(mv), "egim_mv_sn": None if egim is None else round(egim, 1),
                        "oturdu": None if egim is None else abs(egim) < OTURDU_MV_SN}
        # Testin ön kontrolüyle aynı karar (kart_testi.olcutler.on_kontrol), aynı pencere
        sure = min(kt.ON_KONTROL_SN, son_t - gsr[0][0])
        son_gsr = [g for t, g in gsr if t >= son_t - sure]
        eksikler += [s[0].upper() + s[1:] for s in on_kontrol(son_gsr, sum(1 for t in atimlar if t >= son_t - sure), sure)]
        if not klips:
            eksikler.append("Nabız gelmiyor: kulak klipsi takılı mı?")
        if elektrot and egim is None:
            eksikler.append("GSR yeni geldi: oturup oturmadığı birkaç saniye içinde belli olacak")
        if elektrot and egim is not None and abs(egim) >= OTURDU_MV_SN:
            eksikler.append(f"GSR henüz oturmadı (saniyede {egim:+.0f} mV kayıyor): birkaç saniye bekleyin")
    g = goruntu.durum() if goruntu is not None else None
    yuz = bool((((g or {}).get("son") or {}).get("vision") or {}).get("face_detected"))
    sonuc["kamera"] = {"bagli": bool(g and g.get("bagli")), "yuz_var": yuz}   # test için şart değil
    sonuc["eksikler"] = list(dict.fromkeys(eksikler))      # aynı uyarı iki kez yazılmasın
    sonuc["hazir"] = not sonuc["eksikler"]
    return sonuc


def _egim(noktalar: list[tuple[float, float]]) -> float:
    """En küçük kareler doğrusunun eğimi (mV/sn)."""
    n = len(noktalar)
    ort_t = sum(t for t, _ in noktalar) / n
    ort_g = sum(g for _, g in noktalar) / n
    pay = sum((t - ort_t) * (g - ort_g) for t, g in noktalar)
    payda = sum((t - ort_t) ** 2 for t, _ in noktalar)
    return pay / payda if payda else 0.0


izleyici = _Izleyici()
