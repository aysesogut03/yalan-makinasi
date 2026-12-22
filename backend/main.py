import asyncio
import threading
import time
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import json

import analiz
import ayarlar
import veritabani as vt
import goruntu
import kart
import goruntu_sureci
import hazirlik
import kart_testi_akisi
import sinyal_arsivi
import veri_seti
from schemas import LoginRequest, KatilimciCreate, OturumCreate, OturumBitis, SoruSor, SoruCevap
from auth import authenticate_user, create_access_token, token_kullanicisi
from kayit_okuyucu import (
    CanliOkuyucu, canli_mi, en_guncel_oturum, oturum_klasorleri, oturum_meta, oturum_ozeti, KAYIT_DIZINI,
)

app = FastAPI(title="Yalan Makinesi REST API", version="1.0")

# Giriş: /api uçları (giriş hariç) geçerli token ister. Token "Authorization: Bearer ..." başlığında,
# başlık eklenemeyen indirme bağlantısında ?token=... ile gelir. Websocket'ler aşağıda _ws_kabul ile.
# Bu middleware CORS'tan önce eklenir: Starlette'te son eklenen en dışta çalışır, 401 de CORS başlığı alır.
ACIK_YOLLAR = {"/api/login"}


@app.middleware("http")
async def giris_denetimi(request: Request, call_next):
    if request.url.path.startswith("/api/") and request.url.path not in ACIK_YOLLAR and request.method != "OPTIONS":
        baslik = request.headers.get("authorization", "")
        token = baslik[7:] if baslik.lower().startswith("bearer ") else request.query_params.get("token")
        if token_kullanicisi(token) is None:
            return JSONResponse({"detail": "Giriş gerekli"}, status_code=401)
    return await call_next(request)


async def _ws_kabul(websocket: WebSocket) -> bool:
    """Websocket'i yalnızca geçerli token'la (?token=...) kabul eder; tarayıcı websocket'e başlık ekleyemez."""
    if token_kullanicisi(websocket.query_params.get("token")) is None:
        await websocket.close(code=1008)
        return False
    await websocket.accept()
    return True

