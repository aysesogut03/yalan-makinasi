# SQLite'taki kayıtları (backend/yalan_makinesi.db) .env'deki PostgreSQL'e taşır.
# Kimlik numaraları (id) korunur; böylece oturum-katılımcı-soru bağlantıları bozulmaz.
# Güvenlik için yalnızca PostgreSQL tarafı BOŞSA çalışır; SQLite dosyasına dokunmaz.
#
# Kullanım (backend klasöründe):
#   .venv/bin/python sqlite_aktar.py

import sqlite3
import sys

import veritabani as vt

TABLOLAR = ["katilimcilar", "oturumlar", "sorular"]  # Sıra önemli: önce bağlanılan tablolar


def main() -> int:
    if not vt.postgres_mi():
        print("backend/.env içinde DATABASE_URL yok; aktarılacak PostgreSQL bulunamadı.")
        return 1
    if not vt.sqlite_yolu().exists():
        print(f"SQLite dosyası yok: {vt.sqlite_yolu()}")
        return 1

    print("Hedef:", vt.nerede())
    vt.kur()

    kaynak = sqlite3.connect(vt.sqlite_yolu())
    kaynak.row_factory = sqlite3.Row
    with vt.baglan() as db:
        dolu = {t: db.deger(f"SELECT COUNT(*) AS n FROM {t}") for t in TABLOLAR}
        if any(dolu.values()):
            print("PostgreSQL'de zaten kayıt var, aktarma yapılmadı:", dolu)
            return 1
        for tablo in TABLOLAR:
            satirlar = [dict(s) for s in kaynak.execute(f"SELECT * FROM {tablo} ORDER BY id")]
            for satir in satirlar:
                sutunlar = ", ".join(satir)
                yer = ", ".join("?" for _ in satir)
                db.calistir(f"INSERT INTO {tablo} ({sutunlar}) VALUES ({yer})", tuple(satir.values()))
            # Kimlik sayacını en büyük id'nin üstüne taşı (yeni kayıtlar çakışmasın)
            db.calistir(
                f"SELECT setval(pg_get_serial_sequence('{tablo}', 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {tablo}), 0) + 1, false)"
            )
            print(f"{tablo}: {len(satirlar)} kayıt aktarıldı")
    kaynak.close()
    print("Tamam. SQLite dosyası yedek olarak yerinde duruyor.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
