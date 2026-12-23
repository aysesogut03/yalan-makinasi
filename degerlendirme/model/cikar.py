# MODEL: Tahmindeki ağırlıkların herkese açık veri setlerinden nasıl çıkarıldığı (degerlendirme/README.md).
#
# BU DOSYA (degerlendirme/model/cikar.py): 1. adım. Üç ham veri setindeki her soru için tepkiyi sistemin
#   formülüyle hesaplar; denemeler.csv, dinlenme.csv ve kalite.csv'yi yazar.

import sys, os, glob, numpy as np, pandas as pd
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import ortak as O
K = str(O.VERI)
FS = 50

def anlar_dinlenme(bas, son):
    out = []; tau = bas + 2 + 6
    while tau + 10 <= son:
        out.append(tau); tau += 1.0
    return out

def isle(gsr_us, ekg, ekg_fs, onsetler, etiketler, dinlenme_aralik=None, ek_dinlenme=None):
    """gsr_us: 50 Hz µS. Sisteme uyması için işaret çevrilir (terleme -> düşüş)."""
    gsr_t = list(np.arange(len(gsr_us))/FS); gsr_v = list(-np.asarray(gsr_us, float))
    atim = O.atimlar_ekg(ekg, ekg_fs); nabiz = O.A.temiz_nabiz(list(atim))
    sat = []
    for t, et in zip(onsetler, etiketler):
        r = O.tepkiler(gsr_t, gsr_v, nabiz, t); r.update(et); r["t"] = t; sat.append(r)
    din = []
    if dinlenme_aralik:
        for a in anlar_dinlenme(*dinlenme_aralik):
            din.append(O.tepkiler(gsr_t, gsr_v, nabiz, a))
    if ek_dinlenme is not None:
        din += ek_dinlenme
    kalite = dict(atim=len(atim), temiz=len(nabiz), sure_dk=len(ekg)/ekg_fs/60)
    return sat, din, kalite

def yukselen(m):
    m = np.asarray(m).astype(int); return np.where(np.diff(m) == 1)[0] + 1

# ---------- mgbck ----------
def mgbck(f):
    pp = os.path.basename(f)[8:11]
    d = pd.read_csv(f)
    on = yukselen(d.iloc[:, 9].astype(str).str.strip() == "1")
    et = [dict(veri="mgbck", pp=pp, kosul=int(d.iloc[i, 4]), tur=int(d.iloc[i, 7]),
               hareket=int((d["Movement"].iloc[i:i+10*FS] != 0).any())) for i in on]
    ekg = d[[f"HR{k}" for k in range(1, 11)]].to_numpy().ravel()
    # dinlenme: ayrı 2 dk kayıt
    bf = f.replace("CITPFULL", "BASEHR"); din = None
    if os.path.exists(bf):
        b = pd.read_csv(bf)
        bg = list(np.arange(len(b))/FS); bv = list(-b["SCL"].astype(float).to_numpy())
        bn = O.A.temiz_nabiz(list(O.atimlar_ekg(b[[f"HR{k}" for k in range(1, 11)]].to_numpy().ravel(), 500)))
        din = [O.tepkiler(bg, bv, bn, a) for a in anlar_dinlenme(0, len(b)/FS)]
    sat, din, k = isle(d["SCL"].astype(float).to_numpy(), ekg, 500, on/FS, et, None, din)
    return "mgbck", pp, sat, din, k

# ---------- xm926 ----------
def xm926(f):
    pp = os.path.basename(f)[7:-4]
    d = np.genfromtxt(f, skip_header=1, invalid_raise=False)
    on = yukselen(d[:, 6] == 1)
    et = [dict(veri="xm926", pp=pp, kosul=int(d[i, 0]), tur=int(d[i, 4]), hareket=0) for i in on]
    ekg = d[:, 9:19].ravel()
    ilk = on[0]/FS if len(on) else 0
    sat, din, k = isle(d[:, 7], ekg, 500, on/FS, et, (0, ilk - 1) if ilk > 40 else None)
    return "xm926", pp, sat, din, k

# ---------- gdfqa ----------
def gdfqa(f):
    pp = os.path.basename(f).split("_")[0]
    d = pd.read_csv(f, sep="\t", header=None, usecols=range(6)).to_numpy(float)
    kod = sum(((d[:, 2+j] == 5).astype(int) << j) for j in range(4))
    deg = np.where(np.diff(kod) != 0)[0] + 1
    on = deg[0::2]; on = on[kod[on] < 9]
    r = pd.read_csv(os.path.join(K, "1_ocular_CIT_gdfqa/Data", f"RESULTS_FILE_{pp}.txt"), sep="\t")
    if len(r) != len(on):
        return "gdfqa", pp, [], [], dict(hata=f"{len(on)} isaret / {len(r)} satir")
    et = [dict(veri="gdfqa", pp=pp, kosul=int(k), tur=int(t), hareket=0)
          for k, t in zip(r["CHOSEN_CARD_CONDITION"], r["CURRENT_CARD_RELEVANCE"])]
    gsr50 = d[: len(d)//10*10, 0].reshape(-1, 10).mean(1)
    ilk = on[0]/500
    sat, din, k = isle(gsr50, d[:, 1], 500, on/500, et, (0, ilk - 1) if ilk > 40 else None)
    return "gdfqa", pp, sat, din, k

def calis(is_):
    fn, f = is_
    try:
        return fn(f)
    except Exception as e:
        return fn.__name__, os.path.basename(f), [], [], dict(hata=repr(e))

if __name__ == "__main__":
    isler = [(mgbck, f) for f in sorted(glob.glob(K + "/2_hide_or_seek_mgbck/Data/csv format/CITPFULL*.csv"))]
    isler += [(xm926, f) for f in sorted(glob.glob(K + "/7_orienting_inhibition_xm926/Data files/CITFULL*.txt"))]
    isler += [(gdfqa, f) for f in sorted(glob.glob(K + "/1_ocular_CIT_gdfqa/Data/Physiological/*_exp.txt"))]
    tum, dins, kal = [], [], []
    with Pool(6) as p:
        for veri, pp, sat, din, k in p.imap_unordered(calis, isler):
            tum += sat; dins += [dict(x, veri=veri, pp=pp) for x in din]; kal.append(dict(k, veri=veri, pp=pp))
    O.ARA.mkdir(exist_ok=True); out = str(O.ARA)
    pd.DataFrame(tum).to_csv(out + "/denemeler.csv", index=False)
    pd.DataFrame(dins).to_csv(out + "/dinlenme.csv", index=False)
    pd.DataFrame(kal).to_csv(out + "/kalite.csv", index=False)
    print("bitti", len(tum), "deneme", len(dins), "dinlenme anı")

