# MODEL: Tahmindeki ağırlıkların herkese açık veri setlerinden nasıl çıkarıldığı (degerlendirme/README.md).
#
# BU DOSYA (degerlendirme/model/sinir.py): 3. adım. Ağırlıkları ve karar sınırlarını öğrenir, model.json'a
#   yazar. kart_degerlendir.py bunların iki basamağa yuvarlanmış hâlini kullanır.

import sys, os, numpy as np, pandas as pd, warnings, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import egit as E
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.metrics import roc_auc_score
warnings.filterwarnings("ignore"); rng = np.random.default_rng(0)
z = pd.read_csv(E.D + "/z_notr.csv", dtype={"pp": str})
z["g"] = z.gsr_z.clip(-3, 5); z["h"] = -z.hr_1_8_z.clip(-5, 3)   # h: pozitif = nabız DÜŞTÜ (sistem düzeltilince)
z = z.dropna(subset=["g", "h"])

def agirlik(df):
    m = LogisticRegression(class_weight="balanced").fit(df[["g", "h"]], df.y)
    w = np.abs(m.coef_[0]); return w / w.sum()

print("Katsayılar (toplam 1):")
print("  tüm eğitim (gizle vs ilgisiz + söyle)   GSR %.2f  nabız %.2f" % tuple(agirlik(z)))
print("  sadece gizle vs ilgisiz (klasik kart)   GSR %.2f  nabız %.2f" % tuple(agirlik(z[z.grup != "soyle_onemli"])))
for v in z.veri.unique(): print(f"  sadece {v:6s}                           GSR %.2f  nabız %.2f" % tuple(agirlik(z[z.veri == v])))

def tur3(df, w, n=3, tekrar=20):
    """Her kişi ve grup için rastgele 3 sorunun skor ortalaması = 3 tur ortalaması."""
    df = df.assign(s=w[0] * df.g + w[1] * df.h); out = []
    for (k, gr), x in df.groupby(["kisi", "grup"]):
        v = x.s.to_numpy()
        if len(v) < n: continue
        for _ in range(tekrar if gr != "ilgisiz" else tekrar * 2):
            out.append((k, gr, rng.choice(v, n, replace=False).mean()))
    return pd.DataFrame(out, columns=["kisi", "grup", "s"])

def oranlar(t, yalan, supheli):
    r = {}
    for gr in ["gizle_onemli", "ilgisiz", "soyle_onemli"]:
        s = t[t.grup == gr].s
        r[gr] = dict(yalan=round((s >= yalan).mean(), 3), supheli=round(((s >= supheli) & (s < yalan)).mean(), 3),
                     dogru=round((s < supheli).mean(), 3))
    return r

# --- Kişi bazında çapraz doğrulama: sınırlar eğitim kişilerinden, oranlar doğrulama kişilerinden
kisiler = z.kisi.unique(); sonuc = []; aucs = []
for tr_i, va_i in GroupKFold(5).split(kisiler, groups=kisiler):
    tr = z[z.kisi.isin(kisiler[tr_i])]; va = z[z.kisi.isin(kisiler[va_i])]
    w = agirlik(tr); ttr = tur3(tr, w); tva = tur3(va, w)
    masum = ttr[ttr.grup != "gizle_onemli"].s
    yalan, supheli = np.quantile(masum, 0.95), np.quantile(masum, 0.80)
    sonuc.append(oranlar(tva, yalan, supheli))
    aucs.append((roc_auc_score(tva.grup == "gizle_onemli", tva.s),
                 roc_auc_score(tva[tva.grup != "soyle_onemli"].grup == "gizle_onemli", tva[tva.grup != "soyle_onemli"].s)))
print("\n3 tur ortalamasıyla doğrulama AUC (tüm masumlar / sadece ilgisiz):", np.round(np.mean(aucs, 0), 3), "±", np.round(np.std(aucs, 0), 3))
ort = {g: {k: round(np.mean([s[g][k] for s in sonuc]), 3) for k in ["yalan", "supheli", "dogru"]} for g in sonuc[0]}
print("Doğrulama kişilerinde karar oranları (sınırlar eğitimden):")
for g, v in ort.items(): print(f"  {g:13s} {v}")

# --- Son değerler: tüm eğitim verisi
w = agirlik(z); t = tur3(z, w); masum = t[t.grup != "gizle_onemli"].s
yalan, supheli = np.quantile(masum, 0.95), np.quantile(masum, 0.80)
print("\nSON: ağırlık GSR %.2f nabız %.2f | ŞÜPHELİ sınırı %.2f | YALAN sınırı %.2f" % (w[0], w[1], supheli, yalan))
print("Tüm eğitimde karar oranları:", json.dumps(oranlar(t, yalan, supheli), ensure_ascii=False))
# tek soru (tur ortalaması yok) olsaydı
t1 = tur3(z, w, n=1, tekrar=1); print("Tek turla (ortalamasız) aynı sınırlar:", json.dumps(oranlar(t1, yalan, supheli), ensure_ascii=False))
# sadece GSR (nabız kullanılamazsa)
wg = np.array([1.0, 0.0]); tg = tur3(z, wg); mg = tg[tg.grup != "gizle_onemli"].s
yg, sg = np.quantile(mg, 0.95), np.quantile(mg, 0.80)
print("Sadece GSR: ŞÜPHELİ %.2f YALAN %.2f" % (sg, yg), json.dumps(oranlar(tg, yg, sg), ensure_ascii=False))
json.dump(dict(w_gsr=w[0], w_nabiz=w[1], supheli=supheli, yalan=yalan, gsr_supheli=sg, gsr_yalan=yg), open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.json"), "w"))
