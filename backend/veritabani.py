# VERİTABANI: Katılımcılar, oturumlar ve sorular burada tutulur.
#
# Nerede?
#   - backend/.env dosyasında DATABASE_URL varsa: ekibin ortak PostgreSQL veritabanı
#     (Supabase). Soru-cevap tabloları public şemasında, kart testi tabloları ayrı
#     "kart_testi" şemasında (birbirine karışmaz).
#   - Yoksa: bu bilgisayardaki SQLite dosyası (backend/yalan_makinesi.db). İnternet
#     yokken ya da denemeler için.
#   Kod ikisinde de aynı çalışır; SQL'deki küçük farklar aşağıda bu dosyada ele alınır.
#
# Ham sinyaller (GSR, atımlar) önce veri hattının kayitlar/<tarih>/ klasörüne CSV olarak
# yazılır; oturum tablosu o klasörün adını tutar. Oturum bitince oturum aralığındaki CSV'ler
# sıkıştırılıp oturum_sinyalleri tablosuna da yüklenir (backend/sinyal_arsivi.py); böylece
# ölçümü başka bilgisayarda yapılmış oturumların grafiği ve analizi de herkeste açılır.
#
# Tablolar:
#   katilimcilar  kim test edildi
#   oturumlar     bir katılımcının bir testi: normal (kalibrasyon) değerleri, özetler, yalan oranı
#   sorular       oturumda sorulan her soru: ne zaman soruldu, cevap, tepki ve karar
#   goruntu_olcumleri  görüntü işlemenin oturum boyunca saniyede bir verdiği yüz değerleri
#   oturum_sinyalleri  oturumun devreden gelen ham ölçümleri (sıkıştırılmış CSV'ler)
#   veri_seti     biten her ölçümün tek satırlık özeti: kalibrasyon ortalamaları, soru sayıları,
#                 kaç soruya doğru / şüpheli / yalan damgası vuruldu (backend/veri_seti.py)
#   Kart testi tabloları (kart_testleri, kart_gosterimleri, kart_olaylari, kart_sonuclari):
#     PostgreSQL'de ayrı "kart_testi" şemasındadır (soru-cevap tablolarına karışmaz);
#     SQLite'ta şema olmadığı için aynı dosyadadır.
#
# Zamanlar Unix saniyesidir (bilgisayar saati); veri hattı CSV'lerindeki "t" ile aynı saattir.

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass

VARSAYILAN_SQLITE_YOLU = Path(__file__).resolve().parent / "yalan_makinesi.db"

