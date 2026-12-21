# BAŞLATICI: Bütün sistemi tek komutla açar, Ctrl+C ile hepsini birlikte kapatır.
#
# BU DOSYA (baslat.py): Backend'i, arayüzü, ESP32 kaynağını ve veri hattını sırayla başlatır.
#
# AYRINTI: Her parça kendi klasöründe, kendi ortamıyla çalışır; bu dosya yalnızca onları
#   sırayla açar, kapılarının açılmasını bekler ve çıktılarını başlarına etiket koyarak tek
#   pencerede gösterir. Parçalardan biri beklenmedik şekilde kapanırsa hepsi kapatılır; yalnız
#   görüntü (tahmine girmez) kapanırsa sistemin geri kalanı ve süren test açık kalır, görüntü
#   en çok 3 kez yeniden açılır.
#   Yalnızca Python'un kendi kütüphanelerini kullanır; macOS ve Windows'ta çalışır.
#   Yeni bir bilgisayarda bir kez:
#     python3 baslat.py --kur              ortamları ve paketleri kurar
#   Çalıştırma:
#     python3 baslat.py                    sahte ESP32 ile (donanım gerekmez)
#     python3 baslat.py --wokwi            Wokwi ile (VS Code'da: Wokwi: Start Simulator)
#     python3 baslat.py --adres COM3       gerçek ESP32 ile (macOS: /dev/cu.usbserial-0001)
#     python3 baslat.py --esp-bul          gerçek ESP32'nin portunu kendisi bulur (yoksa "ESP'yi takın" der)
#   Kolay başlatma: Windows'ta Baslat.bat, macOS'ta Baslat.command dosyasına çift tıklanır.
#   Önceki çalıştırmadan açık kalan parçalar (yalnızca bu başlatıcının açtıkları) önce kapatılır.
#     python3 baslat.py --goruntu          görüntü işlemeyi de açar (Windows, 8001 kapısı)
#     python3 baslat.py --goruntu --kamera 1   başka kamera (telefon: DroidCam/Iriun) ya da --kamera http://…/video
#     python3 baslat.py --goruntu --kamera tarayici   telefonun tarayıcısı kamera olur (uygulamasız; adres ekrana yazılır)
#     python3 baslat.py --kameralar        kameraları listeler (telefon kamerasının numarasını bulmak için)
#     python3 baslat.py --sahte-goruntu    kamerasız sahte görüntü sunucusu (her işletim sistemi, 8001)
#   Windows'ta "python3" yerine "python" yazılır.

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path

KOK = Path(__file__).resolve().parent
WINDOWS = os.name == "nt"
ARAYUZ_ADRESI = "http://localhost:5173"
WOKWI_KAPISI = 4000
PID_DOSYASI = KOK / ".baslat.pid"      # bu başlatıcının ve açtığı parçaların süreç numaraları (.gitignore'da)
# ESP32 kartlarındaki USB-seri yongalarının üretici numaraları (Bluetooth seri portları bunlardan değildir)
ESP_USB = {0x10C4: "CP210x", 0x1A86: "CH340/CH9102", 0x0403: "FTDI", 0x303A: "Espressif"}


def ortam_python(klasor: Path) -> Path:
    return klasor / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")


def npm_komutu() -> str:
    return "npm.cmd" if WINDOWS else "npm"


def kapi_acik_mi(kapi: int) -> bool:
    for adres in ("127.0.0.1", "::1"):
        aile = socket.AF_INET6 if ":" in adres else socket.AF_INET
        try:
            with socket.socket(aile, socket.SOCK_STREAM) as s:
                s.settimeout(0.3)
                if s.connect_ex((adres, kapi)) == 0:
                    return True
        except OSError:
            pass
    return False


