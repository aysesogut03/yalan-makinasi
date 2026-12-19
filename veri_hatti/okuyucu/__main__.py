# OKUYUCU: Veri hattının asıl işi. ESP32'den gelen satırları, diğer katmanların
#   anlayacağı kayıtlara çevirir ve onlara teslim eder.
#
# BU DOSYA (okuyucu/__main__.py): Başlangıç dosyası: parçaları kurar ve çalıştırır.
#
# AYRINTI: "python -m okuyucu" yazınca çalışan dosya budur. Dört alt katmanın
#   parçalarını oluşturur, birbirine bağlar ve bandı (hat.py) başlatır. Parçaları
#   birbirine bağlayan tek yer burası olduğu için, örneğin yeni bir alıcı eklemek ya da
#   bağlantıyı değiştirmek yalnızca bu dosyada bir satırı değiştirir. Kayıtlar dosyalara
#   yazılırken aynı anda arayüze de canlı yayınlanır (WebSocket, ws://127.0.0.1:8765);
#   yayın açılamazsa uyarı verilir ve kayıt yine sürer. Kullanım:
#     .venv/bin/python -m okuyucu                                  sahte ESP32'ye bağlanır
#     .venv/bin/python -m okuyucu --adres /dev/cu.usbserial-0001    gerçek ESP32 (macOS)
#     .venv\Scripts\python -m okuyucu --adres COM3                  gerçek ESP32 (Windows)
#     .venv/bin/python -m okuyucu --canli-yok                       arayüze yayın yapmadan
#
#     .venv/bin/python -m okuyucu --adres COM3 --yeniden-dene       kart yoksa kapanma, bekle
#
#   --yeniden-dene ile (baslat.py böyle açar) kart takılı değilse, port başka bir programdaysa
#   (ör. Arduino IDE'nin Seri Monitörü) ya da bağlantı koparsa okuyucu kapanmaz: birkaç saniyede
#   bir yeniden dener ve durumu kayitlar/baglanti.json'a yazar (backend bunu Ayarlar ve Canlı
#   Ölçüm'de gösterir). Bu seçenek olmadan eskisi gibi bağlanamayınca ya da bağlantı kopunca çıkar.
#   Windows'ta başka bir program (ör. kalite/kart_testi.py) okuyucuyu CTRL_BREAK ile durdurur;
#   okuyucu bunu Ctrl+C gibi karşılar, kaydı düzgün kapatır ve portu bırakır.

import argparse
import json
import os
import signal
import sys
import time
from pathlib import Path

from .ayristirma import ProtokolV1Ayristirici
from .baglanti.seri_kaynak import BaglantiKurulamadi, SeriKaynak
from .dagitim import KonsolAlici, OturumKaydedici
from .donusturme import BirimCevirici, MesajDonusturucu, SiraTakipcisi, ZamanEslestirici
from .hat import VeriHatti


class BilgisayarSaati:
    def simdi(self) -> float:
        return time.time()


def _argumanlari_oku(argv: list[str] | None) -> argparse.Namespace:
    komut_satiri = argparse.ArgumentParser(
        prog="python -m okuyucu",
        description="ESP32 satırlarını okur, kayıtlara çevirir ve kaydeder.",
    )
    komut_satiri.add_argument(
        "--adres", default="socket://127.0.0.1:7600",
        help="seri port ya da sahte ESP32 adresi (varsayılan: socket://127.0.0.1:7600)",
    )
    komut_satiri.add_argument("--baud", type=int, default=115200, help="seri port hızı (varsayılan: 115200)")
    komut_satiri.add_argument("--kayit-klasoru", default="kayitlar", help="kayıtların yazılacağı klasör (varsayılan: kayitlar)")
    komut_satiri.add_argument("--gsr-kalibrasyon", type=int, default=None, help="GSR sensörünün kalibrasyon değeri (oturum.json'a yazılır)")
    komut_satiri.add_argument("--sessiz", action="store_true", help="ekrana özet basma")
    komut_satiri.add_argument("--canli-kapi", type=int, default=8765, help="arayüze canlı yayın kapısı (varsayılan: 8765)")
    komut_satiri.add_argument("--canli-yok", action="store_true", help="arayüze canlı yayın yapma")
    komut_satiri.add_argument("--yeniden-dene", action="store_true",
                              help="bağlanamayınca ya da bağlantı kopunca kapanma, birkaç saniyede bir yeniden dene")
    return komut_satiri.parse_args(argv)


