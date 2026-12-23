# DEĞERLENDİRME: Testin adımları, puanlama ve tahmin; sensörleri test öncesi sınayan araçlar.
#
# BU DOSYA (degerlendirme/okuyucu_sureci.py): Terminal araçları için veri hattının okuyucusunu
#   ayrı bir program olarak başlatır ve durdurur.
#
# AYRINTI: Okuyucunun koduna bağlanmaz; onu komut satırından çalıştırır ve yazdığı kayıt klasörünü
#   öğrenir. macOS/Linux'ta SIGINT ile, Windows'ta CTRL_BREAK ile durdurulur (Windows SIGINT
#   göndermeyi desteklemez); okuyucu bunu Ctrl+C gibi karşılar ve kaydı kapatır.

import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import VERI_HATTI

WINDOWS = os.name == "nt"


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


def okuyucu_calisiyor_mu(surec: subprocess.Popen) -> None:
    if surec.poll() is not None:
        raise RuntimeError("okuyucu kapandı: kart çıkmış ya da bağlantı kopmuş olabilir")
