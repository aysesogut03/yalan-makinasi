# KART TESTİ AKIŞI: kart testini backend'den (arayüzden) yürütür.
#
# Kurallar README.md, 7. bölümde. Bu dosya terminal aracının (kart_testi/akis.py, ekran modu)
# yaptığını aynen yapar ve aynı dosyaları yazar. Tahmin değişmesin diye aracın parçaları içe
# aktarılır, kopyalanmaz:
#   soru sırası ve tampon kart       kart_testi.akis.ekran_sirasi
#   sorular.csv, kart_testi.json     kart_testi.akis.sorulari_yaz / ayarlari_yaz
#   kişinin önündeki ekran (telefon) kart_testi.ekran.Ekran (kart anı = kartın ekrana çizildiği an)
#   sensör ön kontrolü               kart_testi.akis.son_saniyeler + kart_testi.olcutler.on_kontrol
#   tahmin                           kart_testi.kart_degerlendir (kaydi_oku, kartlari_degerlendir, ozet)
#
# Araçtan tek farkı: kendi okuyucusunu açmaz. Seri portu aynı anda yalnızca bir program açabilir
# (README, 7. bölüm); sistemin çalışan okuyucusunun canlı kaydı (veri_hatti/kayitlar/<tarih>/) kullanılır.
# Test bitince test aralığındaki ölçümler (±30 sn) test klasörüne kopyalanır. Klasör terminal aracının
# klasörüyle aynı biçimdedir; "python -m kart_testi.kart_degerlendir <klasör>" ile de değerlendirilir ve
# aynı skorları vermelidir (README, 7. bölüm).
#
# Test klasörleri backend/kart_testleri/<tarih_saat>/ altındadır (kişisel veri, git'e girmez).
# veri_hatti/kayitlar/ altına konmaz: backend orada en yeni klasörü canlı kayıt sayar.

import bisect
import csv
import json
import random
import re
import statistics as st
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path

_KOK = str(Path(__file__).resolve().parent.parent)
if _KOK not in sys.path:
    sys.path.append(_KOK)

from kart_testi import kart_degerlendir as kd  # noqa: E402
from kart_testi import akis as kt  # noqa: E402
from kart_testi.ekran import VARSAYILAN_KAPI, Ekran  # noqa: E402
from kart_testi.olcutler import on_kontrol  # noqa: E402

import sinyal_arsivi  # noqa: E402
from kayit_okuyucu import CanliOkuyucu, canli_mi, en_guncel_oturum  # noqa: E402

TEST_DIZINI = Path(__file__).resolve().parent / "kart_testleri"
KARE_DURAKLATMA_SN = 1.0   # kart bu kadar sn kala telefon kamera karesi göndermeyi keser (kart çizilince sürer)
SERTIFIKA_MODULU = Path(__file__).resolve().parent.parent / "goruntu_isleme" / "yerel_sertifika.py"


def _sertifika():
    """Kart sayfası HTTPS olsun diye (telefonun kamerası yalnız HTTPS'te açılır) görüntü işlemenin
    sertifikası; telefon iki sayfa için aynı sertifikayı bir kez onaylar. Üretilemezse None (HTTP)."""
    try:
        import importlib.util
        tanim = importlib.util.spec_from_file_location("yerel_sertifika", SERTIFIKA_MODULU)
        modul = importlib.util.module_from_spec(tanim)
        tanim.loader.exec_module(modul)
        return modul.ensure_cert(modul.lan_ip())
    except Exception as hata:          # cryptography yoksa: kartlar yine gösterilir, kamera açılmaz
        print(f"Kart sayfası HTTP açılıyor (sertifika üretilemedi: {hata})", flush=True)
        return None
PAY_SN = 30            # ölçümler test aralığının bu kadar dışından da kopyalanır
SAKINLESME_SN = 10     # telefon bağlantısı geri gelince

# Kararlaştırılan ayarlar (README, 7. bölüm): 10 kişilik testlerde ve sunumda aynı
KARARLAR = {
    "kartlar": ["maça 2", "kupa 5", "sinek 7", "karo 4", "kupa 9"],
    "tur_sayisi": 5, "aralik_sn": 20.0, "kart_suresi_sn": 3.0, "mola_sn": 30.0,
    "kalibrasyon_sn": 60.0, "cevap": "sessiz",
}
KISI_KODU = re.compile(r"^[A-Z]{1,3}\d{1,4}$")   # isim değil: K1, K2...


VT_SONUC_ALANLARI = ("tahmin", "gizli_sira", "dogru", "skor1", "skor2", "fark", "guven", "gsr_sira", "nabiz_sira",
                     "nabiz_kalitesi", "gsr_kalitesi", "tahmin_3tur", "tahmin_5tur", "tur_tahminleri", "kartlar")


class TestDurdu(Exception):
    pass


def ayarlari_dogrula(degisiklik: dict | None = None) -> dict:
    """Kararlaştırılan ayarlar; değişiklik verilirse (ör. sahte ESP ile kısa deneme) denetlenip uygulanır."""
    ayar = {**KARARLAR, **(degisiklik or {})}
    ayar["kartlar"] = kt.kartlari_oku(",".join(ayar["kartlar"]))
    if not all(kt.oyun_karti_mi(k) for k in ayar["kartlar"]):
        raise ValueError("kartlar oyun kartı olmalı (ör. \"maça 2\"): tampon kart desteden seçilir")
    if len({kt._gorunum(k) for k in ayar["kartlar"]}) != len(ayar["kartlar"]):
        raise ValueError("iki kart ekranda aynı görünüyor")
    if not 1 <= int(ayar["tur_sayisi"]) <= 8:
        raise ValueError("tur sayısı 1–8 olmalı")
    if ayar["cevap"] not in kt.YONERGE:
        raise ValueError("cevap 'sessiz' ya da 'sesli' olmalı")
    for alan in ("aralik_sn", "kart_suresi_sn", "mola_sn", "kalibrasyon_sn"):
        if float(ayar[alan]) <= 0:
            raise ValueError(f"{alan} sıfırdan büyük olmalı")
    if float(ayar["kart_suresi_sn"]) >= float(ayar["aralik_sn"]):
        raise ValueError("kart süresi kartlar arası süreden kısa olmalı")
    return ayar


def _canli_klasor() -> Path | None:
    klasor = en_guncel_oturum()
    return klasor if klasor is not None and canli_mi(klasor) else None


