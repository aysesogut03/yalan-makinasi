"""Telefonun tarayıcısını kamera olarak kullanır: uygulama kurmak gerekmez.

Tarayıcılar kamerayı yalnızca HTTPS sayfada açar (localhost hariç). Bu yüzden ana sunucunun
(HTTP, localhost) yanında, yalnızca telefon için ağa açık ikinci bir HTTPS sunucusu çalışır:
GET /telefon sayfayı verir, /telefon/ws JPEG kareleri alır. Sertifika kendinden imzalıdır
(ilk çalıştırmada üretilir); telefon ilk açılışta bir kez uyarı gösterir. Aynı ağdaki başka
biri kare gönderemesin diye adres her açılışta değişen bir anahtar (?k=...) içerir.
"""
import datetime
import ipaddress
import secrets
import socket
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, PlainTextResponse

HERE = Path(__file__).parent
CERT_DIR = HERE / "sertifika"          # .gitignore'da: özel anahtar asla repoya girmez
PAGE = (HERE / "phone.html").read_text(encoding="utf-8")
MAX_BYTES = 1 << 20                    # bir kare ~50 KB; daha büyük mesaj reddedilir
MAX_PIXELS = 1920 * 1920               # küçük dosyada dev çözünürlük (bellek bombası) reddedilir


def jpeg_size(b):
    """JPEG başlığındaki (genişlik, yükseklik); kareyi açmadan. Okunamazsa None."""
    i = 2
    while i + 9 < len(b) and b[i] == 0xFF:
        if b[i + 1] in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(b[i + 7:i + 9], "big"), int.from_bytes(b[i + 5:i + 7], "big")
        i += 2 + int.from_bytes(b[i + 2:i + 4], "big")
    return None


class BrowserCamera:
    """Telefondan gelen JPEG kareler. cv2.VideoCapture gibi read() / release() verir: yalnızca
    EN SON kareyi tutar, aynı kareyi iki kez vermez; 1 sn kare gelmezse (False, None)."""

    def __init__(self):
        self.frame, self.n, self.seen = None, 0, 0
        self.bagli = 0                 # açık telefon sayfası sayısı (arayüzde durum için)
        self.son_kare = 0.0            # son karenin geldiği an (time.time())
        self.cond = threading.Condition()

    def put_jpeg(self, data):
        wh = jpeg_size(data)
        if wh is None or wh[0] * wh[1] > MAX_PIXELS:
            return
        f = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if f is None:
            return
        with self.cond:
            self.frame, self.n = f, self.n + 1
            self.son_kare = time.time()
            self.cond.notify_all()

    def read(self):
        with self.cond:
            if not self.cond.wait_for(lambda: self.n != self.seen, timeout=1.0):
                return False, None
            self.seen = self.n
            return True, self.frame

    def release(self):
        pass


def lan_ip():
    """Bilgisayarın yerel ağ adresi. UDP 'connect' paket göndermez, yalnızca yolu seçer."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def ensure_cert(ip):
    """Kendinden imzalı sertifika: yoksa üretir, (sertifika, anahtar) yollarını döndürür."""
    cert, key = CERT_DIR / "cert.pem", CERT_DIR / "key.pem"
    if cert.exists() and key.exists():
        return cert, key
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    k = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Yalan Makinesi (yerel)")])
    now = datetime.datetime.now(datetime.timezone.utc)
    san = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address(ip))]
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
         .public_key(k.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - datetime.timedelta(days=1))
         .not_valid_after(now + datetime.timedelta(days=365))
         .add_extension(x509.SubjectAlternativeName(san), critical=False)
         .sign(k, hashes.SHA256()))
    CERT_DIR.mkdir(exist_ok=True)
    key.write_bytes(k.private_bytes(serialization.Encoding.PEM,
                                    serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()))
    cert.write_bytes(c.public_bytes(serialization.Encoding.PEM))
    return cert, key


def start(camera, port):
    """HTTPS telefon sunucusunu arka planda başlatır, telefonda açılacak adresi döndürür."""
    token = secrets.token_urlsafe(8)
    app = FastAPI()

    @app.get("/telefon")
    def page(k: str = ""):
        if not secrets.compare_digest(k, token):
            return PlainTextResponse("Geçersiz anahtar: bilgisayarda yazan adresi açın", 403)
        return HTMLResponse(PAGE)

    @app.websocket("/telefon/ws")
    async def frames(ws: WebSocket, k: str = ""):
        if not secrets.compare_digest(k, token):
            await ws.close(code=1008)
            return
        await ws.accept()
        print("Telefon bağlandı")
        camera.bagli += 1
        try:
            while True:
                camera.put_jpeg(await ws.receive_bytes())
                await ws.send_text("ok")     # bir sonraki kare için onay: kuyruk birikmez
        except (WebSocketDisconnect, RuntimeError):
            print("Telefon ayrıldı (sayfayı yeniden açınca devam eder)")
        finally:
            camera.bagli = max(0, camera.bagli - 1)

    ip = lan_ip()
    cert, key = ensure_cert(ip)
    server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=port, log_level="warning", ws_max_size=MAX_BYTES,
                                           ssl_certfile=str(cert), ssl_keyfile=str(key)))
    threading.Thread(target=server.run, daemon=True).start()
    return f"https://{ip}:{port}/telefon?k={token}"
