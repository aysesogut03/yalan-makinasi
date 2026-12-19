import csv
import json
import time
from collections import deque
from pathlib import Path

from analiz import ATIM_MAX_SN, ATIM_MIN_SN, ELEKTROT_YOK_MV  # bunun üstü: GSR elektrotları parmakta değil

KAYIT_DIZINI = Path(__file__).resolve().parent.parent / "veri_hatti" / "kayitlar"
BAYAT_SN = 3
NABIZ_PENCERE_SN = 10
NABIZ_TUTMA_SN = 6     # son geçerli nabız bu kadar süre ekranda tutulur
NABIZ_YUMUSATMA = 0.3  # üstel ortalama katsayısı (küçük = daha sakin)
MIN_KAYIT_BAYT = 100000
# ESP32 veri işlemez, yalnızca gönderir; kesilmeyi burada ham akıştan buluruz. Eşik, kart kodundaki
# NABIZ_YOK kuralıyla aynı (veri_hatti/README.md, 4. bölüm): 2 saniyedir atım gelmediyse nabız kesik.
NABIZ_KESIK_SN = 2.0


def sayi(deger):
    try:
        return float(str(deger).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None


def oturum_klasorleri():
    if not KAYIT_DIZINI.exists():
        return []
    return sorted(k for k in KAYIT_DIZINI.iterdir() if k.is_dir())


def canli_mi(klasor):
    try:
        return time.time() - (klasor / "olcumler.csv").stat().st_mtime < 10
    except OSError:
        return False


def en_guncel_oturum():
    klasorler = oturum_klasorleri()
    for klasor in reversed(klasorler):
        try:
            boyut = (klasor / "olcumler.csv").stat().st_size
        except OSError:
            continue
        if boyut > MIN_KAYIT_BAYT or canli_mi(klasor):
            return klasor
    return klasorler[-1] if klasorler else None


def oturum_meta(klasor):
    try:
        with open(klasor / "oturum.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def csv_oku(yol):
    try:
        with open(yol, "r", encoding="utf-8-sig", newline="") as f:
            return [satir for satir in csv.DictReader(f) if satir]
    except OSError:
        return []


def _atim_araliklari(zamanlar):
    # analiz.py ve veri hattıyla (kalite/olcutler.py) aynı sınır: 0.33-1.5 sn (40-180 bpm)
    return [b - a for a, b in zip(zamanlar, zamanlar[1:]) if ATIM_MIN_SN <= b - a <= ATIM_MAX_SN]


def nabiz_tahmini(atimlar, simdi):
    """Son ~10 sn'deki atımlardan nabız. Aralıklar 0.33-1.5 sn (40-180 bpm) olmalı;
    medyandan %30'dan fazla sapan aralıklar (kaçan ya da çift sayılan atım) atılır."""
    son = [t for t in atimlar if simdi - t <= NABIZ_PENCERE_SN]
    if len(son) < 3:
        return None
    aralik = [b - a for a, b in zip(son, son[1:]) if ATIM_MIN_SN <= b - a <= ATIM_MAX_SN]
    if len(aralik) < 2:
        return None
    med = sorted(aralik)[len(aralik) // 2]
    temiz = [x for x in aralik if abs(x - med) <= 0.3 * med]
    if len(temiz) < 2:
        return None
    temiz.sort()
    return 60 / temiz[len(temiz) // 2]


def oturum_ozeti(klasor):
    olcum = csv_oku(klasor / "olcumler.csv")
    atim = csv_oku(klasor / "atimlar.csv")
    zaman = [z for z in (sayi(r.get("t")) for r in olcum) if z is not None]
    gsr = [g for g in (sayi(r.get("gsr_mv")) for r in olcum) if g is not None]
    atim_t = [z for z in (sayi(r.get("t")) for r in atim) if z is not None]
    aralik = _atim_araliklari(atim_t)
    return {
        "ortalama_bpm": round(60 / (sum(aralik) / len(aralik)), 1) if aralik else 0.0,
        "ortalama_gsr": round(sum(gsr) / len(gsr), 1) if gsr else 0.0,
        "sure_sn": round(zaman[-1] - zaman[0], 1) if len(zaman) > 1 else 0.0,
        "olcum_sayisi": len(olcum),
        "atim_sayisi": len(atim),
    }


class _DosyaTakipci:
    def __init__(self, yol):
        self.yol = yol
        self.konum = 0
        self.baslik = None
        self.artik = ""

    def yeni_satirlar(self):
        try:
            with open(self.yol, "rb") as f:
                f.seek(self.konum)
                veri = f.read()
        except OSError:
            return []
        self.konum += len(veri)
        satirlar = (self.artik + veri.decode("utf-8", errors="ignore")).split("\n")
        self.artik = satirlar.pop()
        sonuc = []
        for satir in satirlar:
            satir = satir.strip("\r")
            if not satir:
                continue
            alanlar = next(csv.reader([satir]))
            if self.baslik is None:
                self.baslik = [a.lstrip("\ufeff").strip() for a in alanlar]
                continue
            sonuc.append(dict(zip(self.baslik, alanlar)))
        return sonuc


class CanliOkuyucu:
    def __init__(self, klasor, oynat=False):
        self.oynat = oynat
        self._olcum = _DosyaTakipci(klasor / "olcumler.csv")
        self._atim = _DosyaTakipci(klasor / "atimlar.csv")
        self._bek_olcum = deque()
        self._bek_atim = deque()
        self._sanal_t = None
        self._atimlar = deque(maxlen=40)
        self._nabiz = None
        self._nabiz_t = None
        self._son_gsr = None
        self._son_t = 0.0
        self._son_gelis = 0.0

    @property
    def bitti(self):
        return self.oynat and self._sanal_t is not None and not self._bek_olcum

    def _al(self, bekleyen):
        alinan = []
        while bekleyen and (sayi(bekleyen[0].get("t")) or 0.0) <= self._sanal_t:
            alinan.append(bekleyen.popleft())
        return alinan

    def _isle(self, olcum, atim):
        for r in olcum:
            t, gsr = sayi(r.get("t")), sayi(r.get("gsr_mv"))
            if t is None or gsr is None:
                continue
            self._son_t, self._son_gsr, self._son_gelis = t, gsr, time.monotonic()
        for r in atim:
            t = sayi(r.get("t"))
            if t is not None:
                self._atimlar.append(t)

    def ilerle(self):
        olcum = self._olcum.yeni_satirlar()
        atim = self._atim.yeni_satirlar()
        if self.oynat:
            self._bek_olcum.extend(olcum)
            self._bek_atim.extend(atim)
            if self._sanal_t is None:
                if not self._bek_olcum:
                    return
                self._sanal_t = (sayi(self._bek_olcum[0].get("t")) or 0.0) + 20
            else:
                self._sanal_t += 1.0
            olcum = self._al(self._bek_olcum)
            atim = self._al(self._bek_atim)
        self._isle(olcum, atim)

    def _guncel_nabiz(self):
        """Nabız her ölçümde yeniden hesaplanmaz, yumuşatılır ve son geçerli değer kısa bir
        süre tutulur; böylece ekranda gelip gitmez. Parmak sensörden çekilince atım gelmez ve
        NABIZ_TUTMA_SN sonra None döner (arayüz "--" gösterir), uydurma değer gösterilmez."""
        yeni = nabiz_tahmini(list(self._atimlar), self._son_t)
        if yeni is not None:
            if self._nabiz is None or abs(yeni - self._nabiz) > 40:
                self._nabiz = yeni
            else:
                self._nabiz += NABIZ_YUMUSATMA * (yeni - self._nabiz)
            self._nabiz_t = self._son_t
        son_atim = self._atimlar[-1] if self._atimlar else None
        if self._nabiz is None or son_atim is None or self._son_t - son_atim > NABIZ_TUTMA_SN:
            self._nabiz = None
            return None
        return round(self._nabiz)

    def nokta(self):
        if self._son_gsr is None or time.monotonic() - self._son_gelis > BAYAT_SN:
            return None
        # GSR varsa nokta her zaman gönderilir; nabız hesaplanamıyorsa (parmak sensörde
        # değilse) None olur ve arayüz onu "--" olarak gösterir.
        nabiz = self._guncel_nabiz()
        son_atim = self._atimlar[-1] if self._atimlar else None
        atimsiz = None if son_atim is None else max(0.0, self._son_t - son_atim)
        return {
            "timestamp": round(self._son_t * 1000),
            "heartRate": nabiz,
            "ppg": nabiz,
            "gsr": round(self._son_gsr, 1),
            # Kalibrasyon için: GSR elektrotları parmakta mı (açık devrede ~2050 mV okunur)
            "elektrot": self._son_gsr < ELEKTROT_YOK_MV,
            # Kesilme: son atımdan bu yana geçen süre (atım hiç gelmediyse null) ve 2 sn'yi aştı mı
            "atimsiz_sn": None if atimsiz is None else round(atimsiz, 1),
            "nabiz_kesik": atimsiz is None or atimsiz > NABIZ_KESIK_SN,
        }