def olcumleri_kopyala(kaynaklar: list[Path], hedef: Path, bas: float, son: float) -> bool:
    """Canlı kayıt klasörlerinden [bas-PAY, son+PAY] aralığındaki satırları hedefe yazar. Okuyucu test
    sırasında yeniden başladıysa birden çok klasör olur; satırlar sırayla birleştirilir."""
    for ad in sinyal_arsivi.DOSYALAR:
        baslik, satirlar = None, []
        for klasor in kaynaklar:
            metin = sinyal_arsivi._suz(klasor / ad, bas - PAY_SN, son + PAY_SN)
            if metin is None:
                continue
            ilk, *govde = metin.splitlines()
            baslik = baslik or ilk
            satirlar += govde
        if baslik is not None:
            (hedef / ad).write_text("\n".join([baslik, *satirlar]) + "\n", encoding="utf-8")
    for klasor in kaynaklar:
        if (klasor / "oturum.json").exists():
            (hedef / "oturum.json").write_text((klasor / "oturum.json").read_text(encoding="utf-8"), encoding="utf-8")
            break
    return (hedef / "olcumler.csv").exists()


# --- görüntü (README.md, 7. bölüm): tahmine KATILMAZ (ağırlık 0), gösterilir ve kaydedilir ---
# Görüntü pencereleri (kart 3 sn ekranda): taban -8..-2 (önceki kartın etkisi geçmiş, yeni kart beklentisi
# başlamamış; 2 sn'lik taban göz kırpma için çok kısa), kart sırasında 0..3 (kırpma bastırılır), kart
# sonrasında 3..6 (kırpma toparlanır). Tek 0..5 penceresi bu iki zıt etkiyi birbirine katıyordu
# (Leal & Vrij 2008; Peth ve ark. 2013; Marchak 2013). Tahmine katılmaz (ağırlık 0).
GORUNTU_ONCE, GORUNTU_SIRASINDA, GORUNTU_SONRA = (-8.0, -2.0), (0.0, 3.0), (3.0, 6.0)
GORUNTU_OLAYLARI = ("kirpma", "bakis_kacirma", "mikro_ifade", "dokunma", "bas_jesti")
GORUNTU_SUTUNLARI = ["t", "yuz_var", "kalibrasyon", "ifade_skoru", "hareket", "kirpma_dk", "bakis_kacirma", "mikro_ifade"]


def goruntu_oku(klasor: Path) -> tuple[list[tuple[float, int, float | None]], list[tuple[float, str]]]:
    """Test klasöründeki görüntü kaydı: saniyelik seri (t, yüz var mı, hareket) ve olaylar (t, tür)."""
    seri = [(float(r["t"]), int(r["yuz_var"] or 0), float(r["hareket"]) if r.get("hareket") else None)
            for r in _csv_oku(klasor / "goruntu.csv") if r.get("t")]
    olaylar = sorted((float(r["t"]), r["tur"]) for r in _csv_oku(klasor / "goruntu_olaylari.csv") if r.get("t"))
    return seri, olaylar


def goruntu_tepkisi(seri: list, olaylar: list, t: float) -> dict | None:
    """Kart anına göre görüntü tepkisi. Saniyedeki olay sayısı: sirasinda = (0..3) - taban,
    sonra = (3..6) - taban, olay = (3..6) - (0..3) (bastırma sonrası toparlanma; türe göre de).
    hareket = kart sırasındaki ortalama baş hareketi - taban. Pencerelerden birinde yüz yoksa None."""
    def yuzlu(a, b):
        return [s for s in seri if a <= s[0] - t <= b and s[1]]
    once, sirasinda, sonra = yuzlu(*GORUNTU_ONCE), yuzlu(*GORUNTU_SIRASINDA), yuzlu(*GORUNTU_SONRA)
    if not once or not sirasinda or not sonra:
        return None

    def hiz(tur, pencere):
        a, b = pencere
        return sum(1 for o in olaylar if (tur is None or o[1] == tur) and a <= o[0] - t < b) / (b - a)
    turler = {tur: round(hiz(tur, GORUNTU_SONRA) - hiz(tur, GORUNTU_SIRASINDA), 3) for tur in GORUNTU_OLAYLARI}
    taban = hiz(None, GORUNTU_ONCE)
    hareket_once = [s[2] for s in once if s[2] is not None]
    hareket_sirasinda = [s[2] for s in sirasinda if s[2] is not None]
    hareket = (round(st.mean(hareket_sirasinda) - st.mean(hareket_once), 4)
               if hareket_once and hareket_sirasinda else None)
    return {"olay": round(sum(turler.values()), 3),
            "olay_sirasinda": round(hiz(None, GORUNTU_SIRASINDA) - taban, 3),
            "olay_sonra": round(hiz(None, GORUNTU_SONRA) - taban, 3),
            "hareket": hareket, "turler": turler}


def goruntu_kartlari(klasor: Path) -> list[dict]:
    """Her kartın sayılan gösterimlerindeki görüntü tepkisinin ortalaması, toplam olay farkına göre sıralı."""
    seri, olaylar = goruntu_oku(klasor)
    if not seri:
        return []
    kartlar: dict[str, list[dict]] = {}
    for g in klasor_gosterimleri(klasor):
        if g["sira"] and not g["iptal"]:
            tepki = goruntu_tepkisi(seri, olaylar, g["t"])
            kartlar.setdefault(g["kart"], [])
            if tepki:
                kartlar[g["kart"]].append(tepki)
    sonuc = []
    for kart, tepkiler in kartlar.items():
        hareketler = [t["hareket"] for t in tepkiler if t["hareket"] is not None]
        sonuc.append({"kart": kart, "gosterim": len(tepkiler),
                      "olay": round(st.mean(t["olay"] for t in tepkiler), 3) if tepkiler else None,
                      "hareket": round(st.mean(hareketler), 4) if hareketler else None})
    return sorted(sonuc, key=lambda k: (k["olay"] is None, -(k["olay"] or 0)))


def guven(fark: float | None) -> str | None:
    """1. ve 2. kartın skor farkına göre güven (5. bölüm; yüzdeler veri setlerinden, 5 tur için)."""
    if fark is None:
        return None
    return "dusuk" if fark < 0.3 else "orta" if fark < 0.7 else "yuksek"


