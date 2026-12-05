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
#     ağırlığı en küçüktür (goruntu_isleme/README.md, 6. bölüm). Soru sonrası 10 sn'deki göz kaçırma
#     sayısı da normaline göre z-skoruna çevrilir; görüntü z'si ikisinden büyük olanıdır.
#  5. Asıl soru, skoru hem gürültüden (z ≥ 2) hem de kontrol sorularının ortalamasından
#     büyükse "tepki var" sayılır. Yalan oranı = tepki verilen asıl soru / asıl soru.
#  6. Yalan skoru (0-100): asıl soruların ortalama skoru ile kontrol sorularınınki arasındaki
#     fark; 50 = eşit tepki, fark büyüdükçe 100'e (asıl daha güçlü) ya da 0'a yaklaşır.
#  7. Soru başına karar, her soru için (karar_ver):
#       yalan   : skor eşiği geçti (5. adımdaki "tepki var"). Eşik asıl sorularda kontrol
#                 sorularının ortalama tepkisi (en az TEPKI_ESIGI), nötr ve kontrol sorularda TEPKI_ESIGI.
#       şüpheli : skor SUPHELI_ESIGI ile eşik arasında, ya da sinyallerden biri (görüntü dahil:
#                 ifade ya da göz kaçırma) tek başına eşiği geçti ama birleşik skor geçmedi (sinyaller çelişiyor)
#       doğru   : belirgin tepki yok
#     Yalan oranı ve yalan skoru yine yalnızca asıl sorulardan hesaplanır.
#     Ölçüm sürerken her soru, tepki penceresi kapanınca (SORU_PENCERE_SN) o ana kadarki
#     verilerle analiz edilir; oturum bitince bütün oturum yeniden analiz edilir.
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
SUPHELI_ESIGI = 1.0          # z-skoru: bunun altı "doğru", eşiğe kadar "şüpheli"

# Bir sorunun tepkisi, sorulduktan bu kadar saniye sonra ölçülmüş olur (en uzun pencere + 1 sn pay)
SORU_PENCERE_SN = max(GSR_SONRA[1], NABIZ_SONRA[1]) + 1.0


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


def normal_degerler(gsr_t, gsr_v, nabiz, bas: float, son: float) -> dict:
    """Kişinin normal (dinlenme) değerleri: [bas, son] aralığındaki GSR ve temiz nabzın
    ortancası ve yayılımı. Ortanca kullanılır; tek bir kıpırdanma ortalamayı kaydırmasın."""
    dinlenme_gsr = _aralik(gsr_t, gsr_v, bas, son)
    dinlenme_nabiz = [b for z, b in nabiz if bas <= z <= son]
    return {
        "dinlenme_sn": _yuvarla(max(0.0, son - bas), 1),
        # Ekranda gösterilen aritmetik ortalamalar ve kaç ölçümden hesaplandıkları
        "ortalama_gsr": _yuvarla(st.fmean(dinlenme_gsr), 1) if dinlenme_gsr else None,
        "ortalama_bpm": _yuvarla(st.fmean(dinlenme_nabiz), 1) if dinlenme_nabiz else None,
        "gsr_olcum_sayisi": len(dinlenme_gsr),
        "nabiz_olcum_sayisi": len(dinlenme_nabiz),
        "normal_gsr": _yuvarla(st.median(dinlenme_gsr), 1) if dinlenme_gsr else None,
        "normal_gsr_std": _yuvarla(st.pstdev(dinlenme_gsr), 1) if len(dinlenme_gsr) > 1 else None,
        "normal_bpm": _yuvarla(st.median(dinlenme_nabiz), 1) if dinlenme_nabiz else None,
        "normal_bpm_std": _yuvarla(st.pstdev(dinlenme_nabiz), 1) if len(dinlenme_nabiz) > 1 else None,
    }


def kalibrasyonu_hesapla(klasor: Path, bas: float, son: float) -> dict:
    """Kalibrasyon biter bitmez, sorulardan önce: kişinin normal değerleri (Canlı Ölçüm'de gösterilir)."""
    gsr_t, gsr_v, atimlar, _ = sinyalleri_oku(klasor, bas, son)
    return normal_degerler(gsr_t, gsr_v, temiz_nabiz(atimlar), bas, son)


def karar_ver(tur: str, skor: float | None, zler: list[float | None],
              asil_esigi: float, tepki_esigi: float) -> str | None:
    """Her soru için 'yalan' / 'supheli' / 'dogru'; ölçülemediyse None. Asıl sorular kontrol
    sorularından çıkan eşikle, nötr ve kontrol sorular kişinin normal dalgalanmasıyla kıyaslanır."""
    if skor is None:
        return None
    if skor >= (asil_esigi if tur == "asil" else tepki_esigi):
        return "yalan"
    if skor >= SUPHELI_ESIGI or any(z is not None and z >= tepki_esigi for z in zler):
        return "supheli"
    return "dogru"


