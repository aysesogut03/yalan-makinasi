# KALİTE: Bir kaydın modelin veri seti için uygun olup olmadığını ölçer.
#
# BU DOSYA (kalite/kart_degerlendir.py): Kart testi kaydını veri setindeki modelin kurallarıyla
#   değerlendirir: gizlenen kart diğerlerinden ayrılıyor mu?
#
# AYRINTI: hazir_veri_setleri/README.md, 7. bölümdeki model uygulanır; sistemin analiz
#   koduna (backend/analiz.py) dokunulmaz. Her soru için:
#     GSR tepkisi  = sorudan önceki 2 sn'nin ortalaması − soru sonrası 1–6 sn'nin en düşüğü (mV;
#                    Grove'da terleme değeri düşürür, yani pozitif = terleme arttı). Değer ESP32'nin
#                    güvenilir alt sınırına (150 mV) inmişse tepki kırpılmıştır; o soru GSR'da sayılmaz.
#     nabız tepkisi = sorudan önceki 6 sn'nin ortalama nabzı − soru sonrası 1–8 sn'ninki
#                    (BPM; pozitif = nabız düştü, model yalanda düşüş buldu)
#   Bir kartın her sorusu, diğer kartların sorularına göre z-skoruna çevrilir (en küçük sapma
#   GSR'da 3 mV, nabızda 1,5 BPM; z en fazla ±5), kartın 3 turu ortalanır ve
#   0,33 × GSR z + 0,67 × nabız z ile birleştirilir. ŞÜPHELİ ≥ 0,43, YALAN ≥ 0,88. En yüksek
#   skoru alan kart sistemin tahminidir; 5 kartta rastgele tahminin şansı %20'dir.
#   Atım temizleme kuralı olcutler.py'deki ile aynıdır (backend'deki temiz_nabiz). Kullanım:
#     .venv/bin/python -m kalite.kart_degerlendir                      en son kart testi kaydı
#     .venv/bin/python -m kalite.kart_degerlendir --gizli "kupa papazı"

import argparse
import bisect
import csv
import statistics as st
import sys
from dataclasses import dataclass
from pathlib import Path

from .olcutler import ADC_ALT_MV, temiz_araliklar

GSR_ONCE, GSR_SONRA = (-2.0, 0.0), (1.0, 6.0)
NABIZ_ONCE, NABIZ_SONRA = (-6.0, 0.0), (1.0, 8.0)
OLCUM_HZ = 50
MIN_DOLULUK = 0.6
MIN_GSR_SAPMA, MIN_NABIZ_SAPMA = 3.0, 1.5
Z_SINIR = 5.0
AGIRLIK_GSR, AGIRLIK_NABIZ = 0.33, 0.67
SUPHELI, YALAN = 0.43, 0.88
SUPHELI_YALNIZ_GSR, YALAN_YALNIZ_GSR = 0.62, 1.92


@dataclass
class Soru:
    t: float
    sira: int
    tur: int
    kart: str
    gsr: float | None = None
    nabiz: float | None = None


@dataclass
class KartSonucu:
    kart: str
    soru_sayisi: int
    gsr_mv: float | None
    nabiz_bpm: float | None
    gsr_z: float | None
    nabiz_z: float | None
    skor: float | None
    karar: str


def _aralik(zaman: list[float], deger: list[float], bas: float, son: float) -> list[float]:
    return deger[bisect.bisect_left(zaman, bas):bisect.bisect_right(zaman, son)]


def gsr_tepkisi(zaman: list[float], deger: list[float], t: float) -> float | None:
    once = _aralik(zaman, deger, t + GSR_ONCE[0], t + GSR_ONCE[1])
    sonra = _aralik(zaman, deger, t + GSR_SONRA[0], t + GSR_SONRA[1])
    if (len(once) < MIN_DOLULUK * OLCUM_HZ * (GSR_ONCE[1] - GSR_ONCE[0])
            or len(sonra) < MIN_DOLULUK * OLCUM_HZ * (GSR_SONRA[1] - GSR_SONRA[0])
            or min(sonra) < ADC_ALT_MV):
        return None
    return st.fmean(once) - min(sonra)


