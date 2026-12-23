# MODEL: Tahmindeki ağırlıkların herkese açık veri setlerinden nasıl çıkarıldığı (degerlendirme/README.md).
#
# BU DOSYA (degerlendirme/model/egit.py): 2. adım. Hangi z yöntemi, pencere ve model? Kişi bazında çapraz
#   doğrulamayla karşılaştırır (secim.csv); test veri setlerine dokunmaz.

import sys, os, numpy as np, pandas as pd, warnings
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import GroupKFold
from sklearn.metrics import roc_auc_score
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import ortak as O
D = str(O.ARA)
den = pd.read_csv(D + "/denemeler.csv", dtype={"pp": str}); din = pd.read_csv(D + "/dinlenme.csv", dtype={"pp": str})
den["kisi"] = den.veri + "_" + den.pp.astype(str); din["kisi"] = din.veri + "_" + din.pp.astype(str)
den = den[den.tur.isin([1, 2])].copy()
den["y"] = ((den.kosul == 1) & (den.tur == 1)).astype(int)          # gizlenen = yalan
den["grup"] = np.select([den.y == 1, (den.kosul == 2) & (den.tur == 1)], ["gizle_onemli", "soyle_onemli"], "ilgisiz")
SIG = ["gsr", "gsr_dt", "hr_1_8", "hr_1_10", "hr_3_10"]
MIN_SD = {"gsr": 1e-3, "gsr_dt": 1e-3, "hr_1_8": 0.5, "hr_1_10": 0.5, "hr_3_10": 0.5}

def z_ekle(df, yontem):
    out = []
    for k, g in df.groupby("kisi"):
        g = g.copy(); r = din[din.kisi == k]
        for s in SIG:
            irr = g.loc[g.tur == 2, s]
            if yontem == "notr":
                ref_sum, ref_n = irr.sum(), irr.count(); ref_sq = (irr**2).sum()
                # ilgisiz denemenin kendisi kendi referansına girmesin (leave-one-out)
                x = g[s]; ic = (g.tur == 2) & x.notna()
                n = np.where(ic, ref_n - 1, ref_n); sm = np.where(ic, ref_sum - x.fillna(0), ref_sum)
                sq = np.where(ic, ref_sq - x.fillna(0)**2, ref_sq)
                mu = sm / n; sd = np.sqrt(np.maximum(sq / n - mu**2, 0))
            else:
                ref = r[s].dropna() if yontem == "dinlenme" else pd.concat([r[s].dropna(), irr.dropna()])
                if len(ref) < 5: g[s + "_z"] = np.nan; continue
                mu, sd = ref.mean(), ref.std(ddof=0)
            g[s + "_z"] = (g[s] - mu) / np.maximum(sd, MIN_SD[s])
        out.append(g)
    return pd.concat(out)

def cv(df, ozellik, model="lr", k=5):
    df = df.dropna(subset=ozellik); X = df[ozellik].to_numpy(); y = df.y.to_numpy(); gr = df.kisi.to_numpy()
    tr_auc, va_auc, kats = [], [], []
    for tr, va in GroupKFold(k).split(X, y, gr):
        m = (LogisticRegression(class_weight="balanced") if model == "lr"
             else HistGradientBoostingClassifier(max_depth=3, max_iter=150, class_weight="balanced"))
        m.fit(X[tr], y[tr])
        tr_auc.append(roc_auc_score(y[tr], m.predict_proba(X[tr])[:, 1]))
        va_auc.append(roc_auc_score(y[va], m.predict_proba(X[va])[:, 1]))
        if model == "lr": kats.append(m.coef_[0])
    return np.mean(tr_auc), np.mean(va_auc), np.std(va_auc), np.array(kats), len(df), df.kisi.nunique()

def lodo(df, ozellik):
    df = df.dropna(subset=ozellik); res = {}
    for v in df.veri.unique():
        tr, te = df[df.veri != v], df[df.veri == v]
        m = LogisticRegression(class_weight="balanced").fit(tr[ozellik], tr.y)
        res[v] = roc_auc_score(te.y, m.predict_proba(te[ozellik])[:, 1])
    return res

if __name__ == "__main__":
    print("deneme sayısı:", den.groupby(["veri", "grup"]).size().unstack().to_string())
    print("dinlenme anı olan kişi:", din.groupby("veri").kisi.nunique().to_dict())
    sonuc = []
    for yontem in ["notr", "dinlenme", "sistem"]:
        z = z_ekle(den, yontem)
        if yontem != "notr": z = z[z.veri.isin(din.veri.unique())]
        z.to_csv(f"{D}/z_{yontem}.csv", index=False)
        for hr in ["hr_1_8", "hr_1_10", "hr_3_10"]:
            for oz in (["gsr_z"], [hr + "_z"], ["gsr_z", hr + "_z"]):
                if oz == ["gsr_z"] and hr != "hr_1_8": continue
                tr, va, sd, kat, n, nk = cv(z, oz)
                sonuc.append(dict(yontem=yontem, ozellik="+".join(oz), egitim_auc=round(tr, 3), dogrulama_auc=round(va, 3),
                                  auc_sapma=round(sd, 3), fark=round(tr - va, 3), kat_ort=np.round(kat.mean(0), 3).tolist(),
                                  kat_sapma=np.round(kat.std(0), 3).tolist(), deneme=n, kisi=nk))
    r = pd.DataFrame(sonuc); pd.set_option("display.width", 250); print(r.to_string())
    r.to_csv(D + "/secim.csv", index=False)