def _canli_yayin(kapi: int, komut_alici=None):
    try:
        from .dagitim.websocket_alici import WebSocketAlici

        return WebSocketAlici(port=kapi, komut_alici=komut_alici)
    except (ImportError, RuntimeError) as hata:
        print(f"Arayüze canlı yayın açılamadı, kayıt yine de sürüyor: {hata}", file=sys.stderr)
        return None


YENIDEN_DENEME_SN = 3
PYTHON_KOMUTU = "python" if os.name == "nt" else "python3"


class _KomutYonlendirici:
    """Backend'den gelen komutları (G, R, D) o anki bağlantıya iletir; bağlantı yoksa atar."""

    def __init__(self) -> None:
        self.kaynak = None

    def yaz(self, satir: str) -> bool:
        kaynak = self.kaynak
        return kaynak.yaz(satir) if kaynak is not None else False


class _KaliciAlici:
    """Canlı yayın yeniden bağlanmalar boyunca açık kalsın: bant kapanınca o kapatılmaz."""

    def __init__(self, alici) -> None:
        self._alici = alici

    def al(self, kayit) -> None:
        self._alici.al(kayit)

    def kapat(self) -> None:
        pass


def seri_portlar() -> list[str]:
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    return sorted(p.device for p in list_ports.comports())


def anlasilir_hata(adres: str, hata: Exception) -> str:
    metin = str(hata)
    kucuk = metin.lower()
    if adres.startswith("socket://"):
        return f"Sahte ESP32'ye bağlanılamadı ({adres})"
    if "filenotfound" in kucuk or "no such file" in kucuk or "could not find" in kucuk:
        return f"{adres} bulunamadı (kart takılı mı, port doğru mu?)"
    if "permission" in kucuk or "access is denied" in kucuk or "erişim" in kucuk:
        return f"{adres} başka bir program tarafından kullanılıyor (Arduino IDE Seri Monitörü açık olabilir)"
    return f"{adres} açılamadı: {metin}"


def durum_yaz(klasor: Path, **alanlar) -> None:
    """Bağlantı durumunu backend'in okuyacağı kayitlar/baglanti.json'a yazar."""
    try:
        klasor.mkdir(parents=True, exist_ok=True)
        gecici = klasor / "baglanti.json.tmp"
        gecici.write_text(json.dumps({"t": round(time.time(), 3), **alanlar}, ensure_ascii=False), encoding="utf-8")
        os.replace(gecici, klasor / "baglanti.json")
    except OSError:
        pass


def _baglan(argumanlar, klasor: Path) -> SeriKaynak | None:
    """Bağlantıyı açar. --yeniden-dene yoksa ilk hatada None döner (çağıran çıkar)."""
    son_uyari = None
    while True:
        try:
            return SeriKaynak(argumanlar.adres, baud=argumanlar.baud)
        except BaglantiKurulamadi as hata:
            if not argumanlar.yeniden_dene:
                print(f"Bağlanılamadı: {hata}", file=sys.stderr)
                if argumanlar.adres.startswith("socket://"):
                    print(f"Sahte ESP32 çalışıyor mu? Başka bir terminalde: {PYTHON_KOMUTU} -m simulator", file=sys.stderr)
                else:
                    portlar = seri_portlar()
                    print("Bu bilgisayardaki seri portlar: " + (", ".join(portlar) if portlar else "hiç yok"), file=sys.stderr)
                return None
            ozet = anlasilir_hata(argumanlar.adres, hata.__cause__ or hata)
            portlar = seri_portlar()
            durum_yaz(klasor, bagli=False, adres=argumanlar.adres, hata=ozet, portlar=portlar)
            if ozet != son_uyari:           # aynı uyarı her denemede tekrar basılmasın
                son_uyari = ozet
                print(f"ESP32 bağlı değil: {ozet}", file=sys.stderr)
                if argumanlar.adres.startswith("socket://"):
                    print(f"Sahte ESP32 çalışıyor mu? Başka bir terminalde: {PYTHON_KOMUTU} -m simulator", file=sys.stderr)
                else:
                    print("Bu bilgisayardaki seri portlar: " + (", ".join(portlar) if portlar else "hiç yok (kart takılı değil)"),
                          file=sys.stderr)
                print(f"{YENIDEN_DENEME_SN} saniyede bir yeniden deneniyor; sistemin geri kalanı çalışmaya devam ediyor.",
                      file=sys.stderr)
            time.sleep(YENIDEN_DENEME_SN)


