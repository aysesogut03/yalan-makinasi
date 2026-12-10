# SİSTEM AYARLARI
#
# Arayüzdeki Ayarlar sayfasından değiştirilen değerler. Bu bilgisayarda backend/ayarlar.json
# dosyasında tutulur (git'e girmez). Dosya yoksa ya da bir değer bozuksa varsayılan kullanılır,
# böylece yanlış bir ayar sistemi durdurmaz.
#
#   olcum.kalibrasyon_sn   ilk sorudan önce sakin bekleme (Canlı Ölçüm)
#   olcum.soru_araligi_sn  iki soru arasındaki en kısa süre
#   analiz.agirliklar      GSR / nabız / görüntü ağırlıkları (toplamı 1 olacak şekilde ölçeklenir)
#   analiz.tepki_esigi     bir sorunun "tepki var" sayılması için gereken z-skoru
#   sorular.*              Yeni Oturum'da gelen hazır sorular
#   giris_sifresi          admin şifresi (yalnızca tuzlu özeti saklanır)

import copy
import hashlib
import json
import os
import secrets
import threading
from pathlib import Path

DOSYA = Path(__file__).resolve().parent / "ayarlar.json"

VARSAYILAN = {
    "olcum": {"kalibrasyon_sn": 30, "soru_araligi_sn": 15},
    "analiz": {"agirliklar": {"gsr": 0.55, "nabiz": 0.25, "goruntu": 0.20}, "tepki_esigi": 2.0},
    "sorular": {
        "notr": [
            "Şu anda bir sandalyede oturuyor musun?",
            "Bu deneye kendi isteğinle mi katıldın?",
            "Türkçe konuşabiliyor musun?",
            "Bulunduğumuz odanın ışıkları açık mı?",
        ],
        "kontrol": [
            "Hayatında hiç yalan söyledin mi?",
            "Hiç sana ait olmayan bir şeyi izinsiz aldın mı?",
        ],
        "asil": [
            "Bu oturumda bizden bir şey saklıyor musun?",
            "Buraya gelmeden önce bu soruları biliyor muydun?",
        ],
    },
}

SINIRLAR = {
    ("olcum", "kalibrasyon_sn"): (20, 300),
    ("olcum", "soru_araligi_sn"): (8, 60),
    ("analiz", "tepki_esigi"): (1.0, 4.0),
}

_kilit = threading.Lock()


class AyarHatasi(ValueError):
    pass


def _ham_oku() -> dict:
    try:
        with open(DOSYA, "r", encoding="utf-8") as f:
            veri = json.load(f)
        return veri if isinstance(veri, dict) else {}
    except (OSError, ValueError):
        return {}


def _yaz(veri: dict) -> None:
    gecici = DOSYA.with_suffix(".tmp")
    with open(gecici, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=2)
    os.replace(gecici, DOSYA)


def _sayi(deger, alt, ust, varsayilan):
    try:
        x = float(deger)
    except (TypeError, ValueError):
        return varsayilan
    return x if alt <= x <= ust else varsayilan


def _soru_listesi(deger, varsayilan):
    if not isinstance(deger, list):
        return varsayilan
    temiz = [str(s).strip()[:200] for s in deger if str(s).strip()]
    return temiz[:30]


def _dogrula(ham: dict) -> dict:
    """Ham sözlükten geçerli ayarları üretir; geçersiz her değer yerine varsayılan konur."""
    v = copy.deepcopy(VARSAYILAN)
    olcum = ham.get("olcum") or {}
    analiz = ham.get("analiz") or {}
    for (grup, ad), (alt, ust) in SINIRLAR.items():
        kaynak = olcum if grup == "olcum" else analiz
        v[grup][ad] = _sayi(kaynak.get(ad), alt, ust, v[grup][ad])
    v["olcum"]["kalibrasyon_sn"] = int(v["olcum"]["kalibrasyon_sn"])
    v["olcum"]["soru_araligi_sn"] = int(v["olcum"]["soru_araligi_sn"])
    ag = analiz.get("agirliklar") or {}
    agirlik = {k: _sayi(ag.get(k), 0, 1, None) for k in ("gsr", "nabiz", "goruntu")}
    if all(x is not None for x in agirlik.values()) and agirlik["gsr"] + agirlik["nabiz"] > 0:
        toplam = sum(agirlik.values())
        v["analiz"]["agirliklar"] = {k: round(x / toplam, 3) for k, x in agirlik.items()}
    sorular = ham.get("sorular") or {}
    for tur in ("notr", "kontrol", "asil"):
        v["sorular"][tur] = _soru_listesi(sorular.get(tur), v["sorular"][tur])
    return v


def oku() -> dict:
    with _kilit:
        return _dogrula(_ham_oku())


def guncelle(yeni: dict) -> dict:
    """Arayüzden gelen ayarları kaydeder. Gönderilmeyen gruplar olduğu gibi kalır."""
    if not isinstance(yeni, dict):
        raise AyarHatasi("Ayarlar bir nesne olmalı")
    ag = (yeni.get("analiz") or {}).get("agirliklar")
    if ag is not None:
        try:
            fizyolojik = float(ag.get("gsr", 0)) + float(ag.get("nabiz", 0))
        except (TypeError, ValueError, AttributeError):
            raise AyarHatasi("Ağırlıklar sayı olmalı")
        if fizyolojik <= 0:
            raise AyarHatasi("GSR ve nabız ağırlıklarının ikisi birden 0 olamaz; görüntü tek başına karar vermez")
    with _kilit:
        ham = _ham_oku()
        for grup in ("olcum", "analiz", "sorular"):
            if isinstance(yeni.get(grup), dict):
                ham[grup] = {**(ham.get(grup) or {}), **yeni[grup]}
        gecerli = _dogrula(ham)
        ham.update({k: gecerli[k] for k in ("olcum", "analiz", "sorular")})
        _yaz(ham)
        return gecerli


def varsayilana_don() -> dict:
    """Şifre dışındaki her şeyi varsayılana döndürür."""
    with _kilit:
        ham = _ham_oku()
        kalan = {k: ham[k] for k in ("giris_sifresi",) if k in ham}
        _yaz(kalan)
        return _dogrula(kalan)


# --- Giriş şifresi ---

def _ozet(sifre: str, tuz: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", sifre.encode("utf-8"), bytes.fromhex(tuz), 120_000).hex()


def sifre_kayitli_mi(kullanici: str) -> bool:
    return kullanici in (_ham_oku().get("giris_sifresi") or {})


def sifre_dogru_mu(kullanici: str, sifre: str) -> bool | None:
    """Ayarlarda şifre kaydı yoksa None (koddaki varsayılan şifre geçerli)."""
    kayit = (_ham_oku().get("giris_sifresi") or {}).get(kullanici)
    if not isinstance(kayit, dict) or "tuz" not in kayit or "ozet" not in kayit:
        return None
    try:
        return secrets.compare_digest(_ozet(sifre, kayit["tuz"]), kayit["ozet"])
    except ValueError:
        return None


def sifre_degistir(kullanici: str, yeni_sifre: str) -> None:
    if len(yeni_sifre) < 4:
        raise AyarHatasi("Yeni şifre en az 4 karakter olmalı")
    tuz = secrets.token_hex(16)
    with _kilit:
        ham = _ham_oku()
        sifreler = ham.get("giris_sifresi") or {}
        sifreler[kullanici] = {"tuz": tuz, "ozet": _ozet(yeni_sifre, tuz)}
        ham["giris_sifresi"] = sifreler
        _yaz(ham)