# SQLite ve PostgreSQL için ortak şema; yalnızca otomatik artan kimlik ve sayı türü farklı.
_SEMA = """
CREATE TABLE IF NOT EXISTS katilimcilar (
    id          {kimlik},
    ad          TEXT    NOT NULL,
    soyad       TEXT    NOT NULL,
    yas         INTEGER,
    cinsiyet    TEXT,
    notlar      TEXT,
    olusturma   {ondalik} NOT NULL
);

CREATE TABLE IF NOT EXISTS oturumlar (
    id              {kimlik},
    kayit_id        TEXT    NOT NULL UNIQUE,
    katilimci_id    INTEGER NOT NULL REFERENCES katilimcilar(id) ON DELETE CASCADE,
    test_adi        TEXT,
    notlar          TEXT,
    klasor_adi      TEXT,
    baslangic       {ondalik} NOT NULL,
    bitis           {ondalik},
    sure_sn         {ondalik},
    durum           TEXT    NOT NULL DEFAULT 'devam' CHECK (durum IN ('devam', 'bitti')),
    ortalama_bpm    {ondalik},
    ortalama_gsr    {ondalik},
    normal_bpm      {ondalik},
    normal_bpm_std  {ondalik},
    normal_gsr      {ondalik},
    normal_gsr_std  {ondalik},
    yalan_orani     {ondalik},
    yalan_skoru     {ondalik},
    kalibrasyon_bas {ondalik},
    kalibrasyon_son {ondalik}
);

CREATE TABLE IF NOT EXISTS sorular (
    id           {kimlik},
    oturum_id    INTEGER NOT NULL REFERENCES oturumlar(id) ON DELETE CASCADE,
    sira         INTEGER NOT NULL,
    metin        TEXT    NOT NULL,
    tur          TEXT    NOT NULL CHECK (tur IN ('notr', 'kontrol', 'asil')),
    t            {ondalik} NOT NULL,
    sure_sn      {ondalik},
    cevap        TEXT    CHECK (cevap IN ('evet', 'hayir')),
    gsr_tepki    {ondalik},
    nabiz_tepki  {ondalik},
    skor         {ondalik},
    tepki_var    INTEGER,
    karar        TEXT    CHECK (karar IN ('dogru', 'supheli', 'yalan')),
    UNIQUE (oturum_id, sira)
);

CREATE TABLE IF NOT EXISTS goruntu_olcumleri (
    id              {kimlik},
    oturum_id       INTEGER NOT NULL REFERENCES oturumlar(id) ON DELETE CASCADE,
    t               {ondalik} NOT NULL,
    yuz_var         INTEGER NOT NULL,
    kalibrasyon     INTEGER NOT NULL DEFAULT 0,
    ifade_skoru     {ondalik},
    kirpma_dk       {ondalik},
    kirpma_ms       {ondalik},
    bakis_kacirma   INTEGER,
    bakis_yonu      TEXT,
    mikro_ifade     INTEGER,
    yuze_dokunma    INTEGER,
    dokunma_bolgesi TEXT,
    bas_jesti       TEXT,
    hareket         {ondalik},
    gulumseme_std   {ondalik},
    kas_catma_std   {ondalik}
);

CREATE TABLE IF NOT EXISTS oturum_sinyalleri (
    oturum_id   INTEGER PRIMARY KEY REFERENCES oturumlar(id) ON DELETE CASCADE,
    veri        {ikili}  NOT NULL,
    boyut       INTEGER NOT NULL,
    yukleme     {ondalik} NOT NULL
);

-- Veri seti: biten her ölçüm için tek satır özet (analiz edilince yazılır, yeniden analizde güncellenir)
CREATE TABLE IF NOT EXISTS veri_seti (
    oturum_id            INTEGER PRIMARY KEY REFERENCES oturumlar(id) ON DELETE CASCADE,
    kayit_id             TEXT    NOT NULL,
    katilimci_id         INTEGER NOT NULL,
    yas                  INTEGER,
    cinsiyet             TEXT,
    olcum_zamani         {ondalik} NOT NULL,
    sure_sn              {ondalik},
    kalibrasyon_sn       {ondalik},
    kal_ortalama_gsr     {ondalik},
    kal_ortalama_bpm     {ondalik},
    kal_gsr_std          {ondalik},
    kal_bpm_std          {ondalik},
    soru_sayisi          INTEGER NOT NULL,
    notr_sayisi          INTEGER NOT NULL,
    kontrol_sayisi       INTEGER NOT NULL,
    asil_sayisi          INTEGER NOT NULL,
    dogru_sayisi         INTEGER NOT NULL,
    supheli_sayisi       INTEGER NOT NULL,
    yalan_sayisi         INTEGER NOT NULL,
    olculemeyen_sayisi   INTEGER NOT NULL,
    asil_dogru_sayisi    INTEGER NOT NULL,
    asil_supheli_sayisi  INTEGER NOT NULL,
    asil_yalan_sayisi    INTEGER NOT NULL,
    evet_sayisi          INTEGER NOT NULL,
    hayir_sayisi         INTEGER NOT NULL,
    yalan_orani          {ondalik},
    yalan_skoru          {ondalik},
    analiz_hatasi        TEXT,
    guncelleme           {ondalik} NOT NULL
);

-- Kart testi (README.md, 7. bölüm). Kişi adla değil kodla (K1, K2...) tutulur.
CREATE TABLE IF NOT EXISTS {ks}kart_testleri (
    id              {kimlik},
    kayit_id        TEXT    NOT NULL UNIQUE,
    kisi_kodu       TEXT    NOT NULL,
    baslangic       {ondalik} NOT NULL,
    bitis           {ondalik},
    durum           TEXT    NOT NULL DEFAULT 'suruyor' CHECK (durum IN ('suruyor', 'bitti', 'iptal')),
    mod             TEXT,
    cevap           TEXT,
    kartlar         TEXT    NOT NULL,
    tur_sayisi      INTEGER,
    aralik_sn       {ondalik},
    kart_suresi_sn  {ondalik},
    mola_sn         {ondalik},
    kalibrasyon_sn  {ondalik},
    on_kontrol      TEXT,
    ekran           TEXT,
    gizli_kart      TEXT
);

CREATE TABLE IF NOT EXISTS {ks}kart_gosterimleri (
    id              {kimlik},
    test_id         INTEGER NOT NULL REFERENCES {ks}kart_testleri(id) ON DELETE CASCADE,
    no              INTEGER NOT NULL,
    t               {ondalik} NOT NULL,
    sira            INTEGER NOT NULL,
    tur             INTEGER NOT NULL,
    kart            TEXT    NOT NULL,
    tampon          INTEGER NOT NULL,
    iptal           INTEGER NOT NULL,
    gecikme_ms      {ondalik},
    belirsizlik_ms  {ondalik},
    gsr_tepki       {ondalik},
    nabiz_tepki     {ondalik},
    UNIQUE (test_id, no)
);

CREATE TABLE IF NOT EXISTS {ks}kart_olaylari (
    id              {kimlik},
    test_id         INTEGER NOT NULL REFERENCES {ks}kart_testleri(id) ON DELETE CASCADE,
    t               {ondalik} NOT NULL,
    tur             TEXT    NOT NULL,
    ayrinti         TEXT
);

CREATE TABLE IF NOT EXISTS {ks}kart_sonuclari (
    test_id         INTEGER PRIMARY KEY REFERENCES {ks}kart_testleri(id) ON DELETE CASCADE,
    tahmin          TEXT,
    gizli_sira      INTEGER,
    dogru           INTEGER,
    skor1           {ondalik},
    skor2           {ondalik},
    fark            {ondalik},
    guven           TEXT,
    gsr_sira        INTEGER,
    nabiz_sira      INTEGER,
    nabiz_kalitesi  TEXT,
    gsr_kalitesi    TEXT,
    tahmin_3tur     TEXT,
    tahmin_5tur     TEXT,
    tur_tahminleri  TEXT,
    kartlar         TEXT,
    guncelleme      {ondalik} NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_oturumlar_katilimci ON oturumlar(katilimci_id);
CREATE INDEX IF NOT EXISTS ix_kart_gosterim_test ON {ks}kart_gosterimleri(test_id);
CREATE INDEX IF NOT EXISTS ix_kart_olay_test ON {ks}kart_olaylari(test_id);
CREATE INDEX IF NOT EXISTS ix_sorular_oturum ON sorular(oturum_id);
CREATE INDEX IF NOT EXISTS ix_goruntu_oturum ON goruntu_olcumleri(oturum_id, t);
"""
# Sütunların anlamı:
#   oturumlar.klasor_adi        veri_hatti/kayitlar/ altındaki CSV klasörü
#   oturumlar.normal_*          kalibrasyon: kişinin normal değerleri (dinlenme / nötr sorular)
#   oturumlar.kalibrasyon_bas/son  Canlı Ölçüm'de elektrotlar takılı ve sinyal temizken geçen
#                               kalibrasyon aralığı (Unix saniye); normal değerler buradan hesaplanır
#   oturumlar.yalan_orani       tepki verilen asıl soru / asıl soru (0-1)
#   oturumlar.yalan_skoru       0-100, arayüzde gösterilen skor
#   sorular.t                   sorulduğu an (Unix saniye)
#   sorular.sure_sn             ölçüm başından beri geçen süre (gösterim için)
#   sorular.gsr_tepki/nabiz_tepki  soru sonrası artış, normal değerlere göre z-skoru
#   sorular.tepki_var           1: belirgin tepki, 0: yok, NULL: henüz analiz edilmedi
#   goruntu_olcumleri.ifade_skoru  0-1, ağız/kaş hareketliliği (kişinin baz çizgisine göre); kalibrasyonda NULL
#   goruntu_olcumleri.kirpma_dk    dakikadaki göz kırpma (son 30 sn); bakis_kacirma/mikro_ifade son 10 sn'deki sayı

