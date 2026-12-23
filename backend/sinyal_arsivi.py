# HAM SİNYAL ARŞİVİ: devreden gelen ölçümleri ortak veri tabanına taşır.
#
# Veri hattı ham ölçümleri yalnızca ölçümün yapıldığı bilgisayara yazar
# (veri_hatti/kayitlar/<tarih>/olcumler.csv, atimlar.csv, olaylar.csv). Ekipteki başka
# biri o oturumu açtığında grafik ve analiz bu dosyaları bulamazdı.
#
# Bu yüzden oturum bitince oturum aralığındaki satırlar (önünde ve arkasında PAY_SN payla)
# sıkıştırılıp oturum_sinyalleri tablosuna yüklenir. Dosyalar bu bilgisayarda yoksa
# veri tabanından indirilip backend/sinyal_onbellek/<kayit_id>/<klasor_adi>/ altına açılır;
# analiz ve grafik kodu oradaki CSV'leri, yereldekilerle aynı biçimde okur.

import csv
import gzip
import io
import json
import shutil
import threading
from pathlib import Path

DOSYALAR = ("olcumler.csv", "atimlar.csv", "olaylar.csv")
PAY_SN = 30  # analiz, sorudan önceki/sonraki pencereler için oturum sınırının biraz dışına bakar
ONBELLEK = Path(__file__).resolve().parent / "sinyal_onbellek"

_kilit = threading.Lock()


def _zaman(deger):
    try:
        return float(deger)
    except (TypeError, ValueError):
        return None


def araligi_suz(yol: Path, bas: float, son: float) -> str | None:
    """CSV'nin başlığını ve t sütunu [bas, son] aralığındaki satırlarını metin olarak döner."""
    try:
        with open(yol, "r", encoding="utf-8-sig", newline="") as f:
            okuyucu = csv.reader(f)
            baslik = next(okuyucu, None)
            if not baslik:
                return None
            cikti = io.StringIO()
            yazici = csv.writer(cikti, lineterminator="\n")
            yazici.writerow(baslik)
            i = baslik.index("t") if "t" in baslik else 0
            for satir in okuyucu:
                t = _zaman(satir[i]) if len(satir) > i else None
                if t is not None and bas <= t <= son:
                    yazici.writerow(satir)
            return cikti.getvalue()
    except OSError:
        return None


def paketle(klasor: Path, bas: float, son: float) -> bytes | None:
    """Oturum aralığındaki CSV'leri tek bir sıkıştırılmış pakete koyar; ölçüm yoksa None."""
    dosyalar = {}
    for ad in DOSYALAR:
        metin = araligi_suz(klasor / ad, bas - PAY_SN, son + PAY_SN)
        if metin is not None:
            dosyalar[ad] = metin
    if dosyalar.get("olcumler.csv", "").count("\n") < 2:
        return None
    try:
        dosyalar["oturum.json"] = (klasor / "oturum.json").read_text(encoding="utf-8")
    except OSError:
        pass
    return gzip.compress(json.dumps(dosyalar, ensure_ascii=False).encode("utf-8"), compresslevel=6)


def _ac(veri: bytes, hedef: Path) -> None:
    dosyalar = json.loads(gzip.decompress(veri).decode("utf-8"))
    gecici = hedef.with_name(hedef.name + ".yariyor")
    shutil.rmtree(gecici, ignore_errors=True)
    gecici.mkdir(parents=True)
    for ad, metin in dosyalar.items():
        if ad in DOSYALAR or ad == "oturum.json":
            (gecici / ad).write_text(metin, encoding="utf-8")
    shutil.rmtree(hedef, ignore_errors=True)
    gecici.rename(hedef)


def yukle(vt, oturum: dict, kayit_dizini: Path) -> bool:
    """Bitmiş oturumun ham ölçümlerini ortak veri tabanına yükler. Ölçüm klasörü bu
    bilgisayarda değilse ya da içinde oturum aralığına düşen ölçüm yoksa False."""
    ad = oturum.get("klasor_adi")
    if not ad or not (kayit_dizini / ad).is_dir():
        return False
    son = oturum.get("bitis")
    if son is None:
        return False
    veri = paketle(kayit_dizini / ad, oturum["baslangic"], son)
    if veri is None:
        return False
    vt.sinyal_kaydet(oturum["id"], veri)
    return True


def kayit_dizini(vt, oturum: dict, yerel_dizin: Path) -> Path:
    """Oturumun CSV klasörünü içeren dizin: klasör bu bilgisayarda varsa yerel kayıt dizini,
    yoksa ortak veri tabanından indirilmiş kopyanın bulunduğu önbellek. İkisi de yoksa yerel
    dizin döner (çağıran 'bulunamadı' hatasını yine eskisi gibi verir)."""
    ad = oturum.get("klasor_adi")
    if not ad or (yerel_dizin / ad).is_dir():
        return yerel_dizin
    dizin = ONBELLEK / oturum["kayit_id"]
    hedef = dizin / ad
    with _kilit:
        if (hedef / "olcumler.csv").exists():
            return dizin
        try:
            veri = vt.sinyal_getir(oturum["id"])
        except Exception as h:  # veri tabanına ulaşılamazsa yerel davranış sürer
            print(f"[sinyal] {oturum['kayit_id']} indirilemedi: {h}")
            return yerel_dizin
        if veri is None:
            return yerel_dizin
        _ac(veri, hedef)
    return dizin


def eksikleri_yukle(vt, yerel_dizin: Path) -> int:
    """Bu bilgisayarda ölçülmüş ama ham verisi henüz ortak veri tabanında olmayan bitmiş
    oturumları yükler (bu özellikten önce yapılmış testler için). Yüklenen sayıyı döner."""
    if not yerel_dizin.is_dir():
        return 0
    yerel = {k.name for k in yerel_dizin.iterdir() if k.is_dir()}
    yuklu = vt.sinyali_olan_oturumlar()
    sayi = 0
    for o in vt.oturumlari_listele():
        if o["id"] in yuklu or o.get("durum") != "bitti" or o.get("klasor_adi") not in yerel:
            continue
        try:
            if yukle(vt, o, yerel_dizin):
                sayi += 1
        except Exception as h:
            print(f"[sinyal] {o['kayit_id']} yüklenemedi: {h}")
    return sayi
