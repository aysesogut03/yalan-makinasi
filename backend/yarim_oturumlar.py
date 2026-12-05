"""Yarım kalmış oturumları listeler ve istenirse siler.

Eskiden Yeni Oturum'da "Ölçüme geç"e her basışta veri tabanına bir oturum yazılıyordu; ölçüme hiç
başlanmadıysa bu oturumlar "devam" durumunda, sorusuz kalıyordu. Artık oturum "Ölçümü Başlat"ta
açılıyor; bu araç eskiden kalanları temizlemek içindir.

Silinecekler: durumu "devam", hiç soru sorulmamış ve en az --saat saat önce açılmış oturumlar
(şu an süren bir ölçüme dokunulmaz). Soru sorulmuş yarım oturumlar yalnızca listelenir.

    .venv/bin/python yarim_oturumlar.py          # yalnızca listeler, hiçbir şey silmez
    .venv/bin/python yarim_oturumlar.py --sil    # sorusuz yarım oturumları siler
"""
import argparse
import time

import veritabani as vt


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sil", action="store_true", help="sorusuz yarım oturumları sil")
    ap.add_argument("--saat", type=float, default=1.0, help="en az bu kadar saat önce açılmış olanlar (varsayılan 1)")
    a = ap.parse_args()

    print("Veritabanı:", vt.nerede())
    sinir = time.time() - a.saat * 3600
    yarim = [o for o in vt.oturumlari_listele() if o["durum"] == "devam" and o["baslangic"] < sinir]
    sorusuz = [o for o in yarim if not o["soru_sayisi"]]
    sorulu = [o for o in yarim if o["soru_sayisi"]]

    def yaz(o):
        zaman = time.strftime("%Y-%m-%d %H:%M", time.localtime(o["baslangic"]))
        print(f"  #{o['id']:<4} {zaman}  {o['ad_soyad']:<25} {o['soru_sayisi']} soru")

    print(f"\nSorusuz yarım oturumlar ({len(sorusuz)}):")
    for o in sorusuz:
        yaz(o)
    if sorulu:
        print(f"\nSoru sorulmuş ama bitirilmemiş oturumlar ({len(sorulu)}; silinmez, Oturum Geçmişi'nden bakın):")
        for o in sorulu:
            yaz(o)

    if not a.sil:
        if sorusuz:
            print("\nSilmek için: .venv/bin/python yarim_oturumlar.py --sil")
    else:
        for o in sorusuz:
            vt.oturum_sil(o["id"])
        print(f"\n{len(sorusuz)} oturum silindi.")
    vt.kapat()


if __name__ == "__main__":
    main()
