# TESTLER: Otomatik kontroller. Veri hattının her parçasının doğru çalıştığını denetler.
#   Çalıştırmak için (veri_hatti klasöründen): .venv/bin/python -m unittest -v
#
# BU DOSYA (tests/test_kalite.py): Kalite raporunu denetler: uygun kaydı uygun, sorunlu
#   kaydı sorunlu buluyor mu?
#
# AYRINTI: Uydurma atım ve GSR dizileriyle denenir: tam düzenli (üretilmiş) atımlar,
#   gerçeğe benzer küçük oynamalı atımlar, çok oynak atımlar, çift sayılan atım, GSR gürültüsü,
#   elektrotun takılı olmaması ve kaydın yalnızca bir bölümünün değerlendirilmesi. Son test,
#   okuyucunun yazdığı biçimde dosyalar oluşturup raporu baştan sona çalıştırır.

import csv
import math
import random
import tempfile
import unittest
from pathlib import Path

from kalite.__main__ import rapor
from kalite.olcutler import akis_olc, ardisik_fark_sapmasi_ms, genel_karar, gsr_olc, nabiz_olc, temiz_araliklar


def atimlar_uret(sure_sn: float, aralik_sn: float, oynama_ms: float, tohum: int = 1) -> list[float]:
    rastgele = random.Random(tohum)
    t, atimlar = 0.0, []
    while t < sure_sn:
        t += aralik_sn + rastgele.gauss(0, oynama_ms / 1000)
        atimlar.append(t)
    return atimlar


def gsr_uret(sure_sn: float, taban: float, gurultu_mv: float, tohum: int = 1) -> list[float]:
    rastgele = random.Random(tohum)
    return [taban + 20 * (i / (sure_sn * 50)) + rastgele.gauss(0, gurultu_mv) for i in range(int(sure_sn * 50))]


class NabizTesti(unittest.TestCase):
    def test_tam_duzenli_atimlar_uretilmis_sayilir(self):
        atimlar = [i * 0.8 for i in range(1, 200)]
        self.assertEqual(nabiz_olc(atimlar, 0, 160).karar, "uretilmis")

    def test_yumusatilmis_gercek_atimlar_zayif(self):
        t, atimlar, i = 0.0, [], 0
        while t < 180:
            t += 0.7 + 0.06 * math.sin(i / 8) + random.Random(i).gauss(0, 0.008)
            atimlar.append(t); i += 1
        nabiz = nabiz_olc(atimlar, 0, 180)
        self.assertLess(nabiz.fark_sapmasi_ms, 20)
        self.assertEqual(nabiz.karar, "zayif")

    def test_gercege_benzer_atimlar_uygun(self):
        nabiz = nabiz_olc(atimlar_uret(180, 0.8, 30), 0, 180)
        self.assertEqual(nabiz.karar, "uygun")
        self.assertAlmostEqual(nabiz.ortalama_bpm, 75, delta=2)

    def test_cok_oynak_atimlar_guvenilmez(self):
        t, atimlar = 0.0, []
        for i in range(220):
            t += 0.71 if i % 2 else 0.89
            atimlar.append(t)
        nabiz = nabiz_olc(atimlar, 0, t)
        self.assertAlmostEqual(nabiz.fark_sapmasi_ms, 180, delta=1)
        self.assertEqual(nabiz.karar, "guvenilmez")

    def test_cift_sayilan_atim_temizlenir(self):
        atimlar = [i * 0.8 for i in range(1, 30)]
        atimlar.insert(10, atimlar[9] + 0.4)
        temiz = temiz_araliklar(atimlar)
        self.assertTrue(all(abs(d - 0.8) < 1e-9 for _, d in temiz))

    def test_az_atimla_olculemedi(self):
        self.assertIsNone(ardisik_fark_sapmasi_ms(temiz_araliklar([0.8, 1.6, 2.4])))
        self.assertEqual(nabiz_olc([0.8, 1.6, 2.4], 0, 180).karar, "olculemedi")

    def test_parmak_cekilince_atimsiz_bosluk_sayilir(self):
        atimlar = [t for t in atimlar_uret(180, 0.8, 30) if not 60 < t < 140]
        nabiz = nabiz_olc(atimlar, 0, 180)
        self.assertAlmostEqual(nabiz.atimsiz_oran, 80 / 180, delta=0.02)
        self.assertEqual(nabiz.karar, "guvenilmez")


