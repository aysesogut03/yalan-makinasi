# UYGULAMA: FastAPI sunucusu; giriş denetimi, açılış/kapanış ve uçların bağlanması.

import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from giris import authenticate_user, create_access_token, token_kullanicisi
from schemas import LoginRequest
from servisler import Servisler
from uclar import canli, kart_testi, katilimcilar, oturumlar, sistem

ACIK_YOLLAR = {"/api/login"}


def uygulama_olustur(s: Servisler) -> FastAPI:
    @asynccontextmanager
    async def yasam(_):
        s.goruntu.baslat()
        print("Görüntü işleme adresi:", s.goruntu.adres)
        threading.Thread(target=s.oturumlar.eksik_sinyalleri_yukle, daemon=True).start()
        yield
        if s.kart_testleri.aktif is not None:
            s.kart_testleri.aktif.kapat()
        s.goruntu.durdur()
        s.kamera.kapat()
        s.vt.kapat()

    uygulama = FastAPI(title="Yalan Makinesi REST API", version="1.0", lifespan=yasam)

    # Giriş: /api uçları (giriş hariç) geçerli token ister. Token "Authorization: Bearer ..." başlığında,
    # başlık eklenemeyen indirme bağlantısında ?token=... ile gelir. Websocket'ler giris.ws_kabul ile.
    # Bu middleware CORS'tan önce eklenir: Starlette'te son eklenen en dışta çalışır, 401 de CORS başlığı alır.
    @uygulama.middleware("http")
    async def giris_denetimi(request: Request, call_next):
        if request.url.path.startswith("/api/") and request.url.path not in ACIK_YOLLAR and request.method != "OPTIONS":
            baslik = request.headers.get("authorization", "")
            token = baslik[7:] if baslik.lower().startswith("bearer ") else request.query_params.get("token")
            if token_kullanicisi(token) is None:
                return JSONResponse({"detail": "Giriş gerekli"}, status_code=401)
        return await call_next(request)

    uygulama.add_middleware(
        CORSMiddleware,
        # Yalnızca bu bilgisayardaki sayfalar (arayüz: localhost:5173). "*" iken tarayıcıda açılan herhangi
        # bir site localhost:8000'den katılımcı ve ölçüm verisini okuyabilirdi.
        allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @uygulama.post("/api/login")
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

    for uclar in (katilimcilar, oturumlar, canli, sistem, kart_testi):
        uygulama.include_router(uclar.olustur(s))
    return uygulama
