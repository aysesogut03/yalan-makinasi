# KART TESTİ: Gizli kartı bulan testin çekirdeği ve sensörleri test öncesi sınayan araçlar.
#
# BU DOSYA (kart_testi/ekran.py): Kartları kişinin önündeki ekranda (bilgisayar ya da aynı Wi-Fi'deki
#   telefon tarayıcısı) gösteren küçük web sunucusu.
#
# AYRINTI: Veri setlerindeki deneylerde kart bilgisayar ekranında ~1 sn görünür; soru anını
#   operatör değil bilgisayar kaydeder. Bu sunucu ekran.html sayfasını verir; sayfa sunucuya
#   bağlanır, "şu kartı göster" komutunu alınca kartı çizer ve ekrana geldiği anı geri bildirir.
#   Telefon uzaktan bağlandığında komut birkaç on–yüz ms geç ulaşabilir; bu yüzden soru anı
#   olarak komutun gönderildiği an değil, sayfanın kartı gerçekten çizdiği an yazılır. Sayfa
#   başta ve her 20 sn'de sunucu saatini birkaç kez sorup kendi saatiyle farkı bulur (en hızlı
#   gidip gelen cevaba göre). Bu farkın hatası en fazla gidiş-dönüş süresinin yarısıdır ve
#   gosterim kaydında "belirsizlik_ms" olarak tutulur. Sayfa 2 sn'den eski bir kart komutunu
#   (ör. telefon bir an arka plana geçtiyse) göstermez; o soru sayılmaz. Aynı ağdaki başka biri
#   ekranı ele geçiremesin diye adres her açılışta değişen bir anahtar (?k=...) içerir. Başka bir
#   cihazda Başla'ya basılırsa yeni cihaz kullanılır, eskisi "devre dışı" yazar ve terminal
#   uyarır. Yalnızca Python'un kendi kütüphanesi kullanılır. Okuyucunun canlı yayın kapısıyla
#   (8765) çakışmasın diye varsayılan kapı 8770. Telefon başka ağdaysa (ya da okul/iş Wi-Fi'ı
#   cihazların birbirini görmesini engelliyorsa) bilgisayar telefonun hotspot'una bağlanır; test
#   internet istemez. Telefonda otomatik kilit kapatılmalı, "Rahatsız Etme" açılmalı.
#   İsteğe bağlı (backend kullanır): sertifika verilirse sayfa HTTPS'tir; kare verilirse ve
#   kamera_istenir() doğruysa sayfa Başla'da ön kamerayı açar, kişiye göstermeden kareleri /kare'ye
#   yollar (görüntü işleme için). Kamera açılmasa ya da kopsa da test sürer.

import json
import ssl
import secrets
import socket
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SAYFA = Path(__file__).with_name("ekran.html")
VARSAYILAN_KAPI = 8770
BEKLEME_SN = 2.0          # telefonun bekleyen isteği en çok bu kadar açık kalır (bağlılık için sık yoklasın)
BAGLI_SAYILMA_SN = 4.0    # telefon bu kadar süredir yeni istek atmadıysa kopmuş sayılır
KARE_EN_COK = 1 << 20     # kamera karesi (JPEG) en çok bu kadar bayt; ~40 KB gelir

RENKLER = {"maça": ("♠", False), "kupa": ("♥", True), "karo": ("♦", True), "sinek": ("♣", False)}
DEGERLER = {"as": "A", "papaz": "K", "kız": "Q", "vale": "J", "iki": "2", "üç": "3", "dör": "4", "beş": "5",
            "altı": "6", "yedi": "7", "sekiz": "8", "dokuz": "9", "on": "10"}


@dataclass(frozen=True)
class Gosterim:
    t: float
    gecikme_ms: float
    belirsizlik_ms: float


def kart_gorunumu(ad: str) -> dict:
    parcalar = ad.casefold().split()
    if len(parcalar) == 2 and parcalar[0] in RENKLER:
        simge, kirmizi = RENKLER[parcalar[0]]
        deger = parcalar[1]
        if deger.isdigit() and 2 <= int(deger) <= 10:
            return {"simge": simge, "deger": deger, "kirmizi": kirmizi}
        for kok, etiket in sorted(DEGERLER.items(), key=lambda x: -len(x[0])):
            if deger.startswith(kok):
                return {"simge": simge, "deger": etiket, "kirmizi": kirmizi}
    return {"yazi": ad.replace("i", "İ").upper()}


def yerel_adres() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


