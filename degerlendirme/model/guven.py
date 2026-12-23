# MODEL: Tahmindeki ağırlıkların herkese açık veri setlerinden nasıl çıkarıldığı (degerlendirme/README.md).
#
# BU DOSYA (degerlendirme/model/guven.py): 4. adım. Tur sayısına göre başarı ve güven grupları
#   (0,3 / 0,7). Çıktısı: guven_sonuc.txt
#
# AYRINTI: Skor kart_degerlendir.py ile aynı kuralla hesaplanır. Gizleyen kişilerin gösterimleri
#   oturumdaki sırayla alınır (ilk R tur); ilgisiz gösterimler her turda 4 karta rastgele dağıtılır.
#   Güven = 1. kartın skoru − 2. kartın skoru. Sınırlar bir veri setinde, oranlar başkasında ölçülür.

import json, os, sys, numpy as np, pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import ortak as O
D = str(O.ARA)
M = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.json")))
W_GSR, W_NABIZ = M["w_gsr"], M["w_nabiz"]
TABAN_GSR, TABAN_NABIZ, Z_SINIR = 1e-3, 1.5, 5.0          # GSR veri setinde µS olduğu için taban küçük
N_KART, TEKRAR = 5, 100
rng = np.random.default_rng(19)

den = pd.read_csv(f"{D}/denemeler.csv", dtype={"pp": str})
den = den[(den.kosul == 1) & den.tur.isin([1, 2])].copy()
den["kisi"] = den.veri + "_" + den.pp
den["nabiz"] = -den.hr_1_8                                 # pozitif = nabız düştü (sistemdeki gibi)
den = den.sort_values("t")


def kart_z(deger, taban):
    """deger: kart × tur. Her gösterim, diğer kartların bütün gösterimlerine göre z; kartın ortalaması."""
    z = np.full(deger.shape[0], np.nan)
    for c in range(deger.shape[0]):
        ref = np.delete(deger, c, axis=0).ravel(); ref = ref[~np.isnan(ref)]
        kendi = deger[c][~np.isnan(deger[c])]
        if len(ref) < 3 or len(kendi) == 0:
            continue
        z[c] = np.clip((kendi - ref.mean()) / max(ref.std(), taban), -Z_SINIR, Z_SINIR).mean()
    return z


def testler(x, R):
    """Bir kişiden R turluk benzetilmiş testler: (doğru mu, gizli kartın sırası, güven farkı, en yüksek skor)."""
    p = x[x.tur == 1]; i = x[x.tur == 2]
    if len(p) < R or len(i) < (N_KART - 1) * R:
        return []
    pg, pn = p.gsr.to_numpy()[:R], p.nabiz.to_numpy()[:R]
    ig = i.gsr.to_numpy()[:(N_KART - 1) * R].reshape(R, N_KART - 1)
    inb = i.nabiz.to_numpy()[:(N_KART - 1) * R].reshape(R, N_KART - 1)
    out = []
    for _ in range(TEKRAR):
        k = np.argsort(rng.random((R, N_KART - 1)), axis=1)
        g = np.vstack([pg, np.take_along_axis(ig, k, 1).T]); n = np.vstack([pn, np.take_along_axis(inb, k, 1).T])
        s = W_GSR * kart_z(g, TABAN_GSR) + W_NABIZ * kart_z(n, TABAN_NABIZ)
        if np.isnan(s).any():
            continue
        sirali = np.sort(s)[::-1]
        out.append((int(np.argmax(s) == 0), 1 + int((s[1:] > s[0]).sum()), sirali[0] - sirali[1], sirali[0]))
    return out


def tablo(veriler, R):
    rows = []
    for kisi, x in den[den.veri.isin(veriler)].groupby("kisi"):
        rows += [(kisi, x.veri.iloc[0], *t) for t in testler(x, R)]
    return pd.DataFrame(rows, columns=["kisi", "veri", "dogru", "sira", "fark", "en_yuksek"])


def kisi_sayisi(t):
    return t.kisi.nunique()


print("=" * 100)
print("1) TUR SAYISINA GÖRE BAŞARI (5 kart, şans %20; gizli kartın sırası, şans 3,0)")
print("=" * 100)
TUM = {}
for veri in ["gdfqa", "mgbck", "xm926"]:
    print(f"\n{veri}:")
    for R in range(1, 9):
        t = tablo([veri], R)
        if kisi_sayisi(t) < 20:
            continue
        TUM[(veri, R)] = t
        kisi = t.groupby("kisi").dogru.mean()
        print(f"  {R} tur ({kisi_sayisi(t):3d} kişi): bulma %{100 * t.dogru.mean():4.1f}  "
              f"(kişiler arası ±{100 * 1.96 * kisi.std() / np.sqrt(len(kisi)):.0f})  ort. sıra {t.sira.mean():.2f}")

