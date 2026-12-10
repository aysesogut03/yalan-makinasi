# ANALİZ: Bir oturumun kalibrasyonu ve soru soru tepki analizi.
#
# Girdi:  veritabanındaki oturum ve soruları + veri hattının CSV'leri
#         (kayitlar/<klasor_adi>/olcumler.csv, atimlar.csv, olaylar.csv)
# Çıktı:  kişinin normal değerleri, her soru için tepki skoru, yalan oranı ve skoru
#
# YÖNTEM (kontrol sorusu tekniği):
#  1. Kalibrasyon: İlk sorudan önceki dinlenme süresinden kişinin normal GSR'ı ve nabzı.
#  2. Her soru için, sorulduğu andan sonraki pencerede:
#       GSR tepkisi  = sorudan önceki 2 sn'nin ortalaması − soru sonrası 1-6 sn'deki en düşük değer
#                      (Bu devrede terleme arttıkça GSR voltajı DÜŞER; parmak takılıyken ~1100 mV,
#                      elektrot açıkken ~2050 mV ölçüldü. Pozitif tepki = terleme arttı.)
#       Nabız tepkisi = soru sonrası 1-8 sn'deki ortalama nabız − sorudan önceki 6 sn'deki ortalama
#  3. Bu tepkiler, aynı ölçüm dinlenme sırasında rastgele anlarda yapılsaydı ne çıkardı sorusuyla
#     karşılaştırılır (dinlenme + nötr sorular = "gürültü dağılımı"): z = (tepki − ort) / sapma.
#     Böylece kişinin kendi doğal dalgalanmasından büyük olan tepkiler ayırt edilir.
#  4. Skor = 0.55 × GSR z + 0.25 × nabız z + 0.20 × görüntü z. Ölçülemeyen sinyal çıkarılır ve
#     kalan ağırlıklar toplamı 1 olacak şekilde büyütülür (ör. görüntü yoksa 0.69 GSR + 0.31 nabız).
#     GSR, stresi en net gösteren sinyal olduğu için ağırlığı büyüktür. Görüntü z'si
#     (backend/goruntu.py): sorudan 1-10 sn sonraki ifade hareketliliğinin, ilk asıl sorudan
#     önceki normal değerine göre sapması. Görüntü tek başına zayıf bir işaret olduğu için
#     ağırlığı en küçüktür (goruntu_isleme/README.md, 6. bölüm).
#  5. Asıl soru, skoru hem gürültüden (z ≥ 2) hem de kontrol sorularının ortalamasından
#     büyükse "tepki var" sayılır. Yalan oranı = tepki verilen asıl soru / asıl soru.
#  6. Yalan skoru (0-100): asıl soruların ortalama skoru ile kontrol sorularınınki arasındaki
#     fark; 50 = eşit tepki, fark büyüdükçe 100'e (asıl daha güçlü) ya da 0'a yaklaşır.
#
# KART BULMA TESTİ (Gizli Bilgi Testi): sorulardan en az birinde "kart" alanı doluysa oturum bu
# yöntemle analiz edilir (kart_bulma_analizi). Kişi 5 karttan birini gizlice seçer, her soruya
# "Hayır" der; hangi kartta en güçlü tepki çıktığına bakılır:
#  1. GSR tepkisi yukarıdaki gibi. Nabız için DÜŞÜŞ işaret sayılır (gizli bilgide nabız yavaşlar):
#     nabız düşüşü = sorudan önceki ortalama − soru sonrası ortalama.
#  2. Her kart sorusu, kişinin diğer bütün kart sorularıyla karşılaştırılır (sorunun kendisi
#     referansa girmez): z = (tepki − diğerlerinin ortalaması) / diğerlerinin sapması.
#  3. z'ler kırpılır (GSR −3…5, nabız −5…3). Skor = 0.33 × GSR z + 0.67 × nabız düşüşü z.
#     Nabız verisi kötüyse (kart sorularının çoğunda ölçülemediyse) yalnızca GSR kullanılır.
#  4. Operatörün "bozuk" işaretlediği sorular hesaba katılmaz. Her kartın kalan sorularının
#     ortalaması alınır; en yüksek ortalamalı kart sonuçtur. Görüntü karara katılmaz.
#
# Bu yöntem yalanı değil stres tepkisini ölçer; sonuç araştırma amaçlıdır.

