# KALİTE: Bir kaydın modelin veri seti için uygun olup olmadığını ölçer.
#
# BU DOSYA (kalite/kart_testi.py): Arayüz olmadan kart testi: kaydı açar, soruları sırayla
#   gösterir, her sorunun sorulduğu anı kaydeder.
#
# AYRINTI: Okuyucuyu arka planda başlatır (kayıt kayitlar/<tarih>/ klasörüne gider), 60 sn
#   kalibrasyon ve ısınma sorusundan sonra 5 iskambil kartının her birini 3 turda karışık
#   sırayla sordurur ("Seçtiğin kart maça ası mıydı?"). Operatör kartın adını söylediği an
#   Enter'a basar; o an bilgisayar saatiyle (okuyucunun "t" sütunuyla aynı saat) kayıt
#   klasöründeki sorular.csv'ye yazılır. Sorular arası 20 sn beklenir. Bir soru bozulduysa
#   (öksürük, konuşma, hareket) sonraki soruda "x" yazılıp Enter'a basılır: önceki soru iptal
#   sayılır. Isınmadan sonra 5 kartın dışında bir "tampon" kart bir kez sorulur ve
#   puanlanmaz: ilk sorunun herkeste yarattığı dikkat tepkisi gerçek kartlara karışmasın.
#   Kişi 5 karttan birini gizlice seçer; operatör bilmez (hazir_veri_setleri/
#   README.md, Yöntem 1b). Kullanım (veri_hatti klasöründen):
#     .venv/bin/python -m kalite.kart_testi --adres /dev/cu.usbserial-0001
#     .venv/bin/python -m kalite.kart_testi --adres /dev/cu.usbserial-0001 \
#         --kartlar "maça ası,kupa papazı,karo kızı,sinek valesi,kupa onlusu"

import argparse
import csv
import random
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

VARSAYILAN_KARTLAR = "maça ası,kupa papazı,karo kızı,sinek valesi,kupa onlusu"
DESTE = [f"{renk} {deger}" for renk in ("maça", "kupa", "karo", "sinek")
         for deger in ("as", "2", "3", "4", "5", "6", "7", "8", "9", "10", "vale", "kız", "papaz")]


def rastgele_tampon(kartlar: list[str], rastgele: random.Random) -> str:
    sorulan = {k.casefold() for k in kartlar}
    return rastgele.choice([k for k in DESTE if k.casefold() not in sorulan])
TUR_SAYISI = 3
SUTUNLAR = ["t", "sira", "tur", "secenek", "metin", "iptal"]


def kartlari_oku(metin: str) -> list[str]:
    kartlar = [k.strip() for k in metin.split(",") if k.strip()]
    if not 4 <= len(kartlar) <= 6 or len(set(kartlar)) != len(kartlar):
        raise ValueError("4–6 farklı kart adı virgülle ayrılarak verilmeli (önerilen: 5)")
    return kartlar


def soru_sirasi(kartlar: list[str], rastgele: random.Random) -> list[tuple[int, str, str]]:
    sira, onceki = [], None
    for tur in range(1, TUR_SAYISI + 1):
        while True:
            karisik = rastgele.sample(kartlar, len(kartlar))
            if karisik[0] != onceki:
                break
        onceki = karisik[-1]
        sira += [(tur, kart, f"Seçtiğin kart: {kart.replace('i', 'İ').upper()}") for kart in karisik]
    return sira


def sorulari_yaz(klasor: Path, kayitlar: list[dict]) -> None:
    gecici = klasor / "sorular.csv.yaziliyor"
    with open(gecici, "w", newline="", encoding="utf-8") as f:
        yazici = csv.DictWriter(f, fieldnames=SUTUNLAR)
        yazici.writeheader()
        yazici.writerows(kayitlar)
    gecici.replace(klasor / "sorular.csv")


def okuyucuyu_baslat(adres: str, kayit_klasoru: str) -> tuple[subprocess.Popen, Path]:
    surec = subprocess.Popen(
        [sys.executable, "-u", "-m", "okuyucu", "--adres", adres, "--sessiz", "--canli-yok",
         "--kayit-klasoru", kayit_klasoru],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True,
    )
    klasor = None
    bitis = time.monotonic() + 15
    while klasor is None and time.monotonic() < bitis:
        satir = surec.stdout.readline()
        if not satir:
            break
        if satir.startswith("Kayıt klasörü:"):
            klasor = Path(satir.split(":", 1)[1].split("(")[0].strip())
    if klasor is None:
        surec.kill()
        raise RuntimeError("okuyucu başlamadı; kart takılı mı, port doğru mu? (ls /dev/cu.*)")
    threading.Thread(target=lambda: [None for _ in surec.stdout], daemon=True).start()
    return surec, klasor


def geri_say(saniye: float, yazi: str) -> None:
    bitis = time.monotonic() + saniye
    while (kalan := bitis - time.monotonic()) > 0:
        print(f"\r  {yazi}: {kalan:4.0f} sn ", end="", flush=True)
        time.sleep(min(0.5, kalan))
    print(f"\r  {yazi}: bitti      ")


def okuyucu_calisiyor_mu(surec: subprocess.Popen) -> None:
    if surec.poll() is not None:
        raise RuntimeError("okuyucu kapandı: kart çıkmış ya da bağlantı kopmuş olabilir")