OTURUM_SONUC_ALANLARI = {
    "ortalama_bpm", "ortalama_gsr", "sure_sn",
    "normal_bpm", "normal_bpm_std", "normal_gsr", "normal_gsr_std",
    "yalan_orani", "yalan_skoru", "klasor_adi",
}
SORU_ANALIZ_ALANLARI = {"gsr_tepki", "nabiz_tepki", "skor", "tepki_var", "karar"}


KART_SEMASI = "kart_testi"


def kart_tablosu(tablo: str) -> str:
    """Kart testi tablosunun tam adı: PostgreSQL'de kart_testi şemasında, SQLite'ta düz ad."""
    return f"{KART_SEMASI}.{tablo}" if postgres_mi() else tablo


def veritabani_adresi() -> str | None:
    """PostgreSQL adresi (.env'deki DATABASE_URL); yoksa None ve SQLite kullanılır."""
    adres = os.environ.get("DATABASE_URL", "").strip()
    return adres or None


def postgres_mi() -> bool:
    return veritabani_adresi() is not None


def sqlite_yolu() -> Path:
    return Path(os.environ.get("YALAN_MAKINESI_DB", VARSAYILAN_SQLITE_YOLU))


def nerede() -> str:
    """İnsan için kısa açıklama (şifre gösterilmez)."""
    if postgres_mi():
        adres = veritabani_adresi()
        sunucu = adres.split("@", 1)[-1].split("/", 1)[0]
        return f"PostgreSQL ({sunucu})"
    return f"SQLite ({sqlite_yolu()})"


