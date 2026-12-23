# Tek etkin kart testini tutar; biten testleri okur ve yeniden değerlendirir.

import json
import threading
import time
from pathlib import Path

from degerlendirme.kartlar import ayni_kart_var_mi

from .akis import KartTesti
from .kayit import PAY_SN, klasor_gosterimleri
from .sinyal import sinyal
from .sonuc import VT_SONUC_ALANLARI, degerlendir, kayitli_sonucu_tamamla


class KartTestiYoneticisi:
    def __init__(self, vt, *, dizin: Path, ekran_ac, canli_klasor, goruntu=None, kamera=None):
        self._vt, self._dizin = vt, dizin
        self._parcalar = {"dizin": dizin, "ekran_ac": ekran_ac, "canli_klasor": canli_klasor,
                          "goruntu": goruntu, "kamera": kamera}
        self._kilit = threading.Lock()
        self.aktif: KartTesti | None = None

    def yeni_test(self, kisi_kodu: str, degisiklik: dict | None = None) -> KartTesti:
        with self._kilit:
            if self.aktif is not None and not self.aktif.bitti_mi:
                raise ValueError("sürmekte olan bir kart testi var; önce onu bitirin ya da durdurun")
            self.aktif = KartTesti(self._vt, kisi_kodu, degisiklik, **self._parcalar)
            return self.aktif

    def liste(self) -> list[dict]:
        return self._vt.kart_testleri_listele()

    def getir(self, kayit_id: str) -> dict | None:
        test = self._vt.kart_testi_getir(kayit_id, ayrintili=True)
        if test is not None:
            test["sonuc"] = kayitli_sonucu_tamamla(test["sonuc"])
        return test

    def sinyal(self, kayit_id: str) -> dict | None:
        """Etkin test için canlı kayıttan, biten test için test klasöründen. Ham sinyal veri tabanında
        tutulmadığı için klasör bu bilgisayarda yoksa None."""
        test = self.aktif
        if test is not None and test.kayit_id == kayit_id and not test.bitti_mi:
            gosterimler, klasorler = test.canli_gosterimler()
            return sinyal(klasorler, gosterimler, test.baslangic, time.time(), test.klasor)
        klasor = self._dizin / kayit_id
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

    def yeniden_degerlendir(self, kayit_id: str, gizli: str | None) -> dict:
        """Biten testi klasöründen yeniden değerlendirir (ör. gerçek kart sonradan girildi) ve kaydeder."""
        klasor = self._dizin / kayit_id
        test = self._vt.kart_testi_getir(kayit_id, ayrintili=True)
        if test is None:
            raise LookupError("kart testi bulunamadı")
        if test["durum"] != "bitti":
            raise ValueError("yalnızca biten test yeniden değerlendirilir")
        if not (klasor / "olcumler.csv").exists():
            raise LookupError("test klasörü bu bilgisayarda yok (ham ölçümler yalnızca ölçümün yapıldığı bilgisayarda)")
        if gizli:
            eslesen = [k for k in test["kartlar"] if ayni_kart_var_mi(gizli, [k])]
            if not eslesen:
                raise ValueError(f"'{gizli}' testteki kartlardan biri değil")
            gizli = eslesen[0]
        sonuc, tepkiler = degerlendir(klasor, gizli)
        for g in test["gosterimler"]:
            s = tepkiler.get(g["t"]) if g["sira"] and not g["iptal"] else None
            g["gsr_tepki"], g["nabiz_tepki"] = (s.gsr, s.nabiz) if s else (None, None)
        self._vt.kart_testi_kaydet(kayit_id, durum="bitti", on_kontrol=test["on_kontrol"], ekran=test["ekran"], gizli_kart=gizli,
                                   gosterimler=test["gosterimler"], olaylar=test["olaylar"],
                                   sonuc={a: sonuc[a] for a in VT_SONUC_ALANLARI})
        return sonuc
