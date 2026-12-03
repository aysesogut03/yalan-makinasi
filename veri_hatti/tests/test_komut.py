# TESTLER: Bilgisayardan ESP32'ye giden komutların doğrulanması ve iletilmesi.
#   Çalıştırmak için (veri_hatti klasöründen): .venv/bin/python -m unittest -v

import json
import time
import unittest

try:
    import websockets.sync.client as ws_istemci
    from okuyucu.dagitim.websocket_alici import WebSocketAlici, komut_gecerli_mi
except ImportError:  # websockets kurulu değilse atlanır
    ws_istemci = None


@unittest.skipIf(ws_istemci is None, "websockets kurulu değil")
class KomutTesti(unittest.TestCase):
    def test_gecerli_ve_gecersiz_komutlar(self):
        for satir in ("G,35", "G,-1", "G,100", "R,0", "R,-1", "D,0,Tahmin: 7"):
            self.assertTrue(komut_gecerli_mi(satir), satir)
        for satir in ("G,101", "G,abc", "X,1", "G,35\nS,1", "D,8,a", "D,0," + "a" * 22, "R,-5", ""):
            self.assertFalse(komut_gecerli_mi(satir), satir)

    def test_komut_esp32ye_iletilir(self):
        gelenler = []
        alici = WebSocketAlici(port=8799, komut_alici=gelenler.append)
        try:
            with ws_istemci.connect("ws://127.0.0.1:8799") as ws:
                ws.send(json.dumps({"komut": "G,42"}))
                ws.send(json.dumps({"komut": "G,999"}))
                ws.send("bozuk")
                ws.send(json.dumps({"komut": "R,73"}))
                bitis = time.time() + 2
                while len(gelenler) < 2 and time.time() < bitis:
                    time.sleep(0.02)
        finally:
            alici.kapat()
        self.assertEqual(gelenler, ["G,42", "R,73"])


if __name__ == "__main__":
    unittest.main()