def surec_komutu(pid: int) -> str:
    """Çalışan sürecin komut satırı; süreç yoksa boş."""
    try:
        if WINDOWS:
            r = subprocess.run(["powershell", "-NoProfile", "-Command",
                                f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine"],
                               capture_output=True, text=True, timeout=20)
        else:
            r = subprocess.run(["ps", "-p", str(int(pid)), "-o", "command="], capture_output=True, text=True, timeout=5)
        return r.stdout.strip()
    except (OSError, subprocess.SubprocessError, ValueError):
        return ""


def surec_durdur(pid: int) -> None:
    if WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)
        return
    for isaret in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pid, isaret)
        except (ProcessLookupError, PermissionError):
            try:
                os.kill(pid, isaret)
            except (ProcessLookupError, PermissionError):
                return
        time.sleep(1.5)


def oncekini_kapat() -> None:
    """Önceki çalıştırmadan açık kalanları kapatır. Yalnızca kayıtlı süreç numarasında hâlâ aynı komut
    çalışıyorsa: numara bu arada başka bir programa verildiyse ona dokunulmaz."""
    try:
        kayitlar = json.loads(PID_DOSYASI.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    kapatilan = 0
    for kayit in kayitlar:
        if kayit.get("pid") == os.getpid():
            continue
        komut = surec_komutu(kayit.get("pid", 0)).lower()
        parcalar = [Path(p).name.lower() for p in kayit.get("komut", [])]
        if komut and parcalar and all(p in komut for p in parcalar):
            surec_durdur(int(kayit["pid"]))
            kapatilan += 1
    PID_DOSYASI.unlink(missing_ok=True)
    if kapatilan:
        print(f"Önceki çalıştırmadan açık kalan {kapatilan} parça kapatıldı.", flush=True)
        time.sleep(1)


def pid_kaydet(parcalar: list) -> None:
    kayitlar = [{"pid": os.getpid(), "komut": [Path(sys.executable).name, Path(__file__).name]}]
    kayitlar += [{"pid": p.surec.pid, "komut": p.komut} for p in parcalar if p.surec is not None]
    try:
        PID_DOSYASI.write_text(json.dumps(kayitlar), encoding="utf-8")
    except OSError:
        pass


def esp_portlari() -> tuple[list[str], list[str]]:
    """(ESP gibi görünen portlar, bütün portlar). Portları veri hattı ortamındaki pyserial listeler."""
    kod = ("import json, serial.tools.list_ports as l; "
           "print(json.dumps([[p.device, p.vid, p.description] for p in l.comports()]))")
    try:
        r = subprocess.run([str(ortam_python(KOK / "veri_hatti")), "-c", kod], capture_output=True, text=True, timeout=30)
        portlar = json.loads(r.stdout or "[]")
    except (OSError, subprocess.SubprocessError, ValueError):
        return [], []
    esp = [aygit for aygit, vid, _ in portlar if vid in ESP_USB]
    return esp, [f"{aygit} ({aciklama})" for aygit, _, aciklama in portlar]


@dataclass
class Parca:
    ad: str
    komut: list[str]
    klasor: Path
    kapi: int
    bekleme_s: float = 40
    surec: subprocess.Popen | None = field(default=None, repr=False)


class Yonetici:
    def __init__(self) -> None:
        self._parcalar: list[Parca] = []
        self._yazma_kilidi = threading.Lock()

    def yaz(self, ad: str, metin: str) -> None:
        with self._yazma_kilidi:
            try:
                print(f"[{ad}] {metin}", flush=True)
            except (OSError, ValueError):
                pass

    def baslat(self, parca: Parca) -> None:
        ortam = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        ayar = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
        self.yaz(parca.ad, "başlatılıyor…")
        parca.surec = subprocess.Popen(
            parca.komut, cwd=parca.klasor, env=ortam,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **ayar,
        )
        self._parcalar.append(parca)
        pid_kaydet(self._parcalar)
        threading.Thread(target=self._ciktiyi_aktar, args=(parca,), daemon=True).start()
        self._hazir_olmasini_bekle(parca)

    def _ciktiyi_aktar(self, parca: Parca) -> None:
        for satir in parca.surec.stdout:
            metin = satir.decode("utf-8", errors="replace").rstrip()
            if metin:
                self.yaz(parca.ad, metin)

    def _hazir_olmasini_bekle(self, parca: Parca) -> None:
        bitis = time.monotonic() + parca.bekleme_s
        while time.monotonic() < bitis:
            if parca.surec.poll() is not None:
                raise RuntimeError(f"{parca.ad} açılırken kapandı (yukarıdaki [{parca.ad}] satırlarına bakın)")
            if kapi_acik_mi(parca.kapi):
                self.yaz(parca.ad, f"hazır (kapı {parca.kapi})")
                return
            time.sleep(0.3)
        raise RuntimeError(f"{parca.ad} {parca.bekleme_s:.0f} saniyede hazır olmadı")

    def yeniden_baslat(self, parca: Parca) -> bool:
        """Kapanan parçayı listeden çıkarıp yeniden açar; açılamazsa False (sistem açık kalır)."""
        self._parcalar.remove(parca)
        try:
            self.baslat(parca)
            return True
        except (OSError, RuntimeError) as hata:
            if parca in self._parcalar and parca.surec.poll() is not None:
                self._parcalar.remove(parca)
            self.yaz("başlatıcı", f"{parca.ad} yeniden açılamadı: {hata}")
            return False

    def kapanan_var_mi(self) -> Parca | None:
        return next((p for p in self._parcalar if p.surec.poll() is not None), None)

    def hepsini_kapat(self) -> None:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        for parca in reversed(self._parcalar):
            if parca.surec.poll() is None:
                self.yaz(parca.ad, "kapatılıyor…")
                self._durdur(parca.surec)
        self._parcalar.clear()
        PID_DOSYASI.unlink(missing_ok=True)

    def _durdur(self, surec: subprocess.Popen) -> None:
        if WINDOWS:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(surec.pid)], capture_output=True)
            return
        for isaret, sure in ((signal.SIGINT, 5), (signal.SIGTERM, 3), (signal.SIGKILL, 2)):
            try:
                os.killpg(surec.pid, isaret)
            except ProcessLookupError:
                return
            try:
                surec.wait(timeout=sure)
                return
            except subprocess.TimeoutExpired:
                continue