def _gecersiz_nedenleri(sonuclar: list) -> list[str]:
    neden = kd.gecersiz_nedeni(sonuclar)
    if not neden:
        return []
    return list(neden) if isinstance(neden, list) else [n.strip() for n in str(neden).split(";") if n.strip()]


def _tahmin(sorular: list) -> str | None:
    sonuclar = kd.kartlari_degerlendir(sorular)
    if kd.gecersiz_nedeni(sonuclar):
        return None
    return sonuclar[0].kart if sonuclar else None


def _siralama(sonuclar: list, alan: str) -> list[str]:
    return [k.kart for k in sorted((k for k in sonuclar if getattr(k, alan) is not None), key=lambda k: -getattr(k, alan))]


def kayitli_sonucu_tamamla(sonuc: dict | None) -> dict | None:
    """Veri tabanındaki sonuca, orada tutulmayan alanları kayıtlı kart skorlarından ekler. Ölçüm dosyaları
    başka bilgisayarda olan testin özeti de böylece tam görünür; skorlar yeniden hesaplanmaz."""
    if not sonuc or not sonuc.get("kartlar"):
        return sonuc
    kartlar = [kd.KartSonucu(**k) for k in sonuc["kartlar"]]
    return {**sonuc, "gecersiz": _gecersiz_nedenleri(kartlar), "sayilan_soru": sum(k.soru_sayisi for k in kartlar),
            "gsr_siralama": _siralama(kartlar, "gsr_z"), "nabiz_siralama": _siralama(kartlar, "nabiz_z")}


def degerlendir(klasor: Path, gizli: str | None = None) -> tuple[dict, dict]:
    """Bir kart testi klasörünü (backend'in ya da terminal aracının) veri hattının kurallarıyla değerlendirir.
    Kart skorları yalnızca kart_testi.kart_degerlendir'de hesaplanır; burada onlar karşılaştırılır."""
    sorular = kd.kaydi_oku(klasor)
    sonuclar = kd.kartlari_degerlendir(sorular)
    gecersiz = _gecersiz_nedenleri(sonuclar)
    skorlu = [] if gecersiz else [k for k in sonuclar if k.skor is not None]
    fark = round(skorlu[0].skor - skorlu[1].skor, 4) if len(skorlu) >= 2 else None
    turlar = {s.tur for s in sorular}
    sonuc = {
        "tahmin": skorlu[0].kart if skorlu else None,
        "gecersiz": gecersiz,
        "kartlar": [asdict(k) for k in sonuclar],
        "sayilan_soru": len(sorular),
        "skor1": skorlu[0].skor if skorlu else None,
        "skor2": skorlu[1].skor if len(skorlu) >= 2 else None,
        "fark": fark, "guven": guven(fark),
        "gsr_siralama": _siralama(sonuclar, "gsr_z"), "nabiz_siralama": _siralama(sonuclar, "nabiz_z"),
        # Yalnızca ilk 3 / 5 turun kartlarıyla verilecek tahmin (tur o kadar yapıldıysa)
        "tahmin_3tur": _tahmin([s for s in sorular if s.tur <= 3]) if max(turlar, default=0) >= 3 else None,
        "tahmin_5tur": _tahmin([s for s in sorular if s.tur <= 5]) if max(turlar, default=0) >= 5 else None,
        # Her tur sonunda (o tura kadarki kartlarla) verilecek tahmin; yalnız gösterilir
        "tur_tahminleri": [{"tur": r, "tahmin": _tahmin([s for s in sorular if s.tur <= r])}
                           for r in sorted(turlar)],
        "gizli_sira": None, "dogru": None, "gsr_sira": None, "nabiz_sira": None,
    }
    sonuc["nabiz_kalitesi"], sonuc["gsr_kalitesi"] = kd.kalite_ozeti(klasor)
    # Görüntü: yalnızca gösterilir, tahmine ve skorlara girmez (ağırlık 0)
    sonuc["goruntu_kartlar"] = goruntu_kartlari(klasor)
    sonuc["goruntu_siralama"] = [k["kart"] for k in sonuc["goruntu_kartlar"] if k["olay"] is not None]
    if gizli:
        satir = kd.ozet(klasor, gizli)      # terminal aracının sonuç tablosuna yazdığı satırın aynısı
        sonuc["gizli_sira"] = satir["model_sira"] or None
        sonuc["dogru"] = None if sonuc["gizli_sira"] is None else int(sonuc["gizli_sira"] == 1)
        sonuc["gsr_sira"] = satir["gsr_sira"] or None
        sonuc["nabiz_sira"] = satir["nabiz_sira"] or None
    tepkiler = {s.t: s for s in sorular}
    return sonuc, tepkiler


