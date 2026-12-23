# DEĞERLENDİRME: Testin adımları, puanlama ve tahmin; sensörleri test öncesi sınayan araçlar.
#
# BU DOSYA (degerlendirme/olcutler.py): Nabız, GSR ve veri akışı ölçütleri ile kararlar.
#
# AYRINTI: Dosya okumaz; zaman ve değer dizileri alır, sayı ve karar döndürür. Böylece
#   testlerde uydurma dizilerle denenebilir. Nabız: atım aralıkları backend'deki kuralla
#   temizlenir, art arda gelen iki temiz aralığın farkları alınır ve bu farkların standart
#   sapması (ms) hesaplanır. GSR gürültüsü: art arda iki ölçümün farkının standart sapması
#   √2'ye bölünür; yavaş değişen gerçek sinyal 20 ms'de neredeyse hiç değişmediği için bu
#   değer ölçüm gürültüsünü verir. GSR'ın ESP32'nin güvenilir aralığı (11 dB ayarında 150–
#   2450 mV; 150 mV'un altı ~142 mV'ta takılır) dışında kaldığı oran da ölçülür: Grove'da terleme
#   değeri düşürdüğü için alt sınıra dayanan kayıtta tepkiler kırpılır.
#   Testten önce hızlı kontrol (on_kontrol): son saniyelerde GSR ve atım geliyor mu, GSR alt
#   sınıra yakın mı? Nefes testi (nefes_farki): 5 sn al / 5 sn ver nefeste sağlıklı kalp her
#   nefeste hızlanıp yavaşlar (genç yetişkinde en az ~13 BPM, yaşla azalır). Sensör bu
#   salınımı göremiyorsa atım zamanlarını yumuşatıyordur. GSR tepki testi (gsr_tepkisi): derin
#   nefes ter bezlerini uyarır, Grove'un değeri birkaç saniyede düşer. Her denemede önceki 3 sn'nin
#   ortalaması ile sonraki 15 sn'deki en düşük değer (0,5 sn'lik ortalamalarla) karşılaştırılır;
#   en az 50 mV ve %5 düşüş "tepki" sayılır. Kendiliğinden tepki: dinlenmede değerin önceki 5 sn'nin
#   en yükseğinden aynı ölçüde düştüğü anlar.

import math
import statistics as st
from dataclasses import dataclass

OLCUM_HZ = 50
ATIM_MIN_SN, ATIM_MAX_SN = 0.33, 1.5
ATIM_SAPMA = 0.30
ATIMSIZ_BOSLUK_SN = 2.0
OLCUM_BOSLUK_SN = 0.1
ELEKTROT_YOK_MV = 1900
ADC_ALT_MV, ADC_UST_MV = 150, 2450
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

ON_GSR_DUSUK_MV = 300
ON_EN_AZ_ATIM_HZ = 0.6
NEFES_PERIYOT_SN = 10.0
NEFES_IYI_BPM, NEFES_ZAYIF_BPM = 10.0, 5.0
NEFES_EN_AZ_FARK_BPM = 3.0

GSR_TEPKI_ONCE_SN = 3.0
GSR_TEPKI_PENCERE_SN = 15.0
GSR_TEPKI_DILIM_SN = 0.5
GSR_TEPKI_EN_AZ_MV = 50.0
GSR_TEPKI_EN_AZ_ORAN = 0.05
GSR_TEPKI_EN_AZ_DENEME = 2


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


