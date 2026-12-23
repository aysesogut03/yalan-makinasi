# GİRİŞ: hesap denetimi ve oturum anahtarı (token).

import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from jose import JWTError, jwt
import ayarlar

# İlk giriş için hesap; şifre Ayarlar sayfasından değiştirilince bu şifre geçersiz olur
VARSAYILAN_HESAPLAR = {"admin": {"username": "admin", "full_name": "Sistem Yöneticisi", "password": "123"}}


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
    user = VARSAYILAN_HESAPLAR.get(username)
    if not user:
        return False
    # Ayarlar sayfasından şifre değiştirildiyse o geçerlidir; yoksa koddaki varsayılan
    dogru = ayarlar.sifre_dogru_mu(username, password)
    if dogru is None:
        dogru = user["password"] == password
    return user if dogru else False


def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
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
    return kullanici if kullanici in VARSAYILAN_HESAPLAR else None


async def ws_kabul(websocket) -> bool:
    """Websocket'i yalnızca geçerli token'la (?token=...) kabul eder; tarayıcı websocket'e başlık ekleyemez."""
    if token_kullanicisi(websocket.query_params.get("token")) is None:
        await websocket.close(code=1008)
        return False
    await websocket.accept()
    return True
