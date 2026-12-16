# KALİTE: Bir kaydın modelin veri seti için uygun olup olmadığını ölçer.
#
# BU DOSYA (kalite/olcutler.py): Nabız, GSR ve veri akışı ölçütleri ile kararlar.
#
# AYRINTI: Dosya okumaz; zaman ve değer dizileri alır, sayı ve karar döndürür. Böylece
#   testlerde uydurma dizilerle denenebilir. Nabız: atım aralıkları backend'deki kuralla
#   temizlenir, art arda gelen iki temiz aralığın farkları alınır ve bu farkların standart
#   sapması (ms) hesaplanır. GSR gürültüsü: art arda iki ölçümün farkının standart sapması
#   √2'ye bölünür; yavaş değişen gerçek sinyal 20 ms'de neredeyse hiç değişmediği için bu
#   değer ölçüm gürültüsünü verir. GSR'ın ESP32'nin güvenilir aralığı (11 dB ayarında 150–
#   2450 mV; 150 mV'un altı ~142 mV'ta takılır) dışında kaldığı oran da ölçülür: Grove'da terleme
#   değeri düşürdüğü için alt sınıra dayanan kayıtta tepkiler kırpılır.

import math
import statistics as st
from dataclasses import dataclass

OLCUM_HZ = 50
ATIM_MIN_SN, ATIM_MAX_SN = 0.33, 1.5
ATIM_SAPMA = 0.30
ATIMSIZ_BOSLUK_SN = 2.0
OLCUM_BOSLUK_SN = 0.1
ELEKTROT_YOK_MV = 1950
ADC_ALT_MV, ADC_UST_MV = 150, 3100
EN_COK_SINIR_ZAYIF, EN_COK_SINIR_GUVENILMEZ = 0.01, 0.10
DUZ_GSR_MV = 1.0
EN_AZ_FARK = 20
EN_AZ_SURE_SN = 120

NABIZ_URETILMIS_MS = 20
NABIZ_GENEL_OYNAMA_MS = 25
NABIZ_UYGUN_MS = 110
NABIZ_ZAYIF_MS = 150
GSR_UYGUN_MV = 10
GSR_ZAYIF_MV = 20
EN_AZ_OLCUM_HIZI = 45
EN_COK_BOSLUK_ORANI = 0.02
EN_COK_ELEKTROTSUZ_ORAN = 0.5
EN_COK_ATIMSIZ_ORAN = 0.3


@dataclass(frozen=True)
class Akis:
    sure_sn: float
    olcum_sayisi: int
    olcum_hizi: float
    bosluk_sayisi: int
    bosluk_orani: float


@dataclass(frozen=True)
class Nabiz:
    atim_sayisi: int
    temiz_oran: float
    ortalama_bpm: float | None
    fark_sapmasi_ms: float | None
    atimsiz_oran: float
    karar: str
    aciklama: str


@dataclass(frozen=True)
class Gsr:
    ortanca_mv: float | None
    en_kucuk_mv: float | None
    en_buyuk_mv: float | None
    gurultu_mv: float | None
    elektrotsuz_oran: float
    doygun_oran: float
    karar: str
    aciklama: str


def akis_olc(zamanlar: list[float]) -> Akis:
    if len(zamanlar) < 2:
        return Akis(0.0, len(zamanlar), 0.0, 0, 1.0)
    sure = zamanlar[-1] - zamanlar[0]
    farklar = [b - a for a, b in zip(zamanlar, zamanlar[1:])]
    bosluklar = [f for f in farklar if f > OLCUM_BOSLUK_SN]
    return Akis(
        sure_sn=sure,
        olcum_sayisi=len(zamanlar),
        olcum_hizi=(len(zamanlar) - 1) / sure if sure > 0 else 0.0,
        bosluk_sayisi=len(bosluklar),
        bosluk_orani=sum(bosluklar) / sure if sure > 0 else 1.0,
    )