class _Baglanti:
    """sqlite3 ve psycopg arasındaki farkı gizler: her iki tarafta da '?' yer tutucusu
    kullanılır ve satırlar sözlük olarak döner."""

    def __init__(self, ham, pg: bool):
        self.ham = ham
        self.pg = pg

    def calistir(self, sql: str, degerler=()):
        if self.pg:
            sql = sql.replace("?", "%s")
        return self.ham.execute(sql, degerler)

    def toplu_calistir(self, sql: str, satirlar: list) -> None:
        """Aynı komutu birçok satır için tek seferde çalıştırır (uzak veritabanında satır başına
        ayrı gidiş-dönüş olmasın)."""
        if not satirlar:
            return
        if self.pg:
            with self.ham.cursor() as imlec:
                imlec.executemany(sql.replace("?", "%s"), satirlar)
        else:
            self.ham.executemany(sql, satirlar)

    def bir(self, sql: str, degerler=()):
        satir = self.calistir(sql, degerler).fetchone()
        return dict(satir) if satir is not None else None

    def hepsi(self, sql: str, degerler=()):
        return [dict(s) for s in self.calistir(sql, degerler).fetchall()]

    def deger(self, sql: str, degerler=()):
        satir = self.calistir(sql, degerler).fetchone()
        return None if satir is None else list(dict(satir).values())[0]


_havuz = None


def _pg_havuzu():
    """PostgreSQL bağlantı havuzu: bağlantılar bir kez açılır ve tekrar kullanılır.
    Uzak sunucuda yeni bağlantı kurmak (TLS + giriş) saniyeler sürebildiği için her
    istekte yeniden bağlanmak yerine hazır bağlantılardan biri alınır."""
    global _havuz
    if _havuz is None:
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        _havuz = ConnectionPool(
            veritabani_adresi(),
            min_size=1,
            max_size=5,
            kwargs={"row_factory": dict_row, "connect_timeout": 10},
            check=ConnectionPool.check_connection,  # Kopmuş bağlantıyı vermeden önce yeniler
            max_idle=300,
            open=True,
        )
    return _havuz


def kapat() -> None:
    """Bağlantı havuzunu kapatır (program kapanırken)."""
    global _havuz
    if _havuz is not None:
        _havuz.close()
        _havuz = None


@contextmanager
def baglan():
    """DATABASE_URL varsa PostgreSQL, yoksa SQLite."""
    if postgres_mi():
        # Havuzdan alınan bağlantı blok bitince commit edilir (hata olursa rollback) ve
        # havuza geri döner.
        with _pg_havuzu().connection() as ham:
            yield _Baglanti(ham, pg=True)
        return
    else:
        ham = sqlite3.connect(sqlite_yolu())
        ham.row_factory = sqlite3.Row
        ham.execute("PRAGMA foreign_keys = ON")
        baglanti = _Baglanti(ham, pg=False)
    try:
        yield baglanti
        ham.commit()
    except Exception:
        ham.rollback()
        raise
    finally:
        ham.close()