def oturumu_analiz_et(oturum: dict, kayit_dizini: Path, goruntu_z: dict | None = None,
                      agirliklar: dict | None = None, tepki_esigi: float | None = None) -> dict:
    """oturum: veritabanından sorularıyla birlikte (vt.oturum_getir(..., sorularla=True)).
    goruntu_z: {soru sırası: görüntü z-skoru}; görüntü işleme kapalıysa None ya da boş.
    agirliklar, tepki_esigi: Ayarlar sayfasından (backend/ayarlar.py); yoksa bu dosyadakiler."""
    goruntu_z = goruntu_z or {}
    agirliklar = agirliklar or AGIRLIKLAR
    TEPKI_ESIGI = tepki_esigi if tepki_esigi is not None else globals()["TEPKI_ESIGI"]
    sorular = sorted(oturum.get("sorular", []), key=lambda s: s["t"])
    if not sorular:
        raise AnalizHatasi("Oturumda hiç soru yok.")
    if not oturum.get("klasor_adi"):
        raise AnalizHatasi("Bu oturuma bağlı ölçüm kaydı (CSV klasörü) yok. Okuyucu çalışıyor muydu?")
    klasor = kayit_dizini / oturum["klasor_adi"]
    if not klasor.is_dir():
        raise AnalizHatasi(f"Ölçüm kaydı ne bu bilgisayarda ne ortak veri tabanında var: {oturum['klasor_adi']}. "
                           "Ölçümün yapıldığı bilgisayarda backend bir kez açılınca ortak veri tabanına yüklenir.")

    bas = oturum["baslangic"]
    son = (oturum.get("bitis") or sorular[-1]["t"]) + GSR_SONRA[1] + 2
    gsr_t, gsr_v, atimlar, nabiz_yok = sinyalleri_oku(klasor, bas, son)
    if len(gsr_t) < OLCUM_HZ * 10:
        raise AnalizHatasi("Oturum süresince yeterli GSR ölçümü yok. Elektrotlar parmakta mıydı?")
    nabiz = temiz_nabiz(atimlar)
    uyarilar = []

    # --- 1. Kalibrasyon: ilk sorudan önceki dinlenme ---
    # Canlı Ölçüm, elektrotlar takılı ve sinyal temizken geçen aralığı kalibrasyon olarak kaydeder;
    # elektrot takma, konuşma gibi hazırlık anları böylece normal değerlere karışmaz. Bu kayıt
    # yoksa (eski oturumlar) ilk sorudan önceki bütün süre kullanılır.
    if oturum.get("kalibrasyon_bas") and oturum.get("kalibrasyon_son"):
        dinlenme_bas = max(oturum["kalibrasyon_bas"], gsr_t[0])
        dinlenme_son = min(oturum["kalibrasyon_son"], sorular[0]["t"] - 1.0)
    else:
        dinlenme_bas = max(bas, gsr_t[0])
        dinlenme_son = sorular[0]["t"] - 1.0
    dinlenme_sn = dinlenme_son - dinlenme_bas
    if dinlenme_sn < MIN_DINLENME_SN:
        uyarilar.append(f"İlk sorudan önceki dinlenme {max(0, dinlenme_sn):.0f} sn; en az "
                        f"{MIN_DINLENME_SN:.0f} sn olmalı. Normal değerler güvenilir olmayabilir.")
    kalibrasyon = normal_degerler(gsr_t, gsr_v, nabiz, dinlenme_bas, dinlenme_son)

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
            "skor": _yuvarla(s["_skor"]), "tepki_var": s["_tepki"],
            "karar": karar_ver(s["tur"], s["_skor"], [s["_gsr_z"], s["_nabiz_z"], s["_goruntu_z"]], asil_esigi, TEPKI_ESIGI),
            "uyarilar": s["_uyarilar"],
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
    if sonuc["ortalama_bpm"] is not None:
        alanlar["ortalama_bpm"] = sonuc["ortalama_bpm"]
    vt.oturum_guncelle(oturum["kayit_id"], **alanlar)
    for s in sonuc["sorular"]:
        vt.soru_guncelle(
            oturum["id"], s["sira"],
            gsr_tepki=s["gsr_z"], nabiz_tepki=s["nabiz_z"], skor=s["skor"],
            tepki_var=None if s["tepki_var"] is None else int(s["tepki_var"]),
            karar=s.get("karar"),
        )
