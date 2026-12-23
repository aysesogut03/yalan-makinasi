# TESTLER: Otomatik kontroller. Kart testinin doğru çalıştığını denetler.
#   Çalıştırmak için (proje kökünden): veri_hatti/.venv/bin/python -m unittest discover -s degerlendirme -t .
#
# BU DOSYA (degerlendirme/tests/test_kart_testi.py): Kalite raporunu denetler: uygun kaydı uygun, sorunlu
#   kaydı sorunlu buluyor mu?
#
# AYRINTI: Uydurma atım ve GSR dizileriyle denenir: tam düzenli (üretilmiş) atımlar,
#   gerçeğe benzer küçük oynamalı atımlar, çok oynak atımlar, çift sayılan atım, GSR gürültüsü,
#   elektrotun takılı olmaması ve kaydın yalnızca bir bölümünün değerlendirilmesi. Son test,
#   okuyucunun yazdığı biçimde dosyalar oluşturup raporu baştan sona çalıştırır. Ayrıca: testten
#   önceki sensör kontrolü, nefes testi (nefesle salınan ve yumuşatılmış nabız), kart ekranının
#   sunucusu (saati 3,7 sn kaymış, geç cevap veren uydurma bir ekranla), sonuç tablosu ve GSR
#   tepki testi (derin nefeste düşen, düz kalan, alt sınıra dayanan ve elektrotsuz GSR).

import csv
import json
import math
import random
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from degerlendirme.__main__ import rapor
from degerlendirme.olcutler import (akis_olc, ardisik_fark_sapmasi_ms, genel_karar, gsr_olc, gsr_tepki_karari, gsr_tepkisi,
                             kendiliginden_tepki_sayisi, nabiz_olc, nefes_farki, nefes_karari, on_kontrol,
                             temiz_araliklar)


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
        from degerlendirme.kart_degerlendir import kaydi_oku, kartlari_degerlendir
        with tempfile.TemporaryDirectory() as gecici:
            klasor = Path(gecici)
            self.kart_testi_yaz(klasor, "karo kızı")
            sonuclar = kartlari_degerlendir(kaydi_oku(klasor))
            self.assertEqual(sonuclar[0].kart, "karo kızı")
            self.assertEqual(sonuclar[0].karar, "YALAN")
            self.assertGreater(sonuclar[0].nabiz_bpm, 3)
            self.assertTrue(all(k.karar == "DOĞRU" for k in sonuclar[1:]))

    def test_tepki_yoksa_yalan_denmez(self):
        from degerlendirme.kart_degerlendir import kaydi_oku, kartlari_degerlendir
        with tempfile.TemporaryDirectory() as gecici:
            klasor = Path(gecici)
            self.kart_testi_yaz(klasor, None)
            self.assertTrue(all(k.karar != "YALAN" for k in kartlari_degerlendir(kaydi_oku(klasor))))

    def test_kirpilan_gsr_tepkisi_sayilmaz(self):
        from degerlendirme.kart_degerlendir import gsr_tepkisi
        zaman = [i / 50 for i in range(1000)]
        normal = [400.0 - (30 if 11 <= t <= 16 else 0) for t in zaman]
        kirpik = [max(142.0, 170.0 - (60 if 11 <= t <= 16 else 0)) for t in zaman]
        self.assertAlmostEqual(gsr_tepkisi(zaman, normal, 10.0), 30.0)
        self.assertIsNone(gsr_tepkisi(zaman, kirpik, 10.0))

    def test_iptal_edilen_soru_sayilmaz(self):
        from degerlendirme.kart_degerlendir import kaydi_oku
        with tempfile.TemporaryDirectory() as gecici:
            klasor = Path(gecici)
            self.kart_testi_yaz(klasor, "karo kızı")
            satirlar = (klasor / "sorular.csv").read_text(encoding="utf-8").splitlines()
            satirlar[3] = satirlar[3][:-1] + "1"
            (klasor / "sorular.csv").write_text("\n".join(satirlar) + "\n", encoding="utf-8")
            self.assertEqual(len(kaydi_oku(klasor)), 14)

    def test_bir_kartta_gsr_yoksa_test_gecersiz(self):
        from degerlendirme.kart_degerlendir import gecersiz_nedeni, kaydi_oku, kartlari_degerlendir, ozet, rapor
        with tempfile.TemporaryDirectory() as gecici:
            klasor = Path(gecici)
            self.kart_testi_yaz(klasor, "karo kızı")
            self.assertIsNone(gecersiz_nedeni(kartlari_degerlendir(kaydi_oku(klasor))))
            sorular = kaydi_oku(klasor)
            for s in sorular:
                if s.kart == "kupa onlusu":
                    s.gsr = None
            sonuclar = kartlari_degerlendir(sorular)
            self.assertIn("kupa onlusu: GSR", gecersiz_nedeni(sonuclar))
            self.assertIsNone(next(k for k in sonuclar if k.kart == "kupa onlusu").skor)
            olcum = (klasor / "olcumler.csv").read_text(encoding="utf-8").splitlines()
            (klasor / "olcumler.csv").write_text(
                "\n".join(olcum[:1] + [",".join(r.split(",")[:3] + ["140"] + r.split(",")[4:]) for r in olcum[1:]])
                + "\n", encoding="utf-8")
            self.assertIn("TEST GEÇERSİZ", rapor(klasor, "karo kızı"))
            satir = ozet(klasor, "karo kızı")
            self.assertEqual((satir["model_tahmini"], satir["model_sira"]), ("GEÇERSİZ", ""))

    def test_varsayilanlar_kararlarla_ayni(self):
        from degerlendirme import akis as K
        self.assertEqual(K.TUR_SAYISI, 5)
        self.assertEqual(K.kartlari_oku(K.VARSAYILAN_KARTLAR), ["maça 2", "kupa 5", "sinek 7", "karo 4", "kupa 9"])
        self.assertEqual((K.KALIBRASYON_SN, K.KART_SURESI_SN, K.ARALIK_SN, K.MOLA_SN, K.HAZIRLIK_SN, K.SAKINLESME_SN),
                         (60, 3, 20, 30, 3, 10))

    def test_okuyucu_windowsta_ctrl_break_ile_durur(self):
        from unittest import mock
        from degerlendirme import okuyucu_sureci as K
        surec = mock.Mock()
        surec.poll.return_value = None
        with mock.patch.object(K, "WINDOWS", True), mock.patch.object(K.signal, "CTRL_BREAK_EVENT", 1, create=True):
            K.okuyucuyu_durdur(surec)
        surec.send_signal.assert_called_once_with(1)
        surec = mock.Mock()
        surec.poll.return_value = None
        with mock.patch.object(K, "WINDOWS", False):
            K.okuyucuyu_durdur(surec)
        surec.send_signal.assert_called_once_with(K.signal.SIGINT)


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