def _ctrl_break(*_) -> None:
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _ctrl_break)
    argumanlar = _argumanlari_oku(argv)
    saat = BilgisayarSaati()
    kayit_klasoru = Path(argumanlar.kayit_klasoru)
    yonlendirici = _KomutYonlendirici()

    # Canlı yayın, kart bağlanmasa da hemen açılır (başlatıcı bu kapıyı bekler) ve
    # yeniden bağlanmalar boyunca açık kalır. Backend ESP32 ekranına komut (G, R) da gönderir.
    canli = None if argumanlar.canli_yok else _canli_yayin(argumanlar.canli_kapi, komut_alici=yonlendirici.yaz)
    if canli is not None:
        print(f"Arayüze canlı yayın: ws://127.0.0.1:{argumanlar.canli_kapi}")

    durum = argumanlar.yeniden_dene      # durum dosyası yalnızca baslat.py ile çalışırken yazılır
    try:
        while True:
            kaynak = _baglan(argumanlar, kayit_klasoru)
            if kaynak is None:
                return 1
            yonlendirici.kaynak = kaynak
            if durum:
                durum_yaz(kayit_klasoru, bagli=True, adres=argumanlar.adres, hata=None, portlar=seri_portlar())
            kaydedici = OturumKaydedici(
                kayit_klasoru, saat, kaynak=argumanlar.adres, gsr_kalibrasyon=argumanlar.gsr_kalibrasyon
            )
            alicilar = [kaydedici]
            if not argumanlar.sessiz:
                alicilar.append(KonsolAlici())
            if canli is not None:
                alicilar.append(_KaliciAlici(canli))
            hat = VeriHatti(
                kaynak=kaynak,
                ayristirici=ProtokolV1Ayristirici(),
                donusturucu=MesajDonusturucu(SiraTakipcisi(), BirimCevirici(), ZamanEslestirici()),
                alicilar=alicilar,
                saat=saat,
            )
            print(f"Bağlandı: {argumanlar.adres}")
            print(f"Kayıt klasörü: {kaydedici.klasor}  (durdurmak için Ctrl+C)")
            try:
                hat.calistir()
            finally:
                yonlendirici.kaynak = None
            if not argumanlar.yeniden_dene:
                print("Bağlantı kapandı.")
                print(f"Kayıt tamamlandı: {kaydedici.klasor}")
                return 0
            print(f"Bağlantı koptu; kayıt kapandı: {kaydedici.klasor}. Yeniden deneniyor…", file=sys.stderr)
            durum_yaz(kayit_klasoru, bagli=False, adres=argumanlar.adres, hata="Bağlantı koptu (kablo çıktı mı?)",
                      portlar=seri_portlar())
            time.sleep(YENIDEN_DENEME_SN)
    except KeyboardInterrupt:
        print("\nDurduruldu.")
    finally:
        if durum:
            durum_yaz(kayit_klasoru, bagli=False, adres=argumanlar.adres, hata="Veri hattı kapalı", portlar=[])
        if canli is not None:
            canli.kapat()
    return 0


if __name__ == "__main__":
    sys.exit(main())
