"""Kamerayı çalıştırır, her saniye JSON yayınlar.

Varsayılan kapı 8001 (8000 backend'in). Backend bu sunucuyu okuyup arayüze aktarır
(backend/goruntu.py); arayüz yalnızca kamera görüntüsünü doğrudan buradan alır.
  WebSocket  ws://localhost:8001/ws         -> saniyede bir JSON
  GET        http://localhost:8001/latest    -> son JSON
  GET        http://localhost:8001/video     -> yüz ağı çizilmiş canlı görüntü (MJPEG, kaydedilmez)
  POST       http://localhost:8001/calibrate?sure=60 -> kalibrasyonu başlat (açılışta kendiliğinden başlamaz)
Eski prototipten (kullanılmıyor):
  POST       http://<pc-ip>:8001/sensors    body: {"bpm":78,"gsr":4.2}

Çalıştır: python server.py            (önizleme penceresi: q ile çık, c ile kalibre et)
          python server.py --no-preview
"""
import argparse
import asyncio
import csv
import json
import math
import os
import threading
import time

import cv2
import mediapipe as mp
import numpy as np
import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from guided import Guided
import phone
from hud import draw_banner, draw_panel, draw_touch_label
from features import FEATURES
from vision import FINGERTIPS, VisionAnalyzer

app = FastAPI(title="Yalan Makinesi - Görüntü Modülü")
# Yalnızca yerel sayfalar (arayüz geliştirme sunucusu dahil) HTTP ile okuyabilir.
app.add_middleware(CORSMiddleware, allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
                   allow_methods=["*"], allow_headers=["*"])

analyzer = VisionAnalyzer()
latest = {"status": "starting"}
rec = {"on": False, "label": ""}       # kayıt modu durumu
blind = {"on": False}                   # rehberli kayıtta skor gizlenir (kör test)
recal = {"req": False, "sure": None}                  # /calibrate isteği; kamera döngüsü kendi iş parçacığında uygular
sensors = {"t": 0.0, "bpm": None, "gsr": None}
# Arayüzdeki canlı görüntü: kamera döngüsü yalnızca izleyen varken JPEG üretir.
# Kareler bellekte tek kopya tutulur, diske yazılmaz (kişisel veri).
video = {"jpg": None, "seq": 0, "izleyen": 0}
VIDEO_FPS = 15
SENSOR_TIMEOUT = 5.0     # sn; bu kadar süre veri gelmezse null yap


class SensorData(BaseModel):
    bpm: float | None = None
    gsr: float | None = None


@app.post("/sensors")
def post_sensors(d: SensorData):
    # NaN/inf kabul edilmez: JSON'a "NaN" olarak yazılıp arayüzde JSON.parse'ı bozardı.
    # (Kontrol burada: pydantic'in allow_inf_nan=False hatası, yanıt gövdesine NaN koymaya çalışıp 500 veriyordu.)
    if any(v is not None and not math.isfinite(v) for v in (d.bpm, d.gsr)):
        raise HTTPException(status_code=422, detail="bpm ve gsr sonlu sayı olmalı")
    sensors.update(t=time.time(), bpm=d.bpm, gsr=d.gsr)
    return {"ok": True}


# Kameranın nereden geldiği: arayüz telefon adresini ve QR kodunu buradan gösterir
kaynak = {"kaynak": "kamera", "telefon_url": None, "telefon": None}
TELEFON_ZAMAN_ASIMI = 3.0      # bu kadar süre kare gelmezse telefon "bağlı değil" sayılır


def kaynak_bilgisi():
    k = {"kaynak": kaynak["kaynak"], "telefon_url": kaynak["telefon_url"]}
    cam = kaynak["telefon"]
    if cam is not None:       # kare yakın zamanda geldiyse bağlı (telefon sayfası ya da kart sayfası)
        k["telefon_bagli"] = time.time() - cam.son_kare < TELEFON_ZAMAN_ASIMI
    return k


def guncel():
    return {**latest, **kaynak_bilgisi()}


@app.get("/latest")
def get_latest():
    return guncel()


