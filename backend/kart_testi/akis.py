# Kart testinin adımları: telefon bağlanır → kalibrasyon → ön kontrol → turlar → bitiş.
#
# Akış, terminal aracının ekran moduyla (degerlendirme/akis.py) aynı zamanlamayı ve dosyaları kullanır.

import random
import re
import statistics as st
import threading
import time
from pathlib import Path

from degerlendirme.akis import (ARALIK_SN, HAZIRLIK_SN, KALIBRASYON_SN, KART_SURESI_SN, MOLA_SN, SAKINLESME_SN,
                                YONERGE)
from degerlendirme.kartlar import (TUR_SAYISI, VARSAYILAN_KARTLAR, ayni_kart_var_mi, ekran_sirasi, gorunum,
                                   kartlari_oku, oyun_karti_mi)
from degerlendirme.kayit_dosyalari import (ON_KONTROL_SN, ayarlari_yaz, bozulanlari_iptal_et, son_saniyeler,
                                           sorulari_yaz)
from degerlendirme.olcutler import on_kontrol
from kayit_okuyucu import CanliOkuyucu

from .goruntu import GoruntuKaydi
from .kayit import olcumleri_kopyala
from .sonuc import VT_SONUC_ALANLARI, degerlendir

KARE_DURAKLATMA_SN = 1.0   # kart bu kadar sn kala telefon kamera karesi göndermeyi keser (kart çizilince sürer)
# Kararlaştırılan ayarlar (README, 7. bölüm): bütün testlerde aynı; sayılar degerlendirme/ katmanındadır
KARARLAR = {
    "kartlar": kartlari_oku(VARSAYILAN_KARTLAR), "tur_sayisi": TUR_SAYISI, "aralik_sn": ARALIK_SN,
    "kart_suresi_sn": KART_SURESI_SN, "mola_sn": MOLA_SN, "kalibrasyon_sn": KALIBRASYON_SN, "cevap": "sessiz",
}
KISI_KODU = re.compile(r"^[A-Z]{1,3}\d{1,4}$")   # isim değil: K1, K2...
BITMIS = ("bitti", "iptal", "hata")


class TestDurdu(Exception):
    pass


def ayarlari_dogrula(degisiklik: dict | None = None) -> dict:
    """Kararlaştırılan ayarlar; değişiklik verilirse (ör. sahte ESP ile kısa deneme) denetlenip uygulanır."""
    ayar = {**KARARLAR, **(degisiklik or {})}
    ayar["kartlar"] = kartlari_oku(",".join(ayar["kartlar"]))
    if not all(oyun_karti_mi(k) for k in ayar["kartlar"]):
        raise ValueError("kartlar oyun kartı olmalı (ör. \"maça 2\"): tampon kart desteden seçilir")
    if len({gorunum(k) for k in ayar["kartlar"]}) != len(ayar["kartlar"]):
        raise ValueError("iki kart ekranda aynı görünüyor")
    if not 1 <= int(ayar["tur_sayisi"]) <= 8:
        raise ValueError("tur sayısı 1–8 olmalı")
    if ayar["cevap"] not in YONERGE:
        raise ValueError("cevap 'sessiz' ya da 'sesli' olmalı")
    for alan in ("aralik_sn", "kart_suresi_sn", "mola_sn", "kalibrasyon_sn"):
        if float(ayar[alan]) <= 0:
            raise ValueError(f"{alan} sıfırdan büyük olmalı")
    if float(ayar["kart_suresi_sn"]) >= float(ayar["aralik_sn"]):
        raise ValueError("kart süresi kartlar arası süreden kısa olmalı")
    return ayar


