# Kart testinde görüntü: kaydı yazar ve kart anına göre tepkiyi hesaplar. Tahmine KATILMAZ
# (ağırlık 0; README.md, 7. bölüm), yalnız gösterilir ve kaydedilir.

import csv
import statistics as st
import threading
from pathlib import Path

from .kayit import csv_oku, klasor_gosterimleri

# Görüntü pencereleri (kart 3 sn ekranda): taban -8..-2 (önceki kartın etkisi geçmiş, yeni kart beklentisi
# başlamamış; 2 sn'lik taban göz kırpma için çok kısa), kart sırasında 0..3 (kırpma bastırılır), kart
# sonrasında 3..6 (kırpma toparlanır). Tek 0..5 penceresi bu iki zıt etkiyi birbirine katıyordu
# (Leal & Vrij 2008; Peth ve ark. 2013; Marchak 2013).
GORUNTU_ONCE, GORUNTU_SIRASINDA, GORUNTU_SONRA = (-8.0, -2.0), (0.0, 3.0), (3.0, 6.0)
GORUNTU_OLAYLARI = ("kirpma", "bakis_kacirma", "mikro_ifade", "dokunma", "bas_jesti")
GORUNTU_SUTUNLARI = ["t", "yuz_var", "kalibrasyon", "ifade_skoru", "hareket", "kirpma_dk", "bakis_kacirma", "mikro_ifade"]


def goruntu_oku(klasor: Path) -> tuple[list[tuple[float, int, float | None]], list[tuple[float, str]]]:
    """Test klasöründeki görüntü kaydı: saniyelik seri (t, yüz var mı, hareket) ve olaylar (t, tür)."""
    seri = [(float(r["t"]), int(r["yuz_var"] or 0), float(r["hareket"]) if r.get("hareket") else None)
            for r in csv_oku(klasor / "goruntu.csv") if r.get("t")]
    olaylar = sorted((float(r["t"]), r["tur"]) for r in csv_oku(klasor / "goruntu_olaylari.csv") if r.get("t"))
    return seri, olaylar


def goruntu_tepkisi(seri: list, olaylar: list, t: float) -> dict | None:
    """Kart anına göre görüntü tepkisi. Saniyedeki olay sayısı: sirasinda = (0..3) - taban,
    sonra = (3..6) - taban, olay = (3..6) - (0..3) (bastırma sonrası toparlanma; türe göre de).
    hareket = kart sırasındaki ortalama baş hareketi - taban. Pencerelerden birinde yüz yoksa None."""
    def yuzlu(a, b):
        return [s for s in seri if a <= s[0] - t <= b and s[1]]
    once, sirasinda, sonra = yuzlu(*GORUNTU_ONCE), yuzlu(*GORUNTU_SIRASINDA), yuzlu(*GORUNTU_SONRA)
    if not once or not sirasinda or not sonra:
        return None

    def hiz(tur, pencere):
        a, b = pencere
        return sum(1 for o in olaylar if (tur is None or o[1] == tur) and a <= o[0] - t < b) / (b - a)
    turler = {tur: round(hiz(tur, GORUNTU_SONRA) - hiz(tur, GORUNTU_SIRASINDA), 3) for tur in GORUNTU_OLAYLARI}
    taban = hiz(None, GORUNTU_ONCE)
    hareket_once = [s[2] for s in once if s[2] is not None]
    hareket_sirasinda = [s[2] for s in sirasinda if s[2] is not None]
    hareket = (round(st.mean(hareket_sirasinda) - st.mean(hareket_once), 4)
               if hareket_once and hareket_sirasinda else None)
    return {"olay": round(sum(turler.values()), 3),
            "olay_sirasinda": round(hiz(None, GORUNTU_SIRASINDA) - taban, 3),
            "olay_sonra": round(hiz(None, GORUNTU_SONRA) - taban, 3),
            "hareket": hareket, "turler": turler}


def goruntu_kartlari(klasor: Path) -> list[dict]:
    """Her kartın sayılan gösterimlerindeki görüntü tepkisinin ortalaması, toplam olay farkına göre sıralı."""
    seri, olaylar = goruntu_oku(klasor)
    if not seri:
        return []
    kartlar: dict[str, list[dict]] = {}
    for g in klasor_gosterimleri(klasor):
        if g["sira"] and not g["iptal"]:
            tepki = goruntu_tepkisi(seri, olaylar, g["t"])
            kartlar.setdefault(g["kart"], [])
            if tepki:
                kartlar[g["kart"]].append(tepki)
    sonuc = []
    for kart, tepkiler in kartlar.items():
        hareketler = [t["hareket"] for t in tepkiler if t["hareket"] is not None]
        sonuc.append({"kart": kart, "gosterim": len(tepkiler),
                      "olay": round(st.mean(t["olay"] for t in tepkiler), 3) if tepkiler else None,
                      "hareket": round(st.mean(hareketler), 4) if hareketler else None})
    return sorted(sonuc, key=lambda k: (k["olay"] is None, -(k["olay"] or 0)))


class GoruntuKaydi:
    """Test boyunca görüntü sunucusundan gelen değerleri goruntu.csv ve goruntu_olaylari.csv'ye yazar."""

    def __init__(self, istemci, klasor: Path):
        self._istemci, self._klasor = istemci, klasor
        self._kilit = threading.Lock()
        self._dosyalar = None
        self.sayi = 0

    @property
    def suruyor(self) -> bool:
        return self._dosyalar is not None

    def basla(self) -> None:
        seri = open(self._klasor / "goruntu.csv", "w", newline="", encoding="utf-8")
        olay = open(self._klasor / "goruntu_olaylari.csv", "w", newline="", encoding="utf-8")
        yaz_seri, yaz_olay = csv.writer(seri), csv.writer(olay)
        yaz_seri.writerow(GORUNTU_SUTUNLARI)
        yaz_olay.writerow(["t", "tur"])
        with self._kilit:
            self._dosyalar = (seri, olay, yaz_seri, yaz_olay)
        self._istemci.dinleyiciler.append(self._geldi)

    def _geldi(self, mesaj: dict) -> None:
        v = mesaj.get("vision") or {}
        with self._kilit:
            if self._dosyalar is None:
                return
            seri, olay, yaz_seri, yaz_olay = self._dosyalar
            yaz_seri.writerow([f"{mesaj['t']:.3f}", int(bool(v.get("face_detected"))), int(bool(mesaj.get("calibrating"))),
                               mesaj.get("vision_score"), v.get("motion"), v.get("blink_rate"),
                               v.get("gaze_away"), v.get("au_events")])
            for t, tur in mesaj.get("olaylar") or []:
                if tur in GORUNTU_OLAYLARI:
                    yaz_olay.writerow([f"{t:.3f}", tur])
            seri.flush()
            olay.flush()
            self.sayi += 1

    def bitir(self) -> None:
        if self._geldi in self._istemci.dinleyiciler:
            self._istemci.dinleyiciler.remove(self._geldi)
        with self._kilit:
            dosyalar, self._dosyalar = self._dosyalar, None
        if dosyalar:
            dosyalar[0].close()
            dosyalar[1].close()
