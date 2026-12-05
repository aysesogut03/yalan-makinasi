# KAMERAYI AÇIP KAPATMA: Canlı Ölçüm'de "Ölçümü Başlat"a basılınca kamera kendiliğinden açılır.
#
# Kamera, görüntü işleme sunucusu (goruntu_isleme/server.py) çalışırken açıktır. Bu dosya:
#   - Sunucu zaten çalışıyorsa (ör. baslat.py --goruntu ile açıldıysa) ona dokunmaz.
#   - Çalışmıyorsa goruntu_isleme/.venv ortamıyla, önizleme penceresi olmadan başlatır.
#   - Ölçüm bitince yalnızca kendi başlattığı sunucuyu kapatır; kamera ışığı söner.
#
# Kamera numarası backend/.env'de GORUNTU_KAMERA ile seçilir (varsayılan 0, dahili kamera).
# Sunucunun çıktısı backend/goruntu_sunucusu.log dosyasına yazılır (kamera açılmazsa nedeni orada).

import os
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
GORUNTU_KLASORU = KOK / "goruntu_isleme"
GUNLUK = Path(__file__).resolve().parent / "goruntu_sunucusu.log"
WINDOWS = sys.platform.startswith("win")


def _python() -> Path:
    return GORUNTU_KLASORU / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")


class GoruntuSureci:
    def __init__(self, adres: str):
        self.adres = adres.rstrip("/")
        self._surec: subprocess.Popen | None = None
        self._kilit = threading.Lock()

    def _calisiyor_mu(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.adres}/latest", timeout=0.8):
                return True
        except (urllib.error.URLError, OSError):
            return False

    def ac(self) -> dict:
        """Kamerayı açar. durum: 'acik' (zaten çalışıyor), 'aciliyor' (şimdi başlatıldı;
        model yüklenip kamera açılana kadar birkaç saniye sürer) ya da 'acilamadi' (+ hata)."""
        with self._kilit:
            if self._surec is not None and self._surec.poll() is None:
                return {"durum": "acik" if self._calisiyor_mu() else "aciliyor"}
            self._surec = None
            if self._calisiyor_mu():
                return {"durum": "acik"}
            python = _python()
            if not python.exists():
                return {"durum": "acilamadi",
                        "hata": "Görüntü işleme bu bilgisayarda kurulu değil. Kurmak için: "
                                "python3 baslat.py --kur --goruntu"}
            port = self.adres.rsplit(":", 1)[-1]
            komut = [str(python), "server.py", "--port", port, "--no-preview",
                     "--camera", os.environ.get("GORUNTU_KAMERA", "0")]
            try:
                gunluk = open(GUNLUK, "ab")
                self._surec = subprocess.Popen(
                    komut, cwd=GORUNTU_KLASORU, stdout=gunluk, stderr=subprocess.STDOUT,
                    env=dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8"))
                gunluk.close()
            except OSError as h:
                return {"durum": "acilamadi", "hata": f"Görüntü işleme başlatılamadı: {h}"}
            print("Kamera açılıyor (görüntü işleme başlatıldı).")
            return {"durum": "aciliyor"}

    def kapat(self) -> None:
        """Yalnızca bu sınıfın başlattığı görüntü sunucusunu kapatır."""
        with self._kilit:
            surec, self._surec = self._surec, None
        if surec is None or surec.poll() is not None:
            return
        surec.terminate()
        try:
            surec.wait(timeout=5)
        except subprocess.TimeoutExpired:
            surec.kill()
        print("Kamera kapatıldı (görüntü işleme durduruldu).")
