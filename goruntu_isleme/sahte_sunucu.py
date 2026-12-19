"""Sahte görüntü sunucusu: kamera ve MediaPipe olmadan server.py'nin JSON'unu taklit eder.

Gerçek sunucu yalnızca Windows'ta çalışır. Backend'i ve arayüzün Görüntü İşleme sayfasını
macOS/Linux'ta ya da kamerasız denemek için bu dosya kullanılır. Yalnızca fastapi ve
uvicorn gerekir (backend'in sanal ortamında ikisi de var).

Çalıştır:  ../backend/.venv/bin/python sahte_sunucu.py          (kapı 8001)
           python3 baslat.py --sahte-goruntu                     (proje kökünden)

Verdiği uçlar server.py ile aynıdır: /ws, /latest, /calibrate. /video yoktur (404):
arayüz o zaman "kamera görüntüsü yok" yazar. Değerler rastgele yürüyüştür; anlamı yoktur.
"""
import argparse
import asyncio
import json
import math
import random
import time

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

CALIBRATION_SECONDS = 45   # features.py ile aynı
FEATURES = ["blink_rate", "blink_ms", "gaze_away", "au_events", "touch_count", "head_events",
            "motion_mean", "head_std", "gaze_dev", "gaze_y_std", "ear_mean", "brow_std",
            "mouth_std", "smile_std", "furrow_std"]

app = FastAPI(title="Yalan Makinesi - Sahte Görüntü Modülü")
app.add_middleware(CORSMiddleware, allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
                   allow_methods=["*"], allow_headers=["*"])


class Sahte:
    def __init__(self):
        self.t0 = time.time()
        self.calib_start = None          # server.py gibi: kalibrasyon yalnızca istenince
        self.calib_sure = CALIBRATION_SECONDS
        self.score = 0.2
        self.blink = 14.0
        self.motion = 0.15

    def recalibrate(self, sure=None):
        self.calib_start = time.time()
        self.calib_sure = float(sure) if sure else CALIBRATION_SECONDS

    def snapshot(self):
        t = time.time()
        r = random.random
        # Arada bir yüz kaybolur (el yüzü kapatıyor, yan dönüş)
        face = r() > 0.05
        self.score = min(1.0, max(0.0, self.score + random.gauss(0, 0.06) + (0.2 - self.score) * 0.05))
        self.blink = min(40.0, max(4.0, self.blink + random.gauss(0, 1.2)))
        self.motion = min(1.0, max(0.02, self.motion + random.gauss(0, 0.03)))
        left = self.calib_sure - (t - self.calib_start) if self.calib_start is not None else 0
        calibrating = left > 0
        touch = r() < 0.06
        gesture = random.choice([None] * 8 + ["evet", "hayir"])
        yaw = round(0.12 * math.sin(t / 7) + random.gauss(0, 0.02), 3)
        pitch = round(0.06 * math.sin(t / 11) + random.gauss(0, 0.01), 3)
        features = {k: round(abs(random.gauss(0.5, 0.2)) * (0.02 if k.endswith("_std") else 1), 4)
                    for k in FEATURES}
        features.update(blink_rate=round(self.blink, 1), motion_mean=round(self.motion, 3))
        # server.py gibi: son saniyedeki olayların kendi zamanları (kart testi pencereleri için)
        olaylar = sorted([round(t - r(), 3), tur] for tur, olasilik in
                         (("kirpma", 0.25), ("bakis_kacirma", 0.08), ("mikro_ifade", 0.15)) if r() < olasilik)
        if touch:
            olaylar.append([round(t - 0.5, 3), "dokunma"])
        if gesture:
            olaylar.append([round(t - 0.5, 3), "bas_jesti"])
        return {
            "tur": "goruntu",
            "t": round(t, 3),
            "olaylar": sorted(olaylar),
            "vision": {
                "face_detected": face,
                "blink_rate": round(self.blink, 1),
                "blink_ms": int(random.gauss(140, 20)),
                "gaze_away": random.choice([0, 0, 0, 1, 1, 2]),
                "gaze_dir": random.choice(["merkez"] * 6 + ["sag", "sol", "yukari", "asagi"]),
                "au_events": random.choice([0, 0, 1, 1, 2, 3]),
                "last_event": None,
                "face_touch": touch,
                "touch_count": 1 if touch else 0,
                "touch_region": random.choice(["agiz", "burun", "cene", "kulak", "sac", "boyun"]) if touch else None,
                "head_events": 1 if gesture else 0,
                "head_gesture": gesture,
                "motion": round(self.motion, 3),
                "head_yaw": yaw,
                "head_pitch": pitch,
            },
            "vision_score": None if (calibrating or not face or self.calib_start is None) else round(self.score, 3),
            "score_mode": "expression",
            "features": features,
            "features_valid": face and t - self.t0 > 10,
            "calibrating": calibrating,
            "calibration_left": max(0, round(left)),
            "calibration_total": round(self.calib_sure),
            "calibrated": self.calib_start is not None and not calibrating,
            "fps": round(random.uniform(28.5, 30.0), 1),
            "record": None,
            "blind": False,
            "sahte": True,
        }


sahte = Sahte()
latest = {"status": "starting"}


@app.get("/latest")
def get_latest():
    return latest


@app.post("/calibrate")
def calibrate(sure: float | None = None):
    sahte.recalibrate(sure)
    return {"ok": True}


@app.websocket("/ws")
async def ws(sock: WebSocket):
    await sock.accept()
    try:
        while True:
            await sock.send_text(json.dumps(latest))
            await asyncio.sleep(1)
    except (WebSocketDisconnect, RuntimeError):
        pass


@app.on_event("startup")
async def _uret():
    async def dongu():
        global latest
        while True:
            latest = sahte.snapshot()
            await asyncio.sleep(1)
    asyncio.get_running_loop().create_task(dongu())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8001)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    print(f"Sahte görüntü sunucusu: http://localhost:{args.port}  (kamera yok, değerler rastgele)")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
