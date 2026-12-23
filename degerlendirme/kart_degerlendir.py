# DEĞERLENDİRME: Testin adımları, puanlama ve tahmin; sensörleri test öncesi sınayan araçlar.
#
# BU DOSYA (degerlendirme/kart_degerlendir.py): Kart testi kaydını veri setindeki modelin kurallarıyla
#   değerlendirir: gizlenen kart diğerlerinden ayrılıyor mu?
#
# AYRINTI: Ağırlıklar ve sınırlar model/model.json'dan gelir (iki basamağa yuvarlanmış); sistemin analiz
#   koduna (backend/analiz.py) dokunulmaz. Her soru için:
#     GSR tepkisi  = sorudan önceki 2 sn'nin ortalaması − soru sonrası 1–6 sn'nin en düşüğü (mV;
#                    Grove'da terleme değeri düşürür, yani pozitif = terleme arttı). Değer ESP32'nin
#                    güvenilir alt sınırına (150 mV) inmişse tepki kırpılmıştır; o soru GSR'da sayılmaz.
#     nabız tepkisi = sorudan önceki 6 sn'nin ortalama nabzı − soru sonrası 1–8 sn'ninki
#                    (BPM; pozitif = nabız düştü, model yalanda düşüş buldu)
#   Bir kartın her sorusu, diğer kartların sorularına göre z-skoruna çevrilir (en küçük sapma
#   GSR'da 3 mV, nabızda 1,5 BPM; z en fazla ±5), kartın bütün turları ortalanır ve
#   0,33 × GSR z + 0,67 × nabız z ile birleştirilir. ŞÜPHELİ ≥ 0,43, YALAN ≥ 0,88. En yüksek
#   skoru alan kart sistemin tahminidir; 5 kartta rastgele tahminin şansı %20'dir.
#   Atım temizleme kuralı olcutler.py'deki ile aynıdır (backend'deki temiz_nabiz). Bir kartın
#   bütün sorularında GSR ya da nabız ölçülemediyse test GEÇERSİZ sayılır ve tahmin verilmez
#   (kartları farklı ölçülerle karşılaştırmak adil olmaz; sensör düzeltilip test yeniden yapılır).
#   Yalnız GSR'a göre karar (ŞÜPHELİ ≥ 0,62, YALAN ≥ 1,92) bilgi olarak ayrıca yazılır.
#   --gizli verilince sonuç, kayıt klasörünün yanındaki
#   kart_testi_sonuclari.csv'ye bir satır olarak eklenir (aynı kayıt yeniden değerlendirilirse
#   satırı güncellenir); böylece birkaç kişinin testi yan yana karşılaştırılır. Kullanım:
#     veri_hatti/.venv/bin/python -m degerlendirme.kart_degerlendir                      en son kart testi kaydı
#     veri_hatti/.venv/bin/python -m degerlendirme.kart_degerlendir --gizli "kupa papazı"

import argparse
import bisect
import csv
import json
import statistics as st
import sys
from dataclasses import dataclass
from pathlib import Path

from . import KAYITLAR
from .olcutler import ADC_ALT_MV, gsr_olc, nabiz_olc, temiz_araliklar

GSR_ONCE, GSR_SONRA = (-2.0, 0.0), (1.0, 6.0)
NABIZ_ONCE, NABIZ_SONRA = (-6.0, 0.0), (1.0, 8.0)
OLCUM_HZ = 50
MIN_DOLULUK = 0.6
MIN_GSR_SAPMA, MIN_NABIZ_SAPMA = 3.0, 1.5
Z_SINIR = 5.0
AGIRLIK_GSR, AGIRLIK_NABIZ = 0.33, 0.67
SUPHELI, YALAN = 0.43, 0.88
SUPHELI_YALNIZ_GSR, YALAN_YALNIZ_GSR = 0.62, 1.92
SONUC_TABLOSU = "kart_testi_sonuclari.csv"
TABLO_SUTUNLARI = ["kayit", "mod", "cevap", "gizli", "sayilan_soru", "model_tahmini", "model_sira",
                   "model_karar", "gsr_sira", "gsr_karar", "nabiz_sira", "nabiz_kalitesi", "gsr_kalitesi"]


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
        skor = AGIRLIK_GSR * gsr_z + AGIRLIK_NABIZ * nabiz_z if gsr_z is not None and nabiz_z is not None else None
        if skor is None:
            karar = "ölçülemedi"
        elif skor >= YALAN:
            karar = "YALAN"
        elif skor >= SUPHELI:
            karar = "ŞÜPHELİ"
        else:
            karar = "DOĞRU"
        sonuclar.append(KartSonucu(kart, len(kendi), _ortalama([s.gsr for s in kendi]),
                                   _ortalama([s.nabiz for s in kendi]), gsr_z, nabiz_z, skor, karar))
    return sorted(sonuclar, key=lambda k: (k.skor is None, -(k.skor or 0)))


