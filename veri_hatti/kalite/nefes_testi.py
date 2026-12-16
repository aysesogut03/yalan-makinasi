# KALİTE: Bir kaydın modelin veri seti için uygun olup olmadığını ölçer.
#
# BU DOSYA (kalite/nefes_testi.py): Kulak klipsi nabızdaki hızlı değişimi yakalıyor mu? Nefes
#   testiyle sınar.
#
# AYRINTI: Kart testinde nabız atımdan atıma çok az oynuyordu (19 ms). Bu, kişinin nabzının
#   yüksek olmasından da, klipsin atım zamanını yumuşatmasından da olabilir. Ayırmak için:
#   1 dk normal nefes, 1 dk yavaş nefes (5 sn al, 5 sn ver), 1 dk normal nefes. Yavaş nefeste
#   sağlıklı kalp her nefeste belirgin hızlanıp yavaşlar (genç yetişkinde en az ~13 BPM).
#   Klips bunu gösteriyorsa sorun kişiden, göstermiyorsa sensörden gelir. Yönerge terminalde
#   (ve --ekran verilirse kişinin önündeki ekranda) yazar. Bölüm zamanları kayıt klasöründeki
#   nefes.csv'ye yazılır. Kullanım (veri_hatti klasöründen):
#     .venv/bin/python -m kalite.nefes_testi --adres /dev/cu.usbserial-0001
#     .venv/bin/python -m kalite.nefes_testi --adres /dev/cu.usbserial-0001 --ekran
#     .venv/bin/python -m kalite.nefes_testi --degerlendir kayitlar/2026-12-17_10-00-00

import argparse
import csv
import signal
import subprocess
import sys
import time
from pathlib import Path

from .kart_testi import okuyucu_calisiyor_mu, okuyucuyu_baslat
from .olcutler import NEFES_PERIYOT_SN, ardisik_fark_sapmasi_ms, nefes_farki, nefes_karari, temiz_araliklar

KARAR_ADI = {"uygun": "YAKALIYOR", "zayif": "ZAYIF", "guvenilmez": "YAKALAYAMIYOR", "olculemedi": "ÖLÇÜLEMEDİ"}


def bolumleri_yaz(klasor: Path, bolumler: list[tuple[str, float, float]]) -> None:
    with open(klasor / "nefes.csv", "w", newline="", encoding="utf-8") as f:
        yazici = csv.writer(f)
        yazici.writerow(["asama", "t_bas", "t_bit"])
        for ad, bas, son in bolumler:
            yazici.writerow([ad, f"{bas:.3f}", f"{son:.3f}"])


def rapor(klasor: Path) -> str:
    with open(klasor / "nefes.csv", encoding="utf-8", newline="") as f:
        bolumler = [(r["asama"], float(r["t_bas"]), float(r["t_bit"])) for r in csv.DictReader(f)]
    with open(klasor / "atimlar.csv", encoding="utf-8", newline="") as f:
        atimlar = sorted(float(r["t"]) for r in csv.DictReader(f) if r.get("t"))
    # Her bölümün ilk 10 sn'si atlanır: kişi yeni nefes düzenine oturuyor.
    yavas = [(b + NEFES_PERIYOT_SN, s) for ad, b, s in bolumler if ad == "yavas"]
    normal = [(b + NEFES_PERIYOT_SN, s) for ad, b, s in bolumler if ad.startswith("normal")]
    yavas_bpm, yavas_n = nefes_farki(atimlar, yavas)
    normal_bpm, normal_n = nefes_farki(atimlar, normal)
    karar, aciklama = nefes_karari(yavas_bpm, normal_bpm)

    def sapma(bas, son):
        icinde = [t for t in atimlar if bas <= t <= son]
        return ardisik_fark_sapmasi_ms(temiz_araliklar(icinde))

    def sayi(v, b):
        return "—" if v is None else format(v, b)

    satirlar = [f"NEFES TESTİ: {klasor.name}", ""]
    for ad, bas, son in bolumler:
        icinde = [t for t in atimlar if bas <= t <= son]
        temiz = temiz_araliklar(icinde)
        bpm = 60 / (sum(d for _, d in temiz) / len(temiz)) if temiz else None
        satirlar.append(f"  {ad:<9} {son - bas:4.0f} sn  ortalama {sayi(bpm, '.0f')} BPM, "
                        f"atımdan atıma oynama {sayi(sapma(bas, son), '.0f')} ms")
    satirlar += [
        "",
        f"10 sn'lik her nefes döngüsünde en hızlı − en yavaş nabız (ortanca):",
        f"  yavaş nefes:  {sayi(yavas_bpm, '.1f')} BPM  ({yavas_n} döngü)",
        f"  normal nefes: {sayi(normal_bpm, '.1f')} BPM  ({normal_n} döngü, karşılaştırma için)",
        "  (sağlıklı genç yetişkinde yavaş nefeste en az ~13 BPM beklenir; ≥ 10 yakalıyor, 5–10 zayıf, < 5 yakalayamıyor)",
        "",
        f"SONUÇ: KULAK KLİPSİ {KARAR_ADI[karar]}",
        f"  → {aciklama}",
    ]
    return "\n".join(satirlar)


def geri_say_yonerge(saniye: float, yazi: str, surec: subprocess.Popen) -> None:
    bitis = time.monotonic() + saniye
    while (kalan := bitis - time.monotonic()) > 0:
        print(f"\r  {yazi}  {kalan:4.0f} sn ", end="", flush=True)
        time.sleep(min(0.25, kalan))
    print(f"\r  {yazi}  bitti      ")
    okuyucu_calisiyor_mu(surec)