class KartTesti:
    """Bir kart testi: hazırlık → kalibrasyon → ön kontrol → turlar → bitiş. Akış ayrı bir iş
    parçacığında yürür; arayüz başlat / bozuldu / bitir ile yönlendirir."""

    def __init__(self, vt, kisi_kodu: str, degisiklik: dict | None = None, *, dizin: Path, ekran_ac, canli_klasor,
                 tohum: int | None = None, goruntu=None, kamera=None):
        """ekran_ac(bildir, kare, kamera_istenir): kişinin ekranını açar; canli_klasor(): veri hattının
        yazmakta olduğu kayıt klasörü (yoksa None); goruntu, kamera: görüntü istemcisi ve kamera süreci."""
        kisi_kodu = (kisi_kodu or "").strip().upper()
        if not KISI_KODU.match(kisi_kodu):
            raise ValueError("kişi kodu K1, K2… biçiminde olmalı (isim yazılmaz)")
        self.vt = vt
        self.kisi_kodu = kisi_kodu
        self.ayar = ayarlari_dogrula(degisiklik)
        self.sira = ekran_sirasi(self.ayar["kartlar"], random.Random(tohum), self.ayar["tur_sayisi"], None)
        self.sayilan = sum(1 for *_, tampon in self.sira if not tampon)
        self.kayit_id = time.strftime("%Y-%m-%d_%H-%M-%S")
        self.klasor = dizin / self.kayit_id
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
        self._canli_klasor = canli_klasor
        self.goruntu, self.kamera = goruntu, kamera
        self._kamerayi_biz_actik = False
        self._goruntu_kaydi = None if goruntu is None else GoruntuKaydi(goruntu, self.klasor)

        # Tek telefon sayfası: kartlar + (görüntü sunucusu telefon kamerası beklerken) arka planda ön kamera
        self.ekran = ekran_ac(bildir=lambda m: self._uyar(m.strip()),
                              kare=goruntu.kare_gonder if goruntu is not None else None,
                              kamera_istenir=lambda: goruntu is not None and goruntu.tarayici_kamerasi())
        try:
            self.klasor.mkdir(parents=True)
            self.json_ayar = {"mod": "ekran", "cevap": self.ayar["cevap"], "kartlar": self.ayar["kartlar"],
                              "tur_sayisi": self.ayar["tur_sayisi"], "kalibrasyon_sn": self.ayar["kalibrasyon_sn"],
                              "aralik_sn": self.ayar["aralik_sn"], "tohum": tohum, "mola_sn": self.ayar["mola_sn"],
                              "kart_suresi_sn": self.ayar["kart_suresi_sn"], "kisi_kodu": kisi_kodu,
                              "kaynak": "backend", "baslangic": round(self.baslangic, 3)}
            ayarlari_yaz(self.klasor, self.json_ayar)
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
            if self._canli_klasor() is None:
                raise ValueError("devreden veri gelmiyor: veri hattı ve ESP bağlı mı?")
            self._basla.set()

    def bozuldu(self) -> int | None:
        """O anki kartı (son gösterilen, aralığı sürmekte olan sayılan kart) bozuldu diye işaretler."""
        with self._kilit:
            k = self.kayitlar[-1] if self.kayitlar else None
            if (k is None or k["sira"] == 0 or k["iptal"]
                    or time.time() - float(k["t"]) > self.ayar["aralik_sn"]):
                return None
            k["iptal"] = 1
            sorulari_yaz(self.klasor, self.kayitlar)
            self._olay("bozuldu", str(k["sira"]))
            return k["sira"]

    def durdur(self) -> None:
        self._dur.set()

    def kapat(self, en_cok_sn: float = 4.0) -> None:
        """Sunucu kapanırken: biten test kaybolmasın. Sonucu açılmamış test değerlendirilip kaydedilir
        (gerçek kart sonradan Oturum Özeti'nden girilir); sürmekte olan test durduruldu diye yazılır."""
        if self.durum == "bitis":
            try:
                self.bitir([], None)
            except ValueError:      # operatör tam o anda sonucu açtı
                pass
        elif not self.bitti_mi:
            self.durdur()
            self._is.join(en_cok_sn)

    def bitir(self, bozulanlar: list[int], gizli: str | None) -> dict:
        """Bitişte: sonradan bildirilen bozulan kartlar ve kişinin gerçek kartı; sonra değerlendirme."""
        with self._kilit:
            if self.durum != "bitis":
                raise ValueError("test henüz bitmedi")
            if gizli:
                eslesen = [k for k in self.ayar["kartlar"] if ayni_kart_var_mi(gizli, [k])]
                if not eslesen:
                    raise ValueError(f"'{gizli}' testteki kartlardan biri değil")
                gizli = eslesen[0]
            iptaller = bozulanlari_iptal_et(self.kayitlar, " ".join(map(str, bozulanlar)))
            for sira in iptaller:
                self._olay("bozuldu", f"{sira} (bitişte bildirildi)")
            sorulari_yaz(self.klasor, self.kayitlar)
            self.durum = "degerlendiriliyor"
        self._sonlandir("bitti", gizli)
        return self.sonuc

    # --- durum (arayüz için) ---
    @property
    def bitti_mi(self) -> bool:
        return self.durum in BITMIS

    def canli_gosterimler(self) -> tuple[list[dict], list[Path]]:
        """Şimdiye kadar gösterilen kartlar ve ölçümlerin yazıldığı canlı klasörler (grafik için)."""
        with self._kilit:
            return ([{"no": no, "t": float(k["t"]), "sira": k["sira"], "tur": k["tur"], "kart": kart,
                      "tampon": int(k["secenek"] == "tampon"), "iptal": int(k["iptal"])}
                     for no, (k, kart) in enumerate(zip(self.kayitlar, self._kartlar), start=1)],
                    list(self.canli_klasorler))

    def ozet(self) -> dict:
        # Ekran bilgisi _kilit'ten ÖNCE okunur: ekran kendi kilidini tutarken bize uyarı (_uyar,
        # _kilit) gönderebilir; ters sırada kilit almak testi dondurabilir.
        acik = not self.bitti_mi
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
                    "bagli": self.goruntu.bagli, "kaydediliyor": self._goruntu_kaydi.suruyor,
                    "yuz_var": bool(((self.goruntu.son or {}).get("vision") or {}).get("face_detected")),
                    "kaydedilen": self._goruntu_kaydi.sayi,
                    # Kamera telefonun tarayıcısındaysa (veri hattındaki gibi) telefon bağlı mı
                    "kaynak": self.goruntu.kaynak.get("kaynak"),
                    "telefon_kamerasi_bagli": self.goruntu.kaynak.get("telefon_bagli")},
                "on_kontrol": self.on_kontrol_sonucu, "uyarilar": list(self.uyarilar),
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
        klasor = self._canli_klasor()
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
        """Telefon kopmuşsa geri gelmesini, sonra SAKINLESME_SN sakinleşmeyi bekler."""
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
                   "Sonra kartlar ekranda birer birer görünecek. " + YONERGE[ayar["cevap"]]
                   + " Rahat otur, kıpırdama, ekrana bak.")
        self._durum("hazir")
        self._olay_bekle(self._basla)

        # Kalibrasyon ve sensör ön kontrolü
        self._durum("kalibrasyon")
        self._olay("kalibrasyon")
        self._goruntu_kaydina_basla()           # görüntü de test başladığı anda başlar
        ekran.arti("Sakin otur, ekrana bak. Birazdan başlıyor.")
        self._bekle(ayar["kalibrasyon_sn"], "kalibrasyon")
        self._olay("on_kontrol")
        klasor = self.canli_klasorler[-1] if self.canli_klasorler else None
        gsr, atim, sure = son_saniyeler(klasor, ON_KONTROL_SN) if klasor else ([], 0, ON_KONTROL_SN)
        sorunlar = on_kontrol(gsr, atim, sure)
        self.on_kontrol_sonucu = {"gsr_ortanca_mv": round(st.median(gsr)) if gsr else None, "atim_sayisi": atim,
                                  "sure_sn": round(sure, 1), "sorunlar": sorunlar}
        self.json_ayar["on_kontrol"] = self.on_kontrol_sonucu
        ayarlari_yaz(self.klasor, self.json_ayar)
        if sorunlar:
            self._olay("on_kontrol_sorunu", "; ".join(sorunlar))
            self._uyar(f"Sensör sorunu: {'; '.join(sorunlar)}. Sensörü düzeltip testi yeniden başlatın.")
            raise TestDurdu("sensör sorunu yüzünden durduruldu")
        ekran.arti()

        # Turlar: ekran_testi_yurut ile aynı zamanlama
        self._durum("suruyor")
        tur_sayisi, aralik, mola, kart_sn = ayar["tur_sayisi"], ayar["aralik_sn"], ayar["mola_sn"], ayar["kart_suresi_sn"]
        i, onceki_tur, sonraki = 0, 1, time.monotonic() + HAZIRLIK_SN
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
                onceki_tur, sonraki = tur, time.monotonic() + HAZIRLIK_SN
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
                sorulari_yaz(self.klasor, self.kayitlar)
        self._bekle_ana(sonraki, "son_kart")
        ekran.yazi("Test bitti. Teşekkürler!", "Elektrotları ve klipsi çıkarabilirsin.")
        self._olay("bitis")
        self._ekran_ozeti()
        # Ölçümler hemen kopyalanır: sonuç açılmadan bilgisayar kapansa bile test klasörü tamdır
        olcumleri_kopyala(self.canli_klasorler, self.klasor, self.baslangic, time.time())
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
        ayarlari_yaz(self.klasor, self.json_ayar)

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
        if self._goruntu_kaydi is not None:
            self._olay("goruntu_basladi")
            self._goruntu_kaydi.basla()

    def _goruntu_kaydini_bitir(self) -> None:
        if self._goruntu_kaydi is None:
            return
        self._goruntu_kaydi.bitir()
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
