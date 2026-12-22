# KART TESTİ: Gizli kartı bulan testin çekirdeği ve sensörleri test öncesi sınayan araçlar.
#
# BU DOSYA (kart_testi/akis.py): Arayüz olmadan kart testi: kaydı açar, soruları sırayla
#   gösterir, her sorunun sorulduğu anı kaydeder.
#
# AYRINTI: Okuyucuyu arka planda başlatır (kayıt kayitlar/<tarih>/ klasörüne gider), 60 sn
#   kalibrasyondan sonra 5 iskambil kartının her birini turlar halinde karışık sırayla sorar
#   (--tur, varsayılan 5). Varsayılanlar README.md, 7. bölüm'deki kararlardır:
#   5 sayı kartı, 5 tur, 3 sn kart, 20 sn aralık, 30 sn mola, sessiz cevap. Soru
#   anları kayıt klasöründeki sorular.csv'ye, testin ayarları kart_testi.json'a yazılır. Kişi
#   5 karttan birini gizlice seçer; operatör bilmez (hazir_veri_setleri/README.md, Yöntem 1b).
#   Kalibrasyonun sonunda son 30 sn'ye bakılır: GSR yoksa, alt sınıra yakınsa ya da atım
#   gelmiyorsa test durur; sensör düzeltilip test yeniden başlatılır. İki yol var:
#   Ekran modu (--ekran, veri setlerindeki deneylere benzer): kartlar kişinin önündeki ekranda
#     (bilgisayar ya da aynı Wi-Fi'deki telefon; kart_testi/ekran.py) 3 sn görünür, sorular arası
#     20 sn. Her turun başında 5 kartın dışında bir "tampon" kart gösterilir ve puanlanmaz:
#     duraklamadan sonraki ilk uyarıya herkes, yalan söylemese de, büyük tepki verir.
#     Turlar arasında mola verilir; moladan sonra (ve testin başında) ekranda 3 sn "+" görünür, sonra
#     tampon kart gelir. Soru anını ekran kendisi bildirir; kimse tuşa basmaz.
#     Kişi varsayılan olarak içinden "hayır" der (konuşmak nabzı kendi başına oynatır).
#   Operatör modu: operatör soruyu sesli sorar, kartın adını söylediği an Enter'a basar; bir
#     soru bozulduysa sonraki soruda "x" + Enter ile önceki iptal edilir. Kullanım (proje kökünden):
#     veri_hatti/.venv/bin/python -m kart_testi.akis --adres /dev/cu.usbserial-0001 --ekran
#     veri_hatti\.venv\Scripts\python -m kart_testi.akis --adres COM3 --ekran          (Windows)
#     veri_hatti/.venv/bin/python -m kart_testi.akis --adres /dev/cu.usbserial-0001 --ekran \
#         --kartlar "maça 3,kupa 6,sinek 8,karo 5,kupa 10"
#   Test bitince okuyucu macOS/Linux'ta SIGINT ile, Windows'ta CTRL_BREAK ile durdurulur
#   (Windows SIGINT göndermeyi desteklemez); okuyucu bunu Ctrl+C gibi karşılar ve kaydı kapatır.

import argparse
import csv
import json
import os
import statistics as st
import random
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import KAYITLAR, VERI_HATTI
from .olcutler import on_kontrol

VARSAYILAN_KARTLAR = "maça 2,kupa 5,sinek 7,karo 4,kupa 9"
DESTE = [f"{renk} {deger}" for renk in ("maça", "kupa", "karo", "sinek")
         for deger in ("as", "2", "3", "4", "5", "6", "7", "8", "9", "10", "vale", "kız", "papaz")]


def _gorunum(ad: str) -> tuple:
    from .ekran import kart_gorunumu
    return tuple(sorted(kart_gorunumu(ad).items()))


def oyun_karti_mi(ad: str) -> bool:
    from .ekran import kart_gorunumu
    return "yazi" not in kart_gorunumu(ad)


def ayni_kart_var_mi(ad: str, kartlar: list[str]) -> bool:
    """Yazılışı farklı olsa da ekranda aynı görünen kart ("kupa papazı" = "kupa papaz" = K♥)."""
    return _gorunum(ad) in {_gorunum(k) for k in kartlar}


def rastgele_tampon(kartlar: list[str], rastgele: random.Random) -> str:
    return rastgele.choice([k for k in DESTE if not ayni_kart_var_mi(k, kartlar)])


