# ESP32 EKRANINA BİLDİRİM
#
# ESP32'nin ekranı kendi GSR/nabız göstergesine görüntü işlemenin skorunu da katar ve oturum
# bitince birleşik tepki skorunu gösterir. Seri port veri hattının (okuyucu) elindedir; bu
# yüzden komutlar veri hattının canlı yayınına (ws://127.0.0.1:8765) gönderilir, o da ESP32'ye
# iletir. Biçimler veri_hatti/README.md, 4. bölüm:
#   G,<0-100>   canlı görüntü skoru (ifade hareketliliği × 100), saniyede bir; -1 = yok
#   R,<0-100>   oturumun birleşik tepki skoru (analiz.py); -1 = temizle (yeni oturum)
# Veri hattı kapalıysa sessizce yeniden dener; backend'in geri kalanı etkilenmez.

import json
import os
import queue
import threading

VERI_HATTI_WS = os.environ.get("VERI_HATTI_WS", "ws://127.0.0.1:8765")
ARALIK = 1.0


class KartBildirici:
    def __init__(self, goruntu_istemcisi, adres: str = VERI_HATTI_WS):
        self.goruntu = goruntu_istemcisi
        self.adres = adres
        self._kuyruk: queue.Queue[str] = queue.Queue()
        self._dur = threading.Event()
        self._is = None

    def baslat(self):
        if self._is is None:
            self._is = threading.Thread(target=self._dongu, name="kart", daemon=True)
            self._is.start()

    def durdur(self):
        self._dur.set()

    def sonuc_gonder(self, skor: float | None):
        """Oturum bitince birleşik skor; None ya da yeni oturumda -1 (ekrandaki sonuç silinir)."""
        self._kuyruk.put(f"R,{-1 if skor is None else max(0, min(100, round(skor)))}")

    def _goruntu_satiri(self) -> str:
        son = self.goruntu.son if self.goruntu.bagli else None
        skor = son.get("vision_score") if son else None
        yuz = son and son.get("vision", {}).get("face_detected")
        if not yuz or not isinstance(skor, (int, float)):
            return "G,-1"
        return f"G,{max(0, min(100, round(skor * 100)))}"

    def _dongu(self):
        try:
            from websockets.sync.client import connect
        except ImportError:
            print("ESP32 ekranına bildirim kapalı: websockets kurulu değil")
            return
        while not self._dur.is_set():
            try:
                with connect(self.adres, open_timeout=2, max_size=None) as ws:
                    while not self._dur.is_set():
                        # Veri hattı her ölçümü yayınlar; okunmayan mesajlar birikmesin
                        try:
                            while True:
                                ws.recv(timeout=0)
                        except TimeoutError:
                            pass
                        while not self._kuyruk.empty():
                            ws.send(json.dumps({"komut": self._kuyruk.get_nowait()}))
                        ws.send(json.dumps({"komut": self._goruntu_satiri()}))
                        self._dur.wait(ARALIK)
            except Exception:
                self._dur.wait(3)       # veri hattı kapalı ya da yeniden başlıyor