class KartTesti:
    """Bir kart testi: hazırlık → kalibrasyon → ön kontrol → turlar → bitiş. Akış ayrı bir iş
    parçacığında yürür; arayüz başlat / bozuldu / bitir ile yönlendirir."""

    def __init__(self, vt, kisi_kodu: str, degisiklik: dict | None = None, ekran_kapisi: int = VARSAYILAN_KAPI,
                 tohum: int | None = None, goruntu=None, kamera=None):
        kisi_kodu = (kisi_kodu or "").strip().upper()
        if not KISI_KODU.match(kisi_kodu):
            raise ValueError("kişi kodu K1, K2… biçiminde olmalı (isim yazılmaz)")
        self.vt = vt
        self.kisi_kodu = kisi_kodu
        self.ayar = ayarlari_dogrula(degisiklik)
        self.sira = kt.ekran_sirasi(self.ayar["kartlar"], random.Random(tohum), self.ayar["tur_sayisi"], None)
        self.sayilan = sum(1 for *_, tampon in self.sira if not tampon)
        self.kayit_id = time.strftime("%Y-%m-%d_%H-%M-%S")
        self.klasor = TEST_DIZINI / self.kayit_id
        if self.klasor.exists():
            raise ValueError("aynı saniyede ikinci test açılamaz; birkaç saniye sonra yeniden deneyin")

        self.durum = "telefon_bekleniyor"
        self.asama: str | None = None
        self.tur = 0
        self.gosterilen = 0            # sayılan kartlardan kaçı gösterildi
        self.baslangic = time.time()
        self.kayitlar: list[dict] = []     # sorular.csv satırları (terminal aracının biçimi)
        self._kartlar: list[str] = []      # her satırda ekranda gösterilen kart (tampon dahil)
        self.olaylar: list[dict] = []
        self.uyarilar: list[str] = []
        self.canli_klasorler: list[Path] = []
        self.on_kontrol_sonucu: dict | None = None
        self.sonuc: dict | None = None
        self.hata: str | None = None
        self._hedef: float | None = None   # bekleme bitişi (monotonic), kalan süre için
        self._veri_var = True
        self._izleyici: CanliOkuyucu | None = None   # kesilme (elektrot, nabız) için canlı akış
        self._sinyal: dict = {}
        self._kilit = threading.RLock()
        self._dur = threading.Event()
        self._basla = threading.Event()
        self._karar: str | None = None
        self._karar_geldi = threading.Event()
        self.goruntu, self.kamera = goruntu, kamera     # backend'in görüntü istemcisi ve kamera süreci
        self._kamerayi_biz_actik = False
        self._goruntu_dosyalari = None
        self._goruntu_sayisi = 0

        # Tek telefon sayfası: kartlar + (görüntü sunucusu telefon kamerası beklerken) arka planda ön kamera
        self.ekran = Ekran(ekran_kapisi, bildir=lambda m: self._uyar(m.strip()), sertifika=_sertifika(),
                           kare=goruntu.kare_gonder if goruntu is not None else None,
                           kamera_istenir=lambda: goruntu is not None and goruntu.tarayici_kamerasi())
        try:
            self.klasor.mkdir(parents=True)
            self.json_ayar = {"mod": "ekran", "cevap": self.ayar["cevap"], "kartlar": self.ayar["kartlar"],
                              "tur_sayisi": self.ayar["tur_sayisi"], "kalibrasyon_sn": self.ayar["kalibrasyon_sn"],
                              "aralik_sn": self.ayar["aralik_sn"], "tohum": tohum, "mola_sn": self.ayar["mola_sn"],
                              "kart_suresi_sn": self.ayar["kart_suresi_sn"], "kisi_kodu": kisi_kodu,
                              "kaynak": "backend", "baslangic": round(self.baslangic, 3)}
            kt.ayarlari_yaz(self.klasor, self.json_ayar)
            vt.kart_testi_baslat(self.kayit_id, kisi_kodu, {**self.ayar, "mod": "ekran"})
        except Exception:
            self.ekran.kapat()
            raise
        self._kamerayi_ac()
        self._is = threading.Thread(target=self._calistir, name="kart-testi", daemon=True)
        self._is.start()

    # --- arayüzden gelen istekler ---
    def baslat(self) -> None:
        with self._kilit:
            if self.durum != "hazir":
                raise ValueError("test ancak telefon bağlanınca (hazır durumunda) başlatılır")
            if _canli_klasor() is None:
                raise ValueError("devreden veri gelmiyor: veri hattı ve ESP bağlı mı?")
            self._basla.set()

    def on_kontrol_karari(self, devam: bool) -> None:
        with self._kilit:
            if self.durum != "on_kontrol_uyarisi":
                raise ValueError("şu an ön kontrol kararı beklenmiyor")
            self._karar = "devam" if devam else "durdur"
            self._karar_geldi.set()

    def bozuldu(self) -> int | None:
        """O anki kartı (son gösterilen, aralığı sürmekte olan sayılan kart) bozuldu diye işaretler."""
        with self._kilit:
            k = self.kayitlar[-1] if self.kayitlar else None
            if (k is None or k["sira"] == 0 or k["iptal"]
                    or time.time() - float(k["t"]) > self.ayar["aralik_sn"]):
                return None
            k["iptal"] = 1
            kt.sorulari_yaz(self.klasor, self.kayitlar)
            self._olay("bozuldu", str(k["sira"]))
            return k["sira"]

    def durdur(self) -> None:
        self._dur.set()

    def bitir(self, bozulanlar: list[int], gizli: str | None) -> dict:
        """Bitişte: sonradan bildirilen bozulan kartlar ve kişinin gerçek kartı; sonra değerlendirme."""
        with self._kilit:
            if self.durum != "bitis":
                raise ValueError("test henüz bitmedi")
            if gizli:
                eslesen = [k for k in self.ayar["kartlar"] if kt.ayni_kart_var_mi(gizli, [k])]
                if not eslesen:
                    raise ValueError(f"'{gizli}' testteki kartlardan biri değil")
                gizli = eslesen[0]
            iptaller = kt.bozulanlari_iptal_et(self.kayitlar, " ".join(map(str, bozulanlar)))
            for sira in iptaller:
                self._olay("bozuldu", f"{sira} (bitişte bildirildi)")
            kt.sorulari_yaz(self.klasor, self.kayitlar)
            self.durum = "degerlendiriliyor"
        self._sonlandir("bitti", gizli)
        return self.sonuc

    # --- durum (arayüz için) ---
    def ozet(self) -> dict:
        # Ekran bilgisi _kilit'ten ÖNCE okunur: ekran kendi kilidini tutarken bize uyarı (_uyar,
        # _kilit) gönderebilir; ters sırada kilit almak testi dondurabilir.
        acik = self.durum not in ("bitti", "iptal", "hata")
        adresler = self.ekran.adresler() if acik else []
        telefon_bagli = self.ekran.bagli_mi() if acik else False
        with self._kilit:
            kalan = None if self._hedef is None else max(0, round(self._hedef - time.monotonic()))
            return {
                "kayit_id": self.kayit_id, "kisi_kodu": self.kisi_kodu, "durum": self.durum, "asama": self.asama,
                "tur": self.tur, "tur_sayisi": self.ayar["tur_sayisi"], "gosterilen": self.gosterilen,
                "sayilan": self.sayilan, "kalan_sn": kalan, "ayar": self.ayar,
                "telefon_adresleri": adresler, "telefon_bagli": telefon_bagli,
                "veri_var": self._veri_var, "sinyal": self._sinyal if self._veri_var else {},
                "goruntu": None if self.goruntu is None else {
                    "bagli": self.goruntu.bagli, "kaydediliyor": self._goruntu_dosyalari is not None,
                    "yuz_var": bool(((self.goruntu.son or {}).get("vision") or {}).get("face_detected")),
                    "kaydedilen": self._goruntu_sayisi,
                    # Kamera telefonun tarayıcısındaysa (veri hattındaki gibi) telefon bağlı mı
                    "kaynak": self.goruntu.kaynak.get("kaynak"),
                    "telefon_kamerasi_bagli": self.goruntu.kaynak.get("telefon_bagli")}, "on_kontrol": self.on_kontrol_sonucu, "uyarilar": list(self.uyarilar),
                "gosterimler": [{**k, "kart": kart} for k, kart in zip(self.kayitlar, self._kartlar)],
                "olaylar": list(self.olaylar), "sonuc": self.sonuc, "hata": self.hata,
            }

    # --- iç işler ---
    def _olay(self, tur: str, ayrinti: str | None = None) -> None:
        with self._kilit:
            self.olaylar.append({"t": round(time.time(), 3), "tur": tur, "ayrinti": ayrinti})

    def _uyar(self, metin: str) -> None:
        with self._kilit:
            if not self.uyarilar or self.uyarilar[-1] != metin:   # sayfa yenilendikçe aynı uyarı yığılmasın
                self.uyarilar.append(metin)

    def _veriyi_izle(self) -> None:
        klasor = _canli_klasor()
        if klasor is None:
            if self._veri_var:
                self._veri_var = False
                self._olay("veri_kesildi")
                self._uyar("Devreden veri gelmiyor: veri hattı ya da ESP bağlantısı koptu.")
            return
        if not self._veri_var:
            self._veri_var = True
            self._olay("veri_geldi")
        if klasor not in self.canli_klasorler:
            if self.canli_klasorler:
                self._uyar(f"Veri hattı yeni kayıt klasörü açtı ({klasor.name}); ölçümler birleştirilecek.")
            self.canli_klasorler.append(klasor)
            self._olay("veri_klasoru", klasor.name)
            self._izleyici = CanliOkuyucu(klasor)
        # ESP32 veri işlemez: elektrot ve nabız kesilmesi ham akıştan bulunur, olay olarak kaydedilir
        self._izleyici.ilerle()
        nokta = self._izleyici.nokta()
        if nokta is None:
            return
        onceki, self._sinyal = self._sinyal, nokta
        for alan, kesik, olay in (("elektrot", False, "elektrot"), ("nabiz_kesik", True, "nabiz")):
            if alan in onceki and onceki[alan] != nokta[alan]:
                self._olay(f"{olay}_kesildi" if nokta[alan] == kesik else f"{olay}_geldi")

    def _bekle(self, saniye: float, asama: str | None = None) -> None:
        self._bekle_ana(time.monotonic() + max(0.0, saniye), asama)

    def _bekle_ana(self, hedef: float, asama: str | None = None) -> None:
        with self._kilit:
            self._hedef = hedef
            if asama:
                self.asama = asama
        while (kalan := hedef - time.monotonic()) > 0:
            if self._dur.wait(min(0.5, kalan)):
                raise TestDurdu("operatör durdurdu")
            self._veriyi_izle()
        self._veriyi_izle()

    def _olay_bekle(self, olay: threading.Event) -> None:
        while not olay.wait(0.5):
            if self._dur.is_set():
                raise TestDurdu("operatör durdurdu")
            self._veriyi_izle()

    def _durum(self, durum: str, asama: str | None = None) -> None:
        with self._kilit:
            self.durum, self.asama, self._hedef = durum, asama, None

    def _calistir(self) -> None:
        try:
            self._yurut()
        except TestDurdu as h:
            self._olay("durduruldu", str(h))
            self.ekran.yazi("Test durduruldu.", "")
            self._sonlandir("iptal", None)
        except Exception as h:   # beklenmeyen hata: kayıt ve dosyalar korunur, nedeni arayüzde görünür
            self.hata = f"{type(h).__name__}: {h}"
            self._olay("hata", self.hata)
            self._sonlandir("iptal", None, durum="hata")
        finally:
            self._goruntu_kaydini_bitir()
            time.sleep(0.5)          # son yazı ekrana ulaşsın
            if self.durum in ("bitis", "bitti", "iptal", "hata", "degerlendiriliyor"):
                self.ekran.kapat()

    def _telefonu_bekle(self) -> None:
        """Telefon kopmuşsa geri gelmesini, sonra SAKINLESME_SN sakinleşmeyi bekler (4. bölüm)."""
        if self.ekran.bagli_mi():
            return
        self._olay("telefon_koptu")
        self._uyar("Telefon bağlantısı koptu: telefonda sayfayı yenileyip Başla'ya dokunun. Test bekliyor.")
        with self._kilit:
            self.asama = "telefon_bekleniyor"
        while not self.ekran.baglanti_bekle(0.5):
            if self._dur.is_set():
                raise TestDurdu("operatör durdurdu")
            self._veriyi_izle()
        self.ekran.arti()
        self._olay("telefon_baglandi")
        self._bekle(SAKINLESME_SN, "sakinlesme")

    def _yurut(self) -> None:
        ekran, ayar = self.ekran, self.ayar
        self._veriyi_izle()
        ekran.yazi("Bağlandı", "Operatör testi başlatınca yönerge gelecek.")
        while not ekran.baglanti_bekle(0.5):
            if self._dur.is_set():
                raise TestDurdu("operatör durdurdu")
            self._veriyi_izle()
        self._olay("telefon_baglandi")
        ekran.yazi("Elindeki 5 karttan birini seç. Kimseye gösterme, söyleme.",
                   "Sonra kartlar ekranda birer birer görünecek. " + kt.YONERGE[ayar["cevap"]]
                   + " Rahat otur, kıpırdama, ekrana bak.")
        self._durum("hazir")
        self._olay_bekle(self._basla)

        # Kalibrasyon ve sensör ön kontrolü (3. bölüm)
        self._durum("kalibrasyon")
        self._olay("kalibrasyon")
        self._goruntu_kaydina_basla()           # görüntü de test başladığı anda başlar
        ekran.arti("Sakin otur, ekrana bak. Birazdan başlıyor.")
        self._bekle(ayar["kalibrasyon_sn"], "kalibrasyon")
        self._olay("on_kontrol")
        klasor = self.canli_klasorler[-1] if self.canli_klasorler else None
        gsr, atim, sure = kt.son_saniyeler(klasor, kt.ON_KONTROL_SN) if klasor else ([], 0, kt.ON_KONTROL_SN)
        sorunlar = on_kontrol(gsr, atim, sure)
        self.on_kontrol_sonucu = {"gsr_ortanca_mv": round(st.median(gsr)) if gsr else None, "atim_sayisi": atim,
                                  "sure_sn": round(sure, 1), "sorunlar": sorunlar}
        self.json_ayar["on_kontrol"] = self.on_kontrol_sonucu
        kt.ayarlari_yaz(self.klasor, self.json_ayar)
        if sorunlar:
            self._olay("on_kontrol_sorunu", "; ".join(sorunlar))
            self._uyar(f"Sensör sorunu: {'; '.join(sorunlar)}. Sensörü düzeltip testi yeniden başlatın.")
            raise TestDurdu("sensör sorunu yüzünden durduruldu")
        ekran.arti()

        # Turlar (2. ve 3. bölüm): ekran_testi_yurut ile aynı zamanlama
        self._durum("suruyor")
        tur_sayisi, aralik, mola, kart_sn = ayar["tur_sayisi"], ayar["aralik_sn"], ayar["mola_sn"], ayar["kart_suresi_sn"]
        i, onceki_tur, sonraki = 0, 1, time.monotonic() + kt.HAZIRLIK_SN
        self.tur = 1
        self._olay("hazirlik")
        self._olay("tur", "1")
        for tur, kod, tampon_mu in self.sira:
            if tur != onceki_tur:
                self._bekle_ana(sonraki, "son_kart")
                ekran.yazi(f"Mola: {tur_sayisi - onceki_tur} tur kaldı",
                           f"{onceki_tur} / {tur_sayisi} tur bitti. Rahatla, ama elektrotlara ve klipse dokunma. "
                           "Birazdan devam ediyor.")
                self._olay("mola", str(onceki_tur))
                self._bekle(mola, "mola")
                ekran.arti()
                onceki_tur, sonraki = tur, time.monotonic() + kt.HAZIRLIK_SN
                self.tur = tur
                self._olay("hazirlik")
                self._olay("tur", str(tur))
            asama = "hazirlik" if tampon_mu else "bekleme"
            self._bekle_ana(sonraki - KARE_DURAKLATMA_SN, asama)
            ekran.kare_duraklat()          # telefonun kamera yüklemesi kartın çizilmesini geciktirmesin
            self._bekle_ana(sonraki, asama)
            while True:
                self._telefonu_bekle()
                gonderim, sonraki = time.time(), time.monotonic() + aralik
                with self._kilit:
                    self.asama = "tampon" if tampon_mu else "kart"
                gosterim = ekran.kart(kod, sure_ms=int(kart_sn * 1000))
                # Kart gösterilemediyse ve telefon kopmuşsa kart kaybolmaz: telefon dönünce,
                # sakinleşmeden sonra aynı kart yeniden gösterilir.
                if gosterim is not None or ekran.bagli_mi():
                    break
                self._olay("gosterilemedi_tekrar", kod)
            with self._kilit:
                sira_no = 0 if tampon_mu else (i := i + 1)
                satir = {"t": f"{(gosterim.t if gosterim else gonderim):.3f}", "sira": sira_no, "tur": tur,
                         "secenek": "tampon" if tampon_mu else kod, "metin": f"Ekranda: {kod}",
                         "iptal": 1 if tampon_mu or gosterim is None else 0}
                if gosterim:
                    satir["gecikme_ms"] = f"{gosterim.gecikme_ms:.0f}"
                    satir["belirsizlik_ms"] = f"{gosterim.belirsizlik_ms:.0f}"
                else:
                    self._uyar(f"Tur {tur}: {kod} ekranda gösterilemedi; sayılmayacak.")
                    self._olay("gosterilemedi", kod)
                self.kayitlar.append(satir)
                self._kartlar.append(kod)
                self.gosterilen = i
                kt.sorulari_yaz(self.klasor, self.kayitlar)
        self._bekle_ana(sonraki, "son_kart")
        ekran.yazi("Test bitti. Teşekkürler!", "Elektrotları ve klipsi çıkarabilirsin.")
        self._olay("bitis")
        self._ekran_ozeti()
        self._durum("bitis")

    def _ekran_ozeti(self) -> None:
        gecikmeler = [float(k["gecikme_ms"]) for k in self.kayitlar if k.get("gecikme_ms")]
        belirsizlikler = [float(k["belirsizlik_ms"]) for k in self.kayitlar if k.get("belirsizlik_ms")]
        self.json_ayar["ekran"] = {
            "gosterilemeyen": sum(1 for k in self.kayitlar if not k.get("gecikme_ms")),
            "gecikme_ms_ortanca": round(st.median(gecikmeler)) if gecikmeler else None,
            "gecikme_ms_en_cok": round(max(gecikmeler)) if gecikmeler else None,
            "belirsizlik_ms_en_cok": round(max(belirsizlikler)) if belirsizlikler else None,
        }
        kt.ayarlari_yaz(self.klasor, self.json_ayar)

    # --- görüntü: kamera test açılınca açılır (ısınma, yüz görünüyor mu); kayıt ve görüntü kalibrasyonu
    # test başladığı anda (kalibrasyonla birlikte, aynı sürede) başlar, test bitince durur ---
    def _kamerayi_ac(self) -> None:
        if self.goruntu is None or self.kamera is None:
            return
        acilis = self.kamera.ac()
        self._kamerayi_biz_actik = acilis.get("durum") == "aciliyor"
        if acilis.get("durum") == "acilamadi":
            self._uyar(f"Kamera açılamadı; görüntü kaydedilmeyecek: {acilis.get('hata')}")

    def _goruntu_kaydina_basla(self) -> None:
        if self.goruntu is None:
            return
        self._olay("goruntu_basladi")
        seri = open(self.klasor / "goruntu.csv", "w", newline="", encoding="utf-8")
        olay = open(self.klasor / "goruntu_olaylari.csv", "w", newline="", encoding="utf-8")
        self._goruntu_dosyalari = (seri, olay, csv.writer(seri), csv.writer(olay))
        self._goruntu_dosyalari[2].writerow(GORUNTU_SUTUNLARI)
        self._goruntu_dosyalari[3].writerow(["t", "tur"])
        self.goruntu.dinleyiciler.append(self._goruntu_geldi)

    def _goruntu_geldi(self, mesaj: dict) -> None:
        v = mesaj.get("vision") or {}
        with self._kilit:
            if self._goruntu_dosyalari is None:
                return
            seri, olay, yaz_seri, yaz_olay = self._goruntu_dosyalari
            yaz_seri.writerow([f"{mesaj['t']:.3f}", int(bool(v.get("face_detected"))), int(bool(mesaj.get("calibrating"))),
                               mesaj.get("vision_score"), v.get("motion"), v.get("blink_rate"),
                               v.get("gaze_away"), v.get("au_events")])
            for t, tur in mesaj.get("olaylar") or []:
                if tur in GORUNTU_OLAYLARI:
                    yaz_olay.writerow([f"{t:.3f}", tur])
            seri.flush()
            olay.flush()
            self._goruntu_sayisi += 1

    def _goruntu_kaydini_bitir(self) -> None:
        if self.goruntu is None:
            return
        if self._goruntu_geldi in self.goruntu.dinleyiciler:
            self.goruntu.dinleyiciler.remove(self._goruntu_geldi)
        with self._kilit:
            dosyalar, self._goruntu_dosyalari = self._goruntu_dosyalari, None
        if dosyalar:
            dosyalar[0].close()
            dosyalar[1].close()
        if self._kamerayi_biz_actik and self.kamera is not None:
            self.kamera.kapat()

    def _sonlandir(self, vt_durum: str, gizli: str | None, durum: str | None = None) -> None:
        """Ölçümleri test klasörüne kopyalar, (bitti ise) değerlendirir ve veri tabanına yazar."""
        sonuc, tepkiler = None, {}
        try:
            if olcumleri_kopyala(self.canli_klasorler, self.klasor, self.baslangic, time.time()) and vt_durum == "bitti":
                sonuc, tepkiler = degerlendir(self.klasor, gizli)
            elif vt_durum == "bitti":
                self.hata = "Test süresince devreden ölçüm gelmedi; değerlendirilemedi."
        except Exception as h:
            self.hata = f"Değerlendirme yapılamadı: {type(h).__name__}: {h}"
        gosterimler = []
        for no, (k, kart) in enumerate(zip(self.kayitlar, self._kartlar), start=1):
            s = tepkiler.get(float(k["t"])) if k["sira"] and not k["iptal"] else None
            gosterimler.append({"no": no, "t": float(k["t"]), "sira": k["sira"], "tur": k["tur"], "kart": kart,
                                "tampon": int(k["secenek"] == "tampon"), "iptal": int(k["iptal"]),
                                "gecikme_ms": float(k["gecikme_ms"]) if k.get("gecikme_ms") else None,
                                "belirsizlik_ms": float(k["belirsizlik_ms"]) if k.get("belirsizlik_ms") else None,
                                "gsr_tepki": s.gsr if s else None, "nabiz_tepki": s.nabiz if s else None})
        vt_sonuc = None
        if sonuc is not None:
            vt_sonuc = {a: sonuc[a] for a in VT_SONUC_ALANLARI}
        try:
            self.vt.kart_testi_kaydet(self.kayit_id, durum=vt_durum, on_kontrol=self.on_kontrol_sonucu,
                                      ekran=self.json_ayar.get("ekran"), gizli_kart=gizli,
                                      gosterimler=gosterimler, olaylar=self.olaylar, sonuc=vt_sonuc)
        except Exception as h:      # dosyalar yerinde; veri tabanı sonra yeniden yazılabilir
            self._uyar(f"Veri tabanına yazılamadı (dosyalar {self.klasor} içinde duruyor): {h}")
        with self._kilit:
            self.sonuc = sonuc
            self.durum, self.asama, self._hedef = durum or vt_durum, None, None