def on_kontrol(gsr: list[float], atim_sayisi: int, sure_sn: float) -> list[str]:
    if not gsr:
        return ["ölçüm gelmiyor: kart bekleme ekranında olabilir (kulak klipsi takılı mı?) ya da bağlantı yok"]
    sorunlar = []
    orta = st.median(gsr)
    if orta > ELEKTROT_YOK_MV:
        sorunlar.append(f"GSR {orta:.0f} mV: elektrotlar parmakta değil")
    elif orta < ON_GSR_DUSUK_MV:
        sorunlar.append(f"GSR {orta:.0f} mV, alt sınıra ({ADC_ALT_MV} mV) çok yakın: terleme tepkileri kırpılır. "
                        "GSR modülünün ayar vidasıyla parmak takılıyken değeri 600–1500 mV'a getirin")
    if sure_sn > 0 and atim_sayisi / sure_sn < ON_EN_AZ_ATIM_HZ:
        sorunlar.append(f"son {sure_sn:.0f} sn'de yalnızca {atim_sayisi} atım geldi: kulak klipsinin yerini düzeltin")
    return sorunlar


def nefes_farki(atimlar: list[float], bolumler: list[tuple[float, float]],
                periyot_sn: float = NEFES_PERIYOT_SN) -> tuple[float | None, int]:
    nabiz = [(atimlar[i + 1], 60.0 / d) for i, d in temiz_araliklar(atimlar)]
    farklar = []
    for bas, son in bolumler:
        t = bas
        while t + periyot_sn <= son + 1e-9:
            dongu = [b for z, b in nabiz if t <= z < t + periyot_sn]
            if len(dongu) >= 4:
                farklar.append(max(dongu) - min(dongu))
            t += periyot_sn
    return (st.median(farklar) if farklar else None), len(farklar)


def nefes_karari(yavas_bpm: float | None, normal_bpm: float | None) -> tuple[str, str]:
    if yavas_bpm is None:
        return "olculemedi", "yavaş nefes bölümünde yeterli temiz atım yok"
    yavas_bpm = round(yavas_bpm, 1)
    ek = f" (normal nefeste {normal_bpm:.1f} BPM)" if normal_bpm is not None else ""
    if normal_bpm is not None and yavas_bpm >= NEFES_ZAYIF_BPM and yavas_bpm - normal_bpm < NEFES_EN_AZ_FARK_BPM:
        return "zayif", (f"nabız yavaş nefeste {yavas_bpm:.1f} BPM oynuyor ama normal nefeste de {normal_bpm:.1f}: "
                         "oynama nefesle ilgili görünmüyor, atım zamanları gürültülü ya da kişi yönergeye uymadı. "
                         "Bir kez tekrarlayın")
    if yavas_bpm >= NEFES_IYI_BPM:
        return "uygun", (f"nefesle nabız {yavas_bpm:.1f} BPM salınıyor{ek}: klips atımdan atıma değişimi yakalıyor; "
                         "kart testinde düşük oynama sensörden değil kişiden geliyor")
    if yavas_bpm >= NEFES_ZAYIF_BPM:
        return "zayif", (f"nefesle nabız yalnızca {yavas_bpm:.1f} BPM salınıyor{ek}: beklenenin (≥ ~13) altında; "
                         "klips değişimi kısmen yumuşatıyor olabilir ya da kişi yönergeye tam uymadı. Bir kez tekrarlayın")
    return "guvenilmez", (f"nefesle nabız yalnızca {yavas_bpm:.1f} BPM salınıyor{ek}: klips atım zamanlarını yumuşatıyor; "
                          "nabız düşüşü bu sensörle güvenilir ölçülemez (MAX30102 ya da EKG düşünülmeli)")


@dataclass(frozen=True)
class GsrTepkisi:
    onceki_mv: float
    en_dusuk_mv: float
    dusus_mv: float
    dusus_orani: float
    en_dusuk_sn: float
    baslangic_sn: float | None
    tabana_dayandi: bool

    @property
    def var(self) -> bool:
        return self.dusus_mv >= GSR_TEPKI_EN_AZ_MV and self.dusus_orani >= GSR_TEPKI_EN_AZ_ORAN