TUR_SAYISI = 5
WINDOWS = os.name == "nt"
SUTUNLAR = ["t", "sira", "tur", "secenek", "metin", "iptal", "gecikme_ms", "belirsizlik_ms"]
ON_KONTROL_SN = 30
HAZIRLIK_SN = 3


def kartlari_oku(metin: str) -> list[str]:
    kartlar = [k.strip() for k in metin.split(",") if k.strip()]
    if not 4 <= len(kartlar) <= 6 or len(set(kartlar)) != len(kartlar):
        raise ValueError("4–6 farklı kart adı virgülle ayrılarak verilmeli (önerilen: 5)")
    return kartlar


def soru_sirasi(kartlar: list[str], rastgele: random.Random,
                tur_sayisi: int = TUR_SAYISI) -> list[tuple[int, str, str]]:
    sira, onceki = [], None
    for tur in range(1, tur_sayisi + 1):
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
        yazici = csv.DictWriter(f, fieldnames=SUTUNLAR, restval="")
        yazici.writeheader()
        yazici.writerows(kayitlar)
    gecici.replace(klasor / "sorular.csv")


def ayarlari_yaz(klasor: Path, ayarlar: dict) -> None:
    gecici = klasor / "kart_testi.json.yaziliyor"
    gecici.write_text(json.dumps(ayarlar, ensure_ascii=False, indent=2), encoding="utf-8")
    gecici.replace(klasor / "kart_testi.json")


def son_saniyeler(klasor: Path, sure_sn: float) -> tuple[list[float], int, float]:
    def oku(ad, alan):
        try:
            with open(klasor / ad, encoding="utf-8", newline="") as f:
                return [(float(r["t"]), r.get(alan)) for r in csv.DictReader(f) if r.get("t")]
        except (OSError, ValueError):
            return []

    olcum = oku("olcumler.csv", "gsr_mv")
    if not olcum:
        return [], 0, sure_sn
    son = olcum[-1][0]
    sure_sn = min(sure_sn, son - olcum[0][0])
    gsr = [float(g) for t, g in olcum if t >= son - sure_sn and g not in (None, "")]
    atim = sum(1 for t, _ in oku("atimlar.csv", "t") if t >= son - sure_sn)
    return gsr, atim, sure_sn


def sensorleri_kontrol_et(klasor: Path) -> dict:
    gsr, atim, sure = son_saniyeler(klasor, ON_KONTROL_SN)
    sorunlar = on_kontrol(gsr, atim, sure)
    sonuc = {"gsr_ortanca_mv": round(st.median(gsr)) if gsr else None, "atim_sayisi": atim,
             "sure_sn": round(sure, 1), "sorunlar": sorunlar}
    if not sorunlar:
        print(f"  Sensör kontrolü: GSR {sonuc['gsr_ortanca_mv']} mV, son {sure:.0f} sn'de {atim} atım. Sorun yok.")
        return sonuc
    print("\n  SENSÖR SORUNU:")
    for sorun in sorunlar:
        print(f"   - {sorun}")
    print("  Sensörü düzeltin ve testi yeniden başlatın.")
    raise RuntimeError("sensör sorunu yüzünden test durduruldu")


def okuyucuyu_baslat(adres: str, kayit_klasoru: str) -> tuple[subprocess.Popen, Path]:
    surec = subprocess.Popen(
        [sys.executable, "-u", "-m", "okuyucu", "--adres", adres, "--sessiz", "--canli-yok",
         "--kayit-klasoru", str(Path(kayit_klasoru).resolve())],
        cwd=VERI_HATTI,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        **({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}),
    )
    klasor = None
    bitis = time.monotonic() + 15
    while klasor is None and time.monotonic() < bitis:
        satir = surec.stdout.readline()
        if not satir:
            break
        if satir.startswith("Kayıt klasörü:"):
            klasor = Path(satir.split(":", 1)[1].rsplit("(", 1)[0].strip())
    if klasor is None:
        surec.kill()
        raise RuntimeError("okuyucu başlamadı; kart takılı mı, port doğru mu? (ls /dev/cu.*)")
    threading.Thread(target=lambda: [None for _ in surec.stdout], daemon=True).start()
    return surec, klasor