# --- sinyal (arayüzün grafikleri için) ---
PENCERE = (-8.0, 9.0)     # kart ekranı: kart anının 8 sn öncesinden 9 sn sonrasına (6d; görüntü tabanı -8..-2)
ADIM = 0.1                # pencerelerin ortak zaman ızgarası (5 kartın ortalama eğrisi için)
HAZIR_SN = 9.0            # kartın tepkisi kart anından bu kadar sonra hesaplanabilir (4. bölüm)
NABIZ_TUTMA_SN = 3.0      # ızgarada son nabız değeri bu kadar süre geçerli sayılır


def _csv_oku(yol: Path) -> list[dict]:
    try:
        with open(yol, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def klasor_gosterimleri(klasor: Path) -> list[dict]:
    """sorular.csv'deki gösterimler (terminal aracının klasörleri de olur). Tampon kartın adı metinde yazar."""
    gosterimler = []
    for no, r in enumerate(_csv_oku(klasor / "sorular.csv"), start=1):
        kart = r["secenek"] if r["secenek"] not in ("tampon", "isinma") else r["metin"].split(": ", 1)[-1]
        gosterimler.append({"no": no, "t": float(r["t"]), "sira": int(r["sira"]), "tur": int(r["tur"]), "kart": kart,
                            "tampon": int(r["secenek"] in ("tampon", "isinma")), "iptal": int(r["iptal"] or 0)})
    return gosterimler


def sinyal(klasorler: list[Path], gosterimler: list[dict], bas: float, son: float,
           goruntu_klasoru: Path | None = None) -> dict:
    """Testin tamamının GSR ve nabız serisi (GSR saniyede 5 nokta) ve her gösterimin kart penceresi.
    Grafikler içindir; tahmin her zaman ham kayıttan kart_testi.kart_degerlendir ile hesaplanır."""
    gsr_t, gsr_v, atimlar = [], [], []
    for k in klasorler:
        for r in _csv_oku(k / "olcumler.csv"):
            if r.get("gsr_mv"):
                t = float(r["t"])
                if bas - PAY_SN <= t <= son + PAY_SN:
                    gsr_t.append(t)
                    gsr_v.append(float(r["gsr_mv"]))
        atimlar += [float(r["t"]) for r in _csv_oku(k / "atimlar.csv") if r.get("t")]
    atimlar = sorted(t for t in atimlar if bas - PAY_SN <= t <= son + PAY_SN)
    nabiz_t, nabiz_v = kd.temiz_nabiz(atimlar)
    simdi = time.time()
    izgara = [round(PENCERE[0] + i * ADIM, 1) for i in range(round((PENCERE[1] - PENCERE[0]) / ADIM) + 1)]

    def gsr_degeri(t):
        i = bisect.bisect_left(gsr_t, t)
        aday = [j for j in (i - 1, i) if 0 <= j < len(gsr_t) and abs(gsr_t[j] - t) <= 0.05]
        return min(aday, key=lambda j: abs(gsr_t[j] - t), default=None)

    def nabiz_degeri(t):
        i = bisect.bisect_right(nabiz_t, t) - 1
        return round(nabiz_v[i], 1) if i >= 0 and t - nabiz_t[i] <= NABIZ_TUTMA_SN else None

    g_seri, g_olaylar = goruntu_oku(goruntu_klasoru) if goruntu_klasoru else ([], [])
    pencereler = []
    for g in gosterimler:
        t = g["t"]
        gsr = [None if (j := gsr_degeri(t + x)) is None else gsr_v[j] for x in izgara]
        hazir = simdi >= t + HAZIR_SN
        pencereler.append({
            **g, "hazir": hazir,
            "gsr_tepki": kd.gsr_tepkisi(gsr_t, gsr_v, t) if hazir else None,
            "nabiz_tepki": kd.nabiz_tepkisi(nabiz_t, nabiz_v, t) if hazir else None,
            "gsr": gsr, "nabiz": [nabiz_degeri(t + x) for x in izgara],
            # Görüntü (tahmine girmez): penceredeki olaylar kart anına göre ve tepki
            "goruntu_olaylari": [[round(o[0] - t, 2), o[1]] for o in g_olaylar if PENCERE[0] <= o[0] - t <= PENCERE[1]],
            "goruntu_tepki": goruntu_tepkisi(g_seri, g_olaylar, t) if hazir and g_seri else None,
        })
    return {
        "bas": bas,
        "gsr": [[round(t - bas, 2), v] for i, (t, v) in enumerate(zip(gsr_t, gsr_v)) if i % 10 == 0],
        "nabiz": [[round(t - bas, 2), round(b, 1)] for t, b in zip(nabiz_t, nabiz_v)],
        "izgara": izgara,
        "pencereler": {"gsr_once": kd.GSR_ONCE, "gsr_sonra": kd.GSR_SONRA,
                       "nabiz_once": kd.NABIZ_ONCE, "nabiz_sonra": kd.NABIZ_SONRA,
                       "goruntu_once": GORUNTU_ONCE, "goruntu_sirasinda": GORUNTU_SIRASINDA, "goruntu_sonra": GORUNTU_SONRA},
        "goruntu": {"seri": [[round(t - bas, 2), y, h] for t, y, h in g_seri if t >= bas],
                    "olaylar": [[round(t - bas, 2), tur] for t, tur in g_olaylar if t >= bas]},
        "gosterimler": pencereler,
    }


def test_sinyali(kayit_id: str) -> dict | None:
    """Etkin test için canlı kayıttan, biten test için test klasöründen. Ham sinyal veri tabanında
    tutulmadığı için (7e) klasör bu bilgisayarda yoksa None."""
    test = _aktif
    if test is not None and test.kayit_id == kayit_id and test.durum not in ("bitti", "iptal", "hata"):
        with test._kilit:
            gosterimler = [{"no": no, "t": float(k["t"]), "sira": k["sira"], "tur": k["tur"], "kart": kart,
                            "tampon": int(k["secenek"] == "tampon"), "iptal": int(k["iptal"])}
                           for no, (k, kart) in enumerate(zip(test.kayitlar, test._kartlar), start=1)]
            klasorler = list(test.canli_klasorler)
        return sinyal(klasorler, gosterimler, test.baslangic, time.time(), test.klasor)
    klasor = TEST_DIZINI / kayit_id
    if not (klasor / "olcumler.csv").exists():
        return None
    gosterimler = klasor_gosterimleri(klasor)
    bas = gosterimler[0]["t"] - PAY_SN if gosterimler else 0.0
    son = gosterimler[-1]["t"] + PAY_SN if gosterimler else time.time()
    try:
        bas = json.loads((klasor / "kart_testi.json").read_text(encoding="utf-8")).get("baslangic", bas)
    except (OSError, ValueError):
        pass
    return sinyal([klasor], gosterimler, bas, son, klasor)


def yeniden_degerlendir(vt, kayit_id: str, gizli: str | None) -> dict:
    """Biten testi klasöründen yeniden değerlendirir (ör. gerçek kart sonradan girildi) ve kaydeder."""
    klasor = TEST_DIZINI / kayit_id
    test = vt.kart_testi_getir(kayit_id, ayrintili=True)
    if test is None:
        raise LookupError("kart testi bulunamadı")
    if test["durum"] != "bitti":
        raise ValueError("yalnızca biten test yeniden değerlendirilir")
    if not (klasor / "olcumler.csv").exists():
        raise LookupError("test klasörü bu bilgisayarda yok (ham ölçümler yalnızca ölçümün yapıldığı bilgisayarda)")
    if gizli:
        eslesen = [k for k in test["kartlar"] if kt.ayni_kart_var_mi(gizli, [k])]
        if not eslesen:
            raise ValueError(f"'{gizli}' testteki kartlardan biri değil")
        gizli = eslesen[0]
    sonuc, tepkiler = degerlendir(klasor, gizli)
    for g in test["gosterimler"]:
        s = tepkiler.get(g["t"]) if g["sira"] and not g["iptal"] else None
        g["gsr_tepki"], g["nabiz_tepki"] = (s.gsr, s.nabiz) if s else (None, None)
    vt.kart_testi_kaydet(kayit_id, durum="bitti", on_kontrol=test["on_kontrol"], ekran=test["ekran"], gizli_kart=gizli,
                         gosterimler=test["gosterimler"], olaylar=test["olaylar"],
                         sonuc={a: sonuc[a] for a in VT_SONUC_ALANLARI})
    return sonuc


# --- tek etkin test ---
_aktif: KartTesti | None = None
_aktif_kilit = threading.Lock()


def yeni_test(vt, kisi_kodu: str, degisiklik: dict | None = None, **ek) -> KartTesti:
    global _aktif
    with _aktif_kilit:
        if _aktif is not None and _aktif.durum not in ("bitti", "iptal", "hata"):
            raise ValueError("sürmekte olan bir kart testi var; önce onu bitirin ya da durdurun")
        _aktif = KartTesti(vt, kisi_kodu, degisiklik, **ek)
        return _aktif


def aktif_test() -> KartTesti | None:
    return _aktif
