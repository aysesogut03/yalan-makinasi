# Soru-cevap oturumları ve soruları. İş kuralları oturum_servisi.py'dedir.
#
# Her soru, sorulduğu an (bilgisayar saati, Unix saniye) ile kaydedilir. Bu saat veri hattının
# CSV'lerindeki "t" sütunuyla aynıdır; sorudan sonraki GSR ve nabız tepkisi böyle bulunur.

import time
from uuid import uuid4

from fastapi import APIRouter, HTTPException

from kayit_okuyucu import canli_klasor
from schemas import KalibrasyonBitti, OturumBitis, OturumCreate, SoruCevap, SoruSor
from servisler import Servisler


def olustur(s: Servisler) -> APIRouter:
    r = APIRouter()

    def _oturum(kayit_id: str, sorularla: bool = False) -> dict:
        oturum = s.vt.oturum_getir(kayit_id=kayit_id, sorularla=sorularla)
        if oturum is None:
            raise HTTPException(status_code=404, detail="Oturum bulunamadı")
        return oturum

    def _oturum_idyle(oturum_id: int) -> dict:
        oturum = s.vt.oturum_getir(oturum_id=oturum_id, sorularla=True)
        if oturum is None:
            raise HTTPException(status_code=404, detail="Oturum bulunamadı")
        return oturum

    @r.get("/api/oturumlar")
    def get_oturumlar():
        return s.vt.oturumlari_listele()

    @r.get("/api/oturumlar/{oturum_id}")
    def get_oturum(oturum_id: int):
        oturum = _oturum_idyle(oturum_id)
        ozet = s.oturumlar.sinyal_ozeti(oturum)
        if ozet is not None:
            oturum["sinyal_ozeti"] = ozet
        return oturum

    # Yeni oturum: Canlı Ölçüm'de "Ölçümü Başlat" ile açılır (vazgeçilen hazırlıklar veri tabanına
    # yazılmasın); dönen kayit_id ile sorular ve sonuç bağlanır
    @r.post("/api/oturumlar")
    def create_oturum(oturum: OturumCreate):
        if s.vt.katilimci_getir(oturum.katilimci_id) is None:
            raise HTTPException(status_code=404, detail="Katılımcı bulunamadı")
        klasor = canli_klasor()
        kayit = s.vt.oturum_baslat(
            kayit_id=uuid4().hex[:12],
            katilimci_id=oturum.katilimci_id,
            test_adi=oturum.test_adi,
            notlar=oturum.notlar,
            klasor_adi=klasor.name if klasor is not None else None,
        )
        # Oturum açık kaldıkça görüntü değerleri bu oturuma yazılır
        s.goruntu.kayda_basla(kayit["id"])
        return {"status": "success", "data": kayit}

    @r.post("/api/oturumlar/kayit/{kayit_id}/baslat")
    def olcumu_baslat(kayit_id: str):
        oturum = _oturum(kayit_id)
        if oturum["durum"] != "devam":
            raise HTTPException(status_code=409, detail="Bu oturum bitmiş; yeni ölçüm için yeni oturum açın")
        return {"kamera": s.oturumlar.olcumu_baslat(oturum)}

    # Canlı Ölçüm, kalibrasyon süresi boyunca sinyal temiz kalınca çağırır
    @r.post("/api/oturumlar/kayit/{kayit_id}/kalibrasyon")
    def kalibrasyon_bitti(kayit_id: str, k: KalibrasyonBitti):
        normal = s.oturumlar.kalibrasyonu_bitir(_oturum(kayit_id), k.sure_sn)
        return {"oturum": s.vt.oturum_getir(kayit_id=kayit_id), "normal": normal}

    @r.put("/api/oturumlar/kayit/{kayit_id}")
    def bitir_oturum(kayit_id: str, bitis: OturumBitis):
        sonuc, hata = s.oturumlar.bitir(_oturum(kayit_id), bitis.model_dump(exclude_none=True))
        return {"status": "success", "data": s.vt.oturum_getir(kayit_id=kayit_id, sorularla=True),
                "analiz": sonuc, "analiz_hatasi": hata}

    # Analizi yeniden çalıştırma: ör. yöntem değişince eski oturumlar yeniden hesaplanır
    @r.post("/api/oturumlar/{oturum_id}/analiz")
    def analiz_et(oturum_id: int):
        _oturum_idyle(oturum_id)
        sonuc, hata = s.oturumlar.analiz_et(oturum_id)
        if hata:
            raise HTTPException(status_code=400, detail=hata)
        return sonuc

    @r.get("/api/oturumlar/{oturum_id}/sinyal")
    def oturum_sinyali(oturum_id: int):
        sinyal = s.oturumlar.sinyal(_oturum_idyle(oturum_id))
        if sinyal is None:
            raise HTTPException(status_code=404, detail="Bu oturumun ölçüm kaydı ne bu bilgisayarda ne ortak veri tabanında var")
        return sinyal

    @r.get("/api/oturumlar/{oturum_id}/goruntu")
    def oturum_goruntusu(oturum_id: int):
        return s.oturumlar.goruntu_analizi(_oturum_idyle(oturum_id))

    @r.delete("/api/oturumlar/{oturum_id}")
    def delete_oturum(oturum_id: int):
        s.goruntu.kaydi_durdur(oturum_id)
        if not s.vt.oturum_sil(oturum_id):
            raise HTTPException(status_code=404, detail="Oturum bulunamadı")
        return {"status": "success"}

    @r.get("/api/oturumlar/kayit/{kayit_id}")
    def get_oturum_kayit(kayit_id: str):
        """Canlı Ölçüm sayfası için: aktif oturum, katılımcısı ve şimdiye kadar sorulan sorular."""
        oturum = _oturum(kayit_id, sorularla=True)
        oturum["katilimci"] = s.vt.katilimci_getir(oturum["katilimci_id"])
        # Backend yeniden başlatıldıysa görüntü kaydı açık oturuma kaldığı yerden devam eder
        if oturum["durum"] == "devam":
            s.goruntu.kayda_basla(oturum["id"])
        return oturum

    @r.post("/api/oturumlar/kayit/{kayit_id}/sorular")
    def soru_sor(kayit_id: str, soru: SoruSor):
        # Zaman, istek gelir gelmez alınır: veritabanı sorgularının süresi sorunun
        # zamanını kaydırmasın (tepki bu andan sonraki saniyelerde aranır).
        soruldugu_an = round(time.time(), 3)
        oturum = _oturum(kayit_id)
        if oturum["durum"] == "bitti":
            raise HTTPException(status_code=400, detail="Bu oturum bitmiş; yeni soru eklenemez")
        metin = soru.metin.strip()
        if not metin:
            raise HTTPException(status_code=400, detail="Soru metni boş olamaz")
        yeni = s.vt.soru_ekle(oturum["id"], metin, soru.tur, soruldugu_an, soru.sure_sn)
        return {"status": "success", "data": yeni}

    @r.put("/api/oturumlar/kayit/{kayit_id}/sorular/{sira}")
    def soru_cevapla(kayit_id: str, sira: int, cevap: SoruCevap):
        oturum = _oturum(kayit_id)
        soru = s.vt.soru_guncelle(oturum["id"], sira, cevap=cevap.cevap)
        if soru is None:
            raise HTTPException(status_code=404, detail="Soru bulunamadı")
        return {"status": "success", "data": soru}

    @r.get("/api/oturumlar/kayit/{kayit_id}/sorular/{sira}/sonuc")
    def soru_sonucu(kayit_id: str, sira: int):
        sonuc = s.oturumlar.soru_sonucu(_oturum(kayit_id, sorularla=True), sira)
        if sonuc is None:
            raise HTTPException(status_code=404, detail="Soru bulunamadı")
        return sonuc

    return r
