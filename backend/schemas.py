from typing import Literal, Optional

from pydantic import BaseModel, Field


# Giriş İsteği
class LoginRequest(BaseModel):
    username: str
    password: str


# Katılımcı Tanımı: ad ve soyad ayrı gönderilir. Eski arayüzle uyum için yalnızca
# "ad_soyad" da gönderilebilir; o zaman son kelime soyad sayılır.
class KatilimciCreate(BaseModel):
    ad: Optional[str] = None
    soyad: Optional[str] = None
    ad_soyad: Optional[str] = None
    yas: Optional[int] = Field(default=None, ge=0, le=130)
    cinsiyet: Optional[str] = None
    notlar: Optional[str] = None

    def ad_ve_soyad(self) -> tuple[str, str]:
        ad, soyad = (self.ad or "").strip(), (self.soyad or "").strip()
        if not (ad and soyad) and self.ad_soyad:
            parcalar = self.ad_soyad.strip().rsplit(" ", 1)
            ad, soyad = (parcalar[0], parcalar[1]) if len(parcalar) == 2 else (parcalar[0], "")
        return ad.strip(), soyad.strip()


# Oturum Kaydı Tanımı (ortalama/skor alanları eski arayüzden gelebilir, kullanılmaz:
# sonuçlar oturum bitince ve analizde yazılır)
class OturumCreate(BaseModel):
    katilimci_id: int
    test_adi: Optional[str] = "Poligraf Biyosinyal Oturumu"
    notlar: Optional[str] = None
    ortalama_bpm: Optional[float] = None
    ortalama_gsr: Optional[float] = None
    yalan_skoru: Optional[float] = None


# Ölçüm bitince arayüzün gönderdiği özet
class OturumBitis(BaseModel):
    ortalama_bpm: Optional[float] = None
    ortalama_gsr: Optional[float] = None
    sure_sn: Optional[float] = None
    yalan_skoru: Optional[float] = None


SoruTuru = Literal["notr", "kontrol", "asil"]


class SoruSor(BaseModel):
    metin: str
    tur: SoruTuru = "asil"
    sure_sn: Optional[float] = None  # Arayüzdeki ölçüm süresi (gösterim için)
    kart: Optional[str] = None       # Kart bulma testinde sorulan kart; ısınma/tampon sorusunda boş


class SoruBozuk(BaseModel):
    bozuk: bool


class GercekKart(BaseModel):
    kart: Optional[str] = None       # Test sonunda kişinin açtığı kart (boş: silinir)


class SoruCevap(BaseModel):
    cevap: Literal["evet", "hayir"]
