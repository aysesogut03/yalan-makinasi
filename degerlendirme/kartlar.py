# DEĞERLENDİRME: Testin adımları, puanlama ve tahmin; sensörleri test öncesi sınayan araçlar.
#
# BU DOSYA (degerlendirme/kartlar.py): İskambil kartları ve kartların gösterilme sırası.
#
# AYRINTI: Kart adını ("kupa 5") ekrandaki görünüşüne çevirir, iki adın aynı kart olup olmadığına
#   bakar, tampon kart seçer ve turların karışık sırasını kurar. Bir tur, önceki turun son
#   kartıyla başlamaz. Dosya okumaz, ekrana yazmaz.

import random

RENKLER = {"maça": ("♠", False), "kupa": ("♥", True), "karo": ("♦", True), "sinek": ("♣", False)}
DEGERLER = {"as": "A", "papaz": "K", "kız": "Q", "vale": "J", "iki": "2", "üç": "3", "dör": "4", "beş": "5",
            "altı": "6", "yedi": "7", "sekiz": "8", "dokuz": "9", "on": "10"}


def kart_gorunumu(ad: str) -> dict:
    parcalar = ad.casefold().split()
    if len(parcalar) == 2 and parcalar[0] in RENKLER:
        simge, kirmizi = RENKLER[parcalar[0]]
        deger = parcalar[1]
        if deger.isdigit() and 2 <= int(deger) <= 10:
            return {"simge": simge, "deger": deger, "kirmizi": kirmizi}
        for kok, etiket in sorted(DEGERLER.items(), key=lambda x: -len(x[0])):
            if deger.startswith(kok):
                return {"simge": simge, "deger": etiket, "kirmizi": kirmizi}
    return {"yazi": ad.replace("i", "İ").upper()}


VARSAYILAN_KARTLAR = "maça 2,kupa 5,sinek 7,karo 4,kupa 9"
DESTE = [f"{renk} {deger}" for renk in ("maça", "kupa", "karo", "sinek")
         for deger in ("as", "2", "3", "4", "5", "6", "7", "8", "9", "10", "vale", "kız", "papaz")]
TUR_SAYISI = 5


def gorunum(ad: str) -> tuple:
    return tuple(sorted(kart_gorunumu(ad).items()))


def oyun_karti_mi(ad: str) -> bool:
    return "yazi" not in kart_gorunumu(ad)


def ayni_kart_var_mi(ad: str, kartlar: list[str]) -> bool:
    """Yazılışı farklı olsa da ekranda aynı görünen kart ("kupa papazı" = "kupa papaz" = K♥)."""
    return gorunum(ad) in {gorunum(k) for k in kartlar}


def rastgele_tampon(kartlar: list[str], rastgele: random.Random) -> str:
    return rastgele.choice([k for k in DESTE if not ayni_kart_var_mi(k, kartlar)])


def kartlari_oku(metin: str) -> list[str]:
    kartlar = [k.strip() for k in metin.split(",") if k.strip()]
    if not 4 <= len(kartlar) <= 6 or len(set(kartlar)) != len(kartlar):
        raise ValueError("4–6 farklı kart adı virgülle ayrılarak verilmeli (önerilen: 5)")
    return kartlar


def soru_sirasi(kartlar: list[str], rastgele: random.Random,
                tur_sayisi: int = TUR_SAYISI) -> list[tuple[int, str, str]]:
    sira, onceki = [], None
    for tur in range(1, tur_sayisi + 1):
        while True:
            karisik = rastgele.sample(kartlar, len(kartlar))
            if karisik[0] != onceki:
                break
        onceki = karisik[-1]
        sira += [(tur, kart, f"Seçtiğin kart: {kart.replace('i', 'İ').upper()}") for kart in karisik]
    return sira


def ekran_sirasi(kartlar: list[str], rastgele: random.Random, tur_sayisi: int,
                 tampon: str | None) -> list[tuple[int, str, bool]]:
    sira = []
    for tur, kod, _ in soru_sirasi(kartlar, rastgele, tur_sayisi):
        if not sira or sira[-1][0] != tur:
            sira.append((tur, tampon or rastgele_tampon(kartlar, rastgele), True))
        sira.append((tur, kod, False))
    return sira