def gecersiz_nedeni(sonuclar: list[KartSonucu]) -> str | None:
    eksik = []
    for k in sonuclar:
        yok = [ad for ad, z in (("GSR", k.gsr_z), ("nabız", k.nabiz_z)) if z is None]
        if yok:
            eksik.append(f"{k.kart}: {' ve '.join(yok)} ölçülemedi")
    if not sonuclar:
        return "sayılan soru yok"
    return "; ".join(eksik) or None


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


def _karar(skor: float | None, sinir: tuple[float, float]) -> str:
    if skor is None:
        return "ölçülemedi"
    return "YALAN" if skor >= sinir[1] else "ŞÜPHELİ" if skor >= sinir[0] else "DOĞRU"


def _sira(sonuclar: list[KartSonucu], alan: str, kart: str) -> int | None:
    sirali = sorted((k for k in sonuclar if getattr(k, alan) is not None), key=lambda k: -getattr(k, alan))
    return next((i for i, k in enumerate(sirali, 1) if k.kart == kart), None)


def _ayarlar(klasor: Path) -> dict:
    try:
        return json.loads((klasor / "kart_testi.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def kalite_ozeti(klasor: Path) -> tuple[str, str]:
    def oku(ad):
        with open(klasor / ad, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    olcum = [(float(r["t"]), float(r["gsr_mv"])) for r in oku("olcumler.csv") if r.get("gsr_mv")]
    atimlar = sorted(float(r["t"]) for r in oku("atimlar.csv"))
    if not olcum:
        return "olculemedi", "olculemedi"
    return nabiz_olc(atimlar, olcum[0][0], olcum[-1][0]).karar, gsr_olc([g for _, g in olcum]).karar


def ozet(klasor: Path, gizli: str) -> dict:
    sorular = kaydi_oku(klasor)
    sonuclar = kartlari_degerlendir(sorular)
    ayar = _ayarlar(klasor)
    gecersiz = gecersiz_nedeni(sonuclar)
    tahmin = None if gecersiz else sonuclar[0]
    gizli_sonuc = next((k for k in sonuclar if k.kart == gizli), None)
    nabiz_k, gsr_k = kalite_ozeti(klasor)
    return {
        "kayit": klasor.name, "mod": ayar.get("mod", "operator"), "cevap": ayar.get("cevap", "sesli"),
        "gizli": gizli, "sayilan_soru": len(sorular),
        "model_tahmini": tahmin.kart if tahmin else "GEÇERSİZ",
        "model_sira": "" if gecersiz else (_sira(sonuclar, "skor", gizli) or ""),
        "model_karar": gizli_sonuc.karar if gizli_sonuc else "",
        "gsr_sira": _sira(sonuclar, "gsr_z", gizli) or "",
        "gsr_karar": _karar(gizli_sonuc.gsr_z, (SUPHELI_YALNIZ_GSR, YALAN_YALNIZ_GSR)) if gizli_sonuc else "",
        "nabiz_sira": _sira(sonuclar, "nabiz_z", gizli) or "",
        "nabiz_kalitesi": nabiz_k, "gsr_kalitesi": gsr_k,
    }


def tabloya_yaz(tablo: Path, satir: dict) -> None:
    satirlar = []
    if tablo.exists():
        with open(tablo, encoding="utf-8", newline="") as f:
            satirlar = [r for r in csv.DictReader(f) if r.get("kayit") != satir["kayit"]]
    satirlar.append(satir)
    satirlar.sort(key=lambda r: r["kayit"])
    gecici = tablo.with_name(tablo.name + ".yaziliyor")
    with open(gecici, "w", newline="", encoding="utf-8") as f:
        yazici = csv.DictWriter(f, fieldnames=TABLO_SUTUNLARI, extrasaction="ignore", restval="")
        yazici.writeheader()
        yazici.writerows(satirlar)
    gecici.replace(tablo)


def rapor(klasor: Path, gizli: str | None = None) -> str:
    sorular = kaydi_oku(klasor)
    sonuclar = kartlari_degerlendir(sorular)
    ayar = _ayarlar(klasor)
    satirlar = [f"KART TESTİ: {klasor.name}"]
    if ayar:
        bilgi = (f"Test: {'ekran' if ayar.get('mod') == 'ekran' else 'operatör'} modu, "
                 f"cevap {ayar.get('cevap', '?')}, {ayar.get('tur_sayisi', '?')} tur")
        ekran = ayar.get("ekran") or {}
        if ekran.get("gecikme_ms_ortanca") is not None:
            bilgi += (f"; kart ekrana ortalama {ekran['gecikme_ms_ortanca']} ms'de geldi (en çok "
                      f"{ekran['gecikme_ms_en_cok']}), saat hatası ≤ {ekran['belirsizlik_ms_en_cok']} ms")
        if ekran.get("gosterilemeyen"):
            bilgi += f"; {ekran['gosterilemeyen']} kart gösterilemedi"
        satirlar.append(bilgi)
    satirlar += [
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
    tur_sayisi = ayar.get("tur_sayisi") or len({s.tur for s in sorular if s.tur > 0}) or "?"
    satirlar += ["", f"Skor = 0,33 × GSR z + 0,67 × nabız z ({tur_sayisi} turun ortalaması). ŞÜPHELİ ≥ 0,43, YALAN ≥ 0,88."]
    gecersiz = gecersiz_nedeni(sonuclar)
    if gecersiz:
        satirlar.append(f"TEST GEÇERSİZ, tahmin verilmez: {gecersiz}. GSR'ın ölçülememesi çoğunlukla değerin "
                        "ESP32'nin 150 mV alt sınırında kırpılmasından, nabzınki kulak klipsinden olur. "
                        "Sensörü düzeltip testi yeniden yapın.")
    else:
        satirlar.append(f"Sistemin tahmini (en yüksek skor): {sonuclar[0].kart}")
    gsr_en = max((k for k in sonuclar if k.gsr_z is not None), key=lambda k: k.gsr_z, default=None)
    if gsr_en:
        satirlar.append(f"Yalnızca GSR'a göre: {gsr_en.kart} (GSR z {gsr_en.gsr_z:+.2f} → "
                        f"{_karar(gsr_en.gsr_z, (SUPHELI_YALNIZ_GSR, YALAN_YALNIZ_GSR))}; "
                        "ŞÜPHELİ ≥ 0,62, YALAN ≥ 1,92)")
    if gizli:
        sira = next((i for i, k in enumerate(sonuclar, 1) if k.kart == gizli), None)
        if sira is None:
            satirlar.append(f"'{gizli}' adlı kart soru listesinde yok; adını sorular.csv'deki gibi yazın.")
            return "\n".join(satirlar)
        if gecersiz:
            satirlar.append("Test geçersiz olduğu için gizlenen kartın sırası değerlendirilmez.")
        else:
            satirlar.append(f"Gizlenen kart {sira}. sırada ({len(sonuclar)} kart içinde). "
                            + ("TAHMİN DOĞRU." if sira == 1 else "Tahmin tutmadı."))
        for ad, alan in (("yalnız GSR", "gsr_z"), ("yalnız nabız", "nabiz_z")):
            yer = _sira(sonuclar, alan, gizli)
            satirlar.append(f"  {ad} sıralamasında gizlenen kart: {yer if yer else '—'}. sırada")
    return "\n".join(satirlar)


def _en_son_kart_testi(kok: Path) -> Path | None:
    klasorler = sorted(k for k in kok.iterdir() if (k / "sorular.csv").exists()) if kok.exists() else []
    return klasorler[-1] if klasorler else None


def main(argv: list[str] | None = None) -> int:
    komut_satiri = argparse.ArgumentParser(prog="python -m degerlendirme.kart_degerlendir",
                                           description="Kart testi kaydını veri setindeki modelin kurallarıyla değerlendirir.")
    komut_satiri.add_argument("klasor", nargs="?", help="kayıt klasörü (verilmezse en son kart testi)")
    komut_satiri.add_argument("--gizli", help="kişinin seçtiği kart (testten sonra öğrenilir)")
    argumanlar = komut_satiri.parse_args(argv)
    klasor = Path(argumanlar.klasor) if argumanlar.klasor else _en_son_kart_testi(KAYITLAR)
    if klasor is None or not (klasor / "sorular.csv").exists():
        print("Kart testi kaydı bulunamadı (sorular.csv olan bir kayıt klasörü gerekir).", file=sys.stderr)
        return 1
    print(rapor(klasor, argumanlar.gizli))
    if argumanlar.gizli and any(s.kart == argumanlar.gizli for s in kaydi_oku(klasor)):
        tablo = klasor.parent / SONUC_TABLOSU
        tabloya_yaz(tablo, ozet(klasor, argumanlar.gizli))
        print(f"\nSonuç tabloya eklendi: {tablo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
