# Soru-cevap oturumunun katılımcıları.

from fastapi import APIRouter, HTTPException

from schemas import KatilimciCreate
from servisler import Servisler


def olustur(s: Servisler) -> APIRouter:
    r = APIRouter()

    @r.get("/api/katilimcilar")
    def get_katilimcilar():
        return s.vt.katilimcilari_listele()

    @r.post("/api/katilimcilar")
    def create_katilimci(katilimci: KatilimciCreate):
        ad, soyad = katilimci.ad.strip(), katilimci.soyad.strip()
        if not ad or not soyad:
            raise HTTPException(status_code=400, detail="Ad ve soyad boş olamaz")
        return s.vt.katilimci_ekle(ad, soyad, katilimci.yas, katilimci.cinsiyet, katilimci.notlar)

    @r.get("/api/katilimcilar/{katilimci_id}")
    def get_katilimci(katilimci_id: int):
        katilimci = s.vt.katilimci_getir(katilimci_id)
        if katilimci is None:
            raise HTTPException(status_code=404, detail="Katılımcı bulunamadı")
        katilimci["oturumlar"] = s.vt.oturumlari_listele(katilimci_id)
        return katilimci

    @r.delete("/api/katilimcilar/{katilimci_id}")
    def delete_katilimci(katilimci_id: int):
        if not s.vt.katilimci_sil(katilimci_id):
            raise HTTPException(status_code=404, detail="Katılımcı bulunamadı")
        return {"status": "success"}

    return r
