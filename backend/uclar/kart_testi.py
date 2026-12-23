# Kart testi (README.md, 7. bölüm). Akış kart_testi/ klasöründe, tahmin degerlendirme/ katmanındadır.
# Aynı anda tek test yürür.

import asyncio

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from giris import ws_kabul
from kart_testi.akis import KARARLAR
from schemas import KartTestiAc, KartTestiBitir, KartYenidenDegerlendir
from servisler import Servisler


def _kart_istegi(islem):
    try:
        return islem()
    except ValueError as h:
        raise HTTPException(status_code=409, detail=str(h))


def olustur(s: Servisler) -> APIRouter:
    r = APIRouter()

    def _kart_testi_veya_409():
        test = s.kart_testleri.aktif
        if test is None:
            raise HTTPException(status_code=409, detail="Etkin kart testi yok")
        return test

    @r.get("/api/kart-testi/varsayilan")
    def kart_testi_varsayilan():
        return KARARLAR

    @r.post("/api/kart-testi")
    def kart_testi_ac(istek: KartTestiAc):
        try:
            return s.kart_testleri.yeni_test(istek.kisi_kodu, istek.degisiklik).ozet()
        except OSError as h:
            raise HTTPException(status_code=409, detail=f"Telefon ekranı sunucusu açılamadı (8770 kapısı dolu olabilir): {h}")
        except ValueError as h:
            raise HTTPException(status_code=409, detail=str(h))

    @r.get("/api/kart-testi/aktif")
    def kart_testi_aktif():
        test = s.kart_testleri.aktif
        return test.ozet() if test else None

    @r.post("/api/kart-testi/aktif/baslat")
    def kart_testi_baslat():
        test = _kart_testi_veya_409()
        _kart_istegi(test.baslat)
        return test.ozet()

    @r.post("/api/kart-testi/aktif/bozuldu")
    def kart_testi_bozuldu():
        """O anki kartı bozuldu diye işaretler (ani ses, öksürük, kıpırdama). İşaretlenecek kart yoksa sira null."""
        return {"sira": _kart_testi_veya_409().bozuldu()}

    @r.post("/api/kart-testi/aktif/durdur")
    def kart_testi_durdur():
        test = _kart_testi_veya_409()
        test.durdur()
        return test.ozet()

    @r.post("/api/kart-testi/aktif/bitir")
    def kart_testi_bitir(istek: KartTestiBitir):
        test = _kart_testi_veya_409()
        _kart_istegi(lambda: test.bitir(istek.bozulanlar, istek.gizli))
        return test.ozet()

    @r.websocket("/ws/kart-testi")
    async def kart_testi_websocket(websocket: WebSocket):
        """Operatör ekranı için saniyede bir etkin testin durumu (yoksa null)."""
        if not await ws_kabul(websocket):
            return
        try:
            while True:
                test = s.kart_testleri.aktif
                await websocket.send_json({"test": test.ozet() if test else None})
                await asyncio.sleep(1)
        except (WebSocketDisconnect, RuntimeError):
            pass

    @r.get("/api/kart-testleri")
    def kart_testleri():
        return s.kart_testleri.liste()

    @r.get("/api/kart-testleri/{kayit_id}")
    def kart_testi_getir(kayit_id: str):
        test = s.kart_testleri.getir(kayit_id)
        if test is None:
            raise HTTPException(status_code=404, detail="Kart testi bulunamadı")
        return test

    @r.get("/api/kart-testleri/{kayit_id}/sinyal")
    def kart_testi_sinyali(kayit_id: str):
        veri = s.kart_testleri.sinyal(kayit_id)
        if veri is None:
            raise HTTPException(status_code=404, detail="Bu testin ham ölçümleri bu bilgisayarda yok")
        return veri

    @r.post("/api/kart-testleri/{kayit_id}/degerlendir")
    def kart_testi_yeniden_degerlendir(kayit_id: str, istek: KartYenidenDegerlendir):
        try:
            return s.kart_testleri.yeniden_degerlendir(kayit_id, istek.gizli)
        except LookupError as h:
            raise HTTPException(status_code=404, detail=str(h))
        except ValueError as h:
            raise HTTPException(status_code=409, detail=str(h))

    return r