def _dilimler(olcumler: list[tuple[float, float]], bas: float, son: float) -> list[tuple[float, float]]:
    kutular: dict[int, list[float]] = {}
    for t, v in olcumler:
        if bas <= t < son:
            kutular.setdefault(int((t - bas) // GSR_TEPKI_DILIM_SN), []).append(v)
    return [(bas + k * GSR_TEPKI_DILIM_SN, st.mean(v)) for k, v in sorted(kutular.items())]


def gsr_tepkisi(olcumler: list[tuple[float, float]], an: float) -> GsrTepkisi | None:
    """olcumler: (zaman, GSR mV). an: derin nefes yönergesinin verildiği an."""
    once = [v for t, v in olcumler if an - GSR_TEPKI_ONCE_SN <= t < an]
    sonra = _dilimler(olcumler, an, an + GSR_TEPKI_PENCERE_SN)
    gerekli = GSR_TEPKI_PENCERE_SN / GSR_TEPKI_DILIM_SN
    if len(once) < GSR_TEPKI_ONCE_SN * OLCUM_HZ * 0.5 or len(sonra) < gerekli * 0.6:
        return None
    onceki = st.mean(once)
    if onceki > ELEKTROT_YOK_MV or max(v for _, v in sonra) > ELEKTROT_YOK_MV:
        return None
    en_t, en_dusuk = min(sonra, key=lambda x: x[1])
    dusus = onceki - en_dusuk
    baslangic = next((t - an for t, v in sonra if onceki - v >= GSR_TEPKI_EN_AZ_MV / 2), None)
    ham_en_dusuk = min(v for t, v in olcumler if an <= t < an + GSR_TEPKI_PENCERE_SN)
    return GsrTepkisi(onceki, en_dusuk, dusus, dusus / onceki if onceki > 0 else 0.0, en_t - an,
                      baslangic, ham_en_dusuk <= ADC_ALT_MV)


def kendiliginden_tepki_sayisi(olcumler: list[tuple[float, float]], bas: float, son: float) -> int:
    dilim = _dilimler(olcumler, bas, son)
    pencere = round(5.0 / GSR_TEPKI_DILIM_SN)
    sayi, icinde = 0, False
    for i in range(pencere, len(dilim)):
        tepe = max(v for _, v in dilim[i - pencere:i])
        dustu = tepe - dilim[i][1] >= GSR_TEPKI_EN_AZ_MV and (tepe - dilim[i][1]) / tepe >= GSR_TEPKI_EN_AZ_ORAN
        if dustu and not icinde:
            sayi += 1
        icinde = dustu
    return sayi


def gsr_tepki_karari(tepkiler: list[GsrTepkisi | None]) -> tuple[str, str]:
    olculen = [t for t in tepkiler if t is not None]
    if len(olculen) < GSR_TEPKI_EN_AZ_DENEME:
        return "olculemedi", ("denemelerin çoğunda GSR verisi eksik ya da elektrot takılı değil; "
                              "elektrotları kontrol edip tekrarlayın")
    tepkili = sum(t.var for t in olculen)
    ek = (" Bazı denemelerde değer alt sınıra dayandı: tepki kırpılıyor, ayar vidasıyla parmak takılıyken "
          "değeri 600–1500 mV'a getirin." if any(t.tabana_dayandi for t in olculen) else "")
    if tepkili >= GSR_TEPKI_EN_AZ_DENEME:
        return "uygun", (f"{len(olculen)} denemenin {tepkili}'inde belirgin düşüş var: GSR bu kişide tepki veriyor, "
                         "kart testinde kullanılabilir." + ek)
    if tepkili == 1:
        return "zayif", (f"{len(olculen)} denemenin yalnızca 1'inde belirgin düşüş var: tepki zayıf ya da tutarsız. "
                         "Elektrot temasını kontrol edip bir kez tekrarlayın; yine zayıfsa kart testinde GSR'a az güvenin." + ek)
    return "yok", ("hiçbir denemede belirgin düşüş yok: bu kişide GSR tepki vermiyor olabilir (veri setlerinde "
                   "kişilerin %10–50'si). Elektrot temasını ve yerini kontrol edip tekrarlayın; yine yoksa kart "
                   "testinde GSR'a güvenmeyin, sonuç yalnızca nabıza dayanır." + ek)