@app.get("/telefon-qr.png")
def telefon_qr():
    """Telefonla okutulacak QR kodu (yalnızca --camera tarayici ile)."""
    if not kaynak["telefon_url"]:
        raise HTTPException(status_code=404, detail="Telefon kamerası kullanılmıyor")
    qr = cv2.QRCodeEncoder.create().encode(kaynak["telefon_url"])
    qr = cv2.resize(qr, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST)
    qr = cv2.copyMakeBorder(qr, 32, 32, 32, 32, cv2.BORDER_CONSTANT, value=255)
    ok, png = cv2.imencode(".png", qr)
    return Response(png.tobytes(), media_type="image/png", headers={"Cache-Control": "no-store"})


@app.post("/kare")
async def kare_al(istek: Request):
    """Kart sayfasının (telefonun) ön kamera karesi, backend üzerinden; yalnızca --camera tarayici ile.
    Sunucu yalnız 127.0.0.1'i dinler: kareyi ağdan değil, aynı bilgisayardaki backend verir."""
    cam = kaynak["telefon"]
    if cam is None:
        raise HTTPException(status_code=404, detail="Telefon kamerası kullanılmıyor")
    veri = await istek.body()
    if not 0 < len(veri) <= phone.MAX_BYTES:
        raise HTTPException(status_code=413, detail="kare boyutu")
    await asyncio.to_thread(cam.put_jpeg, veri)
    return {"ok": True}


@app.post("/label")
def set_label(value: str = ""):
    """Kayıt modunda etiketi arayüzden de değiştirmek için: truth | lie | (boş)."""
    if value not in ("truth", "lie", ""):
        return {"ok": False, "error": "value: truth | lie | boş olmalı"}
    rec["label"] = value
    return {"ok": True, "label": value}


@app.post("/calibrate")
def calibrate(sure: float | None = None):
    """Kalibrasyonu başlatır. sure: saniye (testin kalibrasyonuyla aynı tutulur; yoksa features.py'deki)."""
    if sure is not None and not 10 <= sure <= 600:
        return {"ok": False, "error": "sure 10-600 sn olmalı"}
    recal["sure"] = sure
    # analyzer'a bu (HTTP) iş parçacığından dokunma: kamera döngüsü snapshot()/_score() ortasındayken
    # baseline None olursa TypeError ile döngü ölürdü. Bayrak bırak, döngü uygulasın.
    recal["req"] = True
    return {"ok": True}


