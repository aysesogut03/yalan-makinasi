# DEĞERLENDİRME: Testin adımları, puanlama ve tahmin; sensörleri test öncesi sınayan araçlar.
#
# BU DOSYA (degerlendirme/kayit_dosyalari.py): Test klasörünün dosyalarını yazar ve okur.
#
# AYRINTI: Soru anlarını sorular.csv'ye, testin ayarlarını kart_testi.json'a yazar; bozulan soruları
#   iptal işaretler; ön kontrol için kaydın son saniyelerini okur. Dosyalar önce geçici adla
#   yazılır, sonra yerine konur; okuyan program yarım dosya görmez. Terminal aracı da backend de
#   bu dosyayı kullanır, bu yüzden iki yolun klasörleri aynı biçimdedir.

import csv
import json
from pathlib import Path

SUTUNLAR = ["t", "sira", "tur", "secenek", "metin", "iptal", "gecikme_ms", "belirsizlik_ms"]
ON_KONTROL_SN = 30


def sorulari_yaz(klasor: Path, kayitlar: list[dict]) -> None:
    gecici = klasor / "sorular.csv.yaziliyor"
    with open(gecici, "w", newline="", encoding="utf-8") as f:
        yazici = csv.DictWriter(f, fieldnames=SUTUNLAR, restval="")
        yazici.writeheader()
        yazici.writerows(kayitlar)
    gecici.replace(klasor / "sorular.csv")


def ayarlari_yaz(klasor: Path, ayarlar: dict) -> None:
    gecici = klasor / "kart_testi.json.yaziliyor"
    gecici.write_text(json.dumps(ayarlar, ensure_ascii=False, indent=2), encoding="utf-8")
    gecici.replace(klasor / "kart_testi.json")


def bozulanlari_iptal_et(kayitlar: list[dict], metin: str) -> list[int]:
    numaralar = {int(n) for n in metin.replace(",", " ").split() if n.isdigit()}
    for k in kayitlar:
        if k["sira"] in numaralar:
            k["iptal"] = 1
    return sorted(n for n in numaralar if any(k["sira"] == n for k in kayitlar))


def son_saniyeler(klasor: Path, sure_sn: float) -> tuple[list[float], int, float]:
    def oku(ad, alan):
        try:
            with open(klasor / ad, encoding="utf-8", newline="") as f:
                return [(float(r["t"]), r.get(alan)) for r in csv.DictReader(f) if r.get("t")]
        except (OSError, ValueError):
            return []

    olcum = oku("olcumler.csv", "gsr_mv")
    if not olcum:
        return [], 0, sure_sn
    son = olcum[-1][0]
    sure_sn = min(sure_sn, son - olcum[0][0])
    gsr = [float(g) for t, g in olcum if t >= son - sure_sn and g not in (None, "")]
    atim = sum(1 for t, _ in oku("atimlar.csv", "t") if t >= son - sure_sn)
    return gsr, atim, sure_sn