class OnKontrolTesti(unittest.TestCase):
    def test_sorunsuz(self):
        self.assertEqual(on_kontrol([900.0] * 1500, 40, 30), [])

    def test_gsr_alt_sinira_yakin(self):
        self.assertIn("ayar vidası", on_kontrol([180.0] * 1500, 40, 30)[0])

    def test_elektrot_takili_degil(self):
        self.assertIn("parmakta değil", on_kontrol([2400.0] * 1500, 40, 30)[0])

    def test_atim_gelmiyor(self):
        self.assertIn("atım", on_kontrol([900.0] * 1500, 3, 30)[0])

    def test_olcum_yok(self):
        self.assertIn("ölçüm gelmiyor", on_kontrol([], 0, 30)[0])


def nefesli_atimlar(sure_sn: float, salinim_bpm: float, tohum: int = 2) -> list[float]:
    rastgele = random.Random(tohum)
    t, atimlar = 0.0, []
    while t < sure_sn:
        bpm = 80 + salinim_bpm / 2 * math.sin(2 * math.pi * t / 10)
        t += 60 / bpm + rastgele.gauss(0, 0.004)
        atimlar.append(t)
    return atimlar


class NefesTesti(unittest.TestCase):
    def test_nefesle_salinan_nabiz_yakalanir(self):
        fark, dongu = nefes_farki(nefesli_atimlar(60, 16), [(0, 60)])
        self.assertEqual(dongu, 6)
        self.assertGreater(fark, 12)
        self.assertEqual(nefes_karari(fark, 3.0)[0], "uygun")

    def test_yumusatilmis_nabiz_yakalanamaz(self):
        fark, _ = nefes_farki(nefesli_atimlar(60, 2), [(0, 60)])
        self.assertLess(fark, 5)
        self.assertEqual(nefes_karari(fark, fark)[0], "guvenilmez")

    def test_nefesle_ilgisiz_oynama_yakaliyor_sayilmaz(self):
        self.assertEqual(nefes_karari(12.0, 11.0)[0], "zayif")

    def test_atim_yoksa_olculemedi(self):
        self.assertEqual(nefes_karari(*[nefes_farki([], [(0, 60)])[0]] * 2)[0], "olculemedi")

    def test_rapor_dosyadan(self):
        from degerlendirme.nefes_testi import bolumleri_yaz, rapor as nefes_raporu
        with tempfile.TemporaryDirectory() as gecici:
            klasor = Path(gecici)
            t0 = 1800000000.0
            normal = [t for t in atimlar_uret(60, 0.75, 25)]
            yavas = [60 + t for t in nefesli_atimlar(60, 16)]
            son = [120 + t for t in atimlar_uret(60, 0.75, 25, tohum=3)]
            with open(klasor / "atimlar.csv", "w", newline="", encoding="utf-8") as f:
                yazici = csv.writer(f)
                yazici.writerow(["t", "seq", "esp_ms"])
                for i, t in enumerate(normal + yavas + son):
                    yazici.writerow([f"{t0 + t:.3f}", i, int(t * 1000)])
            bolumleri_yaz(klasor, [("normal1", t0, t0 + 60), ("yavas", t0 + 60, t0 + 120), ("normal2", t0 + 120, t0 + 180)])
            self.assertIn("KULAK KLİPSİ YAKALIYOR", nefes_raporu(klasor))