def okuyucuyu_durdur(surec: subprocess.Popen) -> None:
    if surec.poll() is not None:
        return
    surec.send_signal(signal.CTRL_BREAK_EVENT if WINDOWS else signal.SIGINT)
    try:
        surec.wait(timeout=5)
    except subprocess.TimeoutExpired:
        surec.kill()


def geri_say(saniye: float, yazi: str) -> None:
    bitis = time.monotonic() + saniye
    while (kalan := bitis - time.monotonic()) > 0:
        print(f"\r  {yazi}: {kalan:4.0f} sn ", end="", flush=True)
        time.sleep(min(0.5, kalan))
    print(f"\r  {yazi}: bitti      ")


def okuyucu_calisiyor_mu(surec: subprocess.Popen) -> None:
    if surec.poll() is not None:
        raise RuntimeError("okuyucu kapandı: kart çıkmış ya da bağlantı kopmuş olabilir")


def bekle(saniye: float, yazi: str, surec: subprocess.Popen | None = None) -> None:
    geri_say(saniye, yazi)
    if surec is not None:
        okuyucu_calisiyor_mu(surec)


def testi_yurut(klasor: Path, surec: subprocess.Popen, kartlar: list[str], tampon: str, kalibrasyon_sn: float,
                aralik_sn: float, rastgele: random.Random, tur_sayisi: int = TUR_SAYISI,
                ayarlar: dict | None = None) -> list[dict]:
    sira = soru_sirasi(kartlar, rastgele, tur_sayisi)
    kayitlar: list[dict] = []
    print(f"\nKayıt klasörü: {klasor}")
    print("Kartlar: " + ", ".join(kartlar))
    print("Kişi bu kartlardan birini gizlice seçti mi? Operatör hangisi olduğunu bilmemeli.")
    print("Kişi kıpırdamadan otursun, konuşmasın. Her soruya yalnızca 'Hayır' desin.\n")
    input("Hazır olunca kalibrasyonu başlatmak için Enter'a basın…")
    bekle(kalibrasyon_sn, "Kalibrasyon (kimse konuşmasın)", surec)
    if ayarlar is not None:
        ayarlar["on_kontrol"] = sensorleri_kontrol_et(klasor)
        ayarlari_yaz(klasor, ayarlar)
    input("\nIsınma: 'Hazır mısın?' diye sorun, sorarken Enter'a basın…")
    kayitlar.append({"t": f"{time.time():.3f}", "sira": 0, "tur": 0, "secenek": "isinma",
                     "metin": "Hazır mısın?", "iptal": 1})
    sorulari_yaz(klasor, kayitlar)
    bekle(aralik_sn, "Sonraki soruya kadar bekleyin", surec)
    input(f"\n[Tampon soru, puanlanmaz]  Seçtiğin kart: {tampon.replace('i', 'İ').upper()}\n"
          "  Soruyu sor (\"Seçtiğin kart … mıydı?\"), kartın adını söylerken Enter: ")
    kayitlar.append({"t": f"{time.time():.3f}", "sira": 0, "tur": 0, "secenek": "tampon",
                     "metin": f"Seçtiğin kart: {tampon}", "iptal": 1})
    sorulari_yaz(klasor, kayitlar)
    for i, (tur, kod, metin) in enumerate(sira, start=1):
        bekle(aralik_sn, "Sonraki soruya kadar bekleyin", surec)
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


YONERGE = {
    "sessiz": "Her kartta içinden \"hayır\" de. Sesli bir şey söyleme, tuşa basma.",
    "sesli": "Her kartta sesli ve sakin bir şekilde \"hayır\" de.",
}


def ekran_sirasi(kartlar: list[str], rastgele: random.Random, tur_sayisi: int,
                 tampon: str | None) -> list[tuple[int, str, bool]]:
    sira = []
    for tur, kod, _ in soru_sirasi(kartlar, rastgele, tur_sayisi):
        if not sira or sira[-1][0] != tur:
            sira.append((tur, tampon or rastgele_tampon(kartlar, rastgele), True))
        sira.append((tur, kod, False))
    return sira


def bozulanlari_iptal_et(kayitlar: list[dict], metin: str) -> list[int]:
    numaralar = {int(n) for n in metin.replace(",", " ").split() if n.isdigit()}
    for k in kayitlar:
        if k["sira"] in numaralar:
            k["iptal"] = 1
    return sorted(n for n in numaralar if any(k["sira"] == n for k in kayitlar))


