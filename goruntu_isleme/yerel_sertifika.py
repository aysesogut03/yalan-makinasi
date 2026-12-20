"""Telefonun tarayıcısı için yerel ağ adresi ve kendinden imzalı sertifika.

Tarayıcılar kamerayı yalnızca HTTPS sayfada açar (localhost hariç). Bu yüzden telefona açılan
sayfalar (phone.py'nin kamera sayfası ve veri hattının kart sayfası) bu sertifikayla HTTPS verilir.
Sertifika ilk çalıştırmada üretilir; telefon ilk açılışta bir kez uyarı gösterir. Kamera
kütüphanelerini yüklemez: backend de (kart sayfası için) içe aktarabilir. Yalnızca 'cryptography' ister.
"""
import datetime
import ipaddress
import socket
from pathlib import Path

CERT_DIR = Path(__file__).parent / "sertifika"     # .gitignore'da: özel anahtar asla repoya girmez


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