def temiz_araliklar(atimlar: list[float]) -> list[tuple[int, float]]:
    aralik = [(i, b - a) for i, (a, b) in enumerate(zip(atimlar, atimlar[1:]))
              if ATIM_MIN_SN <= b - a <= ATIM_MAX_SN]
    temiz = []
    for k, (i, d) in enumerate(aralik):
        orta = st.median(x for _, x in aralik[max(0, k - 3): k + 4])
        if abs(d - orta) <= ATIM_SAPMA * orta:
            temiz.append((i, d))
    return temiz


def ardisik_fark_sapmasi_ms(temiz: list[tuple[int, float]]) -> float | None:
    farklar = [(d2 - d1) * 1000 for (i1, d1), (i2, d2) in zip(temiz, temiz[1:]) if i2 == i1 + 1]
    if len(farklar) < EN_AZ_FARK:
        return None
    return st.pstdev(farklar)


def atimsiz_oran(atimlar: list[float], bas: float, son: float) -> float:
    sure = son - bas
    if sure <= 0:
        return 1.0
    noktalar = [bas] + [t for t in atimlar if bas <= t <= son] + [son]
    bosluk = sum(b - a for a, b in zip(noktalar, noktalar[1:]) if b - a > ATIMSIZ_BOSLUK_SN)
    return bosluk / sure


def nabiz_karari(fark_sapmasi_ms: float | None, atimsiz: float, aralik_sapmasi_ms: float = 0.0) -> tuple[str, str]:
    if fark_sapmasi_ms is None:
        return "olculemedi", "temiz atım çok az; parmak sensörde durmadı ya da atım yakalanmadı"
    if fark_sapmasi_ms < NABIZ_URETILMIS_MS and aralik_sapmasi_ms < NABIZ_GENEL_OYNAMA_MS:
        return "uretilmis", "atımlar fazla düzenli: gerçek kalp atımı değil, ortalamadan üretilmiş olabilir"
    if fark_sapmasi_ms < NABIZ_URETILMIS_MS:
        return "zayif", (f"atımlar gerçek (aralıklar genel olarak {aralik_sapmasi_ms:.0f} ms oynuyor) ama atımdan "
                         "atıma değişim düşük: nabız yüksek olabilir ya da sensör atım zamanını yumuşatıyor olabilir")
    if atimsiz > EN_COK_ATIMSIZ_ORAN:
        return "guvenilmez", f"kaydın %{atimsiz * 100:.0f}'inde 2 sn'den uzun atımsız boşluk var"
    if fark_sapmasi_ms <= NABIZ_UYGUN_MS:
        return "uygun", "atım zamanları yeterince kesin; nabız modelde tam ağırlıkla kullanılabilir"
    if fark_sapmasi_ms <= NABIZ_ZAYIF_MS:
        return "zayif", "atım zamanları biraz oynak; nabız kullanılabilir ama sonuç biraz düşer"
    return "guvenilmez", "atım zamanları çok oynak; nabız kullanılmamalı, yalnızca GSR"


def nabiz_olc(atimlar: list[float], bas: float, son: float) -> Nabiz:
    temiz = temiz_araliklar(atimlar)
    sapma = ardisik_fark_sapmasi_ms(temiz)
    bos = atimsiz_oran(atimlar, bas, son)
    genel = st.pstdev(d for _, d in temiz) * 1000 if len(temiz) > 1 else 0.0
    karar, aciklama = nabiz_karari(sapma, bos, genel)
    return Nabiz(
        atim_sayisi=len(atimlar),
        temiz_oran=len(temiz) / (len(atimlar) - 1) if len(atimlar) > 1 else 0.0,
        ortalama_bpm=60 / st.fmean(d for _, d in temiz) if temiz else None,
        fark_sapmasi_ms=sapma,
        atimsiz_oran=bos,
        karar=karar,
        aciklama=aciklama,
    )


def gsr_gurultusu_mv(degerler: list[float]) -> float | None:
    farklar = [b - a for a, b in zip(degerler, degerler[1:])]
    if len(farklar) < 2:
        return None
    return st.pstdev(farklar) / math.sqrt(2)