GORUNTU_PARCALARI = ("görüntü", "sahte görüntü")
GORUNTU_YENIDEN_DENEME = 3


def parcalari_hazirla(argumanlar: argparse.Namespace) -> tuple[list[Parca], str | None]:
    veri_hatti, backend = KOK / "veri_hatti", KOK / "backend"
    parcalar = [
        Parca("backend", [str(ortam_python(backend)), "-m", "uvicorn", "main:app", "--port", "8000",
                          "--log-level", "warning"], backend, 8000),
        Parca("arayüz", [npm_komutu(), "run", "dev", "--", "--port", "5173", "--strictPort"], KOK / "arayuz", 5173),
    ]
    adres = None
    if argumanlar.wokwi:
        adres = f"rfc2217://localhost:{WOKWI_KAPISI}"
    elif argumanlar.adres:
        adres = argumanlar.adres
    else:
        parcalar.append(Parca("sahte ESP32", [str(ortam_python(veri_hatti)), "-m", "simulator"], veri_hatti, 7600))
    # Kart takılı değilse ya da kablo çıkarsa veri hattı kapanmaz, yeniden dener; sistemin geri kalanı çalışır
    okuyucu = [str(ortam_python(veri_hatti)), "-m", "okuyucu", "--yeniden-dene"] + (["--adres", adres] if adres else [])
    if argumanlar.sessiz:
        okuyucu.append("--sessiz")
    parcalar.append(Parca("veri hattı", okuyucu, veri_hatti, 8765, bekleme_s=20))
    if argumanlar.goruntu:
        goruntu = KOK / "goruntu_isleme"
        kamera = ["--camera", argumanlar.kamera] if argumanlar.kamera else []
        if argumanlar.arka:
            kamera += ["--backend", argumanlar.arka]
        if not WINDOWS:
            kamera += ["--no-preview"]
        parcalar.append(Parca("görüntü", [str(ortam_python(goruntu)), "server.py", "--port", "8001"] + kamera, goruntu, 8001,
                              bekleme_s=90))
    elif argumanlar.sahte_goruntu:
        # Kamera ve MediaPipe gerekmez; backend'in Python ortamındaki fastapi/uvicorn yeter
        parcalar.append(Parca("sahte görüntü", [str(ortam_python(backend)), "sahte_sunucu.py", "--port", "8001"],
                              KOK / "goruntu_isleme", 8001))
    return parcalar, ("wokwi" if argumanlar.wokwi else None)