def testi_yurut(klasor: Path, surec: subprocess.Popen, ekran, normal_sn: float, yavas_sn: float) -> None:
    def goster(baslik, alt=""):
        if ekran:
            ekran.yazi(baslik, alt)

    print(f"\nKayıt klasörü: {klasor}")
    if ekran:
        print(f"Kişinin önündeki ekranda açın: {ekran.adresler()[0]}  (telefonda: {ekran.adresler()[1]})")
        print("Ekranın bağlanması bekleniyor…", end="", flush=True)
        ekran.baglanti_bekle()
        print(" bağlandı.")
    goster("Nefes testi", "Önce 1 dakika normal nefes, sonra 1 dakika yönergeye göre yavaş nefes, "
                          "sonra yine normal nefes. Konuşma, kıpırdama.")
    print("Kişi rahat otursun, konuşmasın, kıpırdamasın. Kulak klipsi ve GSR takılı olsun.")
    input("Hazır olunca Enter'a basın…")
    bolumler = []
    bas = time.time()
    goster("Normal nefes al", "Rahat otur, kıpırdama.")
    geri_say_yonerge(normal_sn, "1/3 Normal nefes", surec)
    bolumler.append(("normal1", bas, time.time()))
    bolumleri_yaz(klasor, bolumler)

    bas = time.time()
    dongu = max(1, round(yavas_sn / NEFES_PERIYOT_SN))
    for i in range(dongu):
        for yon, ad in (("AL", "NEFES AL ▲"), ("VER", "NEFES VER ▼")):
            goster(ad, f"Burnundan yavaşça, 5 saniye boyunca. ({i + 1}/{dongu})")
            hedef = bas + i * NEFES_PERIYOT_SN + (0 if yon == "AL" else NEFES_PERIYOT_SN / 2) + NEFES_PERIYOT_SN / 2
            geri_say_yonerge(max(0.0, hedef - time.time()), f"2/3 Yavaş nefes {i + 1}/{dongu}: {ad:<12}", surec)
    bolumler.append(("yavas", bas, time.time()))
    bolumleri_yaz(klasor, bolumler)

    bas = time.time()
    goster("Normal nefes al", "Rahat otur, kıpırdama. Son bölüm.")
    geri_say_yonerge(normal_sn, "3/3 Normal nefes", surec)
    bolumler.append(("normal2", bas, time.time()))
    bolumleri_yaz(klasor, bolumler)
    goster("Test bitti. Teşekkürler!")


def main(argv: list[str] | None = None) -> int:
    komut_satiri = argparse.ArgumentParser(prog="python -m kalite.nefes_testi",
                                           description="Kulak klipsinin nabız değişimini yakalayıp yakalamadığını nefes testiyle sınar.")
    komut_satiri.add_argument("--adres", help="kartın seri portu (ör. /dev/cu.usbserial-0001)")
    komut_satiri.add_argument("--degerlendir", metavar="KLASOR", help="kayıt almadan, önceki bir nefes testini değerlendir")
    komut_satiri.add_argument("--ekran", action="store_true", help="yönergeyi kişinin önündeki ekranda da göster")
    komut_satiri.add_argument("--kapi", type=int, default=None, help="ekran sunucusunun kapısı (varsayılan: 8770)")
    komut_satiri.add_argument("--kayit-klasoru", default="kayitlar", help="kaydın yazılacağı klasör (varsayılan: kayitlar)")
    komut_satiri.add_argument("--normal", type=float, default=60, help="normal nefes bölümleri, sn (varsayılan: 60)")
    komut_satiri.add_argument("--yavas", type=float, default=60, help="yavaş nefes bölümü, sn (varsayılan: 60)")
    argumanlar = komut_satiri.parse_args(argv)

    if argumanlar.degerlendir:
        klasor = Path(argumanlar.degerlendir)
        if not (klasor / "nefes.csv").exists():
            print(f"{klasor} içinde nefes.csv yok; bu bir nefes testi kaydı değil.", file=sys.stderr)
            return 1
        print(rapor(klasor))
        return 0
    if not argumanlar.adres:
        komut_satiri.error("--adres ya da --degerlendir gerekli")

    ekran = None
    try:
        if argumanlar.ekran:
            from .ekran import VARSAYILAN_KAPI, Ekran
            ekran = Ekran(argumanlar.kapi or VARSAYILAN_KAPI)
        surec, klasor = okuyucuyu_baslat(argumanlar.adres, argumanlar.kayit_klasoru)
    except (OSError, RuntimeError) as hata:
        print(f"HATA: {hata}", file=sys.stderr)
        if ekran:
            ekran.kapat()
        return 1
    try:
        testi_yurut(klasor, surec, ekran, argumanlar.normal, argumanlar.yavas)
    except (RuntimeError, KeyboardInterrupt, EOFError) as hata:
        print(f"\nTest yarıda kaldı ({hata or 'durduruldu'}).")
        return 1
    finally:
        if ekran:
            time.sleep(0.5)
            ekran.kapat()
        if surec.poll() is None:
            surec.send_signal(signal.SIGINT)
            try:
                surec.wait(timeout=5)
            except subprocess.TimeoutExpired:
                surec.kill()
    print()
    print(rapor(klasor))
    return 0


if __name__ == "__main__":
    sys.exit(main())