class EkranTesti(unittest.TestCase):
    def test_kart_gorunumu(self):
        from degerlendirme.kartlar import kart_gorunumu
        self.assertEqual(kart_gorunumu("sinek 2"), {"simge": "♣", "deger": "2", "kirmizi": False})
        self.assertEqual(kart_gorunumu("kupa onlusu"), {"simge": "♥", "deger": "10", "kirmizi": True})
        self.assertEqual(kart_gorunumu("karo kızı")["deger"], "Q")
        self.assertEqual(kart_gorunumu("maça ası")["deger"], "A")
        self.assertEqual(kart_gorunumu("sinek valesi")["deger"], "J")
        self.assertEqual(kart_gorunumu("kupa papazı")["deger"], "K")
        self.assertEqual(kart_gorunumu("joker"), {"yazi": "JOKER"})

    def test_kart_ani_ekranin_cizdigi_an(self):
        from degerlendirme.ekran import Ekran
        ekran = Ekran(kapi=0)
        taban = f"http://127.0.0.1:{ekran.kapi}"
        k = ekran.anahtar
        kayma, gecikme = 3.7, 0.15
        dur = threading.Event()

        def al(yol):
            return json.loads(urllib.request.urlopen(taban + yol, timeout=30).read())

        def gonder(yol, veri):
            istek = urllib.request.Request(taban + yol, json.dumps(veri).encode(), {"Content-Type": "application/json"})
            urllib.request.urlopen(istek, timeout=10).read()

        def sayfa():
            en = None
            for _ in range(5):
                a = time.time() + kayma
                t = al("/saat")["t"]
                b = time.time() + kayma
                if en is None or b - a < en[0]:
                    en = (b - a, t - (a + b) / 2)
            gonder(f"/baslat?k={k}", {"ekran": "test"})
            son = -1
            while not dur.is_set():
                komut = al(f"/komut?son={son}&ekran=test&k={k}")
                if komut["no"] > son:
                    son = komut["no"]
                    if komut["tur"] == "kart":
                        time.sleep(gecikme)
                        self.gercek = time.time()
                        gonder(f"/goruldu?k={k}", {"ekran": "test", "no": son, "t": self.gercek + kayma + en[1],
                                            "belirsizlik_ms": en[0] * 500})

        try:
            threading.Thread(target=sayfa, daemon=True).start()
            self.assertTrue(ekran.baglanti_bekle(5))
            gosterim = ekran.kart("sinek 2")
            self.assertIsNotNone(gosterim)
            self.assertAlmostEqual(gosterim.t, self.gercek, delta=0.06)
            self.assertAlmostEqual(gosterim.gecikme_ms, gecikme * 1000, delta=80)
            self.assertTrue(ekran.bagli_mi())
        finally:
            dur.set()
            ekran.yazi("bitti")
            ekran.kapat()

    def test_anahtarsiz_baglanilamaz_ve_ekrani_baskasi_alinca_uyarilir(self):
        from degerlendirme.ekran import Ekran
        uyarilar = []
        ekran = Ekran(kapi=0, bildir=uyarilar.append)
        taban = f"http://127.0.0.1:{ekran.kapi}"

        def gonder(yol, veri):
            istek = urllib.request.Request(taban + yol, json.dumps(veri).encode(), {"Content-Type": "application/json"})
            return urllib.request.urlopen(istek, timeout=5).status

        try:
            with self.assertRaises(urllib.error.HTTPError) as hata:
                gonder("/baslat?k=yanlis", {"ekran": "yabanci"})
            self.assertEqual(hata.exception.code, 403)
            self.assertFalse(ekran.baglanti_bekle(0.2))
            gonder(f"/baslat?k={ekran.anahtar}", {"ekran": "telefon"})
            gonder(f"/baslat?k={ekran.anahtar}", {"ekran": "bilgisayar"})
            self.assertEqual(len(uyarilar), 1)
            ekran.yazi("deneme")
            eski = json.loads(urllib.request.urlopen(f"{taban}/komut?son=-1&ekran=telefon&k={ekran.anahtar}", timeout=5).read())
            self.assertFalse(eski["etkin"])
        finally:
            ekran.kapat()

    def test_telefon_kopunca_birkac_saniyede_anlasilir_donunce_beklenir(self):
        from degerlendirme import ekran as ekran_modulu
        ekran = ekran_modulu.Ekran(kapi=0)
        taban = f"http://127.0.0.1:{ekran.kapi}"
        k = ekran.anahtar

        def gonder(yol, veri):
            istek = urllib.request.Request(taban + yol, json.dumps(veri).encode(), {"Content-Type": "application/json"})
            urllib.request.urlopen(istek, timeout=5).read()

        def yokla():
            urllib.request.urlopen(f"{taban}/komut?son=999&ekran=telefon&k={k}", timeout=10).read()

        try:
            gonder(f"/baslat?k={k}", {"ekran": "telefon"})
            self.assertTrue(ekran.baglanti_bekle(1))
            # Telefon gitti: bekleyen istek bitse de yeni istek gelmez
            yokla()
            time.sleep(ekran_modulu.BAGLI_SAYILMA_SN + 0.3)
            self.assertFalse(ekran.bagli_mi())
            # Daha önce bağlanmış olması yetmez: şu an bağlı değilse beklenir
            self.assertFalse(ekran.baglanti_bekle(0.3))
            threading.Thread(target=yokla, daemon=True).start()
            self.assertTrue(ekran.baglanti_bekle(3))
        finally:
            ekran.kapat()

    def test_baska_cihaz_uyarisi_ekran_kilidi_disinda_verilir(self):
        # Uyarıyı alan taraf (backend) kendi kilidini alıp ekranı sorgulayabilir; ekran kilidi
        # tutuluyorsa ikisi birbirini bekler ve test donar.
        from degerlendirme.ekran import Ekran
        sonuclar = []

        def bildir(_):
            t = threading.Thread(target=ekran.bagli_mi, daemon=True)
            t.start()
            t.join(1.0)
            sonuclar.append(not t.is_alive())

        ekran = Ekran(kapi=0, bildir=bildir)
        try:
            ekran._baslat("telefon")
            ekran._baslat("bilgisayar")
            self.assertEqual(sonuclar, [True])
        finally:
            ekran.kapat()

    def test_ekran_cevap_vermezse_soru_sayilmaz(self):
        from degerlendirme.ekran import Ekran
        ekran = Ekran(kapi=0)
        try:
            self.assertIsNone(ekran.kart("sinek 2", zaman_asimi=0.3))
            self.assertFalse(ekran.bagli_mi())
        finally:
            ekran.kapat()

    def test_her_tur_tamponla_baslar(self):
        from degerlendirme.kartlar import ekran_sirasi
        kartlar = KartTestiTesti.KARTLAR
        sira = ekran_sirasi(kartlar, random.Random(1), 3, None)
        self.assertEqual(len(sira), 18)
        for tur in (1, 2, 3):
            bu_tur = [(kod, tampon) for t, kod, tampon in sira if t == tur]
            self.assertTrue(bu_tur[0][1])
            self.assertNotIn(bu_tur[0][0], kartlar)
            self.assertEqual(sorted(k for k, tampon in bu_tur if not tampon), sorted(kartlar))

    def test_tampon_yazilisi_farkli_ayni_kart_olamaz(self):
        from degerlendirme.kartlar import ayni_kart_var_mi, rastgele_tampon
        kartlar = ["maça ası", "kupa papazı", "karo kızı", "sinek valesi", "kupa onlusu"]
        self.assertTrue(ayni_kart_var_mi("kupa papaz", kartlar))
        self.assertTrue(ayni_kart_var_mi("maça as", kartlar))
        self.assertFalse(ayni_kart_var_mi("kupa 9", kartlar))
        rastgele = random.Random(3)
        for _ in range(500):
            self.assertFalse(ayni_kart_var_mi(rastgele_tampon(kartlar, rastgele), kartlar))

    def test_kart_disi_seceneklerde_tampon_istenir(self):
        from degerlendirme.akis import main as kart_main
        with tempfile.TemporaryDirectory() as gecici:
            ortak = ["--adres", "socket://127.0.0.1:1", "--kayit-klasoru", gecici, "--ekran"]
            self.assertEqual(kart_main(ortak + ["--kartlar", "kırmızı,mavi,yeşil,sarı,beyaz"]), 1)
            self.assertEqual(kart_main(ortak + ["--kartlar", "kupa papazı,kupa papaz,karo 5,sinek 2,maça 10"]), 1)
            self.assertEqual(kart_main(ortak + ["--kartlar", "karo 5,sinek as,sinek 2,maça 10,kupa 3",
                                                "--tampon", "sinek ası"]), 1)

    def test_bozulan_sorular_iptal(self):
        from degerlendirme.kayit_dosyalari import bozulanlari_iptal_et
        kayitlar = [{"sira": i, "iptal": 0} for i in range(0, 6)]
        self.assertEqual(bozulanlari_iptal_et(kayitlar, "2, 5 99 x"), [2, 5])
        self.assertEqual([k["iptal"] for k in kayitlar], [0, 0, 1, 0, 0, 1])

    def test_kamera_karesi_yalniz_etkin_ekrandan_ve_istenince(self):
        from degerlendirme.ekran import Ekran
        gelen, istenir = [], [True]
        ekran = Ekran(kapi=0, kare=gelen.append, kamera_istenir=lambda: istenir[0])
        taban, k = f"http://127.0.0.1:{ekran.kapi}", ekran.anahtar

        def al(yol):
            return json.loads(urllib.request.urlopen(taban + yol, timeout=10).read())

        def gonder(yol, veri, tur="image/jpeg"):
            urllib.request.urlopen(urllib.request.Request(taban + yol, veri, {"Content-Type": tur}), timeout=10).read()

        try:
            self.assertEqual(al(f"/ayar?k={k}"), {"kamera": True})
            istenir[0] = False
            self.assertEqual(al(f"/ayar?k={k}"), {"kamera": False})
            gonder(f"/kare?k={k}&ekran=a", b"\xff\xd8bir")        # Başla'ya basılmadan: alınmaz
            gonder(f"/baslat?k={k}", json.dumps({"ekran": "a"}).encode(), "application/json")
            gonder(f"/kare?k={k}&ekran=a", b"\xff\xd8iki")
            gonder(f"/kare?k={k}&ekran=b", b"\xff\xd8uc")         # etkin olmayan cihaz: alınmaz
            self.assertEqual(gelen, [b"\xff\xd8iki"])
            # Kart yaklaşınca sayfaya "dur" denir; sonraki komutla kalkar
            def kare_cevabi():
                istek = urllib.request.Request(f"{taban}/kare?k={k}&ekran=a", b"\xff\xd8", {"Content-Type": "image/jpeg"})
                return json.loads(urllib.request.urlopen(istek, timeout=10).read())["dur"]
            self.assertFalse(kare_cevabi())
            ekran.kare_duraklat()
            self.assertTrue(kare_cevabi())
            ekran.arti()
            self.assertFalse(kare_cevabi())
            for yol, veri, kod in (("/kare?k=yanlis&ekran=a", b"x", 403), (f"/kare?k={k}&ekran=a", b"", 413)):
                with self.assertRaises(urllib.error.HTTPError) as h:
                    gonder(yol, veri)
                self.assertEqual(h.exception.code, kod)
        finally:
            ekran.kapat()
        # Kare alıcısı verilmeyen ekran (terminal aracı) kamera istemez
        ekran = Ekran(kapi=0)
        try:
            self.assertEqual(json.loads(urllib.request.urlopen(
                f"http://127.0.0.1:{ekran.kapi}/ayar?k={ekran.anahtar}", timeout=10).read()), {"kamera": False})
        finally:
            ekran.kapat()

    @unittest.skipUnless(__import__("importlib.util").util.find_spec("cryptography"), "cryptography kurulu değil")
    def test_sertifika_verilince_https(self):
        import importlib.util
        import ssl
        from degerlendirme.ekran import Ekran
        tanim = importlib.util.spec_from_file_location(
            "yerel_sertifika", Path(__file__).resolve().parents[2] / "goruntu_isleme" / "yerel_sertifika.py")
        modul = importlib.util.module_from_spec(tanim)
        tanim.loader.exec_module(modul)
        with tempfile.TemporaryDirectory() as klasor:
            modul.CERT_DIR = Path(klasor)
            ekran = Ekran(kapi=0, sertifika=modul.ensure_cert("127.0.0.1"))
            try:
                self.assertTrue(all(a.startswith("https://") for a in ekran.adresler()))
                baglam = ssl.create_default_context()
                baglam.check_hostname, baglam.verify_mode = False, ssl.CERT_NONE
                t = json.loads(urllib.request.urlopen(f"https://127.0.0.1:{ekran.kapi}/saat", context=baglam,
                                                      timeout=10).read())["t"]
                self.assertAlmostEqual(t, time.time(), delta=5)
            finally:
                ekran.kapat()


