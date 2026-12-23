# SORU-CEVAP OTURUMU: ölçümün başlaması, kalibrasyonu, bitişi, analizi ve grafik verisi.
#
# HTTP'yi bilmez (uçlar: uclar/oturumlar.py). Veri tabanı, görüntü istemcisi, kamera ve kayıt klasörü
# dışarıdan verilir; testte yerlerine sahteleri konabilir.

import time
from pathlib import Path

import analiz
import ayarlar
import goruntu
import sinyal_arsivi
import veri_seti
from kayit_okuyucu import en_guncel_oturum, oturum_ozeti

# Canlı soru sonucu: GSR/nabız penceresi ve soru sonrası 10 sn'lik göz kaçırma sayımı kapanınca
SORU_BEKLEME_SN = max(analiz.SORU_PENCERE_SN, goruntu.BAKIS_GECIKME + 1.0)


class OturumServisi:
    def __init__(self, vt, *, goruntu, kamera, kayit_dizini: Path):
        self._vt, self._goruntu, self._kamera = vt, goruntu, kamera
        self._kayit_dizini_yolu = kayit_dizini

    def olcumu_baslat(self, oturum: dict) -> dict:
        """Kamera açılır (kapalıysa), görüntü bu oturuma yazılır ve kamera hazır olunca görüntü
        kalibrasyonu sensörlerinkiyle aynı sürede başlar. Kameranın durumunu döner."""
        self._goruntu.kayda_basla(oturum["id"])
        durum = self._kamera.ac()
        # Sayfa yenilenip aynı oturuma dönüldüyse (kalibrasyon kayıtlı) görüntü yeniden kalibre edilmez
        if durum["durum"] != "acilamadi" and oturum.get("kalibrasyon_son") is None:
            self._goruntu.kalibrasyon_iste(ayarlar.oku()["olcum"]["kalibrasyon_sn"])
        return durum

    def kalibrasyonu_bitir(self, oturum: dict, sure_sn: float) -> dict | None:
        """Kalibrasyon aralığını bilgisayar saatiyle damgalar (CSV'lerle aynı saat) ve kişinin normal
        değerlerini hemen yazar: Canlı Ölçüm, canlı değerlerin normalden ne kadar saptığını gösterir.
        Oturum sonundaki analiz aynı aralıktan yeniden hesaplar."""
        kayit_id, son = oturum["kayit_id"], time.time()
        bas = max(oturum["baslangic"], son - sure_sn)
        self._vt.kalibrasyon_kaydet(kayit_id, bas, son)
        self._klasoru_tamamla(oturum)
        if not oturum.get("klasor_adi"):
            return None
        normal = analiz.kalibrasyonu_hesapla(self._kayit_dizini_yolu / oturum["klasor_adi"], bas, son)
        self._vt.oturum_guncelle(kayit_id, **{a: normal[a] for a in
                                              ("normal_gsr", "normal_gsr_std", "normal_bpm", "normal_bpm_std")})
        return normal

    def bitir(self, oturum: dict, alanlar: dict) -> tuple[dict | None, str | None]:
        """Oturumu kapatır, ham ölçümü ortak veri tabanına yükler ve analiz eder. Analiz yapılamazsa
        (ör. soru yok, ölçüm yok) oturum yine kaydedilir, nedeni ikinci değerdir."""
        self._klasoru_tamamla(oturum)
        self._goruntu.kaydi_durdur(oturum["id"])
        self._kamera.kapat()
        guncel = self._vt.oturum_guncelle(oturum["kayit_id"], bitir=True, **alanlar)
        self._sinyal_yukle(guncel)
        return self.analiz_et(guncel["id"])

    def analiz_et(self, oturum_id: int) -> tuple[dict | None, str | None]:
        """Oturumu analiz edip yazar: (sonuç, None) ya da yapılamadıysa (None, nedeni)."""
        oturum = self._vt.oturum_getir(oturum_id=oturum_id, sorularla=True)
        try:
            sonuc = self._hesapla(oturum, self._dizin(oturum))
        except analiz.AnalizHatasi as h:
            if oturum["durum"] == "bitti":
                veri_seti.kaydet(self._vt, oturum_id, None, str(h), self._kalibrasyon_ortalamalari(oturum))
            return None, str(h)
        analiz.sonuclari_kaydet(self._vt, oturum, sonuc)
        if oturum["durum"] == "bitti":
            veri_seti.kaydet(self._vt, oturum_id, sonuc)
        return sonuc, None

    def soru_sonucu(self, oturum: dict, sira: int) -> dict | None:
        """Ölçüm sürerken tek sorunun anlık sonucu; soru yoksa None. Soru sorulduktan SORU_BEKLEME_SN
        sonra hazır olur, o zamana kadar "bekleniyor" döner. Analiz, tepki penceresi kapanmış bütün
        sorularla yapılır (kalibrasyon, gürültü ve kontrol soruları kıyası için). Veri tabanına yazılmaz;
        oturum bitince bütün oturum analiz edilip yazılır."""
        soru = next((s for s in oturum["sorular"] if s["sira"] == sira), None)
        if soru is None:
            return None
        simdi = time.time()
        kalan = soru["t"] + SORU_BEKLEME_SN - simdi
        if kalan > 0:
            return {"durum": "bekleniyor", "kalan_sn": int(kalan) + 1}
        self._klasoru_tamamla(oturum)
        # Penceresi henüz kapanmamış sorular yarım veriyle hesaplanmasın
        oturum["sorular"] = [s for s in oturum["sorular"] if s["t"] + SORU_BEKLEME_SN <= simdi]
        self._goruntu_tamponunu_yaz(oturum["id"])
        try:
            sonuc = self._hesapla(oturum, self._kayit_dizini_yolu)
        except analiz.AnalizHatasi as h:
            return {"durum": "hata", "mesaj": str(h)}
        s = next(x for x in sonuc["sorular"] if x["sira"] == sira)
        return {
            "durum": "hazir", "sira": sira, "tur": s["tur"], "karar": s["karar"], "skor": s["skor"],
            "tepki_var": s["tepki_var"], "gsr_z": s["gsr_z"], "nabiz_z": s["nabiz_z"], "goruntu_z": s["goruntu_z"],
            "asil_esigi": sonuc["asil_esigi"], "kalibrasyon": sonuc["kalibrasyon"],
            "uyarilar": s["uyarilar"] + sonuc["uyarilar"],
        }

    def sinyal(self, oturum: dict) -> dict | None:
        """Oturum Özeti grafiği: GSR saniyede 5 nokta, nabız her temiz atımda, soruların zamanı (oturum
        başından saniye). Ölçüm kaydı ne bu bilgisayarda ne ortak veri tabanındaysa None."""
        klasor = self._klasor(oturum)
        if klasor is None:
            return None
        bas = oturum["baslangic"]
        son = oturum.get("bitis") or time.time()
        gsr_t, gsr_v, atimlar, _ = analiz.sinyalleri_oku(klasor, bas, son)
        return {
            "gsr": [{"t": round(t - bas, 2), "mv": v} for i, (t, v) in enumerate(zip(gsr_t, gsr_v)) if i % 10 == 0],
            "nabiz": [{"t": round(t - bas, 2), "bpm": round(b, 1)} for t, b in analiz.temiz_nabiz(atimlar)],
            "sorular": [{"sira": q["sira"], "tur": q["tur"], "metin": q["metin"], "t": round(q["t"] - bas, 2),
                         "tepki_var": q.get("tepki_var")} for q in oturum.get("sorular", [])],
        }

    def sinyal_ozeti(self, oturum: dict) -> dict | None:
        klasor = self._klasor(oturum)
        return None if klasor is None else oturum_ozeti(klasor)

    def goruntu_analizi(self, oturum: dict) -> dict:
        self._goruntu_tamponunu_yaz(oturum["id"])
        return goruntu.oturumu_analiz_et(oturum, self._vt.goruntu_olcumleri(oturum["id"]))

    def eksik_sinyalleri_yukle(self) -> None:
        """Bu bilgisayarda ölçülüp ham verisi henüz ortak veri tabanına çıkmamış oturumlar (açılışta)."""
        try:
            sayi = sinyal_arsivi.eksikleri_yukle(self._vt, self._kayit_dizini_yolu)
        except Exception as h:
            print("Ham ölçümler veri tabanına yüklenemedi:", h)
            return
        if sayi:
            print(f"Ham ölçümler veri tabanına yüklendi: {sayi} oturum")

    # --- iç işler ---
    def _klasor(self, oturum: dict) -> Path | None:
        """Oturumun CSV klasörü: bu bilgisayar ya da ortak veri tabanından inen kopya; yoksa None."""
        if not oturum.get("klasor_adi"):
            return None
        klasor = self._dizin(oturum) / oturum["klasor_adi"]
        return klasor if klasor.is_dir() else None

    def _dizin(self, oturum: dict) -> Path:
        return sinyal_arsivi.kayit_dizini(self._vt, oturum, self._kayit_dizini_yolu)

    def _klasoru_tamamla(self, oturum: dict) -> None:
        """Oturum açılırken veri akmıyorduysa (okuyucu sonradan başlatıldı ya da kart sustu) ölçümün
        klasörü sonradan bulunur: oturum başladıktan sonra veri yazılmış en son kayıt klasörü."""
        if oturum.get("klasor_adi"):
            return
        klasor = en_guncel_oturum()
        try:
            if klasor is None or (klasor / "olcumler.csv").stat().st_mtime < oturum["baslangic"]:
                return
        except OSError:
            return
        self._vt.oturum_guncelle(oturum["kayit_id"], klasor_adi=klasor.name)
        oturum["klasor_adi"] = klasor.name

    def _sinyal_yukle(self, oturum: dict) -> None:
        try:
            sinyal_arsivi.yukle(self._vt, oturum, self._kayit_dizini_yolu)
        except Exception as h:      # yükleme hatası oturumu bozmaz
            print(f"[sinyal] {oturum['kayit_id']} yüklenemedi (açılışta yeniden denenecek): {h}")

    def _goruntu_tamponunu_yaz(self, oturum_id: int) -> None:
        """Bu oturuma görüntü yazılıyorsa bellekte bekleyen değerler de hesaba girsin."""
        if self._goruntu.kayit_oturum_id == oturum_id:
            self._goruntu.bosalt()

    def _hesapla(self, oturum: dict, dizin: Path) -> dict:
        a = ayarlar.oku()["analiz"]
        return analiz.oturumu_analiz_et(oturum, dizin, self._goruntu_z(oturum),
                                        agirliklar=a["agirliklar"], tepki_esigi=a["tepki_esigi"])

    def _goruntu_z(self, oturum: dict) -> dict:
        """Soru sırası -> görüntü z-skoru (görüntü işleme o oturumda kapalıysa boş)."""
        satirlar = self._vt.goruntu_olcumleri(oturum["id"])
        if not satirlar:
            return {}
        g = goruntu.oturumu_analiz_et(oturum, satirlar)
        return {s["sira"]: s["tepki_z"] for s in g["sorular"] if s["tepki_z"] is not None}

    def _kalibrasyon_ortalamalari(self, oturum: dict) -> dict | None:
        """Analiz yapılamasa da (ör. soru sorulmadı) kalibrasyon aralığının ortalamaları."""
        if not (oturum.get("kalibrasyon_bas") and oturum.get("kalibrasyon_son")):
            return None
        klasor = self._klasor(oturum)
        if klasor is None:
            return None
        return analiz.kalibrasyonu_hesapla(klasor, oturum["kalibrasyon_bas"], oturum["kalibrasyon_son"])