def kur() -> None:
    """Tablolar yoksa oluşturur (varsa dokunmaz)."""
    pg = postgres_mi()
    sema = _SEMA.format(
        ks=KART_SEMASI + "." if pg else "",
        kimlik="INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY" if pg else "INTEGER PRIMARY KEY AUTOINCREMENT",
        ondalik="DOUBLE PRECISION" if pg else "REAL",
        ikili="BYTEA" if pg else "BLOB",
    )
    ondalik = "DOUBLE PRECISION" if pg else "REAL"
    with baglan() as db:
        if pg:
            db.calistir(f"CREATE SCHEMA IF NOT EXISTS {KART_SEMASI}")
        for komut in sema.split(";"):
            if komut.strip():
                db.calistir(komut)
        if pg:
            # Supabase'in web API'si tablolara ancak izin (policy) varsa erişir; RLS açık, izin yok.
            # Backend tablo sahibi (postgres) olarak doğrudan bağlandığı için RLS'den etkilenmez.
            for tablo in ("katilimcilar", "oturumlar", "sorular", "goruntu_olcumleri", "oturum_sinyalleri", "veri_seti",
                          *(kart_tablosu(t) for t in ("kart_testleri", "kart_gosterimleri", "kart_olaylari", "kart_sonuclari"))):
                db.calistir(f"ALTER TABLE {tablo} ENABLE ROW LEVEL SECURITY")
        # Sonradan eklenen sütunlar: eski veri tabanlarında tablo var ama sütun yok
        for sema_adi, tablo, sutun, tur in (("public", "oturumlar", "kalibrasyon_bas", ondalik),
                                            ("public", "oturumlar", "kalibrasyon_son", ondalik),
                                            ("public", "sorular", "karar", "TEXT"),
                                            (KART_SEMASI, "kart_sonuclari", "tur_tahminleri", "TEXT")):
            if pg:
                mevcut = {s["column_name"] for s in db.hepsi(
                    "SELECT column_name FROM information_schema.columns WHERE table_schema = ? AND table_name = ?",
                    (sema_adi, tablo))}
            else:
                mevcut = {s["name"] for s in db.hepsi(f"PRAGMA table_info({tablo})")}
            if sutun not in mevcut:
                db.calistir(f"ALTER TABLE {sema_adi + '.' if pg else ''}{tablo} ADD COLUMN {sutun} {tur}")


# --- KATILIMCILAR ---

_KATILIMCI_SORGUSU = """
SELECT k.*, k.ad || ' ' || k.soyad AS ad_soyad,
       (SELECT COUNT(*) FROM oturumlar o WHERE o.katilimci_id = k.id) AS test_sayisi
FROM katilimcilar k
"""


def katilimcilari_listele() -> list[dict]:
    with baglan() as db:
        return db.hepsi(_KATILIMCI_SORGUSU + " ORDER BY k.id")


def katilimci_getir(katilimci_id: int) -> dict | None:
    with baglan() as db:
        return db.bir(_KATILIMCI_SORGUSU + " WHERE k.id = ?", (katilimci_id,))


def katilimci_ekle(ad: str, soyad: str, yas: int | None, cinsiyet: str | None, notlar: str | None = None) -> dict:
    with baglan() as db:
        yeni_id = db.deger(
            "INSERT INTO katilimcilar (ad, soyad, yas, cinsiyet, notlar, olusturma) "
            "VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
            (ad, soyad, yas, cinsiyet, notlar, time.time()),
        )
    return katilimci_getir(yeni_id)


def katilimci_sil(katilimci_id: int) -> bool:
    with baglan() as db:
        return db.calistir("DELETE FROM katilimcilar WHERE id = ?", (katilimci_id,)).rowcount > 0


# --- OTURUMLAR ---

_OTURUM_SORGUSU = """
SELECT o.*, k.ad || ' ' || k.soyad AS ad_soyad,
       (SELECT COUNT(*) FROM sorular s WHERE s.oturum_id = o.id) AS soru_sayisi
FROM oturumlar o JOIN katilimcilar k ON k.id = o.katilimci_id
"""


def oturumlari_listele(katilimci_id: int | None = None) -> list[dict]:
    with baglan() as db:
        if katilimci_id is None:
            return db.hepsi(_OTURUM_SORGUSU + " ORDER BY o.baslangic")
        return db.hepsi(_OTURUM_SORGUSU + " WHERE o.katilimci_id = ? ORDER BY o.baslangic", (katilimci_id,))