class GsrTesti(unittest.TestCase):
    def test_gurultu_dogru_olculur(self):
        gsr = gsr_olc(gsr_uret(180, 1200, 4))
        self.assertAlmostEqual(gsr.gurultu_mv, 4, delta=0.5)
        self.assertEqual(gsr.karar, "uygun")

    def test_yuksek_gurultu_guvenilmez(self):
        self.assertEqual(gsr_olc(gsr_uret(180, 1200, 25)).karar, "guvenilmez")

    def test_elektrot_takili_degil(self):
        gsr = gsr_olc([2050 + (i % 3) for i in range(9000)])
        self.assertEqual(gsr.karar, "guvenilmez")
        self.assertGreater(gsr.elektrotsuz_oran, 0.99)

    def test_hic_degismeyen_gsr(self):
        self.assertEqual(gsr_olc([999.0] * 9000).karar, "guvenilmez")

    def test_olcum_tabanina_dayanan_gsr(self):
        degerler = [max(142.0, v) for v in gsr_uret(180, 190, 4)]
        degerler[:3000] = [142.0] * 3000
        gsr = gsr_olc(degerler)
        self.assertEqual(gsr.karar, "guvenilmez")
        self.assertIn("kırpılıyor", gsr.aciklama)

    def test_tabana_az_degen_gsr_zayif(self):
        degerler = gsr_uret(180, 400, 4)
        degerler[:500] = [142.0] * 500
        self.assertEqual(gsr_olc(degerler).karar, "zayif")


class GenelKararTesti(unittest.TestCase):
    def test_akista_bosluk_varsa_uygun_degil(self):
        zamanlar = [i / 50 for i in range(9000) if not 3000 <= i < 3600]
        akis = akis_olc(zamanlar)
        nabiz = nabiz_olc(atimlar_uret(180, 0.8, 30), 0, 180)
        gsr = gsr_olc(gsr_uret(180, 1200, 4))
        self.assertTrue(genel_karar(nabiz, gsr, akis).startswith("UYGUN DEĞİL"))

    def test_nabiz_uretilmisse_yalnizca_gsr(self):
        akis = akis_olc([i / 50 for i in range(9000)])
        nabiz = nabiz_olc([i * 0.8 for i in range(1, 225)], 0, 180)
        gsr = gsr_olc(gsr_uret(180, 1200, 4))
        self.assertTrue(genel_karar(nabiz, gsr, akis).startswith("KISMEN: yalnızca GSR"))


class KartTestiTesti(unittest.TestCase):
    KARTLAR = ["maça ası", "kupa papazı", "karo kızı", "sinek valesi", "kupa onlusu"]

    def kart_testi_yaz(self, klasor: Path, gizli: str | None, tohum: int = 3):
        rastgele = random.Random(tohum)
        sorular = []
        for tur in range(1, 4):
            for kart in rastgele.sample(self.KARTLAR, 5):
                sorular.append((60 + 20 * len(sorular), tur, kart))
        tepkili = [q for q, _, kart in sorular if kart == gizli]
        sure = 60 + 20 * len(sorular) + 20

        def gsr(t):
            dusus = sum(15 * min(1, max(0, (t - q - 1.5) / 2.5)) * (1 if t - q < 12 else 0) for q in tepkili)
            return 1100 - 0.05 * t - dusus + rastgele.gauss(0, 1)

        def nabiz(t):
            return 80 - sum(5 for q in tepkili if 2 <= t - q <= 10)

        t0 = 1800000000.0
        with open(klasor / "olcumler.csv", "w", newline="", encoding="utf-8") as f:
            yazici = csv.writer(f)
            yazici.writerow(["t", "seq", "esp_ms", "gsr_mv", "ax_g", "ay_g", "az_g", "gx_dps", "gy_dps", "gz_dps"])
            for i in range(int(sure * 50)):
                yazici.writerow([f"{t0 + i / 50:.3f}", i, i * 20, f"{gsr(i / 50):.0f}", 0, 0, 0, 0, 0, 0])
        with open(klasor / "atimlar.csv", "w", newline="", encoding="utf-8") as f:
            yazici = csv.writer(f)
            yazici.writerow(["t", "seq", "esp_ms"])
            t, i = 0.0, 0
            while t < sure:
                t += 60 / nabiz(t) + rastgele.gauss(0, 0.02)
                yazici.writerow([f"{t0 + t:.3f}", i, int(t * 1000)])
                i += 1
        with open(klasor / "sorular.csv", "w", newline="", encoding="utf-8") as f:
            yazici = csv.writer(f)
            yazici.writerow(["t", "sira", "tur", "secenek", "metin", "iptal"])
            yazici.writerow([f"{t0 + 40:.3f}", 0, 0, "isinma", "Hazır mısın?", 1])
            for sira, (q, tur, kart) in enumerate(sorular, 1):
                yazici.writerow([f"{t0 + q:.3f}", sira, tur, kart, kart, 0])

    def test_gizlenen_kart_ilk_sirada(self):
        from kalite.kart_degerlendir import kaydi_oku, kartlari_degerlendir
        with tempfile.TemporaryDirectory() as gecici:
            klasor = Path(gecici)
            self.kart_testi_yaz(klasor, "karo kızı")
            sonuclar = kartlari_degerlendir(kaydi_oku(klasor))
            self.assertEqual(sonuclar[0].kart, "karo kızı")
            self.assertEqual(sonuclar[0].karar, "YALAN")
            self.assertGreater(sonuclar[0].nabiz_bpm, 3)
            self.assertTrue(all(k.karar == "DOĞRU" for k in sonuclar[1:]))

    def test_tepki_yoksa_yalan_denmez(self):
        from kalite.kart_degerlendir import kaydi_oku, kartlari_degerlendir
        with tempfile.TemporaryDirectory() as gecici:
            klasor = Path(gecici)
            self.kart_testi_yaz(klasor, None)
            self.assertTrue(all(k.karar != "YALAN" for k in kartlari_degerlendir(kaydi_oku(klasor))))

    def test_kirpilan_gsr_tepkisi_sayilmaz(self):
        from kalite.kart_degerlendir import gsr_tepkisi
        zaman = [i / 50 for i in range(1000)]
        normal = [400.0 - (30 if 11 <= t <= 16 else 0) for t in zaman]
        kirpik = [max(142.0, 170.0 - (60 if 11 <= t <= 16 else 0)) for t in zaman]
        self.assertAlmostEqual(gsr_tepkisi(zaman, normal, 10.0), 30.0)
        self.assertIsNone(gsr_tepkisi(zaman, kirpik, 10.0))

    def test_iptal_edilen_soru_sayilmaz(self):
        from kalite.kart_degerlendir import kaydi_oku
        with tempfile.TemporaryDirectory() as gecici:
            klasor = Path(gecici)
            self.kart_testi_yaz(klasor, "karo kızı")
            satirlar = (klasor / "sorular.csv").read_text(encoding="utf-8").splitlines()
            satirlar[3] = satirlar[3][:-1] + "1"
            (klasor / "sorular.csv").write_text("\n".join(satirlar) + "\n", encoding="utf-8")
            self.assertEqual(len(kaydi_oku(klasor)), 14)


