import os
import secrets
from datetime import datetime, timedelta
from pathlib import Path

from jose import JWTError, jwt
from database import KULLANICILAR_DB
import ayarlar


def _gizli_anahtar() -> str:
    """Token imza anahtarı: .env'deki YALAN_MAKINESI_GIZLI_ANAHTAR; yoksa ilk açılışta rastgele üretilip
    backend/.gizli_anahtar dosyasında saklanır (git'e girmez). Koda yazılı anahtarla herkes token üretebilirdi."""
    anahtar = os.environ.get("YALAN_MAKINESI_GIZLI_ANAHTAR")
    if anahtar:
        return anahtar
    dosya = Path(__file__).resolve().parent / ".gizli_anahtar"
    if not dosya.exists():
        dosya.write_text(secrets.token_urlsafe(32), encoding="utf-8")
    return dosya.read_text(encoding="utf-8").strip()


SECRET_KEY = _gizli_anahtar()
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 12 * 60   # bir deney günü; test ortasında oturum düşmesin

def authenticate_user(username, password):
    user = KULLANICILAR_DB.get(username)
    if not user:
        return False
    # Ayarlar sayfasından şifre değiştirildiyse o geçerlidir; yoksa koddaki varsayılan
    dogru = ayarlar.sifre_dogru_mu(username, password)
    if dogru is None:
        dogru = user["password"] == password
    return user if dogru else False

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def token_kullanicisi(token: str | None) -> str | None:
    """Geçerli ve süresi dolmamış token'ın kullanıcı adı; değilse None."""
    if not token:
        return None
    try:
        kullanici = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM]).get("sub")
    except JWTError:
        return None
    return kullanici if kullanici in KULLANICILAR_DB else None