def oturum_getir(*, oturum_id: int | None = None, kayit_id: str | None = None, sorularla: bool = False) -> dict | None:
    with baglan() as db:
        if oturum_id is not None:
            oturum = db.bir(_OTURUM_SORGUSU + " WHERE o.id = ?", (oturum_id,))
        else:
            oturum = db.bir(_OTURUM_SORGUSU + " WHERE o.kayit_id = ?", (kayit_id,))
        if oturum is not None and sorularla:
            oturum["sorular"] = db.hepsi("SELECT * FROM sorular WHERE oturum_id = ? ORDER BY sira", (oturum["id"],))
        return oturum


def oturum_baslat(kayit_id: str, katilimci_id: int, test_adi: str | None, notlar: str | None,
                  klasor_adi: str | None) -> dict:
    with baglan() as db:
        db.calistir(
            "INSERT INTO oturumlar (kayit_id, katilimci_id, test_adi, notlar, klasor_adi, baslangic) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (kayit_id, katilimci_id, test_adi, notlar, klasor_adi, time.time()),
        )
    return oturum_getir(kayit_id=kayit_id)


def oturum_guncelle(kayit_id: str, bitir: bool = False, **alanlar) -> dict | None:
    bilinmeyen = set(alanlar) - OTURUM_SONUC_ALANLARI
    if bilinmeyen:
        raise ValueError(f"Bilinmeyen oturum alanı: {sorted(bilinmeyen)}")
    atamalar = [f"{ad} = ?" for ad in alanlar]
    degerler = list(alanlar.values())
    if bitir:
        atamalar += ["durum = 'bitti'", "bitis = ?"]
        degerler.append(time.time())
    if atamalar:
        with baglan() as db:
            db.calistir(f"UPDATE oturumlar SET {', '.join(atamalar)} WHERE kayit_id = ?", (*degerler, kayit_id))
    return oturum_getir(kayit_id=kayit_id)


def kalibrasyon_kaydet(kayit_id: str, bas: float, son: float) -> dict | None:
    with baglan() as db:
        db.calistir("UPDATE oturumlar SET kalibrasyon_bas = ?, kalibrasyon_son = ? WHERE kayit_id = ?",
                    (bas, son, kayit_id))
    return oturum_getir(kayit_id=kayit_id)


def oturum_sil(oturum_id: int) -> bool:
    with baglan() as db:
        return db.calistir("DELETE FROM oturumlar WHERE id = ?", (oturum_id,)).rowcount > 0


# --- SORULAR ---

def soru_ekle(oturum_id: int, metin: str, tur: str, t: float, sure_sn: float | None) -> dict:
    with baglan() as db:
        sira = db.deger("SELECT COALESCE(MAX(sira), 0) + 1 AS sira FROM sorular WHERE oturum_id = ?", (oturum_id,))
        return db.bir(
            "INSERT INTO sorular (oturum_id, sira, metin, tur, t, sure_sn) VALUES (?, ?, ?, ?, ?, ?) RETURNING *",
            (oturum_id, sira, metin, tur, t, sure_sn),
        )


def soru_guncelle(oturum_id: int, sira: int, **alanlar) -> dict | None:
    izinli = SORU_ANALIZ_ALANLARI | {"cevap"}
    bilinmeyen = set(alanlar) - izinli
    if bilinmeyen:
        raise ValueError(f"Bilinmeyen soru alanı: {sorted(bilinmeyen)}")
    with baglan() as db:
        if alanlar:
            atamalar = ", ".join(f"{ad} = ?" for ad in alanlar)
            db.calistir(f"UPDATE sorular SET {atamalar} WHERE oturum_id = ? AND sira = ?",
                        (*alanlar.values(), oturum_id, sira))
        return db.bir("SELECT * FROM sorular WHERE oturum_id = ? AND sira = ?", (oturum_id, sira))


# --- GÖRÜNTÜ ÖLÇÜMLERİ ---

GORUNTU_ALANLARI = (
    "t", "yuz_var", "kalibrasyon", "ifade_skoru", "kirpma_dk", "kirpma_ms", "bakis_kacirma",
    "bakis_yonu", "mikro_ifade", "yuze_dokunma", "dokunma_bolgesi", "bas_jesti", "hareket",
    "gulumseme_std", "kas_catma_std",
)