@app.get("/video")
async def get_video():
    """multipart/x-mixed-replace akışı: tarayıcıda <img src=".../video"> ile oynar."""
    async def akis():
        video["izleyen"] += 1
        son = -1
        try:
            while True:
                if video["seq"] != son and video["jpg"] is not None:
                    son, jpg = video["seq"], video["jpg"]
                    yield (b"--kare\r\nContent-Type: image/jpeg\r\nContent-Length: "
                           + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
                await asyncio.sleep(1 / VIDEO_FPS / 2)
        finally:
            video["izleyen"] -= 1
    return StreamingResponse(akis(), media_type="multipart/x-mixed-replace; boundary=kare",
                             headers={"Cache-Control": "no-store"})


@app.websocket("/ws")
async def ws(sock: WebSocket):
    await sock.accept()
    try:
        while True:
            await sock.send_text(json.dumps(guncel()))
            await asyncio.sleep(1)
    except (WebSocketDisconnect, RuntimeError):
        pass


def build_message(snap):
    fresh = time.time() - sensors["t"] < SENSOR_TIMEOUT
    snap["sensors"] = {k: (sensors[k] if fresh else None)
                       for k in ("bpm", "gsr")}
    # Füzyon arkadaşlarla birlikte yapılacak; şimdilik sadece görüntü skoru.
    snap["stress_score"] = snap["vision_score"]
    snap["tur"] = "goruntu"      # ekibin canlı akış kuralı: her mesajda "tur" alanı (olcum, atim, ...)
    snap["record"] = rec["label"] if rec["on"] else None   # None: kayıt kapalı
    snap["blind"] = blind["on"]                            # True: rehberli kayıtta skor gizli
    if blind["on"]:
        snap["vision_score"] = snap["stress_score"] = None
        snap["calibrating"] = False
    return snap


FACE = mp.solutions.face_mesh
CONTOURS = list(FACE.FACEMESH_CONTOURS)    # yüz çevresi, kaşlar, gözler, dudaklar
IRISES = list(FACE.FACEMESH_IRISES)
HAND_CONNECTIONS = list(mp.solutions.hands.HAND_CONNECTIONS)
WIN = "Yalan Makinesi - Goruntu"


def render(frame, pts, snap, cw, ch, banner=None, panel=True):
    """Kareyi pencere boyutuna (cw x ch) büyütür ve çizimleri büyütülmüş görüntüye yapar.

    Çizim analiz çözünürlüğünde (640x480) yapılıp sonra büyütülseydi panel ve yazılar
    bulanıklaşır ve ekranla birlikte devasa olurdu. Burada noktalar ölçeklenir, panel ise
    sınırlı bir ölçekle son çözünürlükte çizilir.
    """
    h, w = frame.shape[:2]
    s = min(cw / w, ch / h)                      # video ölçeği (4:3 oranı korunur)
    dw, dh = int(w * s), int(h * s)
    disp = cv2.resize(frame, (dw, dh),
                      interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)
    th = 1 if s < 2 else 2                       # çizgi kalınlığı
    if pts is not None:
        xy = (pts * s).astype(int)
        for x, y in xy:                                  # 478 noktanın hepsi
            cv2.circle(disp, (x, y), th, (0, 200, 0), -1)
        for a, b in CONTOURS:
            cv2.line(disp, tuple(xy[a]), tuple(xy[b]), (255, 200, 0), th)
        for a, b in IRISES:
            cv2.line(disp, tuple(xy[a]), tuple(xy[b]), (0, 0, 255), th)
    if analyzer.debug_hands:                     # elenen adaylar: gri kutu + "elendi"
        for hp in analyzer.rejected_hands:
            hxy = (hp * s).astype(int)
            x0, y0 = hxy.min(0)
            x1, y1 = hxy.max(0)
            cv2.rectangle(disp, (x0, y0), (x1, y1), (160, 160, 160), 1)
            cv2.putText(disp, "elendi", (x0, max(12, y0 - 5)), cv2.FONT_HERSHEY_SIMPLEX,
                        0.45, (160, 160, 160), 1)
    color = (80, 80, 255) if snap["vision"]["face_touch"] else (255, 0, 255)  # BGR
    for hp in analyzer.hand_pts:
        hxy = (hp * s).astype(int)
        for a, b in HAND_CONNECTIONS:
            cv2.line(disp, tuple(hxy[a]), tuple(hxy[b]), color, th)
        for tip in FINGERTIPS:
            cv2.circle(disp, tuple(hxy[tip]), 3 + th, color, -1)
    if analyzer.touch_now and analyzer.touch_tip is not None:   # dokunulan bölgenin adı
        draw_touch_label(disp, analyzer.touch_tip * s, analyzer.touch_now,
                         scale=min(max(dh / 720, 1.0), 1.4))
    canvas = np.zeros((ch, cw, 3), np.uint8)     # pencereye ortala, 1:1 göster
    ox, oy = (cw - dw) // 2, (ch - dh) // 2
    canvas[oy:oy + dh, ox:ox + dw] = disp
    if not panel:                                # arayüz akışı: değerler arayüzde gösterilir
        return canvas
    ui = min(max(dh / 720, 1.0), 1.4)            # panel ölçeği: büyür ama sınırlı
    draw_panel(canvas, snap, scale=ui, x0=ox + 12 * ui, y0=oy + 12 * ui)
    if banner:
        draw_banner(canvas, banner, ui, ox, oy + dh, dw)
    return canvas


ARKA_UCLAR = {"dshow": cv2.CAP_DSHOW, "msmf": cv2.CAP_MSMF, "any": cv2.CAP_ANY}
ARKA_ADLARI = {cv2.CAP_DSHOW: "dshow", cv2.CAP_MSMF: "msmf", cv2.CAP_ANY: "any"}
# Denenecek ayarlar: ayarsız, 640x480, 640x480 + MJPG. DroidCam gibi sanal kameralar boyut
# açıkça verilmezse düz yeşil/siyah kare verebiliyor.
AYARLAR = (("ayarsız", None, None), ("640x480", (640, 480), None), ("640x480 MJPG", (640, 480), "MJPG"))


def kare_duz_mu(kare) -> bool:
    """Neredeyse tek renk kare (sanal kameranın yeşil/siyah boş görüntüsü)."""
    if kare is None:
        return True
    kucuk = kare[::8, ::8].reshape(-1, kare.shape[-1] if kare.ndim == 3 else 1)
    return float(kucuk.std(axis=0).max()) < 4.0     # her renk kanalı kendi içinde neredeyse sabit


def kamera_dene(numara: int, arka_uc: int, boyut=None, fourcc=None):
    """Kamerayı açar ve birkaç kare okur. (cap, durum) döner; durum 'ok', 'duz' ya da 'yok'."""
    cap = cv2.VideoCapture(numara, arka_uc)
    if not cap.isOpened():
        cap.release()
        return None, "yok"
    if fourcc:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*fourcc))
    if boyut:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, boyut[0])
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, boyut[1])
    kare, bitis = None, time.time() + 3.0
    okunan = 0
    while time.time() < bitis and okunan < 15:   # ilk kareler çoğu kamerada boş gelir
        ok, k = cap.read()
        if ok:
            okunan += 1
            kare = k
            if okunan >= 5 and not kare_duz_mu(kare):
                return cap, "ok"
    if kare is None:
        cap.release()
        return None, "yok"
    return cap, "duz"