def eksikleri_bul(parcalar: list[Parca]) -> list[str]:
    eksik = []
    if shutil.which(npm_komutu()) is None:
        eksik.append("npm bulunamadı: Node.js kurulmalı (https://nodejs.org)")
    if not (KOK / "arayuz" / "node_modules").exists():
        eksik.append("arayuz/node_modules yok")
    # Her parçanın kullandığı Python ortamı (sahte görüntü, backend'in ortamını kullanır)
    ortamlar = {Path(p.komut[0]).parents[2] for p in parcalar if p.klasor.name != "arayuz"}
    for klasor in sorted(ortamlar):
        if not ortam_python(klasor).exists():
            eksik.append(f"{klasor.name}/.venv yok")
        elif klasor.name == "goruntu_isleme":
            surum = python_surumu([str(ortam_python(klasor))])
            if surum and surum > GORUNTU_PYTHON_EN_YENI:
                eksik.append(f"goruntu_isleme/.venv Python {surum[0]}.{surum[1]} ile kurulmuş; mediapipe için 3.12 gerekli")
    return eksik


def ortak_veritabani_var_mi() -> bool:
    """backend/.env'de DATABASE_URL tanımlı mı (yoksa backend yerel SQLite'a yazar)."""
    try:
        satirlar = (KOK / "backend" / ".env").read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    return any(s.strip().startswith("DATABASE_URL=") and s.split("=", 1)[1].strip() for s in satirlar)


KOMUT = "python baslat.py" if WINDOWS else "python3 baslat.py"   # kullanıcıya gösterilen komut

# Görüntü işleme mediapipe 0.10.21'e bağlı; o sürümün Python 3.13+ için paketi yok.
GORUNTU_PYTHON_EN_YENI = (3, 12)


def python_surumu(komut: list[str]) -> tuple[int, int] | None:
    try:
        cikti = subprocess.run(komut + ["-c", "import sys; print(sys.version_info[0], sys.version_info[1])"],
                               capture_output=True, text=True, timeout=20)
        ana, alt = cikti.stdout.split()
        return int(ana), int(alt)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def goruntu_pythonu() -> list[str] | None:
    """Görüntü işleme ortamını kuracak Python: bu Python uygunsa o, değilse Windows'ta py -3.12 / 3.11."""
    if (3, 9) <= sys.version_info[:2] <= GORUNTU_PYTHON_EN_YENI:
        return [sys.executable]
    if WINDOWS and shutil.which("py"):
        for surum in ("3.12", "3.11", "3.10"):
            if python_surumu(["py", f"-{surum}"]):
                return ["py", f"-{surum}"]
    return None


def kur(goruntu: bool) -> int:
    klasorler = [KOK / "veri_hatti", KOK / "backend"] + ([KOK / "goruntu_isleme"] if goruntu else [])
    for klasor in klasorler:
        print(f"[kurulum] {klasor.name}: Python ortamı ve paketleri…", flush=True)
        python = [sys.executable]
        if klasor.name == "goruntu_isleme":
            python = goruntu_pythonu()
            if python is None:
                print("[kurulum] HATA: görüntü işleme Python 3.9-3.12 ister (mediapipe 0.10.21), bu bilgisayarda "
                      "bulunamadı. Python 3.12'yi python.org'dan kurun (\"Add to PATH\" gerekmez, py -3.12 ile "
                      f"bulunur), sonra yeniden: {KOMUT} --kur --goruntu", flush=True)
                return 1
            mevcut = python_surumu([str(ortam_python(klasor))]) if ortam_python(klasor).exists() else None
            if mevcut and mevcut > GORUNTU_PYTHON_EN_YENI:
                print(f"[kurulum] goruntu_isleme/.venv Python {mevcut[0]}.{mevcut[1]} ile kurulmuş (çok yeni); "
                      f"{' '.join(python)} ile yeniden kuruluyor…", flush=True)
                shutil.rmtree(klasor / ".venv")
        if not ortam_python(klasor).exists():
            subprocess.run(python + ["-m", "venv", str(klasor / ".venv")], check=True)
        subprocess.run([str(ortam_python(klasor)), "-m", "pip", "install", "-q", "-r", "requirements.txt"],
                       cwd=klasor, check=True)
    print("[kurulum] arayuz: npm paketleri…", flush=True)
    npm_islem = "ci" if (KOK / "arayuz" / "package-lock.json").exists() else "install"
    subprocess.run([npm_komutu(), npm_islem], cwd=KOK / "arayuz", check=True)
    print(f"[kurulum] tamam. Çalıştırmak için: {KOMUT}" + (" --goruntu" if goruntu else ""), flush=True)
    return 0