class RaporTesti(unittest.TestCase):
    def kayit_yaz(self, klasor: Path, atimlar, gsr, t0=1800000000.0):
        with open(klasor / "olcumler.csv", "w", newline="", encoding="utf-8") as f:
            yazici = csv.writer(f)
            yazici.writerow(["t", "seq", "esp_ms", "gsr_mv", "ax_g", "ay_g", "az_g", "gx_dps", "gy_dps", "gz_dps"])
            for i, g in enumerate(gsr):
                yazici.writerow([f"{t0 + i / 50:.3f}", i, i * 20, round(g), 0, 0, 0, 0, 0, 0])
        with open(klasor / "atimlar.csv", "w", newline="", encoding="utf-8") as f:
            yazici = csv.writer(f)
            yazici.writerow(["t", "seq", "esp_ms"])
            for i, t in enumerate(atimlar):
                yazici.writerow([f"{t0 + t:.3f}", i, int(t * 1000)])
        (klasor / "olaylar.csv").write_text("t,tur,ayrinti\n", encoding="utf-8")
        (klasor / "oturum.json").write_text('{"kaynak": "/dev/cu.usbserial-test"}', encoding="utf-8")

    def test_uygun_kayit_uygun_cikar(self):
        with tempfile.TemporaryDirectory() as gecici:
            klasor = Path(gecici)
            self.kayit_yaz(klasor, atimlar_uret(180, 0.8, 30), gsr_uret(180, 1200, 4))
            metin = rapor(klasor)
            self.assertIn("NABIZ: UYGUN", metin)
            self.assertIn("GSR: UYGUN", metin)
            self.assertIn("SONUÇ: UYGUN", metin)

    def test_bolum_secilince_yalnizca_o_bolum_degerlendirilir(self):
        with tempfile.TemporaryDirectory() as gecici:
            klasor = Path(gecici)
            atimlar = [t for t in atimlar_uret(300, 0.8, 30) if t > 120]
            self.kayit_yaz(klasor, atimlar, gsr_uret(300, 1200, 4))
            self.assertIn("NABIZ: GÜVENİLMEZ", rapor(klasor))
            metin = rapor(klasor, bas_sn=125, sure_sn=170)
            self.assertIn("NABIZ: UYGUN", metin)
            self.assertIn("170 sn", metin)


if __name__ == "__main__":
    unittest.main()