def gsr_karari(gurultu: float | None, elektrotsuz: float, doygun: float, sapma: float) -> tuple[str, str]:
    if gurultu is None:
        return "olculemedi", "GSR ölçümü yok"
    if elektrotsuz > EN_COK_ELEKTROTSUZ_ORAN:
        return "guvenilmez", f"kaydın %{elektrotsuz * 100:.0f}'inde elektrotlar parmakta değil (>{ELEKTROT_YOK_MV} mV)"
    sinir_notu = (f"kaydın %{doygun * 100:.0f}'i ESP32'nin güvenilir ölçüm aralığının dışında "
                  f"({ADC_ALT_MV}–{ADC_UST_MV} mV); terleme tepkileri kırpılıyor. GSR modülünün ayar vidasıyla "
                  "dinlenmedeki değer yükseltilmeli")
    if doygun > EN_COK_SINIR_GUVENILMEZ:
        return "guvenilmez", sinir_notu
    if sapma < DUZ_GSR_MV:
        return "guvenilmez", "GSR hiç değişmiyor; sensör ya da kablo bağlı olmayabilir"
    if doygun > EN_COK_SINIR_ZAYIF:
        return "zayif", sinir_notu
    if gurultu <= GSR_UYGUN_MV:
        return "uygun", "gürültü düşük; GSR modelde kullanılabilir"
    if gurultu <= GSR_ZAYIF_MV:
        return "zayif", "gürültü biraz yüksek; GSR kullanılabilir ama sonuç biraz düşer"
    return "guvenilmez", "gürültü çok yüksek; kablo, elektrot teması ya da topraklamayı kontrol et"


def gsr_olc(degerler: list[float]) -> Gsr:
    if not degerler:
        return Gsr(None, None, None, None, 0.0, 0.0, *gsr_karari(None, 0.0, 0.0, 0.0))
    takili = [v for v in degerler if v <= ELEKTROT_YOK_MV] or degerler
    elektrotsuz = 1 - len([v for v in degerler if v <= ELEKTROT_YOK_MV]) / len(degerler)
    doygun = len([v for v in degerler if v < ADC_ALT_MV or v >= ADC_UST_MV]) / len(degerler)
    gurultu = gsr_gurultusu_mv(takili)
    karar, aciklama = gsr_karari(gurultu, elektrotsuz, doygun, st.pstdev(takili))
    return Gsr(
        ortanca_mv=st.median(takili),
        en_kucuk_mv=min(takili),
        en_buyuk_mv=max(takili),
        gurultu_mv=gurultu,
        elektrotsuz_oran=elektrotsuz,
        doygun_oran=doygun,
        karar=karar,
        aciklama=aciklama,
    )


def akis_sorunlari(akis: Akis) -> list[str]:
    sorunlar = []
    if akis.olcum_hizi < EN_AZ_OLCUM_HIZI:
        sorunlar.append(f"saniyede {akis.olcum_hizi:.1f} ölçüm geliyor, en az {EN_AZ_OLCUM_HIZI} olmalı")
    if akis.bosluk_orani > EN_COK_BOSLUK_ORANI:
        sorunlar.append(f"kaydın %{akis.bosluk_orani * 100:.1f}'i veri gelmeyen boşluk")
    if akis.sure_sn < EN_AZ_SURE_SN:
        sorunlar.append(f"kayıt {akis.sure_sn:.0f} sn; sensör testi için en az {EN_AZ_SURE_SN} sn kıpırdamadan kayıt gerekir")
    return sorunlar


def genel_karar(nabiz: Nabiz, gsr: Gsr, akis: Akis) -> str:
    kullanilir = ("uygun", "zayif")
    if akis.olcum_hizi < EN_AZ_OLCUM_HIZI or akis.bosluk_orani > EN_COK_BOSLUK_ORANI:
        return "UYGUN DEĞİL: veri akışında kayıp var"
    if nabiz.karar in kullanilir and gsr.karar in kullanilir:
        return "UYGUN: nabız ve GSR modelde birlikte kullanılabilir"
    if gsr.karar in kullanilir:
        return "KISMEN: yalnızca GSR kullanılabilir (model nabızsız sınırlarla çalışır)"
    if nabiz.karar in kullanilir:
        return "KISMEN: yalnızca nabız kullanılabilir (GSR sorunlu)"
    return "UYGUN DEĞİL: nabız da GSR de kullanılamaz"