def kamera_ac(numara: int, arka: str | None = None):
    """Kamerayı açar: DirectShow, Media Foundation ve varsayılan arka uç, farklı ayarlarla denenir.
    Düz renk (ör. yeşil) kare veren deneme geçersiz sayılır. arka verilirse yalnızca o arka uç."""
    arkalar = [ARKA_UCLAR[arka]] if arka else [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY]
    yedek = None        # hiçbiri "iyi" görüntü vermezse ilk açılan kullanılır (ör. çok karanlık oda)
    for arka_uc in arkalar:
        for ad, boyut, fourcc in AYARLAR:
            cap, durum = kamera_dene(numara, arka_uc, boyut, fourcc)
            if durum == "ok":
                print(f"  kamera {numara}: {ARKA_ADLARI[arka_uc]}, {ad} ile açıldı", flush=True)
                if yedek:
                    yedek[0].release()
                return cap, arka_uc
            if durum == "duz":
                print(f"  kamera {numara}: {ARKA_ADLARI[arka_uc]}, {ad}: düz renk görüntü, başka yol deneniyor", flush=True)
                if yedek is None:
                    yedek = (cap, arka_uc)
                else:
                    cap.release()
            elif ad == "ayarsız":
                break                            # bu arka uçta hiç açılmıyor; ayarları deneme
    if yedek:
        print(f"  kamera {numara}: yalnızca düz/karanlık görüntü alındı; yine de {ARKA_ADLARI[yedek[1]]} ile açılıyor"
              " (oda karanlıksa ışığı açın)", flush=True)
        return yedek
    return None, None


def adres_adaylari(adres: str) -> list[str]:
    """Telefon kamerası adresi için denenecek adresler. DroidCam /video'nun yanında /mjpegfeed de verir."""
    adres = adres.strip().rstrip("/")
    adaylar = [adres]
    if adres.endswith("/video"):
        adaylar.append(adres[: -len("/video")] + "/mjpegfeed")
    elif "/" not in adres.split("://", 1)[-1]:      # yalnızca http://ip:kapı yazıldıysa
        adaylar += [adres + "/video", adres + "/mjpegfeed"]
    return adaylar


