# KALİTE: Bir kaydın modelin veri seti için uygun olup olmadığını ölçer.
#
# BU DOSYA (kalite/gsr_tepki_testi.py): GSR bu kişide tepki veriyor mu? Derin nefes testiyle sınar.
#
# AYRINTI: GSR'ın gürültüsü ve seviyesi iyi olsa da bazı kişilerde terleme tepkisi hiç olmaz
#   (veri setlerinde %10–50) ya da elektrot teması zayıf olur. Ayırmak için: 1 dk sakin oturma,
#   sonra 30 sn arayla 3 kez "derin nefes al, 3 sn tut, bırak", son denemeden sonra 30 sn bekleme.
#   Derin nefes ter bezlerini uyarır; Grove'un değeri 2–4 sn içinde düşmeye başlar. Her denemede
#   önceki 3 sn ile sonraki 15 sn'deki en düşük değer karşılaştırılır; en az 50 mV ve %5 düşüş
#   tepki sayılır. 3 denemenin en az 2'sinde tepki varsa GSR kart testinde kullanılabilir.
#   Dinlenmedeki kendiliğinden tepkiler de sayılır (kart testinde gürültü yaratırlar). Yönerge
#   terminalde (ve --ekran verilirse kişinin önündeki ekranda) yazar; Enter'a operatör basar,
#   kişi hiçbir tuşa dokunmaz. Deneme anları kayıt klasöründeki gsr_tepki.csv'ye yazılır.
#   Kullanım (veri_hatti klasöründen):
#     .venv/bin/python -m kalite.gsr_tepki_testi --adres /dev/cu.usbserial-0001
#     .venv/bin/python -m kalite.gsr_tepki_testi --adres /dev/cu.usbserial-0001 --ekran
#     .venv/bin/python -m kalite.gsr_tepki_testi --degerlendir kayitlar/2026-12-18_12-50-25

import argparse
import csv
import signal
import subprocess
import sys
import time
from pathlib import Path

from .kart_testi import okuyucu_calisiyor_mu, okuyucuyu_baslat
from .nefes_testi import geri_say_yonerge
from .olcutler import gsr_tepki_karari, gsr_tepkisi, kendiliginden_tepki_sayisi

KARAR_ADI = {"uygun": "TEPKİ VERİYOR", "zayif": "ZAYIF", "yok": "TEPKİ VERMİYOR", "olculemedi": "ÖLÇÜLEMEDİ"}
DINLENME_SN, ARA_SN, DENEME_SAYISI = 60.0, 30.0, 3
DINLENME_ATLA_SN = 10.0


def anlari_yaz(klasor: Path, anlar: list[tuple[int, float]]) -> None:
    with open(klasor / "gsr_tepki.csv", "w", newline="", encoding="utf-8") as f:
        yazici = csv.writer(f)
        yazici.writerow(["deneme", "t"])
        for no, t in anlar:
            yazici.writerow([no, f"{t:.3f}"])


def rapor(klasor: Path) -> str:
    with open(klasor / "gsr_tepki.csv", encoding="utf-8", newline="") as f:
        anlar = [(int(r["deneme"]), float(r["t"])) for r in csv.DictReader(f)]
    with open(klasor / "olcumler.csv", encoding="utf-8", newline="") as f:
        olcumler = [(float(r["t"]), float(r["gsr_mv"])) for r in csv.DictReader(f) if r.get("gsr_mv")]
    tepkiler = [gsr_tepkisi(olcumler, t) for _, t in anlar]
    karar, aciklama = gsr_tepki_karari(tepkiler)

    satirlar = [f"GSR TEPKİ TESTİ: {klasor.name}", "",
                "Her derin nefeste: önceki 3 sn → sonraki 15 sn'deki en düşük değer"]
    for (no, _), tepki in zip(anlar, tepkiler):
        if tepki is None:
            satirlar.append(f"  {no}. deneme: ölçülemedi (veri eksik ya da elektrot takılı değil)")
            continue
        bas = "—" if tepki.baslangic_sn is None else f"{tepki.baslangic_sn:.1f}. sn"
        satirlar.append(f"  {no}. deneme: {tepki.onceki_mv:.0f} → {tepki.en_dusuk_mv:.0f} mV, "
                        f"düşüş {tepki.dusus_mv:.0f} mV (%{100 * tepki.dusus_orani:.0f}), başlangıç {bas}, "
                        f"en düşük {tepki.en_dusuk_sn:.1f}. sn  {'TEPKİ' if tepki.var else 'tepki yok'}")
    satirlar.append("  (tepki: en az 50 mV ve %5 düşüş; 3 denemenin en az 2'sinde olmalı)")
    if anlar and olcumler:
        ilk = anlar[0][1]
        dinlenme_bas = max(olcumler[0][0], ilk - DINLENME_SN) + DINLENME_ATLA_SN
        if ilk - dinlenme_bas >= 20:
            sayi = kendiliginden_tepki_sayisi(olcumler, dinlenme_bas, ilk)
            satirlar += ["", f"Dinlenmede kendiliğinden tepki: {sayi} kez ({ilk - dinlenme_bas:.0f} sn içinde)",
                         "  (dakikada 1–2 normal; fazlası kart testinde gürültü yaratır: kişi kıpırdamasın, "
                         "normal nefes alsın)"]
    satirlar += ["", f"SONUÇ: GSR {KARAR_ADI[karar]}", f"  → {aciklama}"]
    return "\n".join(satirlar)


