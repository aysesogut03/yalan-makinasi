# Kart testinin grafik verisi: testin tamamının GSR ve nabız serisi, her kartın penceresi.

import bisect
import time
from pathlib import Path

from degerlendirme import kart_degerlendir as kd

from .goruntu import GORUNTU_ONCE, GORUNTU_SIRASINDA, GORUNTU_SONRA, goruntu_oku, goruntu_tepkisi
from .kayit import PAY_SN, csv_oku

PENCERE = (-8.0, 9.0)     # kart ekranı: kart anının 8 sn öncesinden 9 sn sonrasına (görüntü tabanı -8..-2)
ADIM = 0.1                # pencerelerin ortak zaman ızgarası (5 kartın ortalama eğrisi için)
HAZIR_SN = 9.0            # kartın tepkisi kart anından bu kadar sonra hesaplanabilir
NABIZ_TUTMA_SN = 3.0      # ızgarada son nabız değeri bu kadar süre geçerli sayılır


def sinyal(klasorler: list[Path], gosterimler: list[dict], bas: float, son: float,
           goruntu_klasoru: Path | None = None) -> dict:
    """Testin tamamının GSR ve nabız serisi (GSR saniyede 5 nokta) ve her gösterimin kart penceresi.
    Grafikler içindir; tahmin her zaman ham kayıttan degerlendirme.kart_degerlendir ile hesaplanır."""
    gsr_t, gsr_v, atimlar = [], [], []
    for k in klasorler:
        for r in csv_oku(k / "olcumler.csv"):
            if r.get("gsr_mv"):
                t = float(r["t"])
                if bas - PAY_SN <= t <= son + PAY_SN:
                    gsr_t.append(t)
                    gsr_v.append(float(r["gsr_mv"]))
        atimlar += [float(r["t"]) for r in csv_oku(k / "atimlar.csv") if r.get("t")]
    atimlar = sorted(t for t in atimlar if bas - PAY_SN <= t <= son + PAY_SN)
    nabiz_t, nabiz_v = kd.temiz_nabiz(atimlar)
    simdi = time.time()
    izgara = [round(PENCERE[0] + i * ADIM, 1) for i in range(round((PENCERE[1] - PENCERE[0]) / ADIM) + 1)]

    def gsr_degeri(t):
        i = bisect.bisect_left(gsr_t, t)
        aday = [j for j in (i - 1, i) if 0 <= j < len(gsr_t) and abs(gsr_t[j] - t) <= 0.05]
        return min(aday, key=lambda j: abs(gsr_t[j] - t), default=None)

    def nabiz_degeri(t):
        i = bisect.bisect_right(nabiz_t, t) - 1
        return round(nabiz_v[i], 1) if i >= 0 and t - nabiz_t[i] <= NABIZ_TUTMA_SN else None

    g_seri, g_olaylar = goruntu_oku(goruntu_klasoru) if goruntu_klasoru else ([], [])
    pencereler = []
    for g in gosterimler:
        t = g["t"]
        gsr = [None if (j := gsr_degeri(t + x)) is None else gsr_v[j] for x in izgara]
        hazir = simdi >= t + HAZIR_SN
        pencereler.append({
            **g, "hazir": hazir,
            "gsr_tepki": kd.gsr_tepkisi(gsr_t, gsr_v, t) if hazir else None,
            "nabiz_tepki": kd.nabiz_tepkisi(nabiz_t, nabiz_v, t) if hazir else None,
            "gsr": gsr, "nabiz": [nabiz_degeri(t + x) for x in izgara],
            # Görüntü (tahmine girmez): penceredeki olaylar kart anına göre ve tepki
            "goruntu_olaylari": [[round(o[0] - t, 2), o[1]] for o in g_olaylar if PENCERE[0] <= o[0] - t <= PENCERE[1]],
            "goruntu_tepki": goruntu_tepkisi(g_seri, g_olaylar, t) if hazir and g_seri else None,
        })
    return {
        "bas": bas,
        "gsr": [[round(t - bas, 2), v] for i, (t, v) in enumerate(zip(gsr_t, gsr_v)) if i % 10 == 0],
        "nabiz": [[round(t - bas, 2), round(b, 1)] for t, b in zip(nabiz_t, nabiz_v)],
        "izgara": izgara,
        "pencereler": {"gsr_once": kd.GSR_ONCE, "gsr_sonra": kd.GSR_SONRA,
                       "nabiz_once": kd.NABIZ_ONCE, "nabiz_sonra": kd.NABIZ_SONRA,
                       "goruntu_once": GORUNTU_ONCE, "goruntu_sirasinda": GORUNTU_SIRASINDA, "goruntu_sonra": GORUNTU_SONRA},
        "goruntu": {"seri": [[round(t - bas, 2), y, h] for t, y, h in g_seri if t >= bas],
                    "olaylar": [[round(t - bas, 2), tur] for t, tur in g_olaylar if t >= bas]},
        "gosterimler": pencereler,
    }
