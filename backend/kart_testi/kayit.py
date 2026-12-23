# Kart testi klasörünün dosyalarını okur; canlı kayıttan test aralığını kopyalar.

import csv
from pathlib import Path

import sinyal_arsivi

PAY_SN = 30            # ölçümler test aralığının bu kadar dışından da kopyalanır


def csv_oku(yol: Path) -> list[dict]:
    try:
        with open(yol, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def olcumleri_kopyala(kaynaklar: list[Path], hedef: Path, bas: float, son: float) -> bool:
    """Canlı kayıt klasörlerinden [bas-PAY, son+PAY] aralığındaki satırları hedefe yazar. Okuyucu test
    sırasında yeniden başladıysa birden çok klasör olur; satırlar sırayla birleştirilir."""
    for ad in sinyal_arsivi.DOSYALAR:
        baslik, satirlar = None, []
        for klasor in kaynaklar:
            metin = sinyal_arsivi.araligi_suz(klasor / ad, bas - PAY_SN, son + PAY_SN)
            if metin is None:
                continue
            ilk, *govde = metin.splitlines()
            baslik = baslik or ilk
            satirlar += govde
        if baslik is not None:
            (hedef / ad).write_text("\n".join([baslik, *satirlar]) + "\n", encoding="utf-8")
    for klasor in kaynaklar:
        if (klasor / "oturum.json").exists():
            (hedef / "oturum.json").write_text((klasor / "oturum.json").read_text(encoding="utf-8"), encoding="utf-8")
            break
    return (hedef / "olcumler.csv").exists()


def klasor_gosterimleri(klasor: Path) -> list[dict]:
    """sorular.csv'deki gösterimler (terminal aracının klasörleri de olur). Tampon kartın adı metinde yazar."""
    gosterimler = []
    for no, r in enumerate(csv_oku(klasor / "sorular.csv"), start=1):
        kart = r["secenek"] if r["secenek"] not in ("tampon", "isinma") else r["metin"].split(": ", 1)[-1]
        gosterimler.append({"no": no, "t": float(r["t"]), "sira": int(r["sira"]), "tur": int(r["tur"]), "kart": kart,
                            "tampon": int(r["secenek"] in ("tampon", "isinma")), "iptal": int(r["iptal"] or 0)})
    return gosterimler