def wokwiyi_bekle(yonetici: Yonetici) -> None:
    if kapi_acik_mi(WOKWI_KAPISI):
        return
    yonetici.yaz("wokwi", "VS Code'da Cmd/Ctrl+Shift+P → 'Wokwi: Start Simulator' ile simülasyonu başlatın…")
    bitis = time.monotonic() + 180
    while not kapi_acik_mi(WOKWI_KAPISI):
        if time.monotonic() > bitis:
            raise RuntimeError(f"Wokwi 3 dakikada açılmadı ({WOKWI_KAPISI} kapısı kapalı)")
        time.sleep(0.5)
    yonetici.yaz("wokwi", "simülasyon açık")


def kapatma_isteginde_durdur(*_) -> None:
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    for isaret in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, isaret):
            signal.signal(getattr(signal, isaret), kapatma_isteginde_durdur)
    komut_satiri = argparse.ArgumentParser(prog=KOMUT, description="Bütün sistemi tek komutla açar.")
    kaynak = komut_satiri.add_mutually_exclusive_group()
    kaynak.add_argument("--wokwi", action="store_true", help="Wokwi simülasyonuna bağlan (4000 kapısı)")
    kaynak.add_argument("--adres", help="gerçek ESP32'nin seri portu (COM3, /dev/cu.usbserial-0001)")
    kaynak.add_argument("--esp-bul", action="store_true",
                        help="gerçek ESP32'nin portunu bul; bulunamazsa sahte ESP'ye geçmeden çık")
    goruntu = komut_satiri.add_mutually_exclusive_group()
    goruntu.add_argument("--goruntu", action="store_true", help="görüntü işlemeyi de aç (Windows, 8001 kapısı)")
    komut_satiri.add_argument("--kamera", help="görüntü için kamera numarası (0, 1, 2…), 'tarayici' (telefonun tarayıcısı, "
                              "uygulamasız) ya da telefon kamerası adresi (http://192.168.1.50:8080/video)")
    komut_satiri.add_argument("--arka", choices=["dshow", "msmf", "any"],
                              help="kamera arka ucunu zorla (--kameralar hangisinin çalıştığını gösterir)")
    goruntu.add_argument("--sahte-goruntu", action="store_true",
                         help="kamerasız sahte görüntü sunucusunu aç (arayüzü denemek için, 8001 kapısı)")
    komut_satiri.add_argument("--sessiz", action="store_true", help="veri hattının saniyelik özetini gösterme")
    komut_satiri.add_argument("--tarayici-yok", action="store_true", help="tarayıcıyı kendiliğinden açma")
    komut_satiri.add_argument("--kur", action="store_true", help="ortamları ve paketleri kur, sonra çık")
    komut_satiri.add_argument("--kameralar", action="store_true", help="görüntü için kullanılabilecek kameraları listele")
    argumanlar = komut_satiri.parse_args(argv)

    if argumanlar.kameralar:
        goruntu = KOK / "goruntu_isleme"
        if not ortam_python(goruntu).exists():
            print(f"Önce görüntü ortamını kurun: {KOMUT} --kur --goruntu")
            return 1
        print("Kameralar deneniyor (telefon uygulamasının bilgisayar programı açık olmalı)…")
        return subprocess.run([str(ortam_python(goruntu)), "server.py", "--list-cameras"], cwd=goruntu).returncode

    if argumanlar.kur:
        return kur(argumanlar.goruntu)

    oncekini_kapat()
    if argumanlar.esp_bul:
        esp, butun = esp_portlari()
        if not esp:
            print("ESP bulunamadı: ESP'yi USB ile takın (şarj kablosu değil, veri kablosu olmalı), sonra yeniden başlatın."
                  + ("\nGörülen portlar: " + ", ".join(butun) if butun else ""))
            return 1
        if len(esp) > 1:
            print(f"Birden çok ESP gibi port var: {', '.join(esp)}; {esp[0]} kullanılıyor (başkası için: --adres).")
        argumanlar.adres = esp[0]
        print(f"ESP bulundu: {esp[0]}", flush=True)
    parcalar, bekle = parcalari_hazirla(argumanlar)
    eksik = eksikleri_bul(parcalar)
    if eksik:
        print("Kurulum eksik:\n  - " + "\n  - ".join(eksik) + "\nÖnce şunu çalıştırın: " + KOMUT + " --kur" + (" --goruntu" if argumanlar.goruntu else ""))
        return 1
    if not ortak_veritabani_var_mi():
        print("UYARI: backend/.env içinde DATABASE_URL yok. Katılımcılar ve ölçümler ekibin ortak\n"
              "veri tabanına DEĞİL, yalnızca bu bilgisayardaki SQLite dosyasına yazılacak; ekip\n"
              "bunları göremez. Bağlantı adresini proje sahibinden isteyip backend/.env dosyasına\n"
              "koyun (ayrıntı: backend/README.md). İnternetsiz deneme yapıyorsanız devam edebilirsiniz.")
    dolu = [f"{p.kapi} ({p.ad})" for p in parcalar if kapi_acik_mi(p.kapi)]
    if dolu:
        print("Bu kapılar başka bir program tarafından kullanılıyor: " + ", ".join(dolu)
              + "\nÖnceki çalıştırma açık kalmış olabilir; onu kapatıp yeniden deneyin.")
        return 1

    yonetici = Yonetici()
    try:
        for parca in parcalar:
            if parca.ad == "veri hattı" and bekle == "wokwi":
                wokwiyi_bekle(yonetici)
            yonetici.baslat(parca)
        yonetici.yaz("başlatıcı", f"sistem hazır: {ARAYUZ_ADRESI}  (giriş: admin / 123, kapatmak için Ctrl+C)")
        if not argumanlar.tarayici_yok:
            webbrowser.open(ARAYUZ_ADRESI)
        goruntu_denemesi = 0
        while True:
            kapanan = yonetici.kapanan_var_mi()
            if kapanan and kapanan.ad in GORUNTU_PARCALARI:
                # Görüntü tahmine girmez: çökmesi ESP'yi, backend'i ve süren kart testini durdurmasın
                goruntu_denemesi += 1
                if goruntu_denemesi > GORUNTU_YENIDEN_DENEME:
                    yonetici._parcalar.remove(kapanan)
                    yonetici.yaz("başlatıcı", f"{kapanan.ad} {GORUNTU_YENIDEN_DENEME} kez kapandı; görüntüsüz devam ediliyor")
                    continue
                yonetici.yaz("başlatıcı", f"{kapanan.ad} kapandı; sistem açık kalıyor, görüntü yeniden açılıyor "
                                          f"({goruntu_denemesi}/{GORUNTU_YENIDEN_DENEME})")
                yonetici.yeniden_baslat(kapanan)
                continue
            if kapanan:
                yonetici.yaz("başlatıcı", f"{kapanan.ad} kapandı; bütün sistem kapatılıyor")
                return 1
            time.sleep(0.5)
    except KeyboardInterrupt:
        yonetici.yaz("başlatıcı", "kapatılıyor…")
        return 0
    except RuntimeError as hata:
        yonetici.yaz("başlatıcı", f"HATA: {hata}")
        return 1
    finally:
        yonetici.hepsini_kapat()


if __name__ == "__main__":
    sys.exit(main())