print("\n" + "=" * 100)
print("2) GÜVEN: 1. ile 2. kartın skor farkına göre tahminin doğru çıkma oranı")
print("   Grup sınırları EĞİTİM veri setlerinden (üçte birlikler), oranlar dışarıda bırakılan veri setinde.")
print("=" * 100)


def gruplar(egitim, R):
    f = pd.concat([TUM[(v, R)] for v in egitim if (v, R) in TUM]).fark
    return np.round(np.quantile(f, [1 / 3, 2 / 3]), 2)


def oranlar(t, sinir):
    etiket = np.digitize(t.fark, sinir)
    return [(t.dogru[etiket == g].mean(), (etiket == g).mean()) for g in range(3)]


for R in (3, 5):
    print(f"\n{R} tur:")
    adaylar = [v for v in ["gdfqa", "mgbck", "xm926"] if (v, R) in TUM]
    for test in adaylar:
        egitim = [v for v in adaylar if v != test]
        if egitim:
            sinir = gruplar(egitim, R); kaynak = "+".join(egitim)
        else:                                                  # tek veri seti: kişilerin yarısında sınır, diğer yarısında oran
            t = TUM[(test, R)]; kisiler = np.array(t.kisi.unique(), dtype=object); rng.shuffle(kisiler); yari = set(kisiler[: len(kisiler) // 2])
            sinir = np.round(np.quantile(t[t.kisi.isin(yari)].fark, [1 / 3, 2 / 3]), 2); kaynak = f"{test} kişilerin yarısı"
            TUM[("_yari", R)] = t[~t.kisi.isin(yari)]; test_t = TUM[("_yari", R)]
        test_t = TUM[(test, R)] if egitim else TUM[("_yari", R)]
        o = oranlar(test_t, sinir)
        print(f"  test {test:<6} (sınırlar {kaynak}: {sinir[0]:.2f} / {sinir[1]:.2f}): "
              f"fark < {sinir[0]:.2f} → %{100 * o[0][0]:.0f}   {sinir[0]:.2f}–{sinir[1]:.2f} → %{100 * o[1][0]:.0f}   "
              f"≥ {sinir[1]:.2f} → %{100 * o[2][0]:.0f}   (genel %{100 * test_t.dogru.mean():.0f})")

print("\n" + "=" * 100)
print("3) ÖNERİLEN SABİT GRUPLAR (üç eğitim setinin birlikte üçte birlikleri, yuvarlanmış) ve her veri setinde oranlar")
print("=" * 100)
for R in (3, 5):
    havuz = pd.concat([TUM[(v, R)] for v in ["gdfqa", "mgbck", "xm926"] if (v, R) in TUM])
    sinir = np.round(np.quantile(havuz.fark, [1 / 3, 2 / 3]), 1)
    print(f"\n{R} tur: gruplar fark < {sinir[0]:.1f} (düşük), {sinir[0]:.1f}–{sinir[1]:.1f} (orta), ≥ {sinir[1]:.1f} (yüksek)")
    for v in ["gdfqa", "mgbck", "xm926"]:
        if (v, R) not in TUM:
            continue
        o = oranlar(TUM[(v, R)], sinir)
        print(f"  {v:<6}: düşük %{100 * o[0][0]:3.0f} ({100 * o[0][1]:.0f}% test)  orta %{100 * o[1][0]:3.0f} ({100 * o[1][1]:.0f}%)  "
              f"yüksek %{100 * o[2][0]:3.0f} ({100 * o[2][1]:.0f}%)")
    o = oranlar(havuz, sinir)
    print(f"  hepsi : düşük %{100 * o[0][0]:3.0f}  orta %{100 * o[1][0]:3.0f}  yüksek %{100 * o[2][0]:3.0f}")
    ust = havuz.en_yuksek >= M["supheli"]
    print(f"  karşılaştırma: en yüksek skor ŞÜPHELİ sınırının (0,43) üstündeyse %{100 * havuz.dogru[ust].mean():.0f} doğru "
          f"({100 * ust.mean():.0f}% test), altındaysa %{100 * havuz.dogru[~ust].mean():.0f}")