class MjpegOkuyucu:
    """HTTP MJPEG akışını (multipart JPEG) doğrudan okur. OpenCV'nin FFmpeg'i bazı telefon
    uygulamalarının akışını (ör. iPhone'da DroidCam) açamıyor; tarayıcı açabiliyorsa bu da açar.
    cv2.VideoCapture gibi read() / release() / isOpened() / set() verir."""

    def __init__(self, adres: str, zaman_asimi: float = 5.0):
        import urllib.request
        self.adres = adres
        self.icerik_turu = None
        self._kare = None
        self._sira = 0
        self._okunan = 0
        self._kilit = threading.Lock()
        self._dur = threading.Event()
        istek = urllib.request.Request(adres, headers={"User-Agent": "Mozilla/5.0 yalan-makinesi"})
        self._yanit = urllib.request.urlopen(istek, timeout=zaman_asimi)
        self.icerik_turu = self._yanit.headers.get("Content-Type", "")
        self._is = threading.Thread(target=self._dongu, daemon=True)
        self._is.start()

    def _dongu(self):
        tampon = b""
        try:
            while not self._dur.is_set():
                parca = self._yanit.read(65536)
                if not parca:
                    break
                tampon += parca
                # Son tam JPEG'i bul (FFD8 ... FFD9); eskileri at, gecikme birikmesin
                son = tampon.rfind(b"\xff\xd9")
                if son < 0:
                    if len(tampon) > 4_000_000:
                        tampon = b""
                    continue
                bas = tampon.rfind(b"\xff\xd8", 0, son)
                if bas >= 0:
                    kare = cv2.imdecode(np.frombuffer(tampon[bas:son + 2], np.uint8), cv2.IMREAD_COLOR)
                    if kare is not None:
                        with self._kilit:
                            self._kare, self._sira = kare, self._sira + 1
                tampon = tampon[son + 2:]
        except Exception as hata:
            print("MJPEG akışı kesildi:", hata, flush=True)
        finally:
            self._dur.set()

    def isOpened(self):
        return not self._dur.is_set()

    def read(self, bekle: float = 2.0):
        bitis = time.time() + bekle
        while time.time() < bitis:
            with self._kilit:
                if self._kare is not None and self._sira != self._okunan:
                    self._okunan = self._sira
                    return True, self._kare.copy()
            if self._dur.is_set():
                return False, None
            time.sleep(0.005)
        return False, None

    def set(self, *_):
        return False

    def release(self):
        self._dur.set()
        try:
            self._yanit.close()
        except Exception:
            pass


def adres_ac(adres: str):
    """Telefon/IP kamera akışını açar; her denemenin sonucunu yazar. Önce doğrudan MJPEG okuyucu
    (tek, hafif bağlantı), olmazsa OpenCV'nin FFmpeg'i denenir."""
    for aday in adres_adaylari(adres):
        if aday.startswith("http"):
            try:
                okuyucu = MjpegOkuyucu(aday)
                ok, _ = okuyucu.read(bekle=5.0)
                if ok:
                    print(f"  {aday} (MJPEG): AÇILDI  [{okuyucu.icerik_turu}]")
                    return okuyucu
                print(f"  {aday} (MJPEG): bağlandı ama JPEG gelmedi  [İçerik türü: {okuyucu.icerik_turu}]")
                okuyucu.release()
            except Exception as hata:
                print(f"  {aday} (MJPEG): {hata}")
    # Adres için OpenCV zaten FFmpeg kullanır; ikinci bir arka uç aynı bağlantıyı bir kez daha açıp
    # tek bağlantı kabul eden uygulamaları (DroidCam) meşgul bırakıyordu.
    for aday in adres_adaylari(adres):
        for arka_uc, ad in ((cv2.CAP_FFMPEG, "FFmpeg"),):
            cap = cv2.VideoCapture(aday, arka_uc)
            if not cap.isOpened():
                print(f"  {aday} ({ad}): bağlanılamadı")
                cap.release()
                continue
            ok, _ = cap.read()
            if ok:
                print(f"  {aday} ({ad}): AÇILDI")
                return cap
            print(f"  {aday} ({ad}): bağlandı ama görüntü gelmedi")
            cap.release()
    return None


