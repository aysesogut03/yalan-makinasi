# MODEL: Tahmindeki ağırlıkların herkese açık veri setlerinden nasıl çıkarıldığı (degerlendirme/README.md).
#
# BU DOSYA (degerlendirme/model/sizintisiz.py): Denetim. Ağırlıklar her veri seti için o set hiç
#   kullanılmadan yeniden öğrenilir; başarı ezberden mi geliyor? Çıktısı: sizintisiz_sonuc.txt

import json, os, numpy as np, warnings
from sklearn.linear_model import LogisticRegression
warnings.filterwarnings("ignore")
import egit as E
M = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.json")))
z = E.z_ekle(E.den, "notr")
z["g"] = z.gsr_z.clip(-3, 5); z["h"] = -z.hr_1_8_z.clip(-5, 3)
z = z.dropna(subset=["g", "h"])
rng = np.random.default_rng(11); TEKRAR = 200; N = 5
def agirlik(df):
    m = LogisticRegression(class_weight="balanced").fit(df[["g", "h"]], df.y)
    w = m.coef_[0]; return w / w.sum()
def oran(df, w, R):
    df = df[df.kosul == 1].assign(s=w[0]*df.g + w[1]*df.h).sort_values("t")
    out = []
    for _, x in df.groupby("kisi"):
        p = x[x.tur==1].s.to_numpy(); i = x[x.tur==2].s.to_numpy()
        if len(p) < R or len(i) < (N-1)*R: continue
        blok = i[:(N-1)*R].reshape(R, N-1); h = 0
        for _ in range(TEKRAR):
            T = np.vstack([p[:R], rng.permuted(blok, axis=1).T]); h += np.argmax(T.mean(1)) == 0
        out.append(h / TEKRAR)
    return (np.mean(out), len(out)) if out else (None, 0)
print(f"Tüm veriyle öğrenilmiş ağırlık (sızıntılı): GSR {M['w_gsr']:.2f} / nabız {M['w_nabiz']:.2f}\n")
for test, egitim in [("xm926", ["mgbck", "gdfqa"]), ("mgbck", ["xm926", "gdfqa"]), ("gdfqa", ["xm926", "mgbck"])]:
    w = agirlik(z[z.veri.isin(egitim)])
    print(f"{test} için ağırlık ({'+'.join(egitim)} ile öğrenildi): GSR {w[0]:.2f} / nabız {w[1]:.2f}")
    for R in (2, 3, 4, 5, 6, 8):
        a, n = oran(z[z.veri == test], w, R); b, _ = oran(z[z.veri == test], np.array([M["w_gsr"], M["w_nabiz"]]), R)
        if n >= 20: print(f"  {R} tur ({n} kişi): sızıntısız %{100*a:.0f}   (sızıntılı ağırlıkla %{100*b:.0f})")
    print()