class Ekran:
    def __init__(self, kapi: int = VARSAYILAN_KAPI, saat=time.time, bildir=print,
                 sertifika=None, kare=None, kamera_istenir=None):
        self._saat = saat
        self._bildir = bildir
        self._kare = kare                                   # kare(jpeg_bayt): kamerayı görüntü işlemeye verir
        self._kamera_istenir = kamera_istenir or (lambda: kare is not None)
        self._sema = "https" if sertifika else "http"
        self._kare_dur = False                              # kart yaklaşıyor: sayfa kare göndermeyi kessin
        self.anahtar = secrets.token_urlsafe(6)
        self._kosul = threading.Condition()
        self._komut: dict = {"no": 0, "tur": "yazi", "baslik": "Bekleniyor…", "alt": ""}
        self._onaylar: dict[int, dict] = {}
        self._etkin: str | None = None
        self._son_yoklama = 0.0
        self._gonderilme: dict[int, float] = {}
        ekran = self

        class Isleyici(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def _json(self, veri, kod=200):
                govde = json.dumps(veri, ensure_ascii=False).encode()
                self.send_response(kod)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(govde)))
                self.end_headers()
                self.wfile.write(govde)

            def _govde(self) -> dict:
                uzunluk = int(self.headers.get("Content-Length") or 0)
                try:
                    return json.loads(self.rfile.read(uzunluk) or b"{}")
                except ValueError:
                    return {}

            def _anahtar_dogru(self, sorgu: str) -> bool:
                if (parse_qs(sorgu).get("k") or [""])[0] == ekran.anahtar:
                    return True
                self._json({"hata": "anahtar yanlış: terminaldeki adresi aynen açın"}, 403)
                return False

            def do_GET(self):
                yol = urlparse(self.path)
                if yol.path in ("/", "/index.html"):
                    govde = SAYFA.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(govde)))
                    self.end_headers()
                    self.wfile.write(govde)
                elif yol.path == "/ayar":
                    if self._anahtar_dogru(yol.query):
                        self._json({"kamera": ekran._kare is not None and bool(ekran._kamera_istenir())})
                elif yol.path == "/saat":
                    self._json({"t": ekran._saat()})
                elif yol.path == "/komut":
                    if not self._anahtar_dogru(yol.query):
                        return
                    sorgu = parse_qs(yol.query)
                    try:
                        son = int((sorgu.get("son") or ["-1"])[0])
                    except ValueError:
                        son = -1
                    kimlik = (sorgu.get("ekran") or [""])[0]
                    self._json(ekran._komut_bekle(son, kimlik))
                else:
                    self.send_error(404)

            def do_POST(self):
                adres = urlparse(self.path)
                yol = adres.path
                if yol == "/kare":
                    self._kare_al(adres.query)
                    return
                veri = self._govde()
                if yol in ("/baslat", "/goruldu") and not self._anahtar_dogru(adres.query):
                    return
                if yol == "/baslat":
                    ekran._baslat(str(veri.get("ekran", "")))
                    self._json({"tamam": True})
                elif yol == "/goruldu":
                    ekran._onayla(veri)
                    self._json({"tamam": True})
                else:
                    self.send_error(404)

            def _kare_al(self, sorgu: str):
                if not self._anahtar_dogru(sorgu):
                    return
                uzunluk = int(self.headers.get("Content-Length") or 0)
                if not 0 < uzunluk <= KARE_EN_COK:
                    self._json({"hata": "kare boyutu"}, 413)
                    return
                govde = self.rfile.read(uzunluk)
                # Yalnız etkin ekranın karesi alınır; iletme hatası testi etkilemez
                if ekran._kare is not None and (parse_qs(sorgu).get("ekran") or [""])[0] == ekran._etkin:
                    try:
                        ekran._kare(govde)
                    except Exception:
                        pass
                self._json({"tamam": True, "dur": ekran._kare_dur})

        class Sunucu(ThreadingHTTPServer):
            def handle_error(self, *_):     # telefon sertifika uyarısında bağlantıyı keser: iz basma
                pass

        self._sunucu = Sunucu(("0.0.0.0", kapi), Isleyici)
        if sertifika:
            baglam = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            baglam.load_cert_chain(str(sertifika[0]), str(sertifika[1]))
            # El sıkışma isteğin kendi iş parçacığında olur: yavaş bir istemci diğerlerini bekletmez
            self._sunucu.socket = baglam.wrap_socket(self._sunucu.socket, server_side=True,
                                                     do_handshake_on_connect=False)
        self._sunucu.daemon_threads = True
        self.kapi = self._sunucu.server_address[1]
        threading.Thread(target=self._sunucu.serve_forever, daemon=True).start()

    def adresler(self) -> list[str]:
        return [f"{self._sema}://localhost:{self.kapi}/?k={self.anahtar}",
                f"{self._sema}://{yerel_adres()}:{self.kapi}/?k={self.anahtar}"]

    def _komut_bekle(self, son: int, kimlik: str) -> dict:
        # Bağlılık yalnızca telefonun yeni istek attığı ana göre sayılır: telefon gidince sunucu
        # bunu bekleyen istekten anlayamaz, ama yeni istek gelmeyince BAGLI_SAYILMA_SN içinde anlar.
        bitis = time.monotonic() + BEKLEME_SN
        with self._kosul:
            if kimlik and kimlik == self._etkin:
                self._son_yoklama = time.monotonic()
                self._kosul.notify_all()          # baglanti_bekle uyansın
            while self._komut["no"] <= son and (kalan := bitis - time.monotonic()) > 0:
                self._kosul.wait(min(kalan, 1.0))
            return {**self._komut, "etkin": kimlik == self._etkin}

    def _baslat(self, kimlik: str) -> None:
        with self._kosul:
            baska_cihaz = self._etkin is not None and self._etkin != kimlik
            self._etkin = kimlik
            self._son_yoklama = time.monotonic()
            self._kosul.notify_all()
        # Uyarı kilit bırakıldıktan sonra: bildir() çağıranın kendi kilidini alabilir (kilitlenme olmasın)
        if baska_cihaz:
            self._bildir("\n  UYARI: başka bir cihazda Başla'ya basıldı; kartlar artık o cihazda gösteriliyor. "
                         "Kişinin önündeki ekran o değilse, kişinin ekranında sayfayı yenileyip Başla'ya dokunun.")

    def _onayla(self, veri: dict) -> None:
        with self._kosul:
            if veri.get("ekran") != self._etkin:
                return
            try:
                no = int(veri["no"])
                float(veri["t"])
            except (KeyError, TypeError, ValueError):
                return
            self._onaylar[no] = veri
            self._kosul.notify_all()

    def _bagli(self) -> bool:            # _kosul tutulurken çağrılır
        return self._etkin is not None and time.monotonic() - self._son_yoklama < BAGLI_SAYILMA_SN

    def bagli_mi(self) -> bool:
        with self._kosul:
            return self._bagli()

    def baglanti_bekle(self, zaman_asimi: float | None = None) -> bool:
        """Telefon şu an bağlıysa (yakın zamanda yoklamışsa) True; daha önce bir kez bağlanmış
        olması yetmez. Kopan telefon geri gelene kadar bekler."""
        bitis = None if zaman_asimi is None else time.monotonic() + zaman_asimi
        with self._kosul:
            while not self._bagli():
                kalan = None if bitis is None else bitis - time.monotonic()
                if kalan is not None and kalan <= 0:
                    return False
                self._kosul.wait(0.5 if kalan is None else min(kalan, 0.5))
            return True

    def _gonder(self, komut: dict) -> int:
        with self._kosul:
            no = self._komut["no"] + 1
            self._gonderilme[no] = self._saat()
            self._komut = {**komut, "no": no, "t": self._gonderilme[no]}
            self._kare_dur = False
            self._kosul.notify_all()
            return no

    def kare_duraklat(self) -> None:
        """Kartı göstermeden ~1 sn önce çağrılır: kamera karesi yüklemek telefonda kartın çizilmesini
        bir ekran karesi (~16 ms) geciktirebiliyor. Sayfa bir sonraki komutu çizene kadar kare göndermez."""
        with self._kosul:
            self._kare_dur = True

    def yazi(self, baslik: str, alt: str = "") -> None:
        self._gonder({"tur": "yazi", "baslik": baslik, "alt": alt})

    def arti(self, alt: str = "") -> None:
        self._gonder({"tur": "arti", "alt": alt})

    def kart(self, ad: str, sure_ms: int = 1000, zaman_asimi: float = 5.0) -> Gosterim | None:
        no = self._gonder({"tur": "kart", "kart": kart_gorunumu(ad), "sure_ms": sure_ms})
        bitis = time.monotonic() + zaman_asimi
        with self._kosul:
            while no not in self._onaylar and (kalan := bitis - time.monotonic()) > 0:
                self._kosul.wait(kalan)
            onay = self._onaylar.get(no)
        if onay is None:
            return None
        t = float(onay["t"])
        return Gosterim(t=t, gecikme_ms=(t - self._gonderilme[no]) * 1000,
                        belirsizlik_ms=float(onay.get("belirsizlik_ms") or 0))

    def kapat(self) -> None:
        self._sunucu.shutdown()
        self._sunucu.server_close()