def temiz_nabiz(atimlar: list[float]) -> tuple[list[float], list[float]]:
    temiz = temiz_araliklar(atimlar)
    return [atimlar[i + 1] for i, _ in temiz], [60.0 / d for _, d in temiz]


def nabiz_tepkisi(zaman: list[float], bpm: list[float], t: float) -> float | None:
    once = _aralik(zaman, bpm, t + NABIZ_ONCE[0], t + NABIZ_ONCE[1])
    sonra = _aralik(zaman, bpm, t + NABIZ_SONRA[0], t + NABIZ_SONRA[1])
    if len(once) < 3 or len(sonra) < 3:
        return None
    return st.fmean(once) - st.fmean(sonra)


def _z(deger: float | None, referans: list[float], taban: float, ust: float, alt: float) -> float | None:
    referans = [r for r in referans if r is not None]
    if deger is None or len(referans) < 3:
        return None
    z = (deger - st.fmean(referans)) / max(st.pstdev(referans), taban)
    return max(alt, min(ust, z))


def _ortalama(degerler: list[float | None]) -> float | None:
    degerler = [d for d in degerler if d is not None]
    return st.fmean(degerler) if degerler else None


def kartlari_degerlendir(sorular: list[Soru]) -> list[KartSonucu]:
    sonuclar = []
    for kart in sorted({s.kart for s in sorular}):
        kendi = [s for s in sorular if s.kart == kart]
        diger = [s for s in sorular if s.kart != kart]
        gsr_z = _ortalama([_z(s.gsr, [d.gsr for d in diger], MIN_GSR_SAPMA, Z_SINIR, -Z_SINIR) for s in kendi])
        nabiz_z = _ortalama([_z(s.nabiz, [d.nabiz for d in diger], MIN_NABIZ_SAPMA, Z_SINIR, -Z_SINIR) for s in kendi])
        if gsr_z is not None and nabiz_z is not None:
            skor = AGIRLIK_GSR * gsr_z + AGIRLIK_NABIZ * nabiz_z
            sinir = (SUPHELI, YALAN)
        else:
            skor = gsr_z
            sinir = (SUPHELI_YALNIZ_GSR, YALAN_YALNIZ_GSR)
        if skor is None:
            karar = "ölçülemedi"
        elif skor >= sinir[1]:
            karar = "YALAN"
        elif skor >= sinir[0]:
            karar = "ŞÜPHELİ"
        else:
            karar = "DOĞRU"
        sonuclar.append(KartSonucu(kart, len(kendi), _ortalama([s.gsr for s in kendi]),
                                   _ortalama([s.nabiz for s in kendi]), gsr_z, nabiz_z, skor, karar))
    return sorted(sonuclar, key=lambda k: (k.skor is None, -(k.skor or 0)))


