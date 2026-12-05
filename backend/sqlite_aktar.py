# Bir bilgisayardaki SQLite kayıtlarını (backend/yalan_makinesi.db) .env'deki ortak
# PostgreSQL'e (Supabase) EKLER. Ortak veri tabanındaki kayıtlara dokunmaz, silmez, ezmez.
#
# Nasıl birleştirir?
#   - Katılımcı: ortakta aynı ad + soyad (büyük/küçük harf farkı yok) varsa o kişi kullanılır,
#     yoksa yeni katılımcı eklenir.
#   - Oturum: her oturumun benzersiz bir kayit_id'si vardır. Ortakta zaten varsa atlanır
#     (betik iki kez çalıştırılsa da kayıt çoğalmaz), yoksa sorularıyla ve görüntü
#     ölçümleriyle birlikte eklenir.
#   - Kimlik numaraları (id) ortak veri tabanında yeniden verilir; oturum → katılımcı ve
#     soru → oturum bağlantıları yeni numaralara göre kurulur.
#   - Hepsi tek işlemde yapılır: bir hata olursa hiçbir şey yazılmaz.
#   SQLite dosyasına dokunmaz; yedek olarak yerinde kalır.
#
# Kullanım (backend klasöründe):
#   .venv/bin/python sqlite_aktar.py                 bu bilgisayarın SQLite dosyası
#   .venv/bin/python sqlite_aktar.py baska.db        başka birinin gönderdiği SQLite dosyası
#   .venv/bin/python sqlite_aktar.py --dene          yazmadan, neyin ekleneceğini gösterir

import argparse
import sqlite3
import sys
from pathlib import Path

import veritabani as vt


class _Deneme(Exception):
    """--dene: işlemi geri almak için."""


def _sutunlar(kaynak: sqlite3.Connection, tablo: str) -> list[str]:
    return [s[1] for s in kaynak.execute(f"PRAGMA table_info({tablo})")]


def _tablo_var(kaynak: sqlite3.Connection, tablo: str) -> bool:
    return kaynak.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tablo,)).fetchone() is not None


def _ekle(db, tablo: str, satir: dict, hedef_sutunlar: set[str]) -> int:
    """Satırı id'siz ekler (yalnızca hedefte de olan sütunlar), yeni id'yi döndürür."""
    veri = {k: v for k, v in satir.items() if k != "id" and k in hedef_sutunlar}
    sutunlar = ", ".join(veri)
    yer = ", ".join("?" for _ in veri)
    return db.deger(f"INSERT INTO {tablo} ({sutunlar}) VALUES ({yer}) RETURNING id", tuple(veri.values()))


def _hedef_sutunlari(db, tablo: str) -> set[str]:
    return {s["column_name"] for s in db.hepsi(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = ?",
        (tablo,))}


def main() -> int:
    ayr = argparse.ArgumentParser(description="SQLite kayıtlarını ortak PostgreSQL'e ekler.")
    ayr.add_argument("dosya", nargs="?", help="SQLite dosyası (varsayılan: backend/yalan_makinesi.db)")
    ayr.add_argument("--dene", action="store_true", help="hiçbir şey yazmadan neyin ekleneceğini göster")
    arg = ayr.parse_args()

    if not vt.postgres_mi():
        print("backend/.env içinde DATABASE_URL yok; aktarılacak ortak veri tabanı bulunamadı.")
        return 1
    dosya = Path(arg.dosya) if arg.dosya else vt.sqlite_yolu()
    if not dosya.exists():
        print(f"SQLite dosyası yok: {dosya}")
        return 1

    print("Kaynak:", dosya)
    print("Hedef: ", vt.nerede())
    vt.kur()

    kaynak = sqlite3.connect(f"file:{dosya}?mode=ro", uri=True)
    kaynak.row_factory = sqlite3.Row
    if not _tablo_var(kaynak, "katilimcilar") or not _tablo_var(kaynak, "oturumlar"):
        print("Bu dosyada katilimcilar/oturumlar tablosu yok; bu backend'in veri tabanı değil.")
        return 1
    goruntu_var = _tablo_var(kaynak, "goruntu_olcumleri")

    sayac = {"yeni_katilimci": 0, "eslesen_katilimci": 0, "yeni_oturum": 0,
             "atlanan_oturum": 0, "soru": 0, "goruntu": 0}
    try:
        with vt.baglan() as db:
            hedef = {t: _hedef_sutunlari(db, t) for t in ("katilimcilar", "oturumlar", "sorular", "goruntu_olcumleri")}

            # Katılımcılar: eski id → ortak veri tabanındaki id
            kisi = {}
            for k in kaynak.execute("SELECT * FROM katilimcilar ORDER BY id"):
                k = dict(k)
                var = db.bir("SELECT id FROM katilimcilar WHERE LOWER(TRIM(ad)) = LOWER(TRIM(?)) "
                             "AND LOWER(TRIM(soyad)) = LOWER(TRIM(?)) ORDER BY id LIMIT 1", (k["ad"], k["soyad"]))
                if var:
                    kisi[k["id"]] = var["id"]
                    sayac["eslesen_katilimci"] += 1
                else:
                    kisi[k["id"]] = _ekle(db, "katilimcilar", k, hedef["katilimcilar"])
                    sayac["yeni_katilimci"] += 1
                    print(f"  + katılımcı: {k['ad']} {k['soyad']}")

            # Oturumlar ve onlara bağlı sorular, görüntü ölçümleri
            for o in kaynak.execute("SELECT * FROM oturumlar ORDER BY id"):
                o = dict(o)
                if db.bir("SELECT id FROM oturumlar WHERE kayit_id = ?", (o["kayit_id"],)):
                    sayac["atlanan_oturum"] += 1
                    continue
                if o["katilimci_id"] not in kisi:
                    print(f"  ! oturum {o['kayit_id']}: katılımcısı yok, atlandı")
                    continue
                eski_id = o["id"]
                o["katilimci_id"] = kisi[o["katilimci_id"]]
                yeni_id = _ekle(db, "oturumlar", o, hedef["oturumlar"])
                sayac["yeni_oturum"] += 1

                for s in kaynak.execute("SELECT * FROM sorular WHERE oturum_id = ? ORDER BY sira", (eski_id,)):
                    s = dict(s)
                    s["oturum_id"] = yeni_id
                    _ekle(db, "sorular", s, hedef["sorular"])
                    sayac["soru"] += 1
                if goruntu_var:
                    for g in kaynak.execute("SELECT * FROM goruntu_olcumleri WHERE oturum_id = ? ORDER BY t", (eski_id,)):
                        g = dict(g)
                        g["oturum_id"] = yeni_id
                        _ekle(db, "goruntu_olcumleri", g, hedef["goruntu_olcumleri"])
                        sayac["goruntu"] += 1

            if arg.dene:
                raise _Deneme
    except _Deneme:
        print("\n--dene: hiçbir şey yazılmadı. Eklenecekler:")
    else:
        print("\nTamam. Eklenenler:")
    finally:
        kaynak.close()

    print(f"  katılımcı: {sayac['yeni_katilimci']} yeni, {sayac['eslesen_katilimci']} zaten vardı")
    print(f"  oturum:    {sayac['yeni_oturum']} yeni, {sayac['atlanan_oturum']} zaten vardı (atlandı)")
    print(f"  soru: {sayac['soru']}, görüntü ölçümü: {sayac['goruntu']}")
    print("SQLite dosyası yedek olarak yerinde duruyor.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
