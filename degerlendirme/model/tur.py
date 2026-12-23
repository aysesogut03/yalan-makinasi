# MODEL: Tahmindeki ağırlıkların herkese açık veri setlerinden nasıl çıkarıldığı (degerlendirme/README.md).
#
# BU DOSYA (degerlendirme/model/tur.py): Tur sayısına göre gizli kartı bulma oranı ve sırası, kart
#   gizlenmeyen testte yanlış alarm. Ana README'deki tablonun kaynağı; çıktısı: tur_sonuc.txt

import json, os, numpy as np, warnings
from scipy.stats import binom
warnings.filterwarnings("ignore")
import egit as E
M = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.json")))
z = E.z_ekle(E.den, "notr")
z["s"] = M["w_gsr"]*z.gsr_z.clip(-3,5) + M["w_nabiz"]*(-z.hr_1_8_z.clip(-5,3))
z["g"] = z.gsr_z.clip(-3,5)
z = z[z.kosul == 1]                     # her şeye "hayır" diyerek gizleyenler
rng = np.random.default_rng(7)
TUR = [1,2,3,4,5,6,8]
def sim(kol, R, n_kart=5, tekrar=300):
    bul, sira, alarm_s, alarm_y, kisi_say = [], [], [], [], 0
    for k, x in z.groupby("kisi"):
        p = x[x.tur==1][kol].dropna().to_numpy(); i = x[x.tur==2][kol].dropna().to_numpy()
        if len(p) < R or len(i) < R*n_kart: continue
        kisi_say += 1
        for _ in range(tekrar):
            ps = rng.choice(p, R, replace=False).mean()
            ir = rng.choice(i, (n_kart, R), replace=False).mean(1)
            others = ir[:n_kart-1]
            bul.append(ps > others.max()); sira.append(1 + (others > ps).sum())
            alarm_s.append(ir.max() >= M["supheli"]); alarm_y.append(ir.max() >= M["yalan"])
    return kisi_say, np.mean(bul), np.mean(sira), np.mean(alarm_s), np.mean(alarm_y)
for ad, kol in [("GSR+nabız (model)", "s"), ("sadece GSR", "g")]:
    print(f"\n{ad}  (5 kart, şans %20, rastgele sıra ortalaması 3,0)")
    print(" tur  kişi  bulma  gizli kartın ort. sırası  boş testte ŞÜPHELİ+  boş testte YALAN")
    for R in TUR:
        n, b, s, a1, a2 = sim(kol, R)
        print(f"  {R}   {n:4d}   %{100*b:3.0f}     {s:.2f}                    %{100*a1:3.0f}                 %{100*a2:3.0f}")
print("\nKaç kişi gerekir? (n kişide 'şanstan iyi' diyebilmek için gereken en az bulma; p<0,05) ve bulma oranı p iken bunu görme olasılığı")
for n in (3,5,8,10,15,20):
    esik = next(k for k in range(n+1) if binom.sf(k-1, n, 0.2) < 0.05)
    print(f"  {n:2d} kişi: en az {esik} bulmalı | p=%50 → %{100*binom.sf(esik-1,n,.5):.0f}, p=%60 → %{100*binom.sf(esik-1,n,.6):.0f}, p=%70 → %{100*binom.sf(esik-1,n,.7):.0f}")
