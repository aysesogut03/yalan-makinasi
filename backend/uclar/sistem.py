# Ayarlar sayfası, sistem durumu ve verilerin dışa aktarılması.

import csv
import io
import json
import time

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

import ayarlar
from giris import authenticate_user
from kayit_okuyucu import canli_klasor, esp32_baglanti_durumu, oturum_klasorleri, oturum_meta
from schemas import SifreDegistir
from servisler import Servisler
from yollar import KAYIT_DIZINI


def _seri_portlar():
    """Bilgisayardaki seri portlar (pyserial kurulu değilse None)."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return None
    return [{"ad": p.device, "aciklama": p.description} for p in list_ports.comports()]


def _klasor_boyutu(klasor) -> int:
    try:
        return sum(f.stat().st_size for f in klasor.rglob("*") if f.is_file())
    except OSError:
        return 0


def olustur(s: Servisler) -> APIRouter:
    r = APIRouter()

    @r.get("/api/ayarlar")
    def ayarlari_getir():
        return {**ayarlar.oku(), "varsayilan": ayarlar.VARSAYILAN}

    @r.put("/api/ayarlar")
    def ayarlari_kaydet(yeni: dict):
        try:
            return ayarlar.guncelle(yeni)
        except ayarlar.AyarHatasi as h:
            raise HTTPException(status_code=400, detail=str(h))

    @r.post("/api/ayarlar/varsayilan")
    def ayarlari_sifirla():
        return ayarlar.varsayilana_don()

    @r.post("/api/ayarlar/sifre")
    def sifre_degistir(istek: SifreDegistir):
        if not authenticate_user(istek.kullanici, istek.mevcut):
            raise HTTPException(status_code=400, detail="Mevcut şifre yanlış")
        try:
            ayarlar.sifre_degistir(istek.kullanici, istek.yeni)
        except ayarlar.AyarHatasi as h:
            raise HTTPException(status_code=400, detail=str(h))
        return {"status": "success"}

    @r.get("/api/sistem")
    def sistem_durumu():
        """Ayarlar sayfasındaki durum kartları: veritabanı, ESP32/veri hattı, görüntü, kayıtlar."""
        klasor = canli_klasor()
        canli = klasor is not None
        kaynak = oturum_meta(klasor).get("kaynak") if canli else None
        baglanti = esp32_baglanti_durumu()
        klasorler = oturum_klasorleri()
        g = s.goruntu.durum()
        return {
            "veritabani": {"nerede": s.vt.nerede(), "postgres": s.vt.postgres_mi(),
                           "katilimci": len(s.vt.katilimcilari_listele()), "oturum": len(s.vt.oturumlari_listele())},
            "esp32": {"canli": canli, "kaynak": kaynak,
                      "sahte": bool(kaynak and kaynak.startswith("socket://")),
                      "klasor": klasor.name if canli else None,
                      "hata": None if canli else baglanti["hata"], "adres": baglanti["adres"]},
            "seri_portlar": _seri_portlar() or [{"ad": p, "aciklama": ""} for p in baglanti["portlar"]],
            "goruntu": {"bagli": g["bagli"], "sunucu_acik": g.get("sunucu_acik"), "hata": g.get("hata"),
                        "adres": g["adres"], "fps": (g["son"] or {}).get("fps") if g["son"] else None,
                        "kaynak": g.get("kaynak"), "telefon_url": g.get("telefon_url"),
                        "telefon_bagli": g.get("telefon_bagli"), "telefon_qr_url": g.get("telefon_qr_url")},
            "kayitlar": {"dizin": str(KAYIT_DIZINI), "sayi": len(klasorler),
                         "boyut_mb": round(sum(_klasor_boyutu(k) for k in klasorler) / 1e6, 1)},
        }

    # Veri seti: biten her ölçümün özeti (veri_seti tablosu); JSON ya da Excel'de açılacak CSV
    @r.get("/api/veri-seti")
    def veri_seti_getir():
        return s.vt.veri_seti_listele()

    @r.get("/api/veri-seti.csv")
    def veri_seti_csv():
        satirlar = s.vt.veri_seti_listele()
        cikti = io.StringIO()
        if satirlar:
            yazici = csv.DictWriter(cikti, fieldnames=list(satirlar[0]))
            yazici.writeheader()
            yazici.writerows(satirlar)
        ad = time.strftime("veri-seti-%Y%m%d-%H%M.csv")
        return Response("\ufeff" + cikti.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{ad}"'})

    @r.get("/api/disa-aktar")
    def disa_aktar():
        """Bütün katılımcılar ve oturumlar (sorularıyla) tek bir JSON dosyası olarak."""
        oturumlar = [s.vt.oturum_getir(oturum_id=o["id"], sorularla=True) for o in s.vt.oturumlari_listele()]
        veri = {"olusturma": time.strftime("%Y-%m-%d %H:%M:%S"),
                "katilimcilar": s.vt.katilimcilari_listele(), "oturumlar": oturumlar}
        govde = json.dumps(veri, ensure_ascii=False, indent=2, default=str)
        ad = time.strftime("yalan-makinesi-%Y%m%d-%H%M.json")
        return Response(govde, media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{ad}"'})

    return r
