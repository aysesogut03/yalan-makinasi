"""Kart testinin bütün akışı: sahte telefon ekranı ve üretilmiş sensör kaydıyla, gerçek cihaz olmadan."""

import json
import math
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import yollar  # noqa: F401  (degerlendirme katmanını bulur)
from degerlendirme import kart_degerlendir as kd
from degerlendirme.ekran import Gosterim
from kart_testi import akis
from kart_testi.sonuc import kayitli_sonucu_tamamla
from kart_testi.yonetici import KartTestiYoneticisi

KISA = {"tur_sayisi": 1, "aralik_sn": 0.3, "kart_suresi_sn": 0.1, "mola_sn": 0.1, "kalibrasyon_sn": 0.2}


class SahteEkran:
    def __init__(self, bildir, kare=None, kamera_istenir=None):
        self.gosterilen, self.bagli, self.kapali = [], True, False

    def adresler(self):
        return ["http://sahte"]

    def bagli_mi(self):
        return self.bagli

    def baglanti_bekle(self, zaman_asimi=None):
        return self.bagli

    def kart(self, ad, sure_ms=1000, zaman_asimi=5.0):
        self.gosterilen.append(ad)
        return Gosterim(t=time.time(), gecikme_ms=5.0, belirsizlik_ms=1.0)

    def yazi(self, baslik, alt=""):
        pass

    def arti(self, alt=""):
        pass

    def kare_duraklat(self):
        pass

    def kapat(self):
        self.kapali = True


class SahteVeriTabani:
    def __init__(self):
        self.testler = {}

    def kart_testi_baslat(self, kayit_id, kisi_kodu, ayar):
        self.testler[kayit_id] = {"kayit_id": kayit_id, "kisi_kodu": kisi_kodu, "kartlar": ayar["kartlar"], "durum": "suruyor"}

    def kart_testi_kaydet(self, kayit_id, **alanlar):
        self.testler[kayit_id].update(alanlar)

    def kart_testi_getir(self, kayit_id, ayrintili=False):
        return self.testler.get(kayit_id)

    def kart_testleri_listele(self):
        return list(self.testler.values())


class SensorKaydi:
    """Okuyucunun yazdığı biçimde canlı kayıt klasörü: son 40 sn dolu, test sürerken büyür."""

    def __init__(self, klasor: Path, gsr=lambda t: 800 + 20 * math.sin(t / 3)):
        self.klasor, self._gsr, self._dur = klasor, gsr, threading.Event()
        klasor.mkdir(parents=True)
        self._olcum, self._atim = open(klasor / "olcumler.csv", "w"), open(klasor / "atimlar.csv", "w")
        self._olcum.write("t,seq,esp_ms,gsr_mv\n")
        self._atim.write("t,seq,esp_ms\n")
        self._t = self._sonraki_atim = time.time() - 40
        self._yaz()
        self._is = threading.Thread(target=self._surdur, daemon=True)
        self._is.start()

    def _yaz(self):
        simdi = time.time()
        while self._t < simdi:
            self._olcum.write(f"{self._t:.3f},0,0,{self._gsr(self._t):.1f}\n")
            if self._t >= self._sonraki_atim:
                self._atim.write(f"{self._t:.3f},0,0\n")
                self._sonraki_atim += 0.8 + 0.04 * math.sin(self._t)
            self._t += 0.02
        self._olcum.flush()
        self._atim.flush()

    def _surdur(self):
        while not self._dur.wait(0.02):
            self._yaz()

    def kapat(self):
        self._dur.set()
        self._is.join()
        self._olcum.close()
        self._atim.close()


