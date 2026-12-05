# VERİ SETİ: biten her ölçümün tek satırlık özeti (veri_seti tablosu, ortak veri tabanında).
#
# Oturum bitip analiz edilince (ya da yeniden analiz edilince) yazılır:
#   - katılımcının yaşı ve cinsiyeti (ad soyad yazılmaz; gerekirse katilimci_id ile bağlanır)
#   - kalibrasyon: süresi, ortalama GSR ve nabız, doğal dalgalanmaları (standart sapma)
#   - kaç soru soruldu (türlerine göre) ve kaçına DOĞRU / ŞÜPHELİ / YALAN damgası vuruldu,
#     kaçı ölçülemedi; asıl sorular ayrıca
#   - operatörün işaretlediği evet / hayır cevap sayıları
#   - oturumun yalan oranı ve yalan skoru
# Analiz yapılamadıysa (ör. elektrot takılı değildi) satır yine yazılır; damgalar boş kalır ve
# nedeni analiz_hatasi sütunundadır.

import time

KARARLAR = ("dogru", "supheli", "yalan")


def satir_olustur(vt, oturum_id: int, sonuc: dict | None, hata: str | None,
                  kalibrasyon: dict | None = None) -> dict | None:
    oturum = vt.oturum_getir(oturum_id=oturum_id, sorularla=True)
    if oturum is None:
        return None
    katilimci = vt.katilimci_getir(oturum["katilimci_id"]) or {}
    sorular = oturum.get("sorular", [])
    # Damgalar: analiz sonucundan (yoksa veri tabanındaki son analizden)
    kararlar = {s["sira"]: s.get("karar") for s in (sonuc["sorular"] if sonuc else sorular)}
    # Kalibrasyon ortalamaları: analizden; analiz yapılamadıysa doğrudan kalibrasyon aralığından
    kal = (sonuc or {}).get("kalibrasyon") or kalibrasyon or {}

    def say(tur=None, karar="__hepsi__"):
        return sum(1 for s in sorular
                   if (tur is None or s["tur"] == tur)
                   and (karar == "__hepsi__" or kararlar.get(s["sira"]) == karar))

    kal_sn = None
    if oturum.get("kalibrasyon_bas") and oturum.get("kalibrasyon_son"):
        kal_sn = round(oturum["kalibrasyon_son"] - oturum["kalibrasyon_bas"], 1)
    elif kal.get("dinlenme_sn") is not None:
        kal_sn = kal["dinlenme_sn"]

    return {
        "oturum_id": oturum["id"],
        "kayit_id": oturum["kayit_id"],
        "katilimci_id": oturum["katilimci_id"],
        "yas": katilimci.get("yas"),
        "cinsiyet": katilimci.get("cinsiyet"),
        "olcum_zamani": oturum["baslangic"],
        "sure_sn": oturum.get("sure_sn"),
        "kalibrasyon_sn": kal_sn,
        "kal_ortalama_gsr": kal.get("ortalama_gsr"),
        "kal_ortalama_bpm": kal.get("ortalama_bpm"),
        "kal_gsr_std": kal.get("normal_gsr_std", oturum.get("normal_gsr_std")),
        "kal_bpm_std": kal.get("normal_bpm_std", oturum.get("normal_bpm_std")),
        "soru_sayisi": len(sorular),
        "notr_sayisi": say("notr"),
        "kontrol_sayisi": say("kontrol"),
        "asil_sayisi": say("asil"),
        "dogru_sayisi": say(karar="dogru"),
        "supheli_sayisi": say(karar="supheli"),
        "yalan_sayisi": say(karar="yalan"),
        "olculemeyen_sayisi": sum(1 for s in sorular if kararlar.get(s["sira"]) not in KARARLAR),
        "asil_dogru_sayisi": say("asil", "dogru"),
        "asil_supheli_sayisi": say("asil", "supheli"),
        "asil_yalan_sayisi": say("asil", "yalan"),
        "evet_sayisi": sum(1 for s in sorular if s.get("cevap") == "evet"),
        "hayir_sayisi": sum(1 for s in sorular if s.get("cevap") == "hayir"),
        "yalan_orani": (sonuc or {}).get("yalan_orani", oturum.get("yalan_orani")),
        "yalan_skoru": (sonuc or {}).get("yalan_skoru", oturum.get("yalan_skoru")),
        "analiz_hatasi": hata,
        "guncelleme": time.time(),
    }


def kaydet(vt, oturum_id: int, sonuc: dict | None, hata: str | None = None,
           kalibrasyon: dict | None = None) -> None:
    """Oturumun veri seti satırını yazar; hata olursa ölçümü bozmaz."""
    try:
        satir = satir_olustur(vt, oturum_id, sonuc, hata, kalibrasyon)
        if satir is not None:
            vt.veri_seti_yaz(satir)
    except Exception as h:
        print(f"[veri seti] oturum {oturum_id} yazılamadı: {h}")