import bisect
import csv
import math
import statistics as st
from pathlib import Path

# --- Pencereler (saniye) ---
GSR_ONCE = (-2.0, 0.0)
GSR_SONRA = (1.0, 6.0)
NABIZ_ONCE = (-6.0, 0.0)
NABIZ_SONRA = (1.0, 8.0)
MIN_DINLENME_SN = 30.0
MIN_SORU_ARALIGI_SN = 12.0

# --- Sinyal kuralları ---
OLCUM_HZ = 50
ELEKTROT_YOK_MV = 1950       # Bunun üstü: GSR elektrotları parmakta değil (açık devre ~2050 mV)
MIN_DOLULUK = 0.6            # Pencerede beklenen örneklerin en az bu kadarı olmalı
ATIM_MIN_SN, ATIM_MAX_SN = 0.33, 1.5   # 40-180 BPM
ATIM_SAPMA = 0.30            # Komşu atımların ortancasından %30'dan fazla sapan aralık atılır

# --- Karar kuralları ---
AGIRLIKLAR = {"gsr": 0.55, "nabiz": 0.25, "goruntu": 0.20}
TEPKI_ESIGI = 2.0            # z-skoru: gürültüden belirgin büyük
MIN_GSR_SAPMA_MV = 3.0       # Gürültü sapması bundan küçük çıkarsa bu kullanılır (sıfıra bölmeyi önler)
MIN_NABIZ_SAPMA = 1.5        # BPM
SKOR_OLCEGI = 2.0            # Yalan skorunun yumuşaklığı (z farkı)

# --- Kart bulma testi ---
KART_AGIRLIKLAR = {"gsr": 0.33, "nabiz": 0.67}
KART_GSR_KIRP = (-3.0, 5.0)
KART_NABIZ_KIRP = (-5.0, 3.0)
KART_MIN_NABIZ_ORANI = 0.7   # Kart sorularının en az bu kadarında nabız ölçülmeli; yoksa yalnızca GSR
KART_MIN_REFERANS = 3        # z için gereken en az diğer soru sayısı
KART_TEKRAR_BOZUK = 2        # Bir kartta bu kadar bozuk soru varsa test sonunda o kart yeniden sorulur


class AnalizHatasi(Exception):
    pass


# =============================================================================
# CSV okuma
# =============================================================================

def _sayi(deger):
    try:
        return float(deger)
    except (TypeError, ValueError):
        return None


