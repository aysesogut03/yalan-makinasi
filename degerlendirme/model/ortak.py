# MODEL: Tahmindeki ağırlıkların herkese açık veri setlerinden nasıl çıkarıldığı (degerlendirme/README.md).
#
# BU DOSYA (degerlendirme/model/ortak.py): Klasörler, EKG'den atım bulma ve sistemin kendi tepki hesabı.

import sys, numpy as np
from pathlib import Path
from scipy.signal import butter, filtfilt, find_peaks
KOK = Path(__file__).resolve().parents[2]
VERI = KOK / "hazir_veri_setleri"        # indirilen veri setleri (git'te yok)
ARA = VERI / "ara"                       # betiklerin birbirine bıraktığı tablolar (git'te yok)
sys.path.insert(0, str(KOK / "backend"))
import analiz as A   # sadece okunur, değiştirilmez

def atimlar_ekg(ekg, fs):
    """EKG -> R tepe zamanları (sn). Bant geçiren filtre, yön seçimi, tepe bulma."""
    ekg = np.asarray(ekg, float)
    ekg = np.nan_to_num(ekg, nan=np.nanmedian(ekg))
    b, a = butter(3, [5/(fs/2), 25/(fs/2)], btype="band")
    x = filtfilt(b, a, ekg)
    if np.percentile(-x, 99.5) > np.percentile(x, 99.5):
        x = -x
    # kayan eşik: 10 sn'lik bloklarda 98. yüzdelik * 0.45
    blok = int(10*fs); esik = np.empty_like(x)
    for i in range(0, len(x), blok):
        esik[i:i+blok] = 0.45*np.percentile(x[i:i+blok], 98)
    tepe, _ = find_peaks(x, distance=int(0.33*fs), height=0)
    tepe = tepe[x[tepe] > esik[tepe]]
    return tepe/fs

def nabiz_tepki(nabiz, t, sonra):
    eski = A.NABIZ_SONRA
    A.NABIZ_SONRA = sonra
    try:
        return A.nabiz_tepkisi(nabiz, t)
    finally:
        A.NABIZ_SONRA = eski

def tepkiler(gsr_t, gsr_v, nabiz, t):
    """Bir an için sistem formülüyle tepkiler. gsr_v: terleme artınca DÜŞEN değer."""
    return dict(gsr=A.gsr_tepkisi(gsr_t, gsr_v, t), gsr_dt=gsr_dip_tepe(gsr_t, gsr_v, t),
                hr_1_8=nabiz_tepki(nabiz, t, (1.0, 8.0)),
                hr_1_10=nabiz_tepki(nabiz, t, (1.0, 10.0)),
                hr_3_10=nabiz_tepki(nabiz, t, (3.0, 10.0)))

def gsr_dip_tepe(gsr_t, gsr_v, t, a=1.0, b=6.0):
    """Araştırmacıların yöntemi (sisteme uyarlanmış: terleme -> düşüş): pencere içinde
    bir noktadan sonra görülen en büyük düşüş. Pozitif = terleme arttı."""
    x = np.asarray(A._aralik(gsr_t, gsr_v, t + a, t + b), float)
    if len(x) < A.MIN_DOLULUK * A.OLCUM_HZ * (b - a):
        return None
    sonraki_min = np.minimum.accumulate(x[::-1])[::-1]
    return float(np.max(x - sonraki_min))
