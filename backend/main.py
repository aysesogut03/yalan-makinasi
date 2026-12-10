import asyncio
import time
from uuid import uuid4

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import json

import analiz
import ayarlar
import veritabani as vt
import goruntu
import kart
from schemas import LoginRequest, KatilimciCreate, OturumCreate, OturumBitis, SoruSor, SoruCevap, SoruBozuk, GercekKart
from auth import authenticate_user, create_access_token
from kayit_okuyucu import (
    CanliOkuyucu, canli_mi, en_guncel_oturum, oturum_klasorleri, oturum_meta, oturum_ozeti, KAYIT_DIZINI,
)

app = FastAPI(title="Yalan Makinesi REST API", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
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
# ESP32 ekranına canlı görüntü skoru ve oturum sonucu (veri hattı üzerinden)
kart_bildirici = kart.KartBildirici(goruntu_istemcisi)


@app.on_event("startup")
def _acilis():
    goruntu_istemcisi.baslat()
    kart_bildirici.baslat()
    print("Görüntü işleme adresi:", goruntu_istemcisi.adres)


@app.on_event("shutdown")
def _kapanis():
    goruntu_istemcisi.durdur()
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
    klasor = KAYIT_DIZINI / oturum["klasor_adi"] if oturum.get("klasor_adi") else None
    if klasor is not None and klasor.is_dir():
        oturum["sinyal_ozeti"] = oturum_ozeti(klasor)
    return oturum


# Yeni oturum: "Ölçüme geç" ile açılır, dönen kayit_id ile sorular ve sonuç bağlanır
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
    guncel = vt.oturum_guncelle(kayit_id, bitir=True, **alanlar)
    # Oturum biter bitmez analiz edilir. Analiz yapılamazsa (ör. soru yok, ölçüm yok)
    # oturum yine kaydedilir; nedeni "analiz_hatasi" olarak döner.
    sonuc, hata = _analiz_et(guncel["id"])
    kart_bildirici.sonuc_gonder(sonuc["yalan_skoru"] if sonuc else None)
    return {"status": "success", "data": vt.oturum_getir(kayit_id=kayit_id, sorularla=True),
            "analiz": sonuc, "analiz_hatasi": hata}


def _goruntu_z(oturum: dict) -> dict:
    """Soru sırası -> görüntü z-skoru (görüntü işleme o oturumda kapalıysa boş)."""
    satirlar = vt.goruntu_olcumleri(oturum["id"])
    if not satirlar:
        return {}
    g = goruntu.oturumu_analiz_et(oturum, satirlar)
    return {s["sira"]: s["ifade_z"] for s in g["sorular"] if s["ifade_z"] is not None}


def _analiz_et(oturum_id: int):
    oturum = vt.oturum_getir(oturum_id=oturum_id, sorularla=True)
    try:
        a = ayarlar.oku()["analiz"]
        sonuc = analiz.oturumu_analiz_et(oturum, KAYIT_DIZINI, _goruntu_z(oturum),
                                         agirliklar=a["agirliklar"], tepki_esigi=a["tepki_esigi"])
    except analiz.AnalizHatasi as h:
        return None, str(h)
    analiz.sonuclari_kaydet(vt, oturum, sonuc)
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
    if not oturum.get("klasor_adi") or not (KAYIT_DIZINI / oturum["klasor_adi"]).is_dir():
        raise HTTPException(status_code=404, detail="Bu oturumun ölçüm kaydı bu bilgisayarda yok")
    bas = oturum["baslangic"]
    son = oturum.get("bitis") or time.time()
    gsr_t, gsr_v, atimlar, _ = analiz.sinyalleri_oku(KAYIT_DIZINI / oturum["klasor_adi"], bas, son)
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
    kart = (soru.kart or "").strip() or None
    yeni = vt.soru_ekle(oturum["id"], metin, soru.tur, soruldugu_an, soru.sure_sn, kart)
    return {"status": "success", "data": yeni}


# Operatör, kişinin kıpırdadığı/öksürdüğü/konuştuğu soruyu "bozuk" işaretler: analizde sayılmaz
@app.put("/api/oturumlar/kayit/{kayit_id}/sorular/{sira}/bozuk")
def soru_bozuk(kayit_id: str, sira: int, istek: SoruBozuk):
    oturum = _oturum_veya_404(kayit_id)
    soru = vt.soru_guncelle(oturum["id"], sira, bozuk=int(istek.bozuk))
    if soru is None:
        raise HTTPException(status_code=404, detail="Soru bulunamadı")
    return {"status": "success", "data": soru}


# Kart bulma testinin sonunda kişi kartını açar: gerçek kart isabeti ölçmek için kaydedilir
@app.put("/api/oturumlar/{oturum_id}/gercek-kart")
def gercek_kart_kaydet(oturum_id: int, istek: GercekKart):
    oturum = vt.oturum_getir(oturum_id=oturum_id)
    if oturum is None:
        raise HTTPException(status_code=404, detail="Oturum bulunamadı")
    kart = (istek.kart or "").strip() or None
    vt.oturum_guncelle(oturum["kayit_id"], gercek_kart=kart)
    return {"status": "success", "data": vt.oturum_getir(oturum_id=oturum_id)}


@app.put("/api/oturumlar/kayit/{kayit_id}/sorular/{sira}")
def soru_cevapla(kayit_id: str, sira: int, cevap: SoruCevap):
    oturum = _oturum_veya_404(kayit_id)
    soru = vt.soru_guncelle(oturum["id"], sira, cevap=cevap.cevap)
    if soru is None:
        raise HTTPException(status_code=404, detail="Soru bulunamadı")
    return {"status": "success", "data": soru}


# 5. Görüntü işleme: canlı yüz değerleri, kalibrasyon ve oturumun görüntü analizi
@app.get("/api/goruntu/durum")
def goruntu_durumu():
    """Görüntü sunucusuna bağlı mı, hangi oturuma kaydediyor ve son değerler."""
    return goruntu_istemcisi.durum()


@app.post("/api/goruntu/kalibre")
def goruntu_kalibre():
    """Kişinin baz çizgisini yeniden alır (45 sn, kişi kontrol sorularına doğru cevap verir)."""
    if not goruntu_istemcisi.kalibre_et():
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
    await websocket.accept()
    try:
        while True:
            await websocket.send_json(goruntu_istemcisi.durum())
            await asyncio.sleep(1)
    except (WebSocketDisconnect, RuntimeError):
        pass


# 6. Canlı Veri WebSocket Akışı
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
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
                    "adres": g["adres"], "fps": (g["son"] or {}).get("fps") if g["son"] else None},
        "kayitlar": {"dizin": str(KAYIT_DIZINI), "sayi": len(klasorler),
                     "boyut_mb": round(sum(_klasor_boyutu(k) for k in klasorler) / 1e6, 1)},
    }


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


# 8. Teşhis
@app.get("/api/debug")
def debug():
    klasor = en_guncel_oturum()
    if klasor is None:
        return {"klasor": None}
    return {"klasor": klasor.name, "canli": canli_mi(klasor), **oturum_ozeti(klasor)}