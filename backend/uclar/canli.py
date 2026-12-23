# Canlı akışlar: sensör değerleri, görüntü değerleri ve "Hazır mı?" durumu.

import asyncio

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

import ayarlar
from giris import ws_kabul
from kayit_okuyucu import CanliOkuyucu, canli_klasor, esp32_baglanti_durumu
from servisler import Servisler


def olustur(s: Servisler) -> APIRouter:
    r = APIRouter()

    @r.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket):
        if not await ws_kabul(websocket):
            return
        # Yalnızca şu an yazılan (canlı) kayıt gönderilir; eski kayıt canlıymış gibi oynatılmaz.
        # Okuyucu yeniden başlatılıp yeni bir kayıt klasörü açarsa ona geçilir.
        klasor, okuyucu = None, None
        try:
            while True:
                guncel = canli_klasor()
                if guncel is None:
                    klasor, okuyucu = None, None
                    b = esp32_baglanti_durumu()
                    await websocket.send_json({"durum": "veri_yok", "esp32_hata": b["hata"], "portlar": b["portlar"]})
                else:
                    if guncel != klasor:
                        klasor, okuyucu = guncel, CanliOkuyucu(guncel)
                    okuyucu.ilerle()
                    nokta = okuyucu.nokta()
                    await websocket.send_json(nokta or {"durum": "hesaplaniyor"})
                await asyncio.sleep(1)
        except (WebSocketDisconnect, RuntimeError):
            print("İstemci canlı veri yayınından ayrıldı.")

    # Teste hazır mı (Kart Testi'ndeki kutu ve bütün sayfalardaki üst rozet; test açık olmasa da)
    @r.get("/api/hazirlik")
    def hazirlik_durumu():
        return s.hazirlik.durum(s.goruntu)

    @r.get("/api/goruntu/durum")
    def goruntu_durumu():
        """Görüntü sunucusuna bağlı mı, hangi oturuma kaydediyor ve son değerler."""
        return s.goruntu.durum()

    @r.post("/api/goruntu/kalibre")
    def goruntu_kalibre():
        """Kişinin baz çizgisini yeniden alır (sensörlerin kalibrasyon süresi kadar, kişi sakin ve doğru cevaplar)."""
        if not s.goruntu.kalibre_et(ayarlar.oku()["olcum"]["kalibrasyon_sn"]):
            raise HTTPException(status_code=503, detail="Görüntü işleme sunucusuna ulaşılamadı")
        return {"status": "success"}

    @r.websocket("/ws/goruntu")
    async def goruntu_websocket(websocket: WebSocket):
        """Arayüzün Görüntü İşleme sayfası için saniyede bir durum + son değerler."""
        if not await ws_kabul(websocket):
            return
        try:
            while True:
                await websocket.send_json(s.goruntu.durum())
                await asyncio.sleep(1)
        except (WebSocketDisconnect, RuntimeError):
            pass

    return r
