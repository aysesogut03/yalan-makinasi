# GÖRÜNTÜ İŞLEME BAĞLANTISI
#
# Görüntü işleme (goruntu_isleme/server.py) ayrı bir süreçtir ve saniyede bir yüz değerlerini
# yayınlar. Bu dosya:
#   1. O sunucuyu saniyede bir okur (GET /latest) ve son değeri arayüze aktarır.
#   2. Bir oturum açıkken değerleri veritabanına (goruntu_olcumleri) yazar.
#   3. Oturum bitince her sorudan sonraki görüntü tepkisini hesaplar.
#
# Görüntü sunucusunun adresi: backend/.env'de GORUNTU_URL (varsayılan http://127.0.0.1:8001).
# Görüntü sunucusu kapalıysa backend normal çalışır; yalnızca görüntü değerleri boş kalır.
#
# Görüntü işleme yalan hükmü vermez (goruntu_isleme/README.md, 6. bölüm). Buradaki "tepki",
# kişinin oturumdaki normal davranışına göre sapmadır; karar puanlamanın işidir.

import json
import os
import threading
import time
import urllib.error
import urllib.request
from statistics import mean, pstdev

GORUNTU_URL = os.environ.get("GORUNTU_URL", "http://127.0.0.1:8001").rstrip("/")
OKUMA_ARALIGI = 1.0    # sn; görüntü sunucusu da saniyede bir yeni değer üretir
BAGLI_SAYILMA = 3.0    # sn; bu süre yeni değer gelmezse "bağlı değil"
TOPLU_YAZMA = 5        # bu kadar satır birikince veritabanına yazılır (uzak veritabanında az istek)

# Tepki penceresi: görüntü özellikleri 10 sn'lik pencerelerle hesaplanır, yani soru anındaki
# davranış ancak sonraki ~10 sn'deki değerlere yansır.
TEPKI_BAS, TEPKI_SON = 1.0, 10.0
TEPKI_Z_ESIGI = 1.0
SKOR_STD_TABANI = 0.05     # ifade skoru neredeyse sabitse küçük dalgalanma "tepki" sayılmasın
KIRPMA_STD_TABANI = 3.0    # kırpma/dk için aynı amaç
# Bakış kaçırma: her satır son 10 sn'deki kaçırma sayısıdır; sorudan ~10 sn sonraki satır tam
# olarak soru anından sonraki 10 sn'yi sayar.
BAKIS_GECIKME, BAKIS_TOLERANS = 10.0, 1.5
BAKIS_STD_TABANI = 0.5


def _satira_cevir(mesaj: dict) -> dict | None:
    """Görüntü sunucusunun JSON'unu goruntu_olcumleri satırına çevirir."""
    v = mesaj.get("vision")
    if not isinstance(v, dict) or not isinstance(mesaj.get("t"), (int, float)):
        return None
    ozellik = mesaj.get("features") or {}
    return {
        "t": float(mesaj["t"]),
        "yuz_var": 1 if v.get("face_detected") else 0,
        "kalibrasyon": 1 if mesaj.get("calibrating") else 0,
        "ifade_skoru": mesaj.get("vision_score"),
        "kirpma_dk": v.get("blink_rate"),
        "kirpma_ms": v.get("blink_ms"),
        "bakis_kacirma": v.get("gaze_away"),
        "bakis_yonu": v.get("gaze_dir"),
        "mikro_ifade": v.get("au_events"),
        "yuze_dokunma": 1 if v.get("face_touch") else 0,
        "dokunma_bolgesi": v.get("touch_region"),
        "bas_jesti": v.get("head_gesture"),
        "hareket": v.get("motion"),
        "gulumseme_std": ozellik.get("smile_std"),
        "kas_catma_std": ozellik.get("furrow_std"),
    }