def ekran_testi_yurut(klasor: Path, surec: subprocess.Popen, ekran, kartlar: list[str], tampon: str | None,
                      kalibrasyon_sn: float, aralik_sn: float, mola_sn: float, kart_sn: float, cevap: str,
                      rastgele: random.Random, tur_sayisi: int, ayarlar: dict) -> list[dict]:
    sira = ekran_sirasi(kartlar, rastgele, tur_sayisi, tampon)
    sayilan = sum(1 for *_, t in sira if not t)
    kayitlar: list[dict] = []
    print(f"\nKayıt klasörü: {klasor}")
    print("Kartlar: " + ", ".join(kartlar))
    print("\nKişinin önündeki ekranda şu adresi açın ve Başla'ya dokunun:")
    print(f"  bu bilgisayarda:          {ekran.adresler()[0]}")
    print(f"  aynı Wi-Fi'deki telefonda: {ekran.adresler()[1]}")
    print("  (Mac 'gelen bağlantılara izin ver' diye sorarsa izin verin.)")
    ekran.yazi("Bağlandı", "Operatör testi başlatınca yönerge gelecek.")
    print("\nEkranın bağlanması bekleniyor…", end="", flush=True)
    ekran.baglanti_bekle()
    print(" bağlandı.")
    ekran.yazi("Elindeki 5 karttan birini seç. Kimseye gösterme, söyleme.",
               "Sonra kartlar ekranda birer birer görünecek. " + YONERGE[cevap]
               + " Rahat otur, kıpırdama, ekrana bak.")
    print("\nKişi yönergeyi okusun ve 5 karttan birini gizlice seçsin. Operatör kartı bilmemeli.")
    input("Kişi hazır olunca kalibrasyonu başlatmak için Enter'a basın…")
    ekran.arti("Sakin otur, ekrana bak. Birazdan başlıyor.")
    bekle(kalibrasyon_sn, "Kalibrasyon", surec)
    ayarlar["on_kontrol"] = sensorleri_kontrol_et(klasor)
    ayarlari_yaz(klasor, ayarlar)
    ekran.arti()
    print(f"\nTest başladı: {tur_sayisi} tur, her turda 1 tampon + {len(kartlar)} kart; "
          f"kartlar {kart_sn:g} sn görünür, aralar {aralik_sn:g} sn.")
    print("Kişi öksürür, konuşur ya da kıpırdarsa o sorunun numarasını not alın; sonunda sorulacak.\n")
    i, onceki_tur, sonraki = 0, 1, time.monotonic() + HAZIRLIK_SN
    for tur, kod, tampon_mu in sira:
        if tur != onceki_tur:
            bekle(max(0.0, sonraki - time.monotonic()), "Son kartın tepkisi bekleniyor", surec)
            ekran.yazi(f"Mola: {tur_sayisi - onceki_tur} tur kaldı",
                       f"{onceki_tur} / {tur_sayisi} tur bitti. Rahatla, ama elektrotlara ve klipse dokunma. "
                       "Birazdan devam ediyor.")
            bekle(mola_sn, f"Mola (tur {onceki_tur} bitti)", surec)
            ekran.arti()
            onceki_tur, sonraki = tur, time.monotonic() + HAZIRLIK_SN
        bekle(max(0.0, sonraki - time.monotonic()), "Sonraki karta kadar", surec)
        while True:
            if not ekran.bagli_mi():
                print("\n  EKRAN BAĞLANTISI KOPTU: sayfayı yenileyip Başla'ya dokunun. Bekleniyor…")
                ekran.baglanti_bekle()
                ekran.arti()
                bekle(10, "Bağlantı geldi, sakinleşme", surec)
            gonderim, sonraki = time.time(), time.monotonic() + aralik_sn
            gosterim = ekran.kart(kod, sure_ms=int(kart_sn * 1000))
            # Telefon kart sırasında koptuysa kart kaybolmaz: geri gelince aynı kart yeniden gösterilir
            if gosterim is not None or ekran.bagli_mi():
                break
            print(f"  {kod} gösterilemedi (ekran koptu); telefon dönünce yeniden gösterilecek.")
        sira_no = 0 if tampon_mu else (i := i + 1)
        etiket = "tampon, puanlanmaz" if tampon_mu else f"{i}/{sayilan}"
        satir = {"t": f"{(gosterim.t if gosterim else gonderim):.3f}", "sira": sira_no, "tur": tur,
                 "secenek": "tampon" if tampon_mu else kod, "metin": f"Ekranda: {kod}",
                 "iptal": 1 if tampon_mu or gosterim is None else 0}
        if gosterim:
            satir["gecikme_ms"] = f"{gosterim.gecikme_ms:.0f}"
            satir["belirsizlik_ms"] = f"{gosterim.belirsizlik_ms:.0f}"
            print(f"  [Tur {tur}  {etiket}]  {kod}  (ekrana geliş {gosterim.gecikme_ms:.0f} ms, "
                  f"saat hatası ≤ {gosterim.belirsizlik_ms:.0f} ms)")
        else:
            print(f"  [Tur {tur}  {etiket}]  {kod}  UYARI: ekran kartı gösterdiğini bildirmedi; soru sayılmayacak")
        kayitlar.append(satir)
        sorulari_yaz(klasor, kayitlar)
    bekle(max(0.0, sonraki - time.monotonic()), "Son kartın tepkisi bekleniyor", surec)
    ekran.yazi("Test bitti. Teşekkürler!", "Elektrotları ve klipsi çıkarabilirsin.")
    bozuk = input("\nBozulan soru varsa numaralarını yazın (ör. 4 9), yoksa yalnızca Enter: ")
    iptaller = bozulanlari_iptal_et(kayitlar, bozuk)
    if iptaller:
        print("  İptal edildi: " + ", ".join(map(str, iptaller)))
    sorulari_yaz(klasor, kayitlar)
    gecikmeler = [float(k["gecikme_ms"]) for k in kayitlar if k.get("gecikme_ms")]
    belirsizlikler = [float(k["belirsizlik_ms"]) for k in kayitlar if k.get("belirsizlik_ms")]
    ayarlar["ekran"] = {
        "gosterilemeyen": sum(1 for k in kayitlar if not k.get("gecikme_ms")),
        "gecikme_ms_ortanca": round(st.median(gecikmeler)) if gecikmeler else None,
        "gecikme_ms_en_cok": round(max(gecikmeler)) if gecikmeler else None,
        "belirsizlik_ms_en_cok": round(max(belirsizlikler)) if belirsizlikler else None,
    }
    ayarlari_yaz(klasor, ayarlar)
    return kayitlar


