from typing import Literal, Optional

from pydantic import BaseModel, Field


# Giriş İsteği
class LoginRequest(BaseModel):
    username: str
    password: str


class KatilimciCreate(BaseModel):
    ad: str
    soyad: str
    yas: Optional[int] = Field(default=None, ge=0, le=130)
    cinsiyet: Optional[str] = None
    notlar: Optional[str] = None


# Yeni soru-cevap oturumu (sonuçlar oturum bitince ve analizde yazılır)
class OturumCreate(BaseModel):
    katilimci_id: int
    test_adi: Optional[str] = "Poligraf Biyosinyal Oturumu"
    notlar: Optional[str] = None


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


class SoruCevap(BaseModel):
    cevap: Literal["evet", "hayir"]


class KalibrasyonBitti(BaseModel):
    sure_sn: float = Field(gt=0, le=600)   # elektrotlar takılı ve sinyal temizken geçen süre


class SifreDegistir(BaseModel):
    kullanici: str = "admin"
    mevcut: str
    yeni: str


class KartTestiAc(BaseModel):
    kisi_kodu: str
    degisiklik: dict | None = None      # yalnızca deneme için (ör. sahte ESP ile kısa test); normal testte boş


class KartTestiBitir(BaseModel):
    bozulanlar: list[int] = []
    gizli: str | None = None


class KartYenidenDegerlendir(BaseModel):
    gizli: str | None = None