def kaydi_oku(klasor: Path) -> list[Soru]:
    def csv_oku(ad):
        with open(klasor / ad, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    olcum = [(float(r["t"]), float(r["gsr_mv"])) for r in csv_oku("olcumler.csv") if r.get("gsr_mv")]
    gsr_t, gsr_v = [t for t, _ in olcum], [v for _, v in olcum]
    nabiz_t, nabiz_v = temiz_nabiz(sorted(float(r["t"]) for r in csv_oku("atimlar.csv")))
    sorular = []
    for r in csv_oku("sorular.csv"):
        if int(r["sira"]) == 0 or r["iptal"] == "1":
            continue
        t = float(r["t"])
        sorular.append(Soru(t, int(r["sira"]), int(r["tur"]), r["secenek"],
                            gsr_tepkisi(gsr_t, gsr_v, t), nabiz_tepkisi(nabiz_t, nabiz_v, t)))
    return sorular


def _bicim(v: float | None, b: str) -> str:
    return "—" if v is None else format(v, b)


def rapor(klasor: Path, gizli: str | None = None) -> str:
    sorular = kaydi_oku(klasor)
    sonuclar = kartlari_degerlendir(sorular)
    satirlar = [
        f"KART TESTİ: {klasor.name}",
        f"Sayılan soru: {len(sorular)}  (GSR ölçülebilen {sum(s.gsr is not None for s in sorular)}, "
        f"nabız ölçülebilen {sum(s.nabiz is not None for s in sorular)})",
        "",
        f"{'Kart':<16} {'soru':>4} {'GSR tepkisi':>12} {'nabız düşüşü':>13} {'GSR z':>7} {'nabız z':>8} {'skor':>6}  karar",
    ]
    for k in sonuclar:
        isaret = "  ← GİZLENEN" if gizli and k.kart == gizli else ""
        satirlar.append(
            f"{k.kart:<16} {k.soru_sayisi:>4} {_bicim(k.gsr_mv, '+.1f'):>9} mV {_bicim(k.nabiz_bpm, '+.1f'):>9} BPM "
            f"{_bicim(k.gsr_z, '+.2f'):>7} {_bicim(k.nabiz_z, '+.2f'):>8} {_bicim(k.skor, '+.2f'):>6}  {k.karar}{isaret}")
    satirlar += ["", "Skor = 0,33 × GSR z + 0,67 × nabız z (3 turun ortalaması). ŞÜPHELİ ≥ 0,43, YALAN ≥ 0,88."]
    tahmin = next((k for k in sonuclar if k.skor is not None), None)
    if tahmin:
        satirlar.append(f"Sistemin tahmini (en yüksek skor): {tahmin.kart}")
    else:
        satirlar.append("Sistemin tahmini: yok. GSR hiçbir soruda ölçülemedi (çoğunlukla değer ESP32'nin "
                        "150 mV alt sınırında kırpıldığı için); model GSR olmadan karar vermez.")
    if gizli:
        sira = next((i for i, k in enumerate(sonuclar, 1) if k.kart == gizli), None)
        if sira is None:
            satirlar.append(f"'{gizli}' adlı kart soru listesinde yok; adını sorular.csv'deki gibi yazın.")
        elif sonuclar[sira - 1].skor is None:
            satirlar.append("Gizlenen kartın model skoru yok.")
            for ad, alan in (("yalnız GSR", "gsr_z"), ("yalnız nabız", "nabiz_z")):
                sirali = sorted((k for k in sonuclar if getattr(k, alan) is not None), key=lambda k: -getattr(k, alan))
                yer = next((i for i, k in enumerate(sirali, 1) if k.kart == gizli), None)
                satirlar.append(f"  {ad} sıralamasında gizlenen kart: {yer if yer else '—'}. sırada")
        else:
            satirlar.append(f"Gizlenen kart {sira}. sırada ({len(sonuclar)} kart içinde). "
                            + ("TAHMİN DOĞRU." if sira == 1 else "Tahmin tutmadı."))
            for ad, alan in (("yalnız GSR", "gsr_z"), ("yalnız nabız", "nabiz_z")):
                sirali = sorted((k for k in sonuclar if getattr(k, alan) is not None), key=lambda k: -getattr(k, alan))
                yer = next((i for i, k in enumerate(sirali, 1) if k.kart == gizli), None)
                satirlar.append(f"  {ad} sıralamasında gizlenen kart: {yer if yer else '—'}. sırada")
    return "\n".join(satirlar)


def _en_son_kart_testi(kok: Path) -> Path | None:
    klasorler = sorted(k for k in kok.iterdir() if (k / "sorular.csv").exists()) if kok.exists() else []
    return klasorler[-1] if klasorler else None


def main(argv: list[str] | None = None) -> int:
    komut_satiri = argparse.ArgumentParser(prog="python -m kalite.kart_degerlendir",
                                           description="Kart testi kaydını veri setindeki modelin kurallarıyla değerlendirir.")
    komut_satiri.add_argument("klasor", nargs="?", help="kayıt klasörü (verilmezse en son kart testi)")
    komut_satiri.add_argument("--gizli", help="kişinin seçtiği kart (testten sonra öğrenilir)")
    argumanlar = komut_satiri.parse_args(argv)
    klasor = Path(argumanlar.klasor) if argumanlar.klasor else _en_son_kart_testi(Path("kayitlar"))
    if klasor is None or not (klasor / "sorular.csv").exists():
        print("Kart testi kaydı bulunamadı (sorular.csv olan bir kayıt klasörü gerekir).", file=sys.stderr)
        return 1
    print(rapor(klasor, argumanlar.gizli))
    return 0


if __name__ == "__main__":
    sys.exit(main())