def kameralari_listele(en_fazla: int = 5):
    """Her kamerayı her arka uçla dener ve sonucu yazar (telefonun numarasını bulmak için)."""
    print("Her kamera DirectShow (dshow) ve Media Foundation (msmf) ile deneniyor…")
    calisan = []
    for numara in range(en_fazla):
        sonuclar = []
        for arka in ("dshow", "msmf"):
            durum_metni = "yok"
            for ad, boyut, fourcc in AYARLAR:
                cap, durum = kamera_dene(numara, ARKA_UCLAR[arka], boyut, fourcc)
                if cap is not None:
                    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                    cap.release()
                if durum == "ok":
                    durum_metni = f"GÖRÜNTÜ VAR {w}x{h} ({ad})"
                    calisan.append((numara, arka))
                    break
                if durum == "duz":
                    durum_metni = "düz renk (boş görüntü)"
                elif ad == "ayarsız":
                    break
            sonuclar.append(f"{arka}: {durum_metni}")
        print(f"  {numara}:  " + "   |   ".join(sonuclar), flush=True)
    if calisan:
        print("Kullanmak için, örneğin: python baslat.py --goruntu --kamera "
              f"{calisan[-1][0]} --arka {calisan[-1][1]}")
    else:
        print("Görüntü veren kamera bulunamadı.")