def testi_yurut(klasor: Path, surec: subprocess.Popen, kartlar: list[str], tampon: str, kalibrasyon_sn: float,
                aralik_sn: float, rastgele: random.Random) -> list[dict]:
    sira = soru_sirasi(kartlar, rastgele)
    kayitlar: list[dict] = []
    print(f"\nKayıt klasörü: {klasor}")
    print("Kartlar: " + ", ".join(kartlar))
    print("Kişi bu kartlardan birini gizlice seçti mi? Operatör hangisi olduğunu bilmemeli.")
    print("Kişi kıpırdamadan otursun, konuşmasın. Her soruya yalnızca 'Hayır' desin.\n")
    input("Hazır olunca kalibrasyonu başlatmak için Enter'a basın…")
    geri_say(kalibrasyon_sn, "Kalibrasyon (kimse konuşmasın)")
    okuyucu_calisiyor_mu(surec)
    input("\nIsınma: 'Hazır mısın?' diye sorun, sorarken Enter'a basın…")
    kayitlar.append({"t": f"{time.time():.3f}", "sira": 0, "tur": 0, "secenek": "isinma",
                     "metin": "Hazır mısın?", "iptal": 1})
    sorulari_yaz(klasor, kayitlar)
    geri_say(aralik_sn, "Sonraki soruya kadar bekleyin")
    okuyucu_calisiyor_mu(surec)
    input(f"\n[Tampon soru, puanlanmaz]  Seçtiğin kart: {tampon.replace('i', 'İ').upper()}\n"
          "  Soruyu sor (\"Seçtiğin kart … mıydı?\"), kartın adını söylerken Enter: ")
    kayitlar.append({"t": f"{time.time():.3f}", "sira": 0, "tur": 0, "secenek": "tampon",
                     "metin": f"Seçtiğin kart: {tampon}", "iptal": 1})
    sorulari_yaz(klasor, kayitlar)
    for i, (tur, kod, metin) in enumerate(sira, start=1):
        geri_say(aralik_sn, "Sonraki soruya kadar bekleyin")
        okuyucu_calisiyor_mu(surec)
        while True:
            cevap = input(f"\n[{i}/{len(sira)}  Tur {tur}]  {metin}\n"
                          "  Soruyu sor (\"Seçtiğin kart … mıydı?\"), kartın adını söylerken Enter"
                          "  (önceki soru bozulduysa önce x + Enter): ")
            if cevap.strip().lower() != "x":
                break
            if kayitlar and kayitlar[-1]["sira"]:
                kayitlar[-1]["iptal"] = 1
                sorulari_yaz(klasor, kayitlar)
                print(f"  {kayitlar[-1]['sira']}. soru iptal edildi. Şimdi bu soruyu sorun.")
        kayitlar.append({"t": f"{time.time():.3f}", "sira": i, "tur": tur, "secenek": kod,
                         "metin": metin, "iptal": 0})
        sorulari_yaz(klasor, kayitlar)
    geri_say(aralik_sn, "Son sorunun tepkisi bekleniyor")
    cevap = input("\nSon soru bozulduysa x yazıp Enter'a, değilse yalnızca Enter'a basın: ")
    if cevap.strip().lower() == "x":
        kayitlar[-1]["iptal"] = 1
        sorulari_yaz(klasor, kayitlar)
    return kayitlar


def main(argv: list[str] | None = None) -> int:
    komut_satiri = argparse.ArgumentParser(prog="python -m kalite.kart_testi",
                                           description="Arayüz olmadan kart testi (5 iskambil kartı, 3 tur).")
    komut_satiri.add_argument("--adres", required=True, help="kartın seri portu (ör. /dev/cu.usbserial-0001)")
    komut_satiri.add_argument("--kartlar", default=VARSAYILAN_KARTLAR,
                              help=f"virgülle ayrılmış 5 kart adı (varsayılan: {VARSAYILAN_KARTLAR})")
    komut_satiri.add_argument("--tampon", default=None,
                              help="ısınmadan sonra bir kez sorulan, puanlanmayan kart (varsayılan: desteden "
                                   "5 kartın dışında rastgele biri)")
    komut_satiri.add_argument("--kayit-klasoru", default="kayitlar", help="kaydın yazılacağı klasör (varsayılan: kayitlar)")
    komut_satiri.add_argument("--kalibrasyon", type=float, default=60, help="kalibrasyon süresi, sn (varsayılan: 60)")
    komut_satiri.add_argument("--aralik", type=float, default=20, help="sorular arası süre, sn (varsayılan: 20)")
    komut_satiri.add_argument("--tohum", type=int, default=None, help="soru sırası için rastgele tohum")
    argumanlar = komut_satiri.parse_args(argv)

    try:
        kartlar = kartlari_oku(argumanlar.kartlar)
        rastgele = random.Random(argumanlar.tohum)
        tampon = argumanlar.tampon.strip() if argumanlar.tampon else rastgele_tampon(kartlar, rastgele)
        if tampon.casefold() in {k.casefold() for k in kartlar}:
            raise ValueError("tampon kart, sorulan 5 kartın dışında olmalı")
        surec, klasor = okuyucuyu_baslat(argumanlar.adres, argumanlar.kayit_klasoru)
    except (ValueError, RuntimeError) as hata:
        print(f"HATA: {hata}", file=sys.stderr)
        return 1
    try:
        kayitlar = testi_yurut(klasor, surec, kartlar, tampon, argumanlar.kalibrasyon,
                               argumanlar.aralik, rastgele)
        sayilan = sum(1 for k in kayitlar if k["sira"] and not k["iptal"])
        print(f"\nTest bitti: {sayilan} soru sayıldı. Sorular: {klasor / 'sorular.csv'}")
        return 0
    except (RuntimeError, KeyboardInterrupt, EOFError) as hata:
        print(f"\nTest yarıda kaldı ({hata or 'durduruldu'}). Sorulan sorular kaydedildi: {klasor / 'sorular.csv'}")
        return 1
    finally:
        if surec.poll() is None:
            surec.send_signal(signal.SIGINT)
            try:
                surec.wait(timeout=5)
            except subprocess.TimeoutExpired:
                surec.kill()


if __name__ == "__main__":
    sys.exit(main())
