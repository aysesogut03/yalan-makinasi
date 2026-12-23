# DEĞERLENDİRME: Testin adımları, puanlama ve tahmin; sensörleri test öncesi sınayan araçlar.
#
# BU DOSYA (degerlendirme/__main__.py): Kayıt klasörünü okur, ölçütleri hesaplatır, raporu yazar.
#
# AYRINTI: "python -m degerlendirme" yazınca çalışan dosya budur. Klasör verilmezse kayitlar/
#   altındaki en son kayıt alınır. --bas ve --sure ile kaydın yalnızca bir bölümü (örneğin
#   kişinin kıpırdamadan oturduğu 2–3 dakika) değerlendirilebilir. Kayıt dosyalarının biçimi
#   README.md, 5. bölümde yazar. Kullanım:
#     veri_hatti/.venv/bin/python -m degerlendirme
#     veri_hatti/.venv/bin/python -m degerlendirme veri_hatti/kayitlar/2026-12-16_14-03-10 --bas 60 --sure 180

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

from . import KAYITLAR
from .olcutler import akis_olc, akis_sorunlari, genel_karar, gsr_olc, nabiz_olc

KARAR_ADI = {
    "uygun": "UYGUN",
    "zayif": "ZAYIF",
    "guvenilmez": "GÜVENİLMEZ",
    "uretilmis": "ÜRETİLMİŞ ATIM",
    "olculemedi": "ÖLÇÜLEMEDİ",
}


def _sayi(deger):
    try:
        return float(deger)
    except (TypeError, ValueError):
        return None


def _csv(yol: Path) -> list[dict]:
    if not yol.exists():
        return []
    with open(yol, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _en_son_kayit(kok: Path) -> Path | None:
    klasorler = sorted(k for k in kok.iterdir() if k.is_dir() and (k / "olcumler.csv").exists()) if kok.exists() else []
    return klasorler[-1] if klasorler else None


def _argumanlari_oku(argv):
    komut_satiri = argparse.ArgumentParser(
        prog="python -m degerlendirme",
        description="Kaydın nabız ve GSR kalitesini ölçer, veri seti için uygun mu söyler.",
    )
    komut_satiri.add_argument("klasor", nargs="?", help="kayıt klasörü (verilmezse kayitlar/ altındaki en son kayıt)")
    komut_satiri.add_argument("--bas", type=float, default=0.0, help="kaydın kaçıncı saniyesinden başlansın (varsayılan: 0)")
    komut_satiri.add_argument("--sure", type=float, default=None, help="kaç saniye değerlendirilsin (varsayılan: sonuna kadar)")
    return komut_satiri.parse_args(argv)


def rapor(klasor: Path, bas_sn: float = 0.0, sure_sn: float | None = None) -> str:
    olcumler = [(t, g) for t, g in ((_sayi(r.get("t")), _sayi(r.get("gsr_mv"))) for r in _csv(klasor / "olcumler.csv"))
                if t is not None]
    if not olcumler:
        return f"{klasor}: ölçüm yok (olcumler.csv boş ya da eksik)"
    ilk = olcumler[0][0]
    bas = ilk + bas_sn
    son = bas + sure_sn if sure_sn else olcumler[-1][0]
    olcumler = [(t, g) for t, g in olcumler if bas <= t <= son]
    atimlar = sorted(t for t in (_sayi(r.get("t")) for r in _csv(klasor / "atimlar.csv")) if t is not None and bas <= t <= son)
    olaylar = Counter(r.get("tur", "?") for r in _csv(klasor / "olaylar.csv"))
    hata_kodlari = Counter(r.get("ayrinti", "") for r in _csv(klasor / "olaylar.csv") if r.get("tur") == "hata")
    try:
        kaynak = json.loads((klasor / "oturum.json").read_text(encoding="utf-8")).get("kaynak", "?")
    except (OSError, ValueError):
        kaynak = "?"

    akis = akis_olc([t for t, _ in olcumler])
    nabiz = nabiz_olc(atimlar, bas, min(son, olcumler[-1][0]) if olcumler else son)
    gsr = gsr_olc([g for _, g in olcumler if g is not None])

    def sayi(v, bicim):
        return "—" if v is None else format(v, bicim)

    satirlar = [
        f"KAYIT: {klasor.name}  (kaynak: {kaynak})",
        f"Değerlendirilen bölüm: {bas_sn:.0f}. sn'den itibaren {akis.sure_sn:.0f} sn",
        "",
        "VERİ AKIŞI",
        f"  ölçüm: {akis.olcum_sayisi}, saniyede {akis.olcum_hizi:.1f} (beklenen 50)",
        f"  boşluk: {akis.bosluk_sayisi} kez, kaydın %{akis.bosluk_orani * 100:.1f}'i",
        "  olaylar: " + (", ".join(f"{tur} {n}" for tur, n in sorted(olaylar.items())) or "yok"),
    ]
    if hata_kodlari:
        satirlar.append("  ESP32 hata bildirimleri: " + ", ".join(f"{k or '?'} ({n})" for k, n in hata_kodlari.items()))
    satirlar += [
        "",
        f"NABIZ: {KARAR_ADI[nabiz.karar]}",
        f"  atım: {nabiz.atim_sayisi}, temiz: %{nabiz.temiz_oran * 100:.0f}, ortalama {sayi(nabiz.ortalama_bpm, '.0f')} BPM",
        f"  ardışık atım aralığı farklarının sapması: {sayi(nabiz.fark_sapmasi_ms, '.0f')} ms"
        "  (uygun ≤ 110, zayıf 110–150, güvenilmez > 150, üretilmiş < 20)",
        f"  2 sn'den uzun atımsız boşluk: kaydın %{nabiz.atimsiz_oran * 100:.0f}'i",
        f"  → {nabiz.aciklama}",
        "",
        f"GSR: {KARAR_ADI[gsr.karar]}",
        f"  değer: ortanca {sayi(gsr.ortanca_mv, '.0f')} mV, en küçük {sayi(gsr.en_kucuk_mv, '.0f')}, en büyük {sayi(gsr.en_buyuk_mv, '.0f')}",
        f"  gürültü: {sayi(gsr.gurultu_mv, '.1f')} mV  (uygun ≤ 10, zayıf 10–20, güvenilmez > 20)",
        f"  elektrot takılı değil: kaydın %{gsr.elektrotsuz_oran * 100:.0f}'i",
        f"  → {gsr.aciklama}",
        "",
        f"SONUÇ: {genel_karar(nabiz, gsr, akis)}",
    ]
    for sorun in akis_sorunlari(akis):
        satirlar.append(f"  not: {sorun}")
    return "\n".join(satirlar)


def main(argv: list[str] | None = None) -> int:
    argumanlar = _argumanlari_oku(argv)
    klasor = Path(argumanlar.klasor) if argumanlar.klasor else _en_son_kayit(KAYITLAR)
    if klasor is None or not klasor.is_dir():
        print("Kayıt klasörü bulunamadı. Örnek: python -m degerlendirme veri_hatti/kayitlar/2026-12-16_14-03-10", file=sys.stderr)
        return 1
    print(rapor(klasor, argumanlar.bas, argumanlar.sure))
    return 0


if __name__ == "__main__":
    sys.exit(main())