def main():
    global latest
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", default="0",
                    help="kamera numarası (0, 1, 2…), 'tarayici' (telefonun tarayıcısı, uygulamasız) "
                         "ya da telefon kamerası adresi "
                         "(örn http://192.168.1.50:8080/video). DroidCam/Iriun gibi uygulamalar "
                         "Windows'ta normal kamera gibi görünür: numarasını deneyin (1, 2…)")
    ap.add_argument("--phone-port", type=int, default=8443,
                    help="--camera tarayici için telefonun bağlandığı HTTPS portu (8443)")
    ap.add_argument("--port", type=int, default=8001)
    ap.add_argument("--list-cameras", action="store_true", help="kameraları listele ve çık")
    ap.add_argument("--backend", choices=sorted(ARKA_UCLAR), default=None,
                    help="kamera arka ucunu zorla: dshow (DirectShow), msmf (Media Foundation), any")
    ap.add_argument("--host", default="127.0.0.1",
                    help="dinlenen adres (varsayılan: yalnızca bu bilgisayar; ağdan erişim için 0.0.0.0)")
    ap.add_argument("--no-preview", action="store_true")
    ap.add_argument("--exposure", type=float, default=None,
                    help="manuel pozlama (örn -5). Kısa pozlama = 30 FPS ama karanlık görüntü")
    ap.add_argument("--gamma", type=float, default=1.0,
                    help="yazılımla aydınlatma (örn 2.2), kısa pozlamayı telafi eder")
    ap.add_argument("--no-mirror", action="store_true",
                    help="görüntüyü aynalama (varsayılan: aynalı, selfie gibi)")
    ap.add_argument("--record", action="store_true",
                    help="özellikleri etiketli CSV'ye kaydet (t=doğru, l=yalan, n=etiketsiz)")
    ap.add_argument("--debug-hands", action="store_true",
                    help="el filtresinin elediği adayları gri kutuyla göster")
    ap.add_argument("--guided", action="store_true",
                    help="rehberli kayıt: ekranda talimat verir, etiketi otomatik koyar")
    ap.add_argument("--pairs", type=int, default=6,
                    help="rehberli kayıtta doğru/yalan bölüm çifti sayısı (en az 3; varsayılan 6)")
    args = ap.parse_args()
    if args.list_cameras:
        kameralari_listele()
        return
    args.record = args.record or args.guided
    guided = Guided(pairs=args.pairs) if args.guided else None
    if guided:      # rehberli kayıt kendi zamanlamasıyla açılışta kalibre olur (giriş = kalibrasyon süresi)
        analyzer.recalibrate()
    banner = None
    analyzer.debug_hands = args.debug_hands
    rec["on"] = args.record
    analyzer.mirrored = not args.no_mirror
    lut = None
    if args.gamma != 1.0:
        lut = np.array([255 * (i / 255) ** (1 / args.gamma) for i in range(256)],
                       np.uint8)

    server = uvicorn.Server(uvicorn.Config(app, host=args.host, port=args.port,
                                           log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()

    tarayici = args.camera.strip() == "tarayici"
    adres_mi = not tarayici and not args.camera.strip().isdigit()
    if adres_mi:
        kaynak["kaynak"] = "adres"
    tarayici_kamera = None
    if tarayici:                                 # telefon sayfayı açınca kareler gelmeye başlar
        tarayici_kamera = phone.BrowserCamera()
        url = phone.start(tarayici_kamera, args.phone_port)
        kaynak.update(kaynak="tarayici", telefon_url=url, telefon=tarayici_kamera)
        latest = {"status": "telefon_bekleniyor", "t": time.time(),
                  "hata": "Telefon bağlı değil: telefonda adresi açın ya da QR kodu okutun."}
        print(f"\nTelefonda (aynı Wi-Fi) şu adresi açın:\n  {url}\n"
              "İlk açılışta 'bağlantı gizli değil' uyarısı çıkar: Gelişmiş > Devam et.\n", flush=True)

    def kamerayi_ac():
        """Kamera açılana kadar dener. Açılmazsa süreç kapanmaz: hata /latest'te ve arayüzde görünür,
        sistemin geri kalanı (backend, veri hattı) çalışmaya devam eder."""
        global latest
        if tarayici:
            return tarayici_kamera
        deneme = 0
        while True:
            deneme += 1
            print(f"Kamera açılıyor: {args.camera} (deneme {deneme})", flush=True)
            arka_uc = None
            if adres_mi:                         # telefon / IP kamera akışı
                cap = adres_ac(args.camera)
            else:
                cap, arka_uc = kamera_ac(int(args.camera), args.backend)
            if cap is not None:
                break
            ipucu = ("Telefon uygulaması açık mı, telefon ve bilgisayar aynı Wi-Fi'da mı? DroidCam aynı anda tek "
                     "bağlantı kabul eder: bilgisayardaki DroidCam programını ve telefon adresini "
                     "açan tarayıcı sekmelerini (/remote dahil) kapatın." if adres_mi else
                     "Kameraları görmek için: python baslat.py --kameralar (telefon uygulamasının bilgisayar "
                     "programı açık olmalı).")
            hata = f"Kamera açılamadı: {args.camera}. {ipucu}"
            # Telefon adresinde seyrek dene: sık deneme, telefon uygulamasını "meşgul" tutar
            bekle = 15 if adres_mi else 5
            print(hata + f" {bekle} sn sonra yeniden denenecek.", flush=True)
            latest = {"status": "kamera_yok", "hata": hata, "kamera": args.camera, "t": time.time()}
            time.sleep(bekle)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 30)
        if args.exposure is not None and arka_uc == cv2.CAP_DSHOW:
            cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)    # DirectShow: 0.25 = manuel
            cap.set(cv2.CAP_PROP_EXPOSURE, args.exposure)
        latest = {"status": "starting"}
        print(f"Kamera açıldı: {args.camera}", flush=True)
        return cap

    print(f"Sunucu: http://localhost:{args.port}  (ws://localhost:{args.port}/ws)", flush=True)
    cap = kamerayi_ac()

    writer = csv_file = None
    if args.record:
        os.makedirs("data", exist_ok=True)
        path = os.path.join("data", time.strftime("session_%Y%m%d_%H%M%S.csv"))
        csv_file = open(path, "w", newline="", encoding="utf-8")
        writer = csv.writer(csv_file)
        writer.writerow(["t", "label", "mode"] + FEATURES)
        csv_file.flush()
        print(f"Kayıt: {path}   t=doğru  l=yalan  n=etiketsiz")
    fullscreen = False
    shot_req, flash_until = False, 0.0
    if not args.no_preview:
        # WINDOW_NORMAL: yeniden boyutlandırılabilir; KEEPRATIO: 4:3 oranı bozulmaz
        cv2.namedWindow(WIN, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
        cv2.resizeWindow(WIN, 960, 720)
    last_snap = last_video = 0.0
    snap = None
    son_kare = time.time()
    while True:
        ok, frame = cap.read()
        if not ok:
            if args.no_preview:
                time.sleep(0.01)         # kamera kesilirse işlemciyi kilitleme
            elif cv2.waitKey(10) & 0xFF == ord("q"):
                break                    # kare beklerken pencere "yanıt vermiyor"a düşmesin
            if tarayici:                 # telefon sayfası kapalı: yeniden açılacak kamera yok
                if time.time() - son_kare > TELEFON_ZAMAN_ASIMI and latest.get("status") != "telefon_bekleniyor":
                    # Eski değerler canlıymış gibi görünmesin; arayüz "telefon bağlı değil" gösterir
                    latest = {"status": "telefon_bekleniyor", "t": time.time(),
                              "hata": "Telefon bağlantısı koptu: telefonda sayfa açık ve ekran açık mı?"}
                    snap = None
                continue
            if time.time() - son_kare > 5:     # telefon bağlantısı koptu: yeniden aç
                print("Kameradan 5 sn görüntü gelmedi; yeniden bağlanılıyor…", flush=True)
                cap.release()
                cap = kamerayi_ac()
                son_kare = time.time()
            continue
        son_kare = time.time()
        if frame.shape[1] > 640:                 # telefon kameraları büyük kare verir; analiz 640 genişlikte
            frame = cv2.resize(frame, (640, round(frame.shape[0] * 640 / frame.shape[1])),
                               interpolation=cv2.INTER_AREA)
        if not args.no_mirror:
            frame = cv2.flip(frame, 1)
        if lut is not None:
            frame = cv2.LUT(frame, lut)
        if recal["req"]:
            recal["req"] = False
            analyzer.recalibrate(recal["sure"])
        pts = analyzer.process(frame)
        if guided:                               # etiketi zamanlama belirler
            banner = guided.state(time.time())
            rec["label"] = banner["label"]
            blind["on"] = True
        if time.time() - last_snap >= 1.0:
            snap = build_message(analyzer.snapshot())
            latest = snap
            last_snap = time.time()
            if writer and snap["features_valid"]:
                writer.writerow([f"{snap['t']:.2f}", rec["label"], snap["score_mode"]]
                                + [snap["features"][k] for k in FEATURES])
                csv_file.flush()
        if video["izleyen"] > 0 and snap and time.time() - last_video >= 1 / VIDEO_FPS:
            last_video = time.time()
            h, w = frame.shape[:2]
            ok_jpg, jpg = cv2.imencode(".jpg", render(frame, pts, snap, w, h, panel=False),
                                       [cv2.IMWRITE_JPEG_QUALITY, 70])
            if ok_jpg:
                video["jpg"], video["seq"] = jpg.tobytes(), video["seq"] + 1
        elif video["izleyen"] == 0:
            video["jpg"] = None
        if not args.no_preview:
            if snap:
                _, _, cw, ch = cv2.getWindowImageRect(WIN)
                if cw < 320 or ch < 240:         # pencere henüz hazır değil / küçültülmüş
                    cw, ch = 960, 720
                frame = render(frame, pts, snap, cw, ch, banner)
            if shot_req:                         # 's' ile istenen fotoğraf: görünen hali kaydet
                os.makedirs("screenshots", exist_ok=True)
                shot = os.path.join("screenshots", time.strftime("foto_%Y%m%d_%H%M%S.png"))
                cv2.imwrite(shot, frame)
                print("Fotoğraf kaydedildi:", shot)
                shot_req, flash_until = False, time.time() + 1.5
            if time.time() < flash_until:        # kaydedildi bildirimi (fotoğrafa girmez)
                cv2.putText(frame, "FOTO KAYDEDILDI", (24, frame.shape[0] - 24),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.9, (80, 220, 120), 2)
            cv2.imshow(WIN, frame)
            k = cv2.waitKey(1) & 0xFF
            if k == ord("q"):
                break
            if k == ord("s"):
                shot_req = True
            if k == ord("c"):
                analyzer.recalibrate()
            if args.record and k in (ord("t"), ord("l"), ord("n")):
                rec["label"] = {ord("t"): "truth", ord("l"): "lie", ord("n"): ""}[k]
            if k == ord("f") or (k == 27 and fullscreen):    # f: tam ekran aç/kapa, Esc: kapa
                fullscreen = not fullscreen
                cv2.setWindowProperty(
                    WIN, cv2.WND_PROP_FULLSCREEN,
                    cv2.WINDOW_FULLSCREEN if fullscreen else cv2.WINDOW_NORMAL)
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