def goruntu_ekle(oturum_id: int, satirlar: list[dict]) -> int:
    """Görüntü değerlerini toplu yazar (backend/goruntu.py birkaç saniyede bir çağırır)."""
    if not satirlar:
        return 0
    sutunlar = ", ".join(("oturum_id",) + GORUNTU_ALANLARI)
    yer = ", ".join("?" * (len(GORUNTU_ALANLARI) + 1))
    with baglan() as db:
        db.toplu_calistir(f"INSERT INTO goruntu_olcumleri ({sutunlar}) VALUES ({yer})",
                          [(oturum_id, *(satir.get(a) for a in GORUNTU_ALANLARI)) for satir in satirlar])
    return len(satirlar)


def goruntu_olcumleri(oturum_id: int) -> list[dict]:
    with baglan() as db:
        return db.hepsi("SELECT * FROM goruntu_olcumleri WHERE oturum_id = ? ORDER BY t", (oturum_id,))


# --- HAM SİNYALLER ---

def sinyal_kaydet(oturum_id: int, veri: bytes) -> None:
    """Oturumun sıkıştırılmış ham ölçümlerini yazar (varsa yenisiyle değiştirir)."""
    with baglan() as db:
        db.calistir(
            "INSERT INTO oturum_sinyalleri (oturum_id, veri, boyut, yukleme) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (oturum_id) DO UPDATE SET veri = excluded.veri, boyut = excluded.boyut, "
            "yukleme = excluded.yukleme",
            (oturum_id, veri, len(veri), time.time()),
        )


def sinyal_getir(oturum_id: int) -> bytes | None:
    with baglan() as db:
        veri = db.deger("SELECT veri FROM oturum_sinyalleri WHERE oturum_id = ?", (oturum_id,))
    return None if veri is None else bytes(veri)


def sinyali_olan_oturumlar() -> set[int]:
    with baglan() as db:
        return {s["oturum_id"] for s in db.hepsi("SELECT oturum_id FROM oturum_sinyalleri")}


# --- VERİ SETİ ---

def veri_seti_yaz(satir: dict) -> None:
    """Oturumun veri seti satırını yazar (varsa günceller)."""
    sutunlar = list(satir)
    guncelle = ", ".join(f"{s} = excluded.{s}" for s in sutunlar if s != "oturum_id")
    with baglan() as db:
        db.calistir(
            f"INSERT INTO veri_seti ({', '.join(sutunlar)}) VALUES ({', '.join('?' * len(sutunlar))}) "
            f"ON CONFLICT (oturum_id) DO UPDATE SET {guncelle}",
            tuple(satir.values()),
        )


def veri_seti_listele() -> list[dict]:
    with baglan() as db:
        return db.hepsi("SELECT * FROM veri_seti ORDER BY olcum_zamani")


# --- KART TESTİ ---
# Ham sinyaller buraya konmaz (README.md, 7. bölüm): test klasöründe kalır, burada adı tutulur.

_KART_JSON = ("kartlar", "on_kontrol", "ekran")
_SONUC_JSON = ("kartlar", "tur_tahminleri")


def _kart_testi_coz(satir: dict | None) -> dict | None:
    if satir is not None:
        for alan in _KART_JSON:
            if satir.get(alan):
                satir[alan] = json.loads(satir[alan])
    return satir


def kart_testi_baslat(kayit_id: str, kisi_kodu: str, ayar: dict) -> dict:
    with baglan() as db:
        db.calistir(
            f"INSERT INTO {kart_tablosu('kart_testleri')} (kayit_id, kisi_kodu, baslangic, mod, cevap, kartlar, tur_sayisi, "
            "aralik_sn, kart_suresi_sn, mola_sn, kalibrasyon_sn) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (kayit_id, kisi_kodu, time.time(), ayar["mod"], ayar["cevap"], json.dumps(ayar["kartlar"], ensure_ascii=False),
             ayar["tur_sayisi"], ayar["aralik_sn"], ayar["kart_suresi_sn"], ayar["mola_sn"], ayar["kalibrasyon_sn"]),
        )
    return kart_testi_getir(kayit_id)