app.add_middleware(
    CORSMiddleware,
    # Yalnızca bu bilgisayardaki sayfalar (arayüz: localhost:5173). "*" iken tarayıcıda açılan herhangi
    # bir site localhost:8000'den katılımcı ve ölçüm verisini okuyabilirdi.
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Tablolar yoksa oluşturulur. backend/.env'de DATABASE_URL varsa ekibin ortak
# PostgreSQL'i (Supabase), yoksa bu bilgisayardaki SQLite dosyası kullanılır.
vt.kur()
print("Veritabanı:", vt.nerede())

# Görüntü işleme sunucusu (goruntu_isleme/server.py) arka planda okunur; kapalıysa sorun değil.
goruntu_istemcisi = goruntu.GoruntuIstemcisi(vt)
# "Ölçümü Başlat"ta kamerayı açar, ölçüm bitince kapatır (yalnızca kendi açtığını)
kamera = goruntu_sureci.GoruntuSureci(goruntu_istemcisi.adres)
# ESP32 ekranına canlı görüntü skoru ve oturum sonucu (veri hattı üzerinden)
kart_bildirici = kart.KartBildirici(goruntu_istemcisi)


@app.on_event("startup")
def _acilis():
    goruntu_istemcisi.baslat()
    kart_bildirici.baslat()
    print("Görüntü işleme adresi:", goruntu_istemcisi.adres)
    # Bu bilgisayarda ölçülüp ham verisi henüz ortak veri tabanına çıkmamış oturumlar
    threading.Thread(target=_eksik_sinyalleri_yukle, daemon=True).start()


def _eksik_sinyalleri_yukle():
    try:
        sayi = sinyal_arsivi.eksikleri_yukle(vt, KAYIT_DIZINI)
    except Exception as h:
        print("Ham ölçümler veri tabanına yüklenemedi:", h)
        return
    if sayi:
        print(f"Ham ölçümler veri tabanına yüklendi: {sayi} oturum")


def _sinyal_yukle(oturum: dict) -> None:
    """Biten oturumun ham ölçümlerini ortak veri tabanına yükler; hata oturumu bozmaz."""
    try:
        sinyal_arsivi.yukle(vt, oturum, KAYIT_DIZINI)
    except Exception as h:
        print(f"[sinyal] {oturum['kayit_id']} yüklenemedi (açılışta yeniden denenecek): {h}")


def _kayit_dizini(oturum: dict):
    """Oturumun CSV klasörünü içeren dizin: bu bilgisayar ya da ortak veri tabanından inen kopya."""
    return sinyal_arsivi.kayit_dizini(vt, oturum, KAYIT_DIZINI)


@app.on_event("shutdown")
def _kapanis():
    if kart_testi_akisi.aktif_test() is not None:
        kart_testi_akisi.aktif_test().durdur()
    goruntu_istemcisi.durdur()
    kamera.kapat()
    kart_bildirici.durdur()
    vt.kapat()


def _canli_klasor_adi():
    """Veri hattının şu an yazdığı kayıt klasörü (okuyucu çalışmıyorsa None)."""
    klasor = en_guncel_oturum()
    return klasor.name if klasor is not None and canli_mi(klasor) else None


def _oturum_sirasinda_yazilan_klasor(baslangic: float):
    """Oturum başladıktan sonra veri yazılmış en son kayıt klasörü (kart arada sustuysa da bulunur)."""
    klasor = en_guncel_oturum()
    try:
        if klasor is not None and (klasor / "olcumler.csv").stat().st_mtime >= baslangic:
            return klasor.name
    except OSError:
        pass
    return None


def esp32_baglanti_durumu() -> dict:
    """Veri hattının yazdığı kayitlar/baglanti.json: kart bağlı değilse nedeni ve portlar.
    Veri hattı bağlanamadığı sürece dosyayı 3 sn'de bir yeniler; eskiyse veri hattı kapalıdır."""
    try:
        d = json.loads((KAYIT_DIZINI / "baglanti.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"hata": None, "portlar": [], "adres": None}
    taze = time.time() - float(d.get("t") or 0) < 10
    hata = d.get("hata") if taze and not d.get("bagli") else None
    return {"hata": hata, "portlar": d.get("portlar") or [], "adres": d.get("adres")}


def _oturum_veya_404(kayit_id: str, sorularla: bool = False):
    oturum = vt.oturum_getir(kayit_id=kayit_id, sorularla=sorularla)
    if oturum is None:
        raise HTTPException(status_code=404, detail="Oturum bulunamadı")
    return oturum


# 1. Giriş Endpoint'i
@app.post("/api/login")
def login(request: LoginRequest):
    user = authenticate_user(request.username, request.password)
    if not user:
        raise HTTPException(status_code=400, detail="Kullanıcı adı veya şifre hatalı!")

    token = create_access_token(data={"sub": user["username"]})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"username": user["username"], "full_name": user["full_name"]}
    }


# 2. Katılımcılar
@app.get("/api/katilimcilar")
def get_katilimcilar():
    return vt.katilimcilari_listele()


@app.post("/api/katilimcilar")
def create_katilimci(katilimci: KatilimciCreate):
    ad, soyad = katilimci.ad_ve_soyad()
    if not ad or not soyad:
        raise HTTPException(status_code=400, detail="Ad ve soyad boş olamaz")
    return vt.katilimci_ekle(ad, soyad, katilimci.yas, katilimci.cinsiyet, katilimci.notlar)


@app.get("/api/katilimcilar/{katilimci_id}")
def get_katilimci(katilimci_id: int):
    katilimci = vt.katilimci_getir(katilimci_id)
    if katilimci is None:
        raise HTTPException(status_code=404, detail="Katılımcı bulunamadı")
    katilimci["oturumlar"] = vt.oturumlari_listele(katilimci_id)
    return katilimci


@app.delete("/api/katilimcilar/{katilimci_id}")
def delete_katilimci(katilimci_id: int):
    if not vt.katilimci_sil(katilimci_id):
        raise HTTPException(status_code=404, detail="Katılımcı bulunamadı")
    return {"status": "success"}


# 3. Oturumlar
@app.get("/api/oturumlar")
def get_oturumlar():
    return vt.oturumlari_listele()


@app.get("/api/oturumlar/{oturum_id}")
def get_oturum(oturum_id: int):
    oturum = vt.oturum_getir(oturum_id=oturum_id, sorularla=True)
    if oturum is None:
        raise HTTPException(status_code=404, detail="Oturum bulunamadı")
    klasor = _kayit_dizini(oturum) / oturum["klasor_adi"] if oturum.get("klasor_adi") else None
    if klasor is not None and klasor.is_dir():
        oturum["sinyal_ozeti"] = oturum_ozeti(klasor)
    return oturum


# Yeni oturum: Canlı Ölçüm'de "Ölçümü Başlat" ile açılır (vazgeçilen hazırlıklar veri tabanına
# yazılmasın); dönen kayit_id ile sorular ve sonuç bağlanır
@app.post("/api/oturumlar")
def create_oturum(oturum: OturumCreate):
    if vt.katilimci_getir(oturum.katilimci_id) is None:
        raise HTTPException(status_code=404, detail="Katılımcı bulunamadı")
    kayit = vt.oturum_baslat(
        kayit_id=uuid4().hex[:12],
        katilimci_id=oturum.katilimci_id,
        test_adi=oturum.test_adi,
        notlar=oturum.notlar,
        klasor_adi=_canli_klasor_adi(),
    )
    # Oturum açık kaldıkça görüntü değerleri bu oturuma yazılır
    goruntu_istemcisi.kayda_basla(kayit["id"])
    kart_bildirici.sonuc_gonder(None)        # ekrandaki önceki sonucu sil
    return {"status": "success", "data": kayit}


# "Ölçümü Başlat": kamera açılır (kapalıysa), görüntü değerleri bu oturuma yazılmaya başlar ve
# kamera hazır olunca görüntü kalibrasyonu (kişinin yüz baz çizgisi) sensörlerin kalibrasyonuyla aynı sürede başlar.
@app.post("/api/oturumlar/kayit/{kayit_id}/baslat")
def olcumu_baslat(kayit_id: str):
    oturum = _oturum_veya_404(kayit_id)
    if oturum["durum"] != "devam":
        raise HTTPException(status_code=409, detail="Bu oturum bitmiş; yeni ölçüm için yeni oturum açın")
    goruntu_istemcisi.kayda_basla(oturum["id"])
    durum = kamera.ac()
    # Sayfa yenilenip aynı oturuma dönüldüyse (kalibrasyon kayıtlı) görüntü yeniden kalibre edilmez
    if durum["durum"] != "acilamadi" and oturum.get("kalibrasyon_son") is None:
        goruntu_istemcisi.kalibrasyon_iste(ayarlar.oku()["olcum"]["kalibrasyon_sn"])
    return {"kamera": durum}


class KalibrasyonBitti(BaseModel):
    sure_sn: float = Field(gt=0, le=600)   # elektrotlar takılı ve sinyal temizken geçen süre


# Canlı Ölçüm, kalibrasyon süresi boyunca sinyal temiz kalınca çağırır. Zaman burada, bilgisayar
# saatiyle damgalanır (veri hattının CSV'leriyle aynı saat); analiz normal değerleri bu aralıktan alır.
@app.post("/api/oturumlar/kayit/{kayit_id}/kalibrasyon")
def kalibrasyon_bitti(kayit_id: str, k: KalibrasyonBitti):
    oturum = _oturum_veya_404(kayit_id)
    son = time.time()
    bas = max(oturum["baslangic"], son - k.sure_sn)
    vt.kalibrasyon_kaydet(kayit_id, bas, son)
    # Kişinin normal değerleri hemen hesaplanıp yazılır: Canlı Ölçüm, soruların sonucunu
    # beklemeden canlı değerlerin bu normalden ne kadar saptığını gösterir. Oturum sonundaki
    # analiz aynı aralıktan yeniden hesaplar.
    if not oturum.get("klasor_adi"):
        klasor_adi = _oturum_sirasinda_yazilan_klasor(oturum["baslangic"])
        if klasor_adi:
            vt.oturum_guncelle(kayit_id, klasor_adi=klasor_adi)
            oturum["klasor_adi"] = klasor_adi
    normal = None
    if oturum.get("klasor_adi"):
        normal = analiz.kalibrasyonu_hesapla(KAYIT_DIZINI / oturum["klasor_adi"], bas, son)
        vt.oturum_guncelle(kayit_id, **{a: normal[a] for a in
                                        ("normal_gsr", "normal_gsr_std", "normal_bpm", "normal_bpm_std")})
    return {"oturum": vt.oturum_getir(kayit_id=kayit_id), "normal": normal}


# Ölçüm bitince sonuçları oturuma yazma
@app.put("/api/oturumlar/kayit/{kayit_id}")
def bitir_oturum(kayit_id: str, bitis: OturumBitis):
    oturum = _oturum_veya_404(kayit_id)
    alanlar = bitis.model_dump(exclude_none=True)
    # Oturum açılırken veri akmıyorduysa (okuyucu sonradan başlatıldı ya da kart sustu)
    # klasör şimdi bulunur
    if not oturum.get("klasor_adi"):
        klasor_adi = _oturum_sirasinda_yazilan_klasor(oturum["baslangic"])
        if klasor_adi:
            alanlar["klasor_adi"] = klasor_adi
    goruntu_istemcisi.kaydi_durdur(oturum["id"])
    kamera.kapat()
    guncel = vt.oturum_guncelle(kayit_id, bitir=True, **alanlar)
    _sinyal_yukle(guncel)
    # Oturum biter bitmez analiz edilir. Analiz yapılamazsa (ör. soru yok, ölçüm yok)
    # oturum yine kaydedilir; nedeni "analiz_hatasi" olarak döner.
    sonuc, hata = _analiz_et(guncel["id"])
    kart_bildirici.sonuc_gonder(sonuc["yalan_skoru"] if sonuc else None)
    return {"status": "success", "data": vt.oturum_getir(kayit_id=kayit_id, sorularla=True),
            "analiz": sonuc, "analiz_hatasi": hata}


# Canlı soru sonucu: GSR/nabız penceresi ve soru sonrası 10 sn'lik göz kaçırma sayımı kapanınca
SORU_BEKLEME_SN = max(analiz.SORU_PENCERE_SN, goruntu.BAKIS_GECIKME + 1.0)


def _goruntu_z(oturum: dict) -> dict:
    """Soru sırası -> görüntü z-skoru (görüntü işleme o oturumda kapalıysa boş)."""
    satirlar = vt.goruntu_olcumleri(oturum["id"])
    if not satirlar:
        return {}
    g = goruntu.oturumu_analiz_et(oturum, satirlar)
    return {s["sira"]: s["tepki_z"] for s in g["sorular"] if s["tepki_z"] is not None}


def _kalibrasyon_ortalamalari(oturum: dict) -> dict | None:
    """Analiz yapılamasa da (ör. soru sorulmadı) kalibrasyon aralığının ortalamaları."""
    if not (oturum.get("klasor_adi") and oturum.get("kalibrasyon_bas") and oturum.get("kalibrasyon_son")):
        return None
    klasor = _kayit_dizini(oturum) / oturum["klasor_adi"]
    if not klasor.is_dir():
        return None
    return analiz.kalibrasyonu_hesapla(klasor, oturum["kalibrasyon_bas"], oturum["kalibrasyon_son"])


def _analiz_et(oturum_id: int):
    oturum = vt.oturum_getir(oturum_id=oturum_id, sorularla=True)
    try:
        a = ayarlar.oku()["analiz"]
        sonuc = analiz.oturumu_analiz_et(oturum, _kayit_dizini(oturum), _goruntu_z(oturum),
                                         agirliklar=a["agirliklar"], tepki_esigi=a["tepki_esigi"])
    except analiz.AnalizHatasi as h:
        if oturum["durum"] == "bitti":
            veri_seti.kaydet(vt, oturum_id, None, str(h), _kalibrasyon_ortalamalari(oturum))
        return None, str(h)
    analiz.sonuclari_kaydet(vt, oturum, sonuc)
    if oturum["durum"] == "bitti":
        veri_seti.kaydet(vt, oturum_id, sonuc)
    return sonuc, None


# Analizi (yeniden) çalıştırma: ör. yöntem değişince eski oturumlar yeniden hesaplanır
@app.post("/api/oturumlar/{oturum_id}/analiz")
def analiz_et(oturum_id: int):
    if vt.oturum_getir(oturum_id=oturum_id) is None:
        raise HTTPException(status_code=404, detail="Oturum bulunamadı")
    sonuc, hata = _analiz_et(oturum_id)
    if hata:
        raise HTTPException(status_code=400, detail=hata)
    return sonuc


# Oturum Özeti grafiği için sinyal: GSR saniyede 5 nokta, nabız her temiz atımda,
# soruların zamanı. Zamanlar oturum başından itibaren saniye.
@app.get("/api/oturumlar/{oturum_id}/sinyal")
def oturum_sinyali(oturum_id: int):
    oturum = vt.oturum_getir(oturum_id=oturum_id, sorularla=True)
    if oturum is None:
        raise HTTPException(status_code=404, detail="Oturum bulunamadı")
    dizin = _kayit_dizini(oturum)
    if not oturum.get("klasor_adi") or not (dizin / oturum["klasor_adi"]).is_dir():
        raise HTTPException(status_code=404, detail="Bu oturumun ölçüm kaydı ne bu bilgisayarda ne ortak veri tabanında var")
    bas = oturum["baslangic"]
    son = oturum.get("bitis") or time.time()
    gsr_t, gsr_v, atimlar, _ = analiz.sinyalleri_oku(dizin / oturum["klasor_adi"], bas, son)
    gsr = [{"t": round(t - bas, 2), "mv": v} for i, (t, v) in enumerate(zip(gsr_t, gsr_v)) if i % 10 == 0]
    nabiz = [{"t": round(t - bas, 2), "bpm": round(b, 1)} for t, b in analiz.temiz_nabiz(atimlar)]
    sorular = [{"sira": q["sira"], "tur": q["tur"], "metin": q["metin"], "t": round(q["t"] - bas, 2),
                "tepki_var": q.get("tepki_var")} for q in oturum.get("sorular", [])]
    return {"gsr": gsr, "nabiz": nabiz, "sorular": sorular}


@app.delete("/api/oturumlar/{oturum_id}")
def delete_oturum(oturum_id: int):
    goruntu_istemcisi.kaydi_durdur(oturum_id)
    if not vt.oturum_sil(oturum_id):
        raise HTTPException(status_code=404, detail="Oturum bulunamadı")
    return {"status": "success"}


# 4. Sorular: her soru, sorulduğu an (bilgisayar saati, Unix saniye) ile kaydedilir.
# Bu saat veri hattının olcumler.csv / atimlar.csv dosyalarındaki "t" sütunuyla aynıdır;
# böylece her sorudan sonraki GSR ve nabız tepkisi bulunabilir.
@app.get("/api/oturumlar/kayit/{kayit_id}")
def get_oturum_kayit(kayit_id: str):
    """Canlı Ölçüm sayfası için: aktif oturum, katılımcısı ve şimdiye kadar sorulan sorular."""
    oturum = _oturum_veya_404(kayit_id, sorularla=True)
    oturum["katilimci"] = vt.katilimci_getir(oturum["katilimci_id"])
    # Backend yeniden başlatıldıysa görüntü kaydı açık oturuma kaldığı yerden devam eder
    if oturum["durum"] == "devam":
        goruntu_istemcisi.kayda_basla(oturum["id"])
    return oturum


@app.get("/api/oturumlar/kayit/{kayit_id}/sorular")
def get_sorular(kayit_id: str):
    return _oturum_veya_404(kayit_id, sorularla=True)["sorular"]


@app.post("/api/oturumlar/kayit/{kayit_id}/sorular")
def soru_sor(kayit_id: str, soru: SoruSor):
    # Zaman, istek gelir gelmez alınır: veritabanı sorgularının süresi sorunun
    # zamanını kaydırmasın (tepki bu andan sonraki saniyelerde aranır).
    soruldugu_an = round(time.time(), 3)
    oturum = _oturum_veya_404(kayit_id)
    if oturum["durum"] == "bitti":
        raise HTTPException(status_code=400, detail="Bu oturum bitmiş; yeni soru eklenemez")
    metin = soru.metin.strip()
    if not metin:
        raise HTTPException(status_code=400, detail="Soru metni boş olamaz")
    yeni = vt.soru_ekle(oturum["id"], metin, soru.tur, soruldugu_an, soru.sure_sn)
    return {"status": "success", "data": yeni}


@app.put("/api/oturumlar/kayit/{kayit_id}/sorular/{sira}")
def soru_cevapla(kayit_id: str, sira: int, cevap: SoruCevap):
    oturum = _oturum_veya_404(kayit_id)
    soru = vt.soru_guncelle(oturum["id"], sira, cevap=cevap.cevap)
    if soru is None:
        raise HTTPException(status_code=404, detail="Soru bulunamadı")
    return {"status": "success", "data": soru}


@app.get("/api/oturumlar/kayit/{kayit_id}/sorular/{sira}/sonuc")
def soru_sonucu(kayit_id: str, sira: int):
    """Ölçüm sürerken tek sorunun anlık sonucu (Canlı Ölçüm'deki soru paneli için).
    Soru sorulduktan SORU_BEKLEME_SN saniye sonra hazır olur; o zamana kadar
    "bekleniyor" döner. Analiz, tepki penceresi kapanmış bütün sorularla o ana kadarki
    ölçümler üzerinden yapılır (kalibrasyon, gürültü ve kontrol soruları kıyası için).
    Sonuç veritabanına yazılmaz; oturum bitince bütün oturum analiz edilip yazılır."""
    oturum = _oturum_veya_404(kayit_id, sorularla=True)
    soru = next((s for s in oturum["sorular"] if s["sira"] == sira), None)
    if soru is None:
        raise HTTPException(status_code=404, detail="Soru bulunamadı")
    simdi = time.time()
    kalan = soru["t"] + SORU_BEKLEME_SN - simdi
    if kalan > 0:
        return {"durum": "bekleniyor", "kalan_sn": int(kalan) + 1}

    if not oturum.get("klasor_adi"):
        klasor_adi = _oturum_sirasinda_yazilan_klasor(oturum["baslangic"])
        if klasor_adi:
            vt.oturum_guncelle(kayit_id, klasor_adi=klasor_adi)
            oturum["klasor_adi"] = klasor_adi
    # Penceresi henüz kapanmamış sorular yarım veriyle hesaplanmasın
    oturum["sorular"] = [s for s in oturum["sorular"] if s["t"] + SORU_BEKLEME_SN <= simdi]
    if goruntu_istemcisi.kayit_oturum_id == oturum["id"]:
        goruntu_istemcisi.bosalt()           # tampondaki görüntü değerleri de hesaba girsin
    try:
        a = ayarlar.oku()["analiz"]
        sonuc = analiz.oturumu_analiz_et(oturum, KAYIT_DIZINI, _goruntu_z(oturum),
                                         agirliklar=a["agirliklar"], tepki_esigi=a["tepki_esigi"])
    except analiz.AnalizHatasi as h:
        return {"durum": "hata", "mesaj": str(h)}
    s = next(x for x in sonuc["sorular"] if x["sira"] == sira)
    return {
        "durum": "hazir", "sira": sira, "tur": s["tur"], "karar": s["karar"], "skor": s["skor"],
        "tepki_var": s["tepki_var"], "gsr_z": s["gsr_z"], "nabiz_z": s["nabiz_z"], "goruntu_z": s["goruntu_z"],
        "asil_esigi": sonuc["asil_esigi"], "kalibrasyon": sonuc["kalibrasyon"],
        "uyarilar": s["uyarilar"] + sonuc["uyarilar"],
    }


# 5. Görüntü işleme: canlı yüz değerleri, kalibrasyon ve oturumun görüntü analizi
@app.get("/api/goruntu/durum")
def goruntu_durumu():
    """Görüntü sunucusuna bağlı mı, hangi oturuma kaydediyor ve son değerler."""
    return goruntu_istemcisi.durum()


@app.post("/api/goruntu/kalibre")
def goruntu_kalibre():
    """Kişinin baz çizgisini yeniden alır (sensörlerin kalibrasyon süresi kadar, kişi sakin ve doğru cevaplar)."""
    if not goruntu_istemcisi.kalibre_et(ayarlar.oku()["olcum"]["kalibrasyon_sn"]):
        raise HTTPException(status_code=503, detail="Görüntü işleme sunucusuna ulaşılamadı")
    return {"status": "success"}


@app.get("/api/oturumlar/{oturum_id}/goruntu")
def oturum_goruntusu(oturum_id: int):
    oturum = vt.oturum_getir(oturum_id=oturum_id, sorularla=True)
    if oturum is None:
        raise HTTPException(status_code=404, detail="Oturum bulunamadı")
    if goruntu_istemcisi.kayit_oturum_id == oturum_id:
        goruntu_istemcisi.bosalt()           # açık oturumda tampondakiler de görünsün
    return goruntu.oturumu_analiz_et(oturum, vt.goruntu_olcumleri(oturum_id))


@app.websocket("/ws/goruntu")
async def goruntu_websocket(websocket: WebSocket):
    """Arayüzün Görüntü İşleme sayfası için saniyede bir durum + son değerler."""
    if not await _ws_kabul(websocket):
        return
    try:
        while True:
            await websocket.send_json(goruntu_istemcisi.durum())
            await asyncio.sleep(1)
    except (WebSocketDisconnect, RuntimeError):
        pass


# 6. Canlı Veri WebSocket Akışı
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    if not await _ws_kabul(websocket):
        return
    # Yalnızca şu an yazılan (canlı) kayıt gönderilir; eski kayıt canlıymış gibi oynatılmaz.
    # Okuyucu yeniden başlatılıp yeni bir kayıt klasörü açarsa ona geçilir.
    klasor, okuyucu = None, None
    try:
        while True:
            guncel = en_guncel_oturum()
            if guncel is None or not canli_mi(guncel):
                klasor, okuyucu = None, None
                b = esp32_baglanti_durumu()
                await websocket.send_json({"durum": "veri_yok", "esp32_hata": b["hata"], "portlar": b["portlar"]})
            else:
                if guncel != klasor:
                    klasor, okuyucu = guncel, CanliOkuyucu(guncel)
                okuyucu.ilerle()
                nokta = okuyucu.nokta()
                await websocket.send_json(nokta or {"durum": "hesaplaniyor"})
            await asyncio.sleep(1)
    except (WebSocketDisconnect, RuntimeError):
        print("İstemci canlı veri yayınından ayrıldı.")


# Teste hazır mı (Kart Testi'ndeki kutu ve bütün sayfalardaki üst rozet; test açık olmasa da)
@app.get("/api/hazirlik")
def hazirlik_durumu():
    return hazirlik.izleyici.durum(goruntu_istemcisi)


# 7. Ayarlar ve sistem durumu (Ayarlar sayfası)
class SifreDegistir(BaseModel):
    kullanici: str = "admin"
    mevcut: str
    yeni: str


@app.get("/api/ayarlar")
def ayarlari_getir():
    return {**ayarlar.oku(), "varsayilan": ayarlar.VARSAYILAN}


@app.put("/api/ayarlar")
def ayarlari_kaydet(yeni: dict):
    try:
        return ayarlar.guncelle(yeni)
    except ayarlar.AyarHatasi as h:
        raise HTTPException(status_code=400, detail=str(h))


@app.post("/api/ayarlar/varsayilan")
def ayarlari_sifirla():
    return ayarlar.varsayilana_don()


@app.post("/api/ayarlar/sifre")
def sifre_degistir(istek: SifreDegistir):
    if not authenticate_user(istek.kullanici, istek.mevcut):
        raise HTTPException(status_code=400, detail="Mevcut şifre yanlış")
    try:
        ayarlar.sifre_degistir(istek.kullanici, istek.yeni)
    except ayarlar.AyarHatasi as h:
        raise HTTPException(status_code=400, detail=str(h))
    return {"status": "success"}


def _seri_portlar():
    """Bilgisayardaki seri portlar (pyserial kurulu değilse None)."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return None
    return [{"ad": p.device, "aciklama": p.description} for p in list_ports.comports()]


def _klasor_boyutu(klasor) -> int:
    try:
        return sum(f.stat().st_size for f in klasor.rglob("*") if f.is_file())
    except OSError:
        return 0


@app.get("/api/sistem")
def sistem_durumu():
    """Ayarlar sayfasındaki durum kartları: veritabanı, ESP32/veri hattı, görüntü, kayıtlar."""
    klasor = en_guncel_oturum()
    canli = klasor is not None and canli_mi(klasor)
    kaynak = oturum_meta(klasor).get("kaynak") if canli else None
    baglanti = esp32_baglanti_durumu()
    klasorler = oturum_klasorleri()
    g = goruntu_istemcisi.durum()
    return {
        "veritabani": {"nerede": vt.nerede(), "postgres": vt.postgres_mi(),
                       "katilimci": len(vt.katilimcilari_listele()), "oturum": len(vt.oturumlari_listele())},
        "esp32": {"canli": canli, "kaynak": kaynak,
                  "sahte": bool(kaynak and kaynak.startswith("socket://")),
                  "klasor": klasor.name if canli else None,
                  "hata": None if canli else baglanti["hata"], "adres": baglanti["adres"]},
        "seri_portlar": _seri_portlar() or [{"ad": p, "aciklama": ""} for p in baglanti["portlar"]],
        "goruntu": {"bagli": g["bagli"], "sunucu_acik": g.get("sunucu_acik"), "hata": g.get("hata"),
                    "adres": g["adres"], "fps": (g["son"] or {}).get("fps") if g["son"] else None,
                    "kaynak": g.get("kaynak"), "telefon_url": g.get("telefon_url"),
                    "telefon_bagli": g.get("telefon_bagli"), "telefon_qr_url": g.get("telefon_qr_url")},
        "kayitlar": {"dizin": str(KAYIT_DIZINI), "sayi": len(klasorler),
                     "boyut_mb": round(sum(_klasor_boyutu(k) for k in klasorler) / 1e6, 1)},
    }


# Veri seti: biten her ölçümün özeti (veri_seti tablosu); JSON ya da Excel'de açılacak CSV
@app.get("/api/veri-seti")
def veri_seti_getir():
    return vt.veri_seti_listele()


@app.get("/api/veri-seti.csv")
def veri_seti_csv():
    import csv
    import io
    satirlar = vt.veri_seti_listele()
    cikti = io.StringIO()
    if satirlar:
        yazici = csv.DictWriter(cikti, fieldnames=list(satirlar[0]))
        yazici.writeheader()
        yazici.writerows(satirlar)
    ad = time.strftime("veri-seti-%Y%m%d-%H%M.csv")
    return Response("\ufeff" + cikti.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{ad}"'})


@app.get("/api/disa-aktar")
def disa_aktar():
    """Bütün katılımcılar ve oturumlar (sorularıyla) tek bir JSON dosyası olarak."""
    oturumlar = [vt.oturum_getir(oturum_id=o["id"], sorularla=True) for o in vt.oturumlari_listele()]
    veri = {"olusturma": time.strftime("%Y-%m-%d %H:%M:%S"),
            "katilimcilar": vt.katilimcilari_listele(), "oturumlar": oturumlar}
    govde = json.dumps(veri, ensure_ascii=False, indent=2, default=str)
    ad = time.strftime("yalan-makinesi-%Y%m%d-%H%M.json")
    return Response(govde, media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{ad}"'})


# 8. Kart testi (README.md, 7. bölüm). Akış backend/kart_testi_akisi.py'de; tahmin
# kart_testi/kart_degerlendir.py'den gelir. Aynı anda tek test yürür; telefon ekranı 8770 kapısında.
class KartTestiAc(BaseModel):
    kisi_kodu: str
    degisiklik: dict | None = None      # yalnızca deneme için (ör. sahte ESP ile kısa test); sunumda boş


class KartOnKontrol(BaseModel):
    devam: bool


class KartTestiBitir(BaseModel):
    bozulanlar: list[int] = []
    gizli: str | None = None


class KartYenidenDegerlendir(BaseModel):
    gizli: str | None = None


def _kart_testi_veya_409():
    test = kart_testi_akisi.aktif_test()
    if test is None:
        raise HTTPException(status_code=409, detail="Etkin kart testi yok")
    return test


def _kart_istegi(islem):
    try:
        return islem()
    except ValueError as h:
        raise HTTPException(status_code=409, detail=str(h))


@app.get("/api/kart-testi/varsayilan")
def kart_testi_varsayilan():
    return kart_testi_akisi.KARARLAR


@app.post("/api/kart-testi")
def kart_testi_ac(istek: KartTestiAc):
    try:
        return kart_testi_akisi.yeni_test(vt, istek.kisi_kodu, istek.degisiklik,
                                          goruntu=goruntu_istemcisi, kamera=kamera).ozet()
    except OSError as h:
        raise HTTPException(status_code=409, detail=f"Telefon ekranı sunucusu açılamadı (8770 kapısı dolu olabilir): {h}")
    except ValueError as h:
        raise HTTPException(status_code=409, detail=str(h))


@app.get("/api/kart-testi/aktif")
def kart_testi_aktif():
    test = kart_testi_akisi.aktif_test()
    return test.ozet() if test else None


@app.post("/api/kart-testi/aktif/baslat")
def kart_testi_baslat():
    test = _kart_testi_veya_409()
    _kart_istegi(test.baslat)
    return test.ozet()


@app.post("/api/kart-testi/aktif/on-kontrol")
def kart_testi_on_kontrol(istek: KartOnKontrol):
    test = _kart_testi_veya_409()
    _kart_istegi(lambda: test.on_kontrol_karari(istek.devam))
    return test.ozet()


@app.post("/api/kart-testi/aktif/bozuldu")
def kart_testi_bozuldu():
    """O anki kartı bozuldu diye işaretler (ani ses, öksürük, kıpırdama). İşaretlenecek kart yoksa sira null."""
    return {"sira": _kart_testi_veya_409().bozuldu()}


@app.post("/api/kart-testi/aktif/durdur")
def kart_testi_durdur():
    test = _kart_testi_veya_409()
    test.durdur()
    return test.ozet()


@app.post("/api/kart-testi/aktif/bitir")
def kart_testi_bitir(istek: KartTestiBitir):
    test = _kart_testi_veya_409()
    _kart_istegi(lambda: test.bitir(istek.bozulanlar, istek.gizli))
    return test.ozet()


@app.websocket("/ws/kart-testi")
async def kart_testi_websocket(websocket: WebSocket):
    """Operatör ekranı için saniyede bir etkin testin durumu (yoksa null)."""
    if not await _ws_kabul(websocket):
        return
    try:
        while True:
            test = kart_testi_akisi.aktif_test()
            await websocket.send_json({"test": test.ozet() if test else None})
            await asyncio.sleep(1)
    except (WebSocketDisconnect, RuntimeError):
        pass


@app.get("/api/kart-testleri")
def kart_testleri():
    return vt.kart_testleri_listele()


@app.get("/api/kart-testleri/{kayit_id}")
def kart_testi_getir(kayit_id: str):
    test = vt.kart_testi_getir(kayit_id, ayrintili=True)
    if test is None:
        raise HTTPException(status_code=404, detail="Kart testi bulunamadı")
    test["sonuc"] = kart_testi_akisi.kayitli_sonucu_tamamla(test["sonuc"])
    return test


@app.get("/api/kart-testleri/{kayit_id}/sinyal")
def kart_testi_sinyali(kayit_id: str):
    veri = kart_testi_akisi.test_sinyali(kayit_id)
    if veri is None:
        raise HTTPException(status_code=404, detail="Bu testin ham ölçümleri bu bilgisayarda yok")
    return veri


@app.post("/api/kart-testleri/{kayit_id}/degerlendir")
def kart_testi_yeniden_degerlendir(kayit_id: str, istek: KartYenidenDegerlendir):
    try:
        return kart_testi_akisi.yeniden_degerlendir(vt, kayit_id, istek.gizli)
    except LookupError as h:
        raise HTTPException(status_code=404, detail=str(h))
    except ValueError as h:
        raise HTTPException(status_code=409, detail=str(h))


# 9. Teşhis
@app.get("/api/debug")
def debug():
    klasor = en_guncel_oturum()
    if klasor is None:
        return {"klasor": None}
    return {"klasor": klasor.name, "canli": canli_mi(klasor), **oturum_ozeti(klasor)}