def _csv(yol: Path):
    try:
        with open(yol, encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def sinyalleri_oku(klasor: Path, bas: float, son: float):
    """Oturum aralığındaki GSR örnekleri (elektrot takılıyken), atım zamanları ve
    'nabız yok' anları."""
    gsr_t, gsr_v = [], []
    for r in _csv(klasor / "olcumler.csv"):
        t, v = _sayi(r.get("t")), _sayi(r.get("gsr_mv"))
        if t is None or v is None or not (bas <= t <= son):
            continue
        if v < ELEKTROT_YOK_MV:
            gsr_t.append(t)
            gsr_v.append(v)
    atimlar = sorted(t for t in (_sayi(r.get("t")) for r in _csv(klasor / "atimlar.csv"))
                     if t is not None and bas - 10 <= t <= son)
    nabiz_yok = [t for r in _csv(klasor / "olaylar.csv")
                 if r.get("tur") == "hata" and "NABIZ_YOK" in (r.get("ayrinti") or "")
                 and (t := _sayi(r.get("t"))) is not None and bas <= t <= son]
    return gsr_t, gsr_v, atimlar, nabiz_yok


# =============================================================================
# Sinyal işleme
# =============================================================================

def _aralik(ts, vs, a, b):
    i, j = bisect.bisect_left(ts, a), bisect.bisect_right(ts, b)
    return vs[i:j]


def temiz_nabiz(atimlar):
    """Atım zamanlarından (zaman, BPM) dizisi. Kişinin ritmine uymayan aralıklar
    (çift sayılan ya da kaçırılan atımlar, parmak oynaması) atılır."""
    aralik = [(b, b - a) for a, b in zip(atimlar, atimlar[1:]) if ATIM_MIN_SN <= b - a <= ATIM_MAX_SN]
    temiz = []
    for i, (t, d) in enumerate(aralik):
        komsular = [x for _, x in aralik[max(0, i - 3): i + 4]]
        orta = st.median(komsular)
        if abs(d - orta) <= ATIM_SAPMA * orta:
            temiz.append((t, 60.0 / d))
    return temiz


def gsr_tepkisi(gsr_t, gsr_v, t):
    """Sorudan önceki ortalama − soru sonrası en düşük değer (mV). Pozitif = terleme arttı."""
    once = _aralik(gsr_t, gsr_v, t + GSR_ONCE[0], t + GSR_ONCE[1])
    sonra = _aralik(gsr_t, gsr_v, t + GSR_SONRA[0], t + GSR_SONRA[1])
    if (len(once) < MIN_DOLULUK * OLCUM_HZ * (GSR_ONCE[1] - GSR_ONCE[0])
            or len(sonra) < MIN_DOLULUK * OLCUM_HZ * (GSR_SONRA[1] - GSR_SONRA[0])):
        return None
    return st.fmean(once) - min(sonra)


def nabiz_tepkisi(nabiz, t):
    """Soru sonrası ortalama nabız − sorudan önceki ortalama nabız (BPM)."""
    zt = [z for z, _ in nabiz]
    bpm = [b for _, b in nabiz]
    once = _aralik(zt, bpm, t + NABIZ_ONCE[0], t + NABIZ_ONCE[1])
    sonra = _aralik(zt, bpm, t + NABIZ_SONRA[0], t + NABIZ_SONRA[1])
    if len(once) < 3 or len(sonra) < 3:
        return None
    return st.fmean(sonra) - st.fmean(once)


def _dagilim(degerler, en_kucuk_sapma):
    degerler = [d for d in degerler if d is not None]
    if len(degerler) < 5:
        return None
    return st.fmean(degerler), max(st.pstdev(degerler), en_kucuk_sapma)


def _z(deger, dagilim):
    if deger is None or dagilim is None:
        return None
    ort, sapma = dagilim
    return (deger - ort) / sapma


def _yuvarla(x, n=2):
    return None if x is None else round(x, n)


# =============================================================================
# Oturum analizi
# =============================================================================

def birlesik_skor(zler: dict, agirliklar: dict | None = None) -> float | None:
    """Ölçülebilen sinyallerin z-skorlarının ağırlıklı ortalaması (ağırlıklar yeniden ölçeklenir)."""
    agirliklar = agirliklar or AGIRLIKLAR
    var = {ad: z for ad, z in zler.items() if z is not None and agirliklar.get(ad, 0) > 0}
    if not var:
        return None
    toplam = sum(agirliklar[ad] for ad in var)
    return sum(agirliklar[ad] * z for ad, z in var.items()) / toplam


def _hazirla(oturum: dict, kayit_dizini: Path):
    """Ortak ilk adımlar: soruları sıralar, CSV'leri okur, kalibrasyonu (dinlenme) hesaplar."""
    sorular = sorted(oturum.get("sorular", []), key=lambda s: s["t"])
    if not sorular:
        raise AnalizHatasi("Oturumda hiç soru yok.")
    if not oturum.get("klasor_adi"):
        raise AnalizHatasi("Bu oturuma bağlı ölçüm kaydı (CSV klasörü) yok. Okuyucu çalışıyor muydu?")
    klasor = kayit_dizini / oturum["klasor_adi"]
    if not klasor.is_dir():
        raise AnalizHatasi(f"Ölçüm klasörü bu bilgisayarda bulunamadı: {oturum['klasor_adi']}. "
                           "Analiz, ölçümün yapıldığı bilgisayarda çalıştırılmalı.")

    bas = oturum["baslangic"]
    son = (oturum.get("bitis") or sorular[-1]["t"]) + GSR_SONRA[1] + 2
    gsr_t, gsr_v, atimlar, nabiz_yok = sinyalleri_oku(klasor, bas, son)
    if len(gsr_t) < OLCUM_HZ * 10:
        raise AnalizHatasi("Oturum süresince yeterli GSR ölçümü yok. Elektrotlar parmakta mıydı?")
    nabiz = temiz_nabiz(atimlar)
    uyarilar = []

    # --- 1. Kalibrasyon: ilk sorudan önceki dinlenme ---
    dinlenme_bas = max(bas, gsr_t[0])
    dinlenme_son = sorular[0]["t"] - 1.0
    dinlenme_sn = dinlenme_son - dinlenme_bas
    if dinlenme_sn < MIN_DINLENME_SN:
        uyarilar.append(f"İlk sorudan önceki dinlenme {max(0, dinlenme_sn):.0f} sn; en az "
                        f"{MIN_DINLENME_SN:.0f} sn olmalı. Normal değerler güvenilir olmayabilir.")
    dinlenme_gsr = _aralik(gsr_t, gsr_v, dinlenme_bas, dinlenme_son)
    dinlenme_nabiz = [b for z, b in nabiz if dinlenme_bas <= z <= dinlenme_son]
    kalibrasyon = {
        "dinlenme_sn": _yuvarla(max(0.0, dinlenme_sn), 1),
        "normal_gsr": _yuvarla(st.median(dinlenme_gsr), 1) if dinlenme_gsr else None,
        "normal_gsr_std": _yuvarla(st.pstdev(dinlenme_gsr), 1) if len(dinlenme_gsr) > 1 else None,
        "normal_bpm": _yuvarla(st.median(dinlenme_nabiz), 1) if dinlenme_nabiz else None,
        "normal_bpm_std": _yuvarla(st.pstdev(dinlenme_nabiz), 1) if len(dinlenme_nabiz) > 1 else None,
    }

    return sorular, gsr_t, gsr_v, nabiz, nabiz_yok, uyarilar, kalibrasyon, (dinlenme_bas, dinlenme_son)


def oturumu_analiz_et(oturum: dict, kayit_dizini: Path, goruntu_z: dict | None = None,
                      agirliklar: dict | None = None, tepki_esigi: float | None = None) -> dict:
    """oturum: veritabanından sorularıyla birlikte (vt.oturum_getir(..., sorularla=True)).
    goruntu_z: {soru sırası: görüntü z-skoru}; görüntü işleme kapalıysa None ya da boş.
    agirliklar, tepki_esigi: Ayarlar sayfasından (backend/ayarlar.py); yoksa bu dosyadakiler."""
    if any(s.get("kart") for s in oturum.get("sorular", [])):
        return kart_bulma_analizi(oturum, kayit_dizini)
    goruntu_z = goruntu_z or {}
    agirliklar = agirliklar or AGIRLIKLAR
    TEPKI_ESIGI = tepki_esigi if tepki_esigi is not None else globals()["TEPKI_ESIGI"]
    sorular, gsr_t, gsr_v, nabiz, nabiz_yok, uyarilar, kalibrasyon, (dinlenme_bas, dinlenme_son) = \
        _hazirla(oturum, kayit_dizini)

    # --- 2. Her sorunun ham tepkisi ---
    for i, s in enumerate(sorular):
        s["_gsr"] = gsr_tepkisi(gsr_t, gsr_v, s["t"])
        s["_nabiz"] = nabiz_tepkisi(nabiz, s["t"])
        if any(s["t"] + NABIZ_ONCE[0] <= y <= s["t"] + NABIZ_SONRA[1] for y in nabiz_yok):
            s["_nabiz"] = None  # Parmak nabız sensöründen çıkmış: o soruda nabza güvenilmez
        s["_uyarilar"] = []
        if s["_gsr"] is None:
            s["_uyarilar"].append("GSR ölçümü eksik (elektrot çıkmış olabilir)")
        if s["_nabiz"] is None:
            s["_uyarilar"].append("Nabız ölçülemedi")
        if i + 1 < len(sorular) and sorular[i + 1]["t"] - s["t"] < MIN_SORU_ARALIGI_SN:
            s["_uyarilar"].append(f"Sonraki soru {sorular[i + 1]['t'] - s['t']:.0f} sn sonra soruldu; "
                                  "tepkiler karışmış olabilir")

    # --- 3. Gürültü dağılımı: dinlenmede her saniye + nötr sorular ---
    anlar = []
    tau = dinlenme_bas - GSR_ONCE[0] - NABIZ_ONCE[0]
    while tau + max(GSR_SONRA[1], NABIZ_SONRA[1]) <= dinlenme_son:
        anlar.append(tau)
        tau += 1.0
    gsr_gurultu = [gsr_tepkisi(gsr_t, gsr_v, a) for a in anlar] + [s["_gsr"] for s in sorular if s["tur"] == "notr"]
    nabiz_gurultu = [nabiz_tepkisi(nabiz, a) for a in anlar] + [s["_nabiz"] for s in sorular if s["tur"] == "notr"]
    gsr_dagilim = _dagilim(gsr_gurultu, MIN_GSR_SAPMA_MV)
    nabiz_dagilim = _dagilim(nabiz_gurultu, MIN_NABIZ_SAPMA)
    if gsr_dagilim is None:
        uyarilar.append("Dinlenme ve nötr sorular, kişinin doğal GSR dalgalanmasını ölçmeye yetmedi; "
                        "skorlar varsayılan gürültüyle hesaplandı.")
        gsr_dagilim = (0.0, 3 * MIN_GSR_SAPMA_MV)

    # --- 4. z-skorları ve birleşik skor ---
    for s in sorular:
        s["_gsr_z"] = _z(s["_gsr"], gsr_dagilim)
        s["_nabiz_z"] = _z(s["_nabiz"], nabiz_dagilim)
        s["_goruntu_z"] = goruntu_z.get(s["sira"])
        if s["_goruntu_z"] is None and goruntu_z:
            s["_uyarilar"].append("Görüntü ölçülemedi (yüz görünmedi)")
        # Görüntü yalnızca GSR ya da nabızla birlikte kullanılır; tek başına karar vermez
        fizyolojik = [ad for ad in ("gsr", "nabiz") if s[f"_{ad}_z"] is not None and agirliklar.get(ad, 0) > 0]
        if not fizyolojik:
            s["_skor"] = None
        else:
            s["_skor"] = birlesik_skor({"gsr": s["_gsr_z"], "nabiz": s["_nabiz_z"], "goruntu": s["_goruntu_z"]}, agirliklar)

    # --- 5. Karar ---
    kontrol = [s["_skor"] for s in sorular if s["tur"] == "kontrol" and s["_skor"] is not None]
    asil = [s for s in sorular if s["tur"] == "asil"]
    if not kontrol:
        uyarilar.append("Kontrol sorusu yok; asıl sorular yalnızca gürültüyle karşılaştırıldı.")
    if not asil:
        uyarilar.append("Asıl soru yok; yalan oranı hesaplanamaz.")
    kontrol_ort = st.fmean(kontrol) if kontrol else None
    asil_esigi = max(TEPKI_ESIGI, kontrol_ort) if kontrol_ort is not None else TEPKI_ESIGI

    for s in sorular:
        if s["_skor"] is None:
            s["_tepki"] = None
        elif s["tur"] == "asil":
            s["_tepki"] = s["_skor"] >= asil_esigi
        else:
            s["_tepki"] = s["_skor"] >= TEPKI_ESIGI

    degerlendirilen = [s for s in asil if s["_tepki"] is not None]
    yalan_orani = (sum(s["_tepki"] for s in degerlendirilen) / len(degerlendirilen)) if degerlendirilen else None
    # Skor (0-100): asıl soruların kontrol sorularına göre ne kadar fazla tepki aldığı.
    # 50 = kontrol sorularıyla aynı tepki; fark 2 z olunca ~73, 4 z olunca ~88 (lojistik eğri).
    yalan_skoru = None
    if degerlendirilen:
        fark = st.fmean(s["_skor"] for s in degerlendirilen) - (kontrol_ort if kontrol_ort is not None else 0.0)
        yalan_skoru = round(100.0 / (1.0 + math.exp(-fark / SKOR_OLCEGI)), 1)

    # --- Oturum geneli özet ---
    tum_nabiz = [b for _, b in nabiz]
    return {
        "kalibrasyon": kalibrasyon,
        "ortalama_bpm": _yuvarla(st.fmean(tum_nabiz), 1) if tum_nabiz else None,
        "ortalama_gsr": _yuvarla(st.fmean(gsr_v), 1),
        "gurultu": {
            "gsr_ort_mv": _yuvarla(gsr_dagilim[0]), "gsr_sapma_mv": _yuvarla(gsr_dagilim[1]),
            "nabiz_ort": _yuvarla(nabiz_dagilim[0]) if nabiz_dagilim else None,
            "nabiz_sapma": _yuvarla(nabiz_dagilim[1]) if nabiz_dagilim else None,
            "ornek_sayisi": len(anlar),
        },
        "kontrol_ortalama_skor": _yuvarla(kontrol_ort),
        "asil_esigi": _yuvarla(asil_esigi),
        "yalan_orani": _yuvarla(yalan_orani, 3),
        "yalan_skoru": yalan_skoru,
        "agirliklar": agirliklar,
        "tepki_esigi": TEPKI_ESIGI,
        "goruntu_kullanildi": any(s["_goruntu_z"] is not None for s in sorular),
        "sorular": [{
            "sira": s["sira"], "tur": s["tur"], "metin": s["metin"], "cevap": s.get("cevap"),
            "t": s["t"], "sure_sn": s.get("sure_sn"),
            "gsr_tepki_mv": _yuvarla(s["_gsr"], 1), "nabiz_tepki_bpm": _yuvarla(s["_nabiz"], 1),
            "gsr_z": _yuvarla(s["_gsr_z"]), "nabiz_z": _yuvarla(s["_nabiz_z"]),
            "goruntu_z": _yuvarla(s["_goruntu_z"]),
            "skor": _yuvarla(s["_skor"]), "tepki_var": s["_tepki"], "uyarilar": s["_uyarilar"],
        } for s in sorted(sorular, key=lambda s: s["sira"])],
        "uyarilar": uyarilar,
    }


def _kirp(x, aralik):
    return None if x is None else min(max(x, aralik[0]), aralik[1])


def _loo_z(degerler: list, i: int, en_kucuk_sapma: float):
    """i. değerin, kendisi hariç diğer değerlere göre z-skoru (diğerleri yetersizse None)."""
    if degerler[i] is None:
        return None
    digerleri = [d for j, d in enumerate(degerler) if j != i and d is not None]
    if len(digerleri) < KART_MIN_REFERANS:
        return None
    sapma = max(st.pstdev(digerleri), en_kucuk_sapma)
    return (degerler[i] - st.fmean(digerleri)) / sapma


def kart_bulma_analizi(oturum: dict, kayit_dizini: Path) -> dict:
    """Kart bulma testi (Gizli Bilgi Testi). Yöntem dosyanın başında anlatılıyor."""
    sorular, gsr_t, gsr_v, nabiz, nabiz_yok, uyarilar, kalibrasyon, _ = _hazirla(oturum, kayit_dizini)

    for i, s in enumerate(sorular):
        s["_uyarilar"] = []
        s["_gsr"] = gsr_tepkisi(gsr_t, gsr_v, s["t"])
        artis = nabiz_tepkisi(nabiz, s["t"])
        if any(s["t"] + NABIZ_ONCE[0] <= y <= s["t"] + NABIZ_SONRA[1] for y in nabiz_yok):
            artis = None
        s["_nabiz"] = artis                                     # gösterim için: soru sonrası − önce
        s["_dusus"] = None if artis is None else -artis         # puanlamada: önce − sonra
        s["_bozuk"] = bool(s.get("bozuk"))
        if not s.get("kart"):
            s["_uyarilar"].append("Isınma/tampon sorusu: puanlanmaz")
        if s["_bozuk"]:
            s["_uyarilar"].append("Operatör bozuk işaretledi: hesaba katılmadı")
        if s["_gsr"] is None:
            s["_uyarilar"].append("GSR ölçümü eksik (elektrot çıkmış olabilir)")
        if s["_nabiz"] is None:
            s["_uyarilar"].append("Nabız ölçülemedi")
        if i + 1 < len(sorular) and sorular[i + 1]["t"] - s["t"] < MIN_SORU_ARALIGI_SN:
            s["_uyarilar"].append(f"Sonraki soru {sorular[i + 1]['t'] - s['t']:.0f} sn sonra soruldu; "
                                  "tepkiler karışmış olabilir")

    gecerli = [s for s in sorular if s.get("kart") and not s["_bozuk"]]
    if len(gecerli) < KART_MIN_REFERANS + 1:
        raise AnalizHatasi(f"Puanlanabilecek kart sorusu {len(gecerli)} tane; en az "
                           f"{KART_MIN_REFERANS + 1} gerekli (bozuk sorular sayılmaz).")

    nabiz_orani = sum(s["_dusus"] is not None for s in gecerli) / len(gecerli)
    sadece_gsr = nabiz_orani < KART_MIN_NABIZ_ORANI
    if sadece_gsr:
        olculen = sum(s["_dusus"] is not None for s in gecerli)
        uyarilar.append(f"Nabız verisi yetersiz: {len(gecerli)} kart sorusunun yalnızca {olculen} tanesinde "
                        "ölçülebildi. Sonuç yalnızca GSR ile hesaplandı.")

    gsr_ler = [s["_gsr"] for s in gecerli]
    dusus_ler = [s["_dusus"] for s in gecerli]
    for s in sorular:
        s["_gsr_z"] = s["_nabiz_z"] = s["_skor"] = None
    for i, s in enumerate(gecerli):
        s["_gsr_z"] = _kirp(_loo_z(gsr_ler, i, MIN_GSR_SAPMA_MV), KART_GSR_KIRP)
        s["_nabiz_z"] = _kirp(_loo_z(dusus_ler, i, MIN_NABIZ_SAPMA), KART_NABIZ_KIRP)
        s["_skor"] = birlesik_skor({"gsr": s["_gsr_z"], "nabiz": None if sadece_gsr else s["_nabiz_z"]},
                                   KART_AGIRLIKLAR)
        if s["_skor"] is not None and s["_gsr_z"] is None:
            s["_uyarilar"].append("Yalnızca nabızla puanlandı")
        elif s["_skor"] is not None and s["_nabiz_z"] is None and not sadece_gsr:
            s["_uyarilar"].append("Yalnızca GSR ile puanlandı")

    # Kart kart ortalama ve sıralama (kartlar ilk soruldukları sırayla)
    kartlar = list(dict.fromkeys(s["kart"] for s in sorular if s.get("kart")))
    ozet = []
    for k in kartlar:
        ks = [s for s in sorular if s.get("kart") == k]
        skorlar = [s["_skor"] for s in ks if s["_skor"] is not None]
        ozet.append({
            "kart": k,
            "ortalama": _yuvarla(st.fmean(skorlar)) if skorlar else None,
            "soru_sayisi": len(ks),
            "gecerli_soru": len(skorlar),
            "bozuk_soru": sum(s["_bozuk"] for s in ks),
        })
    siralama = sorted(ozet, key=lambda o: (o["ortalama"] is None, -(o["ortalama"] or 0.0)))
    for i, o in enumerate(siralama, 1):
        o["sira"] = i
    tahmin = siralama[0]["kart"] if siralama and siralama[0]["ortalama"] is not None else None
    puanli = [o for o in siralama if o["ortalama"] is not None]
    fark = _yuvarla(puanli[0]["ortalama"] - puanli[1]["ortalama"]) if len(puanli) > 1 else None
    for o in ozet:
        if o["gecerli_soru"] == 0:
            uyarilar.append(f"\"{o['kart']}\" kartının hiç puanlanabilir sorusu yok.")
    eksik = [o["kart"] for o in ozet if o["bozuk_soru"] >= KART_TEKRAR_BOZUK]
    if eksik:
        uyarilar.append("Çok bozuk soru olan kartlar: " + ", ".join(eksik) + ". Sonuç daha az güvenilir.")

    for s in sorular:
        s["_tepki"] = None if s["_skor"] is None else s.get("kart") == tahmin

    tum_nabiz = [b for _, b in nabiz]
    agirlik = {"gsr": 1.0, "nabiz": 0.0} if sadece_gsr else dict(KART_AGIRLIKLAR)
    return {
        "mod": "kart",
        "kalibrasyon": kalibrasyon,
        "ortalama_bpm": _yuvarla(st.fmean(tum_nabiz), 1) if tum_nabiz else None,
        "ortalama_gsr": _yuvarla(st.fmean(gsr_v), 1),
        "gurultu": None,
        "kontrol_ortalama_skor": None,
        "asil_esigi": None,
        "yalan_orani": None,
        "yalan_skoru": None,
        "agirliklar": {**agirlik, "goruntu": 0.0},
        "tepki_esigi": None,
        "goruntu_kullanildi": False,
        "kart_bulma": {
            "tahmin": tahmin,
            "fark": fark,
            "siralama": siralama,
            "sadece_gsr": sadece_gsr,
            "nabiz_orani": _yuvarla(nabiz_orani),
            "gecerli_soru": len(gecerli),
            "bozuk_soru": sum(s["_bozuk"] for s in sorular if s.get("kart")),
            "gercek_kart": oturum.get("gercek_kart"),
        },
        "sorular": [{
            "sira": s["sira"], "tur": s["tur"], "metin": s["metin"], "cevap": s.get("cevap"),
            "kart": s.get("kart"), "bozuk": s["_bozuk"],
            "t": s["t"], "sure_sn": s.get("sure_sn"),
            "gsr_tepki_mv": _yuvarla(s["_gsr"], 1), "nabiz_tepki_bpm": _yuvarla(s["_nabiz"], 1),
            "gsr_z": _yuvarla(s["_gsr_z"]), "nabiz_z": _yuvarla(s["_nabiz_z"]), "goruntu_z": None,
            "skor": _yuvarla(s["_skor"]), "tepki_var": s["_tepki"], "uyarilar": s["_uyarilar"],
        } for s in sorted(sorular, key=lambda s: s["sira"])],
        "uyarilar": uyarilar,
    }


def sonuclari_kaydet(vt, oturum: dict, sonuc: dict) -> None:
    """Analiz sonucunu veritabanına yazar (oturum özeti + soru soru tepkiler)."""
    k = sonuc["kalibrasyon"]
    alanlar = {
        "normal_gsr": k["normal_gsr"], "normal_gsr_std": k["normal_gsr_std"],
        "normal_bpm": k["normal_bpm"], "normal_bpm_std": k["normal_bpm_std"],
        "yalan_orani": sonuc["yalan_orani"], "yalan_skoru": sonuc["yalan_skoru"],
        "ortalama_gsr": sonuc["ortalama_gsr"],
    }
    if sonuc.get("mod") == "kart":
        alanlar["tahmin_kart"] = sonuc["kart_bulma"]["tahmin"]
    if sonuc["ortalama_bpm"] is not None:
        alanlar["ortalama_bpm"] = sonuc["ortalama_bpm"]
    vt.oturum_guncelle(oturum["kayit_id"], **alanlar)
    for s in sonuc["sorular"]:
        vt.soru_guncelle(
            oturum["id"], s["sira"],
            gsr_tepki=s["gsr_z"], nabiz_tepki=s["nabiz_z"], skor=s["skor"],
            tepki_var=None if s["tepki_var"] is None else int(s["tepki_var"]),
        )