def kart_testi_kaydet(kayit_id: str, *, durum: str, on_kontrol: dict | None, ekran: dict | None,
                      gizli_kart: str | None, gosterimler: list[dict], olaylar: list[dict],
                      sonuc: dict | None) -> dict | None:
    """Testin sonunu tek işlemde yazar: test satırı, gösterimler, olaylar ve (varsa) sonuç.
    Yeniden çağrılırsa (ör. yeniden değerlendirme) gösterim ve olaylar yenileriyle değiştirilir."""
    with baglan() as db:
        test_id = db.deger(f"SELECT id FROM {kart_tablosu('kart_testleri')} WHERE kayit_id = ?", (kayit_id,))
        if test_id is None:
            return None
        db.calistir(
            f"UPDATE {kart_tablosu('kart_testleri')} SET durum = ?, bitis = COALESCE(bitis, ?), on_kontrol = ?, ekran = ?, gizli_kart = ? "
            "WHERE id = ?",
            (durum, time.time(), json.dumps(on_kontrol, ensure_ascii=False) if on_kontrol is not None else None,
             json.dumps(ekran, ensure_ascii=False) if ekran is not None else None, gizli_kart, test_id),
        )
        db.calistir(f"DELETE FROM {kart_tablosu('kart_gosterimleri')} WHERE test_id = ?", (test_id,))
        db.toplu_calistir(
            f"INSERT INTO {kart_tablosu('kart_gosterimleri')} (test_id, no, t, sira, tur, kart, tampon, iptal, gecikme_ms, "
            "belirsizlik_ms, gsr_tepki, nabiz_tepki) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(test_id, g["no"], g["t"], g["sira"], g["tur"], g["kart"], g["tampon"], g["iptal"],
              g.get("gecikme_ms"), g.get("belirsizlik_ms"), g.get("gsr_tepki"), g.get("nabiz_tepki")) for g in gosterimler])
        db.calistir(f"DELETE FROM {kart_tablosu('kart_olaylari')} WHERE test_id = ?", (test_id,))
        db.toplu_calistir(f"INSERT INTO {kart_tablosu('kart_olaylari')} (test_id, t, tur, ayrinti) VALUES (?, ?, ?, ?)",
                          [(test_id, o["t"], o["tur"], o.get("ayrinti")) for o in olaylar])
        if sonuc is not None:
            alanlar = {**sonuc, "test_id": test_id, "guncelleme": time.time(),
                       **{a: json.dumps(sonuc.get(a), ensure_ascii=False) for a in _SONUC_JSON if a in sonuc}}
            sutunlar = list(alanlar)
            guncelle = ", ".join(f"{s} = excluded.{s}" for s in sutunlar if s != "test_id")
            db.calistir(
                f"INSERT INTO {kart_tablosu('kart_sonuclari')} ({', '.join(sutunlar)}) VALUES ({', '.join('?' * len(sutunlar))}) "
                f"ON CONFLICT (test_id) DO UPDATE SET {guncelle}",
                tuple(alanlar.values()),
            )
    return kart_testi_getir(kayit_id, ayrintili=True)


def kart_testleri_listele() -> list[dict]:
    with baglan() as db:
        satirlar = db.hepsi(
            f"SELECT k.*, s.tahmin, s.gizli_sira, s.dogru, s.guven FROM {kart_tablosu('kart_testleri')} k "
            f"LEFT JOIN {kart_tablosu('kart_sonuclari')} s ON s.test_id = k.id ORDER BY k.baslangic")
    return [_kart_testi_coz(s) for s in satirlar]


def kart_testi_getir(kayit_id: str, ayrintili: bool = False) -> dict | None:
    with baglan() as db:
        test = _kart_testi_coz(db.bir(f"SELECT * FROM {kart_tablosu('kart_testleri')} WHERE kayit_id = ?", (kayit_id,)))
        if test is None or not ayrintili:
            return test
        test["gosterimler"] = db.hepsi(f"SELECT * FROM {kart_tablosu('kart_gosterimleri')} WHERE test_id = ? ORDER BY no", (test["id"],))
        test["olaylar"] = db.hepsi(f"SELECT * FROM {kart_tablosu('kart_olaylari')} WHERE test_id = ? ORDER BY t", (test["id"],))
        sonuc = db.bir(f"SELECT * FROM {kart_tablosu('kart_sonuclari')} WHERE test_id = ?", (test["id"],))
        for alan in _SONUC_JSON:
            if sonuc and sonuc.get(alan):
                sonuc[alan] = json.loads(sonuc[alan])
        test["sonuc"] = sonuc
        return test