class GoruntuIstemcisi:
    """Görüntü sunucusunu arka planda okur; oturum açıkken değerleri kaydeder."""

    def __init__(self, vt, adres: str = GORUNTU_URL):
        self.vt = vt
        self.adres = adres
        self.son: dict | None = None
        self.hata: str | None = None        # görüntü sunucusu açık ama kamera açılamadıysa nedeni
        # Kamera kaynağı: "kamera" (bilgisayar), "adres" (telefon uygulaması), "tarayici" (telefonun tarayıcısı)
        self.kaynak: dict = {"kaynak": None, "telefon_url": None, "telefon_bagli": None}
        self._sunucu_alinma = 0.0
        self._son_alinma = 0.0
        self._son_t = None
        self._oturum_id: int | None = None
        self._tampon: list[dict] = []
        self._kayitli = 0
        self._kalibrasyon_istegi = False   # kamera hazır olunca kalibrasyon başlatılacak
        self._kalibrasyon_suresi: float | None = None
        self.dinleyiciler: list = []        # her yeni değer bunlara da verilir (ör. kart testi kaydı)
        self._kilit = threading.Lock()
        self._dur = threading.Event()
        self._is = None

    # --- yaşam döngüsü ---
    def baslat(self):
        if self._is is None:
            self._is = threading.Thread(target=self._dongu, name="goruntu", daemon=True)
            self._is.start()

    def durdur(self):
        self._dur.set()
        self.bosalt()

    # --- durum ---
    @property
    def bagli(self) -> bool:
        return time.time() - self._son_alinma < BAGLI_SAYILMA

    @property
    def kayit_oturum_id(self) -> int | None:
        return self._oturum_id

    def durum(self) -> dict:
        return {
            "bagli": self.bagli,
            "adres": self.adres,
            "video_url": f"{self.adres}/video",
            "kayit_oturum_id": self._oturum_id,
            "kaydedilen": self._kayitli,
            "kalibrasyon_bekliyor": self._kalibrasyon_istegi,
            "son": self.son if self.bagli else None,
            "sunucu_acik": time.time() - self._sunucu_alinma < BAGLI_SAYILMA,
            "hata": self.hata if time.time() - self._sunucu_alinma < BAGLI_SAYILMA else None,
            **(self.kaynak if time.time() - self._sunucu_alinma < BAGLI_SAYILMA
               else {"kaynak": None, "telefon_url": None, "telefon_bagli": None}),
            "telefon_qr_url": f"{self.adres}/telefon-qr.png",
        }

    # --- kayıt ---
    def kayda_basla(self, oturum_id: int):
        with self._kilit:
            if self._oturum_id == oturum_id:
                return
        self.bosalt()
        with self._kilit:
            self._oturum_id = oturum_id
            self._kayitli = 0

    def kaydi_durdur(self, oturum_id: int | None = None):
        """Oturum bitince çağrılır; tampondaki satırlar yazılır. oturum_id verilirse
        yalnızca o oturum kaydediliyorsa durdurur."""
        if oturum_id is not None and self._oturum_id != oturum_id:
            return
        self.bosalt()
        with self._kilit:
            self._oturum_id = None

    def kalibrasyon_iste(self, sure: float | None = None):
        """Kamera değer vermeye başlayınca (gerekirse açılmasını bekleyerek) kalibrasyonu başlatır.
        sure: testin (sensörlerin) kalibrasyon süresi; görüntü de aynı sürede kalibre olur."""
        self._kalibrasyon_suresi = sure
        self._kalibrasyon_istegi = True

    def kalibre_et(self, sure: float | None = None) -> bool:
        adres = f"{self.adres}/calibrate" + (f"?sure={sure:g}" if sure else "")
        try:
            istek = urllib.request.Request(adres, method="POST", data=b"")
            with urllib.request.urlopen(istek, timeout=2) as yanit:
                return yanit.status == 200
        except (urllib.error.URLError, OSError):
            return False

    # --- telefonun kart sayfasındaki ön kamera ---
    def tarayici_kamerasi(self) -> bool:
        """Görüntü sunucusu açık ve kareyi telefonun tarayıcısından mı bekliyor (--camera tarayici)?"""
        return time.time() - self._sunucu_alinma < BAGLI_SAYILMA and self.kaynak.get("kaynak") == "tarayici"

    def kare_gonder(self, jpeg: bytes) -> None:
        """Kart sayfasından gelen kareyi görüntü sunucusuna iletir; hata sessizce yutulur (test sürer)."""
        try:
            istek = urllib.request.Request(f"{self.adres}/kare", data=jpeg, method="POST",
                                           headers={"Content-Type": "image/jpeg"})
            urllib.request.urlopen(istek, timeout=1).close()
        except (urllib.error.URLError, OSError):
            pass

    # --- iç işler ---
    def _oku(self) -> dict | None:
        try:
            with urllib.request.urlopen(f"{self.adres}/latest", timeout=0.8) as yanit:
                return json.loads(yanit.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError):
            return None

    def _dongu(self):
        while not self._dur.is_set():
            mesaj = self._oku()
            if mesaj is not None:
                self._sunucu_alinma = time.time()
                self.hata = mesaj.get("hata") if mesaj.get("status") in ("kamera_yok", "telefon_bekleniyor") else None
                self.kaynak = {k: mesaj.get(k) for k in ("kaynak", "telefon_url", "telefon_bagli")}
                if mesaj.get("status") == "telefon_bekleniyor":
                    self.son, self._son_alinma = None, 0.0   # telefon koptuysa eski değerler canlıymış gibi gösterilmez
            if mesaj is not None and mesaj.get("tur") == "goruntu":
                self.son = mesaj
                self._son_alinma = time.time()
                if self._kalibrasyon_istegi and self.kalibre_et(self._kalibrasyon_suresi):
                    self._kalibrasyon_istegi = False
                if mesaj.get("t") != self._son_t:      # aynı değeri iki kez yazma
                    self._son_t = mesaj.get("t")
                    self._kaydet(mesaj)
                    for dinleyici in list(self.dinleyiciler):
                        try:
                            dinleyici(mesaj)
                        except Exception as hata:   # bir dinleyicinin hatası okumayı durdurmasın
                            print("Görüntü dinleyicisi hata verdi:", hata)
            self._dur.wait(OKUMA_ARALIGI)

    def _kaydet(self, mesaj: dict):
        if self._oturum_id is None or mesaj.get("blind"):
            return
        satir = _satira_cevir(mesaj)
        if satir is None:
            return
        with self._kilit:
            self._tampon.append(satir)
            dolu = len(self._tampon) >= TOPLU_YAZMA
        if dolu:
            self.bosalt()

    def bosalt(self):
        with self._kilit:
            oturum_id, satirlar, self._tampon = self._oturum_id, self._tampon, []
        if oturum_id is None or not satirlar:
            return
        try:
            self._kayitli += self.vt.goruntu_ekle(oturum_id, satirlar)
        except Exception as hata:   # veritabanı geçici olarak yoksa ölçüm durmasın
            print("Görüntü değerleri kaydedilemedi:", hata)


