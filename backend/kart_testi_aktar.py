# Bir bilgisayardaki SQLite kart testi kayıtlarını (backend/yalan_makinesi.db) .env'deki ortak
# PostgreSQL'in (Supabase) kart_testi şemasına EKLER. Ortaktaki kayıtlara dokunmaz, silmez, ezmez.
#
#   - Her testin benzersiz kayit_id'si (klasör adı) vardır; ortakta zaten varsa atlanır
#     (iki kez çalıştırılsa da çoğalmaz). Yoksa gösterimleri, olayları ve sonucuyla eklenir.
#   - Kimlik numaraları (id) ortakta yeniden verilir; bağlantılar yeni numaraya göre kurulur.
#   - Hepsi tek işlemde yapılır: bir hata olursa hiçbir şey yazılmaz. SQLite dosyasına dokunmaz.
#   - Soru-cevap oturumları için sqlite_aktar.py kullanılır.
#
# Kullanım (backend klasöründe):
#   .venv/bin/python kart_testi_aktar.py             bu bilgisayarın SQLite dosyası
#   .venv/bin/python kart_testi_aktar.py baska.db    başka bir SQLite dosyası
#   .venv/bin/python kart_testi_aktar.py --dene      yazmadan, neyin ekleneceğini gösterir

import argparse
import sqlite3
import sys
from pathlib import Path

import veritabani as vt

TABLOLAR = ("kart_gosterimleri", "kart_olaylari", "kart_sonuclari")


class _Deneme(Exception):
    pass


def _sutunlar(db, tablo: str) -> set[str]:
    return {s["column_name"] for s in db.hepsi(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = ? AND table_name = ?",
        (vt.KART_SEMASI, tablo))}


def _ekle(db, tablo: str, satir: dict, hedef: set[str], kimlik_don: bool = False):
    alanlar = {k: v for k, v in satir.items() if k in hedef and k != "id"}
    sql = (f"INSERT INTO {vt.kart_tablosu(tablo)} ({', '.join(alanlar)}) VALUES ({', '.join('?' * len(alanlar))})"
           + (" RETURNING id" if kimlik_don else ""))
    imlec = db.calistir(sql, tuple(alanlar.values()))
    return imlec.fetchone()["id"] if kimlik_don else None


def main() -> int:
    ap = argparse.ArgumentParser(description="SQLite kart testlerini ortak PostgreSQL'e ekler")
    ap.add_argument("dosya", nargs="?", default=str(vt.VARSAYILAN_SQLITE_YOLU))
    ap.add_argument("--dene", action="store_true", help="yazmadan göster")
    a = ap.parse_args()
    if not vt.postgres_mi():
        print("backend/.env içinde DATABASE_URL yok: ortak veri tabanı tanımlı değil.")
        return 1
    if not Path(a.dosya).exists():
        print(f"Dosya yok: {a.dosya}")
        return 1
    kaynak = sqlite3.connect(a.dosya)
    kaynak.row_factory = sqlite3.Row
    testler = [dict(r) for r in kaynak.execute("SELECT * FROM kart_testleri ORDER BY baslangic")]
    vt.kur()
    eklenen = atlanan = 0
    try:
        with vt.baglan(kart=True) as db:
            hedef = {t: _sutunlar(db, t) for t in ("kart_testleri", *TABLOLAR)}
            for test in testler:
                if db.deger(f"SELECT id FROM {vt.kart_tablosu('kart_testleri')} WHERE kayit_id = ?", (test["kayit_id"],)):
                    atlanan += 1
                    print(f"  atlandı (zaten var): {test['kisi_kodu']} {test['kayit_id']}")
                    continue
                yeni_id = _ekle(db, "kart_testleri", test, hedef["kart_testleri"], kimlik_don=True)
                for tablo in TABLOLAR:
                    satirlar = [{**dict(s), "test_id": yeni_id}
                                for s in kaynak.execute(f"SELECT * FROM {tablo} WHERE test_id = ?", (test["id"],))]
                    if not satirlar:
                        continue
                    sutun = [k for k in satirlar[0] if k in hedef[tablo] and k != "id"]
                    # Tek seferde gönderilir: uzak sunucuya satır başına gidiş-dönüş olmasın
                    db.toplu_calistir(f"INSERT INTO {vt.kart_tablosu(tablo)} ({', '.join(sutun)}) VALUES ({', '.join('?' * len(sutun))})",
                                      [tuple(s[k] for k in sutun) for s in satirlar])
                eklenen += 1
                print(f"  eklendi: {test['kisi_kodu']} {test['kayit_id']} ({test['durum']})")
            if a.dene:
                raise _Deneme
    except _Deneme:
        print(f"Deneme: {eklenen} test eklenecekti, {atlanan} zaten var. Hiçbir şey yazılmadı.")
        return 0
    finally:
        vt.kapat()
    print(f"Bitti: {eklenen} test eklendi, {atlanan} zaten vardı. Yer: {vt.nerede()}, şema {vt.KART_SEMASI}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