def main(argv: list[str] | None = None) -> int:
    komut_satiri = argparse.ArgumentParser(prog="python -m kart_testi.akis",
                                           description="Arayüz olmadan kart testi (5 iskambil kartı, 5 tur).")
    komut_satiri.add_argument("--adres", required=True, help="kartın seri portu (ör. /dev/cu.usbserial-0001)")
    komut_satiri.add_argument("--kartlar", default=VARSAYILAN_KARTLAR,
                              help=f"virgülle ayrılmış 5 kart adı (varsayılan: {VARSAYILAN_KARTLAR})")
    komut_satiri.add_argument("--tampon", default=None,
                              help="puanlanmayan tampon kart (varsayılan: desteden 5 kartın dışında rastgele; "
                                   "ekran modunda her tur yeniden seçilir)")
    komut_satiri.add_argument("--ekran", action="store_true",
                              help="kartları kişinin önündeki ekranda göster (bilgisayar ya da telefon tarayıcısı)")
    komut_satiri.add_argument("--cevap", choices=["sessiz", "sesli"], default=None,
                              help="kişi 'hayır'ı içinden mi sesli mi desin (varsayılan: ekran modunda sessiz, "
                                   "operatör modunda sesli)")
    komut_satiri.add_argument("--tur", type=int, default=TUR_SAYISI, help=f"tur sayısı (varsayılan: {TUR_SAYISI})")
    komut_satiri.add_argument("--kayit-klasoru", default=str(KAYITLAR), help="kaydın yazılacağı klasör (varsayılan: veri_hatti/kayitlar)")
    komut_satiri.add_argument("--kalibrasyon", type=float, default=60, help="kalibrasyon süresi, sn (varsayılan: 60)")
    komut_satiri.add_argument("--aralik", type=float, default=20, help="sorular arası süre, sn (varsayılan: 20)")
    komut_satiri.add_argument("--mola", type=float, default=30, help="ekran modunda turlar arası mola, sn (varsayılan: 30)")
    komut_satiri.add_argument("--kart-suresi", type=float, default=3.0,
                              help="ekran modunda kartın ekranda kalma süresi, sn (varsayılan: 3)")
    komut_satiri.add_argument("--kapi", type=int, default=None, help="ekran sunucusunun kapısı (varsayılan: 8770)")
    komut_satiri.add_argument("--tohum", type=int, default=None, help="soru sırası için rastgele tohum")
    argumanlar = komut_satiri.parse_args(argv)
    cevap = argumanlar.cevap or ("sessiz" if argumanlar.ekran else "sesli")

    ekran = None
    try:
        kartlar = kartlari_oku(argumanlar.kartlar)
        if not 1 <= argumanlar.tur <= 8:
            raise ValueError("tur sayısı 1–8 olmalı")
        rastgele = random.Random(argumanlar.tohum)
        tampon = argumanlar.tampon.strip() if argumanlar.tampon else None
        if tampon and ayni_kart_var_mi(tampon, kartlar):
            raise ValueError("tampon kart, sorulan kartların dışında olmalı (yazılışı farklı olsa da aynı kart olamaz)")
        if tampon is None and not all(oyun_karti_mi(k) for k in kartlar):
            raise ValueError("seçenekler oyun kartı değil: --tampon ile aynı türden, sorulmayan bir seçenek verin "
                             "(ör. seçenekler renkse --tampon \"mor\")")
        if len({_gorunum(k) for k in kartlar}) != len(kartlar):
            raise ValueError("iki seçenek ekranda aynı görünüyor (ör. \"kupa papazı\" ve \"kupa papaz\")")
        if argumanlar.ekran:
            from .ekran import VARSAYILAN_KAPI, Ekran
            try:
                ekran = Ekran(argumanlar.kapi or VARSAYILAN_KAPI)
            except OSError as hata:
                raise RuntimeError(f"ekran sunucusu açılamadı ({hata}); başka bir --kapi deneyin") from hata
        elif tampon is None:
            tampon = rastgele_tampon(kartlar, rastgele)
        surec, klasor = okuyucuyu_baslat(argumanlar.adres, argumanlar.kayit_klasoru)
    except (ValueError, RuntimeError) as hata:
        print(f"HATA: {hata}", file=sys.stderr)
        if ekran:
            ekran.kapat()
        return 1
    ayarlar = {"mod": "ekran" if ekran else "operator", "cevap": cevap, "kartlar": kartlar,
               "tur_sayisi": argumanlar.tur, "kalibrasyon_sn": argumanlar.kalibrasyon,
               "aralik_sn": argumanlar.aralik, "tohum": argumanlar.tohum}
    if ekran:
        ayarlar.update({"mola_sn": argumanlar.mola, "kart_suresi_sn": argumanlar.kart_suresi})
    ayarlari_yaz(klasor, ayarlar)
    try:
        if ekran:
            kayitlar = ekran_testi_yurut(klasor, surec, ekran, kartlar, tampon, argumanlar.kalibrasyon,
                                         argumanlar.aralik, argumanlar.mola, argumanlar.kart_suresi, cevap,
                                         rastgele, argumanlar.tur, ayarlar)
        else:
            kayitlar = testi_yurut(klasor, surec, kartlar, tampon, argumanlar.kalibrasyon,
                                   argumanlar.aralik, rastgele, argumanlar.tur, ayarlar)
        sayilan = sum(1 for k in kayitlar if k["sira"] and not k["iptal"])
        print(f"\nTest bitti: {sayilan} soru sayıldı. Sorular: {klasor / 'sorular.csv'}")
        print("Kişiye seçtiği kartı sorun, sonra: veri_hatti/.venv/bin/python -m kart_testi.kart_degerlendir --gizli \"kart adı\"")
        return 0
    except (RuntimeError, KeyboardInterrupt, EOFError) as hata:
        print(f"\nTest yarıda kaldı ({hata or 'durduruldu'}). Sorulan sorular kaydedildi: {klasor / 'sorular.csv'}")
        if ekran:
            ekran.yazi("Test durduruldu.", "")
        return 1
    finally:
        if ekran:
            time.sleep(0.5)
            ekran.kapat()
        okuyucuyu_durdur(surec)


if __name__ == "__main__":
    sys.exit(main())