# --- ANALİZ ---

def _gecerli(satir: dict) -> bool:
    return bool(satir.get("yuz_var")) and not satir.get("kalibrasyon")


def _ort(degerler):
    degerler = [d for d in degerler if isinstance(d, (int, float))]
    return mean(degerler) if degerler else None


def _std(degerler):
    degerler = [d for d in degerler if isinstance(d, (int, float))]
    return pstdev(degerler) if len(degerler) >= 2 else None


def _yuvarla(v, basamak=3):
    return None if v is None else round(v, basamak)


def oturumu_analiz_et(oturum: dict, satirlar: list[dict]) -> dict:
    """Görüntü değerlerinden zaman serisi, normal değerler ve soru soru tepki çıkarır.

    Normal değerler: ilk asıl sorudan önceki geçerli satırlar (dinlenme, nötr ve kontrol
    soruları). Asıl soru yoksa bütün oturum. Tepki: sorudan 1-10 sn sonraki ortalama ifade
    skorunun ya da soru sonrası 10 sn'deki
    göz kaçırma sayısının normalden z-skoru olarak sapması (hangisi büyükse).
    """
    bas = oturum["baslangic"]
    sorular = oturum.get("sorular") or []
    seri = [{
        "t": round(s["t"] - bas, 2),
        "skor": s["ifade_skoru"],
        "kirpma": s["kirpma_dk"],
        "bakis": s["bakis_kacirma"],
        "mikro": s["mikro_ifade"],
        "hareket": s["hareket"],
        "yuz": bool(s["yuz_var"]),
        "dokunma": bool(s["yuze_dokunma"]),
    } for s in satirlar]

    gecerli = [s for s in satirlar if _gecerli(s)]
    ilk_asil = min((q["t"] for q in sorular if q["tur"] == "asil"), default=None)
    normal_satir = [s for s in gecerli if ilk_asil is None or s["t"] < ilk_asil] or gecerli
    n_skor = _ort(s["ifade_skoru"] for s in normal_satir)
    n_skor_std = _std(s["ifade_skoru"] for s in normal_satir)
    n_kirpma = _ort(s["kirpma_dk"] for s in normal_satir)
    n_kirpma_std = _std(s["kirpma_dk"] for s in normal_satir)
    n_bakis = _ort(s["bakis_kacirma"] for s in normal_satir)
    n_bakis_std = _std(s["bakis_kacirma"] for s in normal_satir)

    soru_sonuclari = []
    for q in sorular:
        pencere = [s for s in satirlar if q["t"] + TEPKI_BAS <= s["t"] <= q["t"] + TEPKI_SON]
        gecerli_p = [s for s in pencere if _gecerli(s)]
        skor = _ort(s["ifade_skoru"] for s in gecerli_p)
        kirpma = _ort(s["kirpma_dk"] for s in gecerli_p)
        z = None
        if skor is not None and n_skor is not None:
            z = (skor - n_skor) / max(n_skor_std or 0, SKOR_STD_TABANI)
        kirpma_z = None
        if kirpma is not None and n_kirpma is not None:
            kirpma_z = (kirpma - n_kirpma) / max(n_kirpma_std or 0, KIRPMA_STD_TABANI)
        # Soru anından sonraki 10 sn'de kaç kez göz kaçırdı, kişinin normaline göre
        bakis_z = None
        aday = [s for s in gecerli if abs(s["t"] - q["t"] - BAKIS_GECIKME) <= BAKIS_TOLERANS
                and isinstance(s["bakis_kacirma"], (int, float))]
        if aday and n_bakis is not None:
            en_yakin = min(aday, key=lambda s: abs(s["t"] - q["t"] - BAKIS_GECIKME))
            bakis_z = (en_yakin["bakis_kacirma"] - n_bakis) / max(n_bakis_std or 0, BAKIS_STD_TABANI)
        # Görüntü tepkisi: ifade hareketliliği ya da göz kaçırma, hangisi normalden daha çok saptıysa
        tepki_z = max((x for x in (z, bakis_z) if x is not None), default=None)
        jestler = [s["bas_jesti"] for s in pencere if s.get("bas_jesti")]
        bolgeler = [s["dokunma_bolgesi"] for s in pencere if s.get("yuze_dokunma") and s.get("dokunma_bolgesi")]
        uyarilar = []
        if pencere and len(gecerli_p) < len(pencere) / 2:
            uyarilar.append("yüz çoğunlukla görünmedi")
        if not pencere:
            uyarilar.append("görüntü kaydı yok")
        soru_sonuclari.append({
            "sira": q["sira"],
            "tur": q["tur"],
            "metin": q["metin"],
            "t": round(q["t"] - bas, 2),
            "ifade_skoru": _yuvarla(skor),
            "ifade_z": _yuvarla(z, 2),
            "kirpma_dk": _yuvarla(kirpma, 1),
            "kirpma_z": _yuvarla(kirpma_z, 2),
            "bakis_z": _yuvarla(bakis_z, 2),
            "tepki_z": _yuvarla(tepki_z, 2),
            "bakis_kacirma": max((s["bakis_kacirma"] or 0 for s in pencere), default=None),
            "mikro_ifade": max((s["mikro_ifade"] or 0 for s in pencere), default=None),
            "yuze_dokunma": any(s.get("yuze_dokunma") for s in pencere),
            "dokunma_bolgesi": bolgeler[-1] if bolgeler else None,
            "bas_jesti": jestler[-1] if jestler else None,
            "yuz_orani": _yuvarla(len(gecerli_p) / len(pencere), 2) if pencere else None,
            "tepki_var": None if tepki_z is None else tepki_z >= TEPKI_Z_ESIGI,
            "uyarilar": uyarilar,
        })

    asil = [s for s in soru_sonuclari if s["tur"] == "asil" and s["tepki_var"] is not None]
    return {
        "satir_sayisi": len(satirlar),
        "yuz_orani": _yuvarla(sum(1 for s in satirlar if s["yuz_var"]) / len(satirlar), 2) if satirlar else None,
        "normal": {
            "ifade_skoru": _yuvarla(n_skor), "ifade_skoru_std": _yuvarla(n_skor_std),
            "kirpma_dk": _yuvarla(n_kirpma, 1), "kirpma_dk_std": _yuvarla(n_kirpma_std, 1),
            "bakis_kacirma": _yuvarla(n_bakis, 2), "bakis_kacirma_std": _yuvarla(n_bakis_std, 2),
            "satir": len(normal_satir),
        },
        "ortalama": {
            "ifade_skoru": _yuvarla(_ort(s["ifade_skoru"] for s in gecerli)),
            "kirpma_dk": _yuvarla(_ort(s["kirpma_dk"] for s in gecerli), 1),
            "hareket": _yuvarla(_ort(s["hareket"] for s in gecerli)),
        },
        "toplam_dokunma": sum(1 for i, s in enumerate(satirlar)
                              if s["yuze_dokunma"] and (i == 0 or not satirlar[i - 1]["yuze_dokunma"])),
        "asil_soru": len(asil),
        "tepkili_asil": sum(1 for s in asil if s["tepki_var"]),
        "esik_z": TEPKI_Z_ESIGI,
        "pencere_sn": [TEPKI_BAS, TEPKI_SON],
        "seri": seri,
        "sorular": soru_sonuclari,
    }
