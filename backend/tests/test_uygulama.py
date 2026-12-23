"""REST uçları: geçici SQLite veri tabanı ve sahte görüntü/kamera ile."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

_GECICI = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = ""          # .env okunmadan önce: ortak veri tabanına asla bağlanılmaz
os.environ["YALAN_MAKINESI_DB"] = str(Path(_GECICI.name) / "deneme.db")
os.environ["YALAN_MAKINESI_GIZLI_ANAHTAR"] = "yalniz-test"

from fastapi.testclient import TestClient  # noqa: E402

import veritabani as vt  # noqa: E402
from hazirlik import HazirlikIzleyici  # noqa: E402
from kart_testi.yonetici import KartTestiYoneticisi  # noqa: E402
from oturum_servisi import OturumServisi  # noqa: E402
from servisler import Servisler  # noqa: E402
from uygulama import uygulama_olustur  # noqa: E402


class SahteGoruntu(SimpleNamespace):
    def __init__(self):
        super().__init__(adres="sahte", kayit_oturum_id=None)

    def baslat(self): pass
    def durdur(self): pass
    def kalibrasyon_iste(self, sure): pass
    def durum(self): return {"bagli": False, "son": None, "adres": "sahte"}
    def kayda_basla(self, oturum_id): self.kayit_oturum_id = oturum_id
    def kaydi_durdur(self, oturum_id): self.kayit_oturum_id = None
    def bosalt(self): pass


class SahteKamera:
    def ac(self): return {"durum": "acik"}
    def kapat(self): pass


class Uclar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        vt.kur()
        assert not vt.postgres_mi()
        kok = Path(_GECICI.name)
        g, k = SahteGoruntu(), SahteKamera()
        s = Servisler(vt=vt, goruntu=g, kamera=k, hazirlik=HazirlikIzleyici(),
                      oturumlar=OturumServisi(vt, goruntu=g, kamera=k, kayit_dizini=kok),
                      kart_testleri=KartTestiYoneticisi(vt, dizin=kok, ekran_ac=None, canli_klasor=lambda: None))
        cls.istemci = TestClient(uygulama_olustur(s))

    @classmethod
    def tearDownClass(cls):
        vt.kapat()
        _GECICI.cleanup()

    def test_anahtarsiz_girilmez(self):
        for yol in ("/api/oturumlar", "/api/kart-testleri", "/api/disa-aktar"):
            self.assertEqual(self.istemci.get(yol).status_code, 401, yol)
        self.assertEqual(self.istemci.get("/api/oturumlar", headers={"authorization": "Bearer uydurma"}).status_code, 401)

    def test_yanlis_sifre(self):
        self.assertEqual(self.istemci.post("/api/login", json={"username": "yok", "password": "x"}).status_code, 400)

    def test_soru_cevap_oturumu(self):
        from giris import create_access_token
        i, b = self.istemci, {"headers": {"authorization": "Bearer " + create_access_token({"sub": "admin"})}}
        kisi = i.post("/api/katilimcilar", json={"ad": "Deneme", "soyad": "Kişi"}, **b).json()
        kayit = i.post("/api/oturumlar", json={"katilimci_id": kisi["id"]}, **b).json()["data"]["kayit_id"]
        yol = f"/api/oturumlar/kayit/{kayit}"
        self.assertEqual(i.post(yol + "/baslat", **b).json(), {"kamera": {"durum": "acik"}})
        self.assertEqual(i.post(yol + "/sorular", json={"metin": "  "}, **b).status_code, 400)
        i.post(yol + "/sorular", json={"metin": "Soru", "tur": "asil"}, **b)
        self.assertEqual(i.get(yol + "/sorular/1/sonuc", **b).json()["durum"], "bekleniyor")
        self.assertEqual(i.get(yol + "/sorular/5/sonuc", **b).status_code, 404)
        son = i.put(yol, json={"sure_sn": 10}, **b).json()
        self.assertEqual(son["data"]["durum"], "bitti")
        self.assertIsNotNone(son["analiz_hatasi"])                       # ölçüm yok: oturum yine de kapanır
        self.assertEqual(i.post(yol + "/sorular", json={"metin": "Geç"}, **b).status_code, 400)
        self.assertEqual(i.post(yol + "/baslat", **b).status_code, 409)

    def test_etkin_kart_testi_yok(self):
        from giris import create_access_token
        b = {"headers": {"authorization": "Bearer " + create_access_token({"sub": "admin"})}}
        self.assertIsNone(self.istemci.get("/api/kart-testi/aktif", **b).json())
        self.assertEqual(self.istemci.post("/api/kart-testi/aktif/baslat", **b).status_code, 409)
        self.assertEqual(self.istemci.get("/api/kart-testleri/yok", **b).status_code, 404)


if __name__ == "__main__":
    unittest.main()
