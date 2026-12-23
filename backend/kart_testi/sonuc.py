# Kart testinin sonucu: değerlendirme katmanının kart skorlarından tahmin, güven ve sıralamalar.

from dataclasses import asdict
from pathlib import Path

from degerlendirme import kart_degerlendir as kd

from .goruntu import goruntu_kartlari

VT_SONUC_ALANLARI = ("tahmin", "gizli_sira", "dogru", "skor1", "skor2", "fark", "guven", "gsr_sira", "nabiz_sira",
                     "nabiz_kalitesi", "gsr_kalitesi", "tahmin_3tur", "tahmin_5tur", "tur_tahminleri", "kartlar")


def guven(fark: float | None) -> str | None:
    """1. ve 2. kartın skor farkına göre güven (README.md, 7. bölüm; yüzdeler veri setlerinden, 5 tur için)."""
    if fark is None:
        return None
    return "dusuk" if fark < 0.3 else "orta" if fark < 0.7 else "yuksek"


def _gecersiz_nedenleri(sonuclar: list) -> list[str]:
    neden = kd.gecersiz_nedeni(sonuclar)
    if not neden:
        return []
    return [n.strip() for n in neden.split(";") if n.strip()]


def _tahmin(sorular: list) -> str | None:
    sonuclar = kd.kartlari_degerlendir(sorular)
    if kd.gecersiz_nedeni(sonuclar):
        return None
    return sonuclar[0].kart if sonuclar else None


def _siralama(sonuclar: list, alan: str) -> list[str]:
    return [k.kart for k in sorted((k for k in sonuclar if getattr(k, alan) is not None), key=lambda k: -getattr(k, alan))]


def kayitli_sonucu_tamamla(sonuc: dict | None) -> dict | None:
    """Veri tabanındaki sonuca, orada tutulmayan alanları kayıtlı kart skorlarından ekler. Ölçüm dosyaları
    başka bilgisayarda olan testin özeti de böylece tam görünür; skorlar yeniden hesaplanmaz."""
    if not sonuc or not sonuc.get("kartlar"):
        return sonuc
    kartlar = [kd.KartSonucu(**k) for k in sonuc["kartlar"]]
    return {**sonuc, "gecersiz": _gecersiz_nedenleri(kartlar), "sayilan_soru": sum(k.soru_sayisi for k in kartlar),
            "gsr_siralama": _siralama(kartlar, "gsr_z"), "nabiz_siralama": _siralama(kartlar, "nabiz_z")}


def degerlendir(klasor: Path, gizli: str | None = None) -> tuple[dict, dict]:
    """Bir kart testi klasörünü (backend'in ya da terminal aracının) veri hattının kurallarıyla değerlendirir.
    Kart skorları yalnızca degerlendirme.kart_degerlendir'de hesaplanır; burada onlar karşılaştırılır."""
    sorular = kd.kaydi_oku(klasor)
    sonuclar = kd.kartlari_degerlendir(sorular)
    gecersiz = _gecersiz_nedenleri(sonuclar)
    skorlu = [] if gecersiz else [k for k in sonuclar if k.skor is not None]
    fark = round(skorlu[0].skor - skorlu[1].skor, 4) if len(skorlu) >= 2 else None
    turlar = {s.tur for s in sorular}
    sonuc = {
        "tahmin": skorlu[0].kart if skorlu else None,
        "gecersiz": gecersiz,
        "kartlar": [asdict(k) for k in sonuclar],
        "sayilan_soru": len(sorular),
        "skor1": skorlu[0].skor if skorlu else None,
        "skor2": skorlu[1].skor if len(skorlu) >= 2 else None,
        "fark": fark, "guven": guven(fark),
        "gsr_siralama": _siralama(sonuclar, "gsr_z"), "nabiz_siralama": _siralama(sonuclar, "nabiz_z"),
        # Yalnızca ilk 3 / 5 turun kartlarıyla verilecek tahmin (tur o kadar yapıldıysa)
        "tahmin_3tur": _tahmin([s for s in sorular if s.tur <= 3]) if max(turlar, default=0) >= 3 else None,
        "tahmin_5tur": _tahmin([s for s in sorular if s.tur <= 5]) if max(turlar, default=0) >= 5 else None,
        # Her tur sonunda (o tura kadarki kartlarla) verilecek tahmin; yalnız gösterilir
        "tur_tahminleri": [{"tur": r, "tahmin": _tahmin([s for s in sorular if s.tur <= r])}
                           for r in sorted(turlar)],
        "gizli_sira": None, "dogru": None, "gsr_sira": None, "nabiz_sira": None,
    }
    sonuc["nabiz_kalitesi"], sonuc["gsr_kalitesi"] = kd.kalite_ozeti(klasor)
    # Görüntü: yalnızca gösterilir, tahmine ve skorlara girmez (ağırlık 0)
    sonuc["goruntu_kartlar"] = goruntu_kartlari(klasor)
    sonuc["goruntu_siralama"] = [k["kart"] for k in sonuc["goruntu_kartlar"] if k["olay"] is not None]
    if gizli:
        satir = kd.ozet(klasor, gizli)      # terminal aracının sonuç tablosuna yazdığı satırın aynısı
        sonuc["gizli_sira"] = satir["model_sira"] or None
        sonuc["dogru"] = None if sonuc["gizli_sira"] is None else int(sonuc["gizli_sira"] == 1)
        sonuc["gsr_sira"] = satir["gsr_sira"] or None
        sonuc["nabiz_sira"] = satir["nabiz_sira"] or None
    tepkiler = {s.t: s for s in sorular}
    return sonuc, tepkiler