def testi_yurut(klasor: Path, surec: subprocess.Popen, ekran) -> None:
    def goster(baslik, alt=""):
        if ekran:
            ekran.yazi(baslik, alt)

    print(f"\nKayıt klasörü: {klasor}")
    if ekran:
        print(f"Kişinin önündeki ekranda açın: {ekran.adresler()[0]}  (telefonda: {ekran.adresler()[1]})")
        print("Ekranın bağlanması bekleniyor…", end="", flush=True)
        ekran.baglanti_bekle()
        print(" bağlandı.")
    goster("GSR tepki testi", "Önce 1 dakika sakin otur. Sonra ekranda yazınca derin nefes al, "
                              "3 saniye tut, bırak. Elini oynatma.")
    print("Kişi rahat otursun, sensörlü eli masada, kıpırdamasın. Enter'a operatör bassın.")
    input("Hazır olunca Enter'a basın…")
    goster("Sakin otur", "Normal nefes al, elini oynatma.")
    geri_say_yonerge(DINLENME_SN, "Dinlenme", surec)
    anlar = []
    for no in range(1, DENEME_SAYISI + 1):
        anlar.append((no, time.time()))
        anlari_yaz(klasor, anlar)
        goster("DERİN NEFES AL", "3 saniye tut, sonra bırak. Elini oynatma.")
        print(f"\a\n  >>> {no}. ŞİMDİ: DERİN NEFES AL, 3 SN TUT, BIRAK <<<")
        time.sleep(5)
        goster("Normal nefes al", "Rahat otur, kıpırdama.")
        geri_say_yonerge(ARA_SN - 5, f"{no}/{DENEME_SAYISI} Normal nefes, bekle", surec)
    goster("Test bitti. Teşekkürler!")


def main(argv: list[str] | None = None) -> int:
    komut_satiri = argparse.ArgumentParser(prog="python -m kalite.gsr_tepki_testi",
                                           description="GSR'ın bu kişide tepki verip vermediğini derin nefes testiyle sınar.")
    komut_satiri.add_argument("--adres", help="kartın seri portu (ör. /dev/cu.usbserial-0001)")
    komut_satiri.add_argument("--degerlendir", metavar="KLASOR", help="kayıt almadan, önceki bir GSR tepki testini değerlendir")
    komut_satiri.add_argument("--ekran", action="store_true", help="yönergeyi kişinin önündeki ekranda da göster")
    komut_satiri.add_argument("--kapi", type=int, default=None, help="ekran sunucusunun kapısı (varsayılan: 8770)")
    komut_satiri.add_argument("--kayit-klasoru", default="kayitlar", help="kaydın yazılacağı klasör (varsayılan: kayitlar)")
    argumanlar = komut_satiri.parse_args(argv)

    if argumanlar.degerlendir:
        klasor = Path(argumanlar.degerlendir)
        if not (klasor / "gsr_tepki.csv").exists():
            print(f"{klasor} içinde gsr_tepki.csv yok; bu bir GSR tepki testi kaydı değil.", file=sys.stderr)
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
        testi_yurut(klasor, surec, ekran)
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