class KartTestiAkisi(unittest.TestCase):
    def setUp(self):
        gecici = tempfile.TemporaryDirectory()
        self.addCleanup(gecici.cleanup)
        self.kok = Path(gecici.name)
        self.vt = SahteVeriTabani()
        self.ekranlar = []
        yama = mock.patch.object(akis, "HAZIRLIK_SN", 0.1)
        yama.start()
        self.addCleanup(yama.stop)

    def yonetici(self, **kayit):
        self.kayit = SensorKaydi(self.kok / "canli", **kayit)
        self.addCleanup(self.kayit.kapat)

        def ekran_ac(**a):
            self.ekranlar.append(SahteEkran(**a))
            return self.ekranlar[-1]
        return KartTestiYoneticisi(self.vt, dizin=self.kok / "testler", ekran_ac=ekran_ac,
                                   canli_klasor=lambda: self.kayit.klasor)

    def bekle(self, test, *durumlar, sn=15):
        bitis = time.monotonic() + sn
        while test.durum not in durumlar:
            self.assertLess(time.monotonic(), bitis, f"{durumlar} beklenirken {test.durum}: {test.hata}")
            time.sleep(0.02)

    def test_sonuc_acilmadan_kapanis(self):
        """Sistem sonuç açılmadan kapatılırsa test kaybolmaz: ölçümler kopyalanır, sonuç kaydedilir."""
        test = self.yonetici().yeni_test("K1", KISA)
        self.bekle(test, "hazir")
        test.baslat()
        self.bekle(test, "bitis")
        self.assertTrue((test.klasor / "olcumler.csv").exists())
        test.kapat()
        satir = self.vt.testler[test.kayit_id]
        self.assertEqual(satir["durum"], "bitti")
        self.assertIsNone(satir["gizli_kart"])
        self.assertEqual(len(satir["gosterimler"]), 6)

    def test_surerken_kapanis(self):
        test = self.yonetici().yeni_test("K1", KISA)
        self.bekle(test, "hazir")
        test.baslat()
        self.bekle(test, "suruyor")
        test.kapat()
        self.assertTrue(test.bitti_mi)
        self.assertEqual(self.vt.testler[test.kayit_id]["durum"], "iptal")

    def test_varsayilan_ayarlar(self):
        """Arayüzdeki test ile terminaldeki aynı ayarlarla başlar (README, 7. bölüm)."""
        self.assertEqual(akis.ayarlari_dogrula(), {
            "kartlar": ["maça 2", "kupa 5", "sinek 7", "karo 4", "kupa 9"], "tur_sayisi": 5, "aralik_sn": 20.0,
            "kart_suresi_sn": 3.0, "mola_sn": 30.0, "kalibrasyon_sn": 60.0, "cevap": "sessiz"})

    def test_basindan_sonuna(self):
        y = self.yonetici()
        test = y.yeni_test("k1", KISA)
        self.bekle(test, "hazir")
        with self.assertRaises(ValueError):
            y.yeni_test("K2", KISA)                      # aynı anda ikinci test açılamaz
        test.baslat()
        while len(self.ekranlar[0].gosterilen) < 4 and not test.bitti_mi:
            time.sleep(0.01)
        time.sleep(0.05)
        self.assertEqual(test.bozuldu(), 3)              # operatör "bu kart bozuldu" dedi (tampondan sonraki 3. kart)
        self.bekle(test, "bitis")
        self.assertEqual(len(self.ekranlar[0].gosterilen), 6)     # 1 tampon + 5 kart
        self.assertNotIn(self.ekranlar[0].gosterilen[0], akis.KARARLAR["kartlar"])
        self.assertCountEqual(self.ekranlar[0].gosterilen[1:], akis.KARARLAR["kartlar"])
        test.bitir([2], "Kupa 5")
        self.bekle(test, "bitti")
        kayitli = self.vt.testler[test.kayit_id]
        self.assertEqual((kayitli["durum"], kayitli["gizli_kart"]), ("bitti", "kupa 5"))
        self.assertEqual([g["sira"] for g in kayitli["gosterimler"] if g["iptal"]], [0, 2, 3])
        self.assertTrue((test.klasor / "olcumler.csv").exists())
        self.assertEqual(json.loads((test.klasor / "kart_testi.json").read_text())["kisi_kodu"], "K1")
        self.assertEqual(len(y.sinyal(test.kayit_id)["gosterimler"]), 6)

    def test_elektrot_takili_degilse_test_durur(self):
        test = self.yonetici(gsr=lambda t: 2000.0).yeni_test("K1", KISA)
        self.bekle(test, "hazir")
        test.baslat()
        self.bekle(test, "iptal")
        self.assertIn("elektrot", test.on_kontrol_sonucu["sorunlar"][0])
        self.assertEqual(self.ekranlar[0].gosterilen, [])

    def test_operator_durdurur(self):
        test = self.yonetici().yeni_test("K1", KISA)
        self.bekle(test, "hazir")
        test.durdur()
        self.bekle(test, "iptal")
        self.assertEqual(self.vt.testler[test.kayit_id]["durum"], "iptal")

    def test_isim_kabul_edilmez(self):
        with self.assertRaises(ValueError):
            self.yonetici().yeni_test("Ahmet", KISA)


class KayitliSonuc(unittest.TestCase):
    def kart(self, ad, gsr, nabiz):
        skor = None if gsr is None else 0.33 * gsr + 0.67 * nabiz
        return kd.KartSonucu(ad, 5, None if gsr is None else 10.0, 1.0, gsr, nabiz, skor, "DOĞRU").__dict__

    def test_siralamalar_kart_skorlarindan_tamamlanir(self):
        s = kayitli_sonucu_tamamla({"kartlar": [self.kart("a", 1.0, 0.0), self.kart("b", 0.0, 1.0)]})
        self.assertEqual((s["gsr_siralama"], s["nabiz_siralama"], s["sayilan_soru"]), (["a", "b"], ["b", "a"], 10))
        self.assertIsNone(kayitli_sonucu_tamamla(None))


if __name__ == "__main__":
    unittest.main()