class ModelTesti(unittest.TestCase):
    def test_koddaki_sayilar_egitilen_modelden(self):
        """model/ yeniden çalıştırılıp model.json değişirse koddaki sayılar sessizce geride kalmasın."""
        from degerlendirme import kart_degerlendir as kd
        m = json.loads((Path(kd.__file__).parent / "model" / "model.json").read_text(encoding="utf-8"))
        koddaki = (kd.AGIRLIK_GSR, kd.AGIRLIK_NABIZ, kd.SUPHELI, kd.YALAN, kd.SUPHELI_YALNIZ_GSR, kd.YALAN_YALNIZ_GSR)
        adlar = ("w_gsr", "w_nabiz", "supheli", "yalan", "gsr_supheli", "gsr_yalan")
        self.assertEqual(koddaki, tuple(round(m[a], 2) for a in adlar))


class SonucTablosuTesti(unittest.TestCase):
    def test_ayni_kayit_guncellenir(self):
        from degerlendirme.kart_degerlendir import ozet, tabloya_yaz
        with tempfile.TemporaryDirectory() as gecici:
            kok = Path(gecici)
            klasor = kok / "2026-12-17_10-00-00"
            klasor.mkdir()
            KartTestiTesti().kart_testi_yaz(klasor, "karo kızı")
            (klasor / "kart_testi.json").write_text('{"mod": "ekran", "cevap": "sessiz"}', encoding="utf-8")
            satir = ozet(klasor, "karo kızı")
            self.assertEqual((satir["mod"], satir["cevap"], satir["model_sira"]), ("ekran", "sessiz", 1))
            tablo = kok / "kart_testi_sonuclari.csv"
            tabloya_yaz(tablo, satir)
            tabloya_yaz(tablo, satir)
            with open(tablo, encoding="utf-8", newline="") as f:
                self.assertEqual(len(list(csv.DictReader(f))), 1)



def tepkili_gsr(sure_sn: float, anlar: list[float], dusus_mv: float, taban: float = 800.0,
                tohum: int = 5) -> list[tuple[float, float]]:
    """50 Hz GSR: her anda 2 sn sonra düşmeye başlayan, ~3 sn'de dibe inip yavaşça dönen tepki."""
    rnd = random.Random(tohum)
    olcum = []
    for i in range(int(sure_sn * 50)):
        t = i / 50
        v = taban + rnd.gauss(0, 2)
        for an in anlar:
            g = t - an - 2.0
            if g > 0:
                v -= dusus_mv * (1 - math.exp(-g / 1.0)) * math.exp(-g / 12.0)
        olcum.append((t, v))
    return olcum


class GsrTepkiTesti(unittest.TestCase):
    ANLAR = [60.0, 90.0, 120.0]

    def test_derin_nefeste_dusen_gsr_tepki_verir(self):
        olcum = tepkili_gsr(150, self.ANLAR, 300)
        tepkiler = [gsr_tepkisi(olcum, an) for an in self.ANLAR]
        self.assertTrue(all(t.var for t in tepkiler))
        self.assertGreater(tepkiler[0].dusus_mv, 150)
        self.assertTrue(2.0 <= tepkiler[0].baslangic_sn <= 4.0)
        self.assertEqual(gsr_tepki_karari(tepkiler)[0], "uygun")

    def test_duz_gsr_tepki_vermez(self):
        olcum = tepkili_gsr(150, self.ANLAR, 0)
        tepkiler = [gsr_tepkisi(olcum, an) for an in self.ANLAR]
        self.assertFalse(any(t.var for t in tepkiler))
        self.assertEqual(gsr_tepki_karari(tepkiler)[0], "yok")

    def test_kucuk_dusus_tepki_sayilmaz(self):
        olcum = tepkili_gsr(150, self.ANLAR, 30)
        self.assertEqual(gsr_tepki_karari([gsr_tepkisi(olcum, an) for an in self.ANLAR])[0], "yok")

    def test_tek_denemede_tepki_zayif(self):
        olcum = tepkili_gsr(150, self.ANLAR[:1], 300)
        self.assertEqual(gsr_tepki_karari([gsr_tepkisi(olcum, an) for an in self.ANLAR])[0], "zayif")

    def test_elektrot_takili_degilse_olculemez(self):
        olcum = tepkili_gsr(150, self.ANLAR, 0, taban=2000)
        tepkiler = [gsr_tepkisi(olcum, an) for an in self.ANLAR]
        self.assertTrue(all(t is None for t in tepkiler))
        self.assertEqual(gsr_tepki_karari(tepkiler)[0], "olculemedi")

    def test_alt_sinira_dayanan_tepki_uyarilir(self):
        olcum = [(t, max(142.0, v)) for t, v in tepkili_gsr(150, self.ANLAR, 400, taban=400)]
        tepkiler = [gsr_tepkisi(olcum, an) for an in self.ANLAR]
        self.assertTrue(tepkiler[0].tabana_dayandi)
        self.assertIn("alt sınıra dayandı", gsr_tepki_karari(tepkiler)[1])

    def test_kendiliginden_tepki_sayilir(self):
        olcum = tepkili_gsr(60, [20.0, 40.0], 120)
        self.assertEqual(kendiliginden_tepki_sayisi(olcum, 0, 60), 2)
        self.assertEqual(kendiliginden_tepki_sayisi(tepkili_gsr(60, [], 0), 0, 60), 0)

    def test_rapor_dosyadan(self):
        from degerlendirme.gsr_tepki_testi import anlari_yaz, rapor as tepki_raporu
        with tempfile.TemporaryDirectory() as gecici:
            klasor = Path(gecici)
            t0 = 1800000000.0
            with open(klasor / "olcumler.csv", "w", newline="", encoding="utf-8") as f:
                yazici = csv.writer(f)
                yazici.writerow(["t", "seq", "esp_ms", "gsr_mv"])
                for i, (t, v) in enumerate(tepkili_gsr(150, self.ANLAR, 300)):
                    yazici.writerow([f"{t0 + t:.3f}", i, int(t * 1000), f"{v:.0f}"])
            anlari_yaz(klasor, [(i + 1, t0 + an) for i, an in enumerate(self.ANLAR)])
            metin = tepki_raporu(klasor)
            self.assertIn("SONUÇ: GSR TEPKİ VERİYOR", metin)
            self.assertIn("kendiliğinden tepki: 0 kez", metin)


if __name__ == "__main__":
    unittest.main()
