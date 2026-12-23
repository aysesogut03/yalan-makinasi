import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity, Camera, Copy, Database, Download, FolderOpen, KeyRound, RefreshCw, RotateCcw, Save, Scale,
  SlidersHorizontal, Terminal, Timer, Usb,
} from 'lucide-react';
import { Ayarlar, DISA_AKTAR_URL, SistemDurumu, ayarService } from '../services/ayarlar';
import { tokenli } from '../services/api';
import { SoruGrubu } from '../components/SoruGrubu';

// Ayarlar sayfası: sistem durumu, başlatma komutu, ölçüm süreleri, karar ağırlıkları, hazır
// sorular, veri dışa aktarma ve giriş şifresi. Ayarlar backend/ayarlar.json'a kaydedilir;
// başlatma komutu seçimleri yalnızca bu tarayıcıda hatırlanır.

const KART = 'rounded-3xl border border-gray-100 bg-white p-6 shadow-card';
const GIRDI =
  'w-full rounded-xl border border-gray-200 bg-white px-4 py-2.5 text-sm text-brand-navy outline-none transition focus:border-brand-orange focus:ring-4 focus:ring-brand-orange/10';

const hata = (e: any, yedek: string) => {
  const d = e?.response?.data?.detail;
  return typeof d === 'string' ? d : yedek;
};

const Baslik: React.FC<{ ikon: React.ReactNode; baslik: string; aciklama?: string; sag?: React.ReactNode }> = ({
  ikon, baslik, aciklama, sag,
}) => (
  <div className="mb-4 flex items-start gap-3">
    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-orange-50 text-brand-orange">{ikon}</span>
    <div className="min-w-0 flex-1">
      <h3 className="text-base font-bold text-brand-navy">{baslik}</h3>
      {aciklama && <p className="mt-0.5 text-xs text-gray-500">{aciklama}</p>}
    </div>
    {sag}
  </div>
);

const Durum: React.FC<{ iyi: boolean | null; metin: string }> = ({ iyi, metin }) => (
  <span
    className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-bold ${
      iyi === null ? 'bg-gray-100 text-gray-500' : iyi ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'
    }`}
  >
    <span className={`h-1.5 w-1.5 rounded-full ${iyi === null ? 'bg-gray-400' : iyi ? 'bg-emerald-500' : 'bg-rose-500'}`} />
    {metin}
  </span>
);

const DurumKarti: React.FC<{ ikon: React.ReactNode; ad: string; durum: React.ReactNode; detay?: React.ReactNode }> = ({
  ikon, ad, durum, detay,
}) => (
  <div className="rounded-2xl border border-gray-100 bg-gray-50/60 p-4">
    <div className="mb-2 flex items-center gap-2 text-xs font-bold text-gray-500">
      {ikon} {ad}
    </div>
    {durum}
    {detay && <div className="mt-2 break-words text-[11px] leading-relaxed text-gray-500">{detay}</div>}
  </div>
);

const SayiAlani: React.FC<{
  etiket: string; aciklama: string; deger: number; min: number; max: number; adim?: number; birim: string;
  degistir: (v: number) => void;
}> = ({ etiket, aciklama, deger, min, max, adim = 1, birim, degistir }) => (
  <label className="block">
    <span className="mb-1 flex items-center justify-between text-xs font-semibold text-gray-600">
      {etiket}
      <span className="font-mono text-brand-navy">
        {deger} {birim}
      </span>
    </span>
    <input
      type="range"
      min={min}
      max={max}
      step={adim}
      value={deger}
      onChange={(e) => degistir(Number(e.target.value))}
      className="w-full cursor-pointer accent-[#EE6C4D]"
    />
    <span className="mt-0.5 block text-[11px] text-gray-400">{aciklama}</span>
  </label>
);

// --- Başlatma komutu (yalnızca bu tarayıcıda hatırlanır) ---
interface KomutSecimi {
  esp32: 'sahte' | 'gercek';
  port: string;
  goruntu: 'kapali' | 'kamera' | 'telefon' | 'sahte';
  kamera: string;
}
const KOMUT_ANAHTARI = 'baslatmaKomutu';
const komutOku = (): KomutSecimi => {
  const v: KomutSecimi = { esp32: 'gercek', port: 'COM3', goruntu: 'kamera', kamera: '0' };
  try {
    return { ...v, ...JSON.parse(localStorage.getItem(KOMUT_ANAHTARI) || '{}') };
  } catch {
    return v;
  }
};

const Secenek: React.FC<{ secili: boolean; onClick: () => void; children: React.ReactNode }> = ({ secili, onClick, children }) => (
  <button
    type="button"
    onClick={onClick}
    className={`rounded-lg px-3 py-1.5 text-xs font-bold transition cursor-pointer ${
      secili ? 'bg-brand-navy text-white' : 'bg-gray-100 text-gray-500 hover:bg-gray-200'
    }`}
  >
    {children}
  </button>
);

export const SettingsPage: React.FC = () => {
  const [ayarlar, setAyarlar] = useState<Ayarlar | null>(null);
  const [kayitli, setKayitli] = useState<string>('');
  const [sistem, setSistem] = useState<SistemDurumu | null>(null);
  const [backendYok, setBackendYok] = useState(false);
  const [mesaj, setMesaj] = useState<{ tur: 'iyi' | 'kotu'; metin: string } | null>(null);
  const [kaydediliyor, setKaydediliyor] = useState(false);
  const [komut, setKomut] = useState<KomutSecimi>(komutOku);
  const [kopyalandi, setKopyalandi] = useState(false);
  const [sifre, setSifre] = useState({ mevcut: '', yeni: '', tekrar: '' });
  const [sifreMesaji, setSifreMesaji] = useState<{ tur: 'iyi' | 'kotu'; metin: string } | null>(null);

  const kullanici = useMemo(() => {
    try {
      return JSON.parse(localStorage.getItem('user') || '{}').username || 'admin';
    } catch {
      return 'admin';
    }
  }, []);

  const durumuYenile = useCallback(() => {
    ayarService
      .sistem()
      .then((s) => {
        setSistem(s);
        setBackendYok(false);
      })
      .catch(() => setBackendYok(true));
  }, []);

  useEffect(() => {
    ayarService
      .getir()
      .then(({ varsayilan: _v, ...a }) => {
        setAyarlar(a);
        setKayitli(JSON.stringify(a));
      })
      .catch(() => setBackendYok(true));
    durumuYenile();
    const id = setInterval(durumuYenile, 5000);
    return () => clearInterval(id);
  }, [durumuYenile]);

  useEffect(() => {
    try {
      localStorage.setItem(KOMUT_ANAHTARI, JSON.stringify(komut));
    } catch {
      /* tarayıcı depolaması kapalıysa seçim yalnızca bu oturumda kalır */
    }
  }, [komut]);

  const degisti = ayarlar !== null && JSON.stringify(ayarlar) !== kayitli;

  const kaydet = async () => {
    if (!ayarlar) return;
    setKaydediliyor(true);
    setMesaj(null);
    try {
      const a = await ayarService.kaydet(ayarlar);
      setAyarlar(a);
      setKayitli(JSON.stringify(a));
      setMesaj({ tur: 'iyi', metin: 'Ayarlar kaydedildi. Yeni oturumlarda ve analizlerde kullanılacak.' });
    } catch (e) {
      setMesaj({ tur: 'kotu', metin: hata(e, 'Ayarlar kaydedilemedi. Backend açık mı?') });
    } finally {
      setKaydediliyor(false);
    }
  };

  const sifirla = async () => {
    try {
      const a = await ayarService.sifirla();
      setAyarlar(a);
      setKayitli(JSON.stringify(a));
      setMesaj({ tur: 'iyi', metin: 'Bütün ayarlar varsayılana döndü (şifre değişmedi).' });
    } catch (e) {
      setMesaj({ tur: 'kotu', metin: hata(e, 'Varsayılana dönülemedi.') });
    }
  };

  const sifreyiDegistir = async (e: React.FormEvent) => {
    e.preventDefault();
    setSifreMesaji(null);
    if (sifre.yeni !== sifre.tekrar) {
      setSifreMesaji({ tur: 'kotu', metin: 'Yeni şifreler aynı değil.' });
      return;
    }
    try {
      await ayarService.sifreDegistir(kullanici, sifre.mevcut, sifre.yeni);
      setSifre({ mevcut: '', yeni: '', tekrar: '' });
      setSifreMesaji({ tur: 'iyi', metin: 'Şifre değişti. Bir sonraki girişte yeni şifreyi kullanın.' });
    } catch (err) {
      setSifreMesaji({ tur: 'kotu', metin: hata(err, 'Şifre değiştirilemedi.') });
    }
  };

  const komutMetni = useMemo(() => {
    const parca = ['python baslat.py'];
    if (komut.goruntu === 'kamera') {
      parca.push('--goruntu');
      if (komut.kamera.trim() && komut.kamera.trim() !== '0') parca.push(`--kamera ${komut.kamera.trim()}`);
    } else if (komut.goruntu === 'telefon') parca.push('--goruntu --kamera tarayici');
    else if (komut.goruntu === 'sahte') parca.push('--sahte-goruntu');
    if (komut.esp32 === 'gercek' && komut.port.trim()) parca.push(`--adres ${komut.port.trim()}`);
    return parca.join(' ');
  }, [komut]);

  const kopyala = async () => {
    try {
      await navigator.clipboard.writeText(komutMetni);
      setKopyalandi(true);
      setTimeout(() => setKopyalandi(false), 1500);
    } catch {
      setKopyalandi(false);
    }
  };

  const agirlik = ayarlar?.analiz.agirliklar;
  const agirlikToplam = agirlik ? agirlik.gsr + agirlik.nabiz + agirlik.goruntu : 1;
  const yuzde = (v: number) => (agirlikToplam > 0 ? Math.round((v / agirlikToplam) * 100) : 0);
  const agirlikDegistir = (ad: 'gsr' | 'nabiz' | 'goruntu', v: number) =>
    setAyarlar((a) => (a ? { ...a, analiz: { ...a.analiz, agirliklar: { ...a.analiz.agirliklar, [ad]: v } } } : a));
  const fizyolojikYok = agirlik ? agirlik.gsr + agirlik.nabiz <= 0 : false;

  return (
    <div className="max-w-6xl animate-fadeUp space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <span className="mb-1 block text-xs font-bold uppercase tracking-[0.18em] text-brand-orange">
            ARAŞTIRMA ARAYÜZÜ / 08
          </span>
          <h1 className="text-3xl font-black tracking-tight text-brand-navy sm:text-4xl">Ayarlar</h1>
        </div>
        {ayarlar && (
          <div className="flex gap-2">
            <button
              type="button"
              onClick={sifirla}
              className="flex cursor-pointer items-center gap-1.5 rounded-xl bg-gray-100 px-4 py-2.5 text-xs font-bold text-gray-600 transition hover:bg-gray-200"
            >
              <RotateCcw size={14} /> Varsayılana dön
            </button>
            <button
              type="button"
              onClick={kaydet}
              disabled={!degisti || kaydediliyor || fizyolojikYok}
              className="flex cursor-pointer items-center gap-1.5 rounded-xl bg-brand-orange px-5 py-2.5 text-xs font-bold text-white shadow-glow transition hover:bg-orange-500 disabled:cursor-not-allowed disabled:opacity-40 disabled:shadow-none"
            >
              <Save size={14} /> {kaydediliyor ? 'Kaydediliyor…' : degisti ? 'Kaydet' : 'Kaydedildi'}
            </button>
          </div>
        )}
      </div>

      {backendYok && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700">
          Backend'e ulaşılamadı. Sistemi <code className="font-mono">python baslat.py</code> ile başlatın.
        </div>
      )}
      {mesaj && (
        <div
          className={`rounded-2xl border px-4 py-3 text-xs font-medium ${
            mesaj.tur === 'iyi' ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-rose-200 bg-rose-50 text-rose-700'
          }`}
        >
          {mesaj.metin}
        </div>
      )}

      {/* Sistem durumu */}
      <section className={KART}>
        <Baslik
          ikon={<Activity size={18} />}
          baslik="Sistem durumu"
          aciklama="Her 5 saniyede yenilenir."
          sag={
            <button type="button" onClick={durumuYenile} title="Yenile" className="rounded-lg p-2 text-gray-400 hover:bg-gray-100 hover:text-brand-navy cursor-pointer">
              <RefreshCw size={15} />
            </button>
          }
        />
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <DurumKarti
            ikon={<Usb size={14} />}
            ad="ESP32 (GSR + nabız)"
            durum={
              !sistem ? <Durum iyi={null} metin="Bilinmiyor" />
                : sistem.esp32.canli ? <Durum iyi metin={sistem.esp32.sahte ? 'Sahte ESP32 veri gönderiyor' : 'Veri geliyor'} />
                : <Durum iyi={false} metin="Veri gelmiyor" />
            }
            detay={
              sistem?.esp32.canli ? `Kaynak: ${sistem.esp32.kaynak}`
                : sistem?.esp32.hata ? `${sistem.esp32.hata}. Birkaç saniyede bir yeniden deneniyor.${sistem.seri_portlar?.length ? ` Portlar: ${sistem.seri_portlar.map((p) => p.ad).join(', ')}` : ''}`
                : 'Veri hattı çalışmıyor. Sistemi python baslat.py ile başlatın.'
            }
          />
          <DurumKarti
            ikon={<Camera size={14} />}
            ad="Görüntü işleme"
            durum={
              !sistem ? <Durum iyi={null} metin="Bilinmiyor" />
                : sistem.goruntu.bagli ? <Durum iyi metin={`${sistem.goruntu.kaynak === 'tarayici' ? 'Telefon bağlı' : 'Bağlı'}${sistem.goruntu.fps ? ` · ${sistem.goruntu.fps.toFixed(0)} fps` : ''}`} />
                : sistem.goruntu.kaynak === 'tarayici' ? <Durum iyi={false} metin="Telefon bekleniyor" />
                : sistem.goruntu.sunucu_acik ? <Durum iyi={false} metin="Kamera açılamadı" />
                : <Durum iyi={null} metin="Kapalı" />
            }
            detay={sistem?.goruntu.hata ?? (sistem && !sistem.goruntu.bagli ? '--goruntu ile başlatılınca açılır.' : sistem?.goruntu.adres)}
          />
          <DurumKarti
            ikon={<Database size={14} />}
            ad="Veritabanı"
            durum={sistem ? <Durum iyi metin={sistem.veritabani.postgres ? 'Ortak (Supabase)' : 'Bu bilgisayar (SQLite)'} /> : <Durum iyi={null} metin="Bilinmiyor" />}
            detay={sistem && `${sistem.veritabani.katilimci} katılımcı · ${sistem.veritabani.oturum} oturum`}
          />
          <DurumKarti
            ikon={<FolderOpen size={14} />}
            ad="Ham kayıtlar"
            durum={sistem ? <Durum iyi={null} metin={`${sistem.kayitlar.sayi} kayıt · ${sistem.kayitlar.boyut_mb} MB`} /> : <Durum iyi={null} metin="Bilinmiyor" />}
            detay={sistem?.kayitlar.dizin}
          />
        </div>
      </section>

      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-2">
        {/* Başlatma komutu */}
        <section className={KART}>
          <Baslik
            ikon={<Terminal size={18} />}
            baslik="Başlatma komutu"
            aciklama="Seçimlere göre komutu hazırlar. Kopyalayıp proje klasöründeki terminalde çalıştırın."
          />
          <div className="space-y-4">
            <div>
              <span className="mb-1.5 block text-xs font-semibold text-gray-600">ESP32</span>
              <div className="flex flex-wrap gap-1.5">
                <Secenek secili={komut.esp32 === 'gercek'} onClick={() => setKomut({ ...komut, esp32: 'gercek' })}>Gerçek kart</Secenek>
                <Secenek secili={komut.esp32 === 'sahte'} onClick={() => setKomut({ ...komut, esp32: 'sahte' })}>Sahte (deneme)</Secenek>
              </div>
              {komut.esp32 === 'gercek' && (
                <div className="mt-2">
                  <input
                    value={komut.port}
                    onChange={(e) => setKomut({ ...komut, port: e.target.value })}
                    placeholder="COM3"
                    list="seri-portlar"
                    className={GIRDI}
                  />
                  <datalist id="seri-portlar">
                    {(sistem?.seri_portlar ?? []).map((p) => (
                      <option key={p.ad} value={p.ad}>{p.aciklama}</option>
                    ))}
                  </datalist>
                  <span className="mt-1 block text-[11px] text-gray-400">
                    {sistem?.seri_portlar?.length
                      ? `Bu bilgisayardaki portlar: ${sistem.seri_portlar.map((p) => p.ad).join(', ')}`
                      : 'Windows\'ta Aygıt Yöneticisi > Bağlantı noktaları (COM ve LPT) altında görünür (ör. COM3).'}
                  </span>
                </div>
              )}
            </div>
            <div>
              <span className="mb-1.5 block text-xs font-semibold text-gray-600">Görüntü işleme</span>
              <div className="flex flex-wrap gap-1.5">
                <Secenek secili={komut.goruntu === 'kamera'} onClick={() => setKomut({ ...komut, goruntu: 'kamera' })}>Kamera</Secenek>
                <Secenek secili={komut.goruntu === 'telefon'} onClick={() => setKomut({ ...komut, goruntu: 'telefon' })}>Telefon (uygulamasız)</Secenek>
                <Secenek secili={komut.goruntu === 'sahte'} onClick={() => setKomut({ ...komut, goruntu: 'sahte' })}>Sahte (deneme)</Secenek>
                <Secenek secili={komut.goruntu === 'kapali'} onClick={() => setKomut({ ...komut, goruntu: 'kapali' })}>Kapalı</Secenek>
              </div>
              {komut.goruntu === 'telefon' && (
                <span className="mt-2 block text-[11px] text-gray-400">
                  Telefonun tarayıcısı kamera olur. Başlatınca Görüntü İşleme sayfasında QR kodu çıkar; telefonla okutun.
                </span>
              )}
              {komut.goruntu === 'kamera' && (
                <div className="mt-2">
                  <input
                    value={komut.kamera}
                    onChange={(e) => setKomut({ ...komut, kamera: e.target.value })}
                    placeholder="0"
                    className={GIRDI}
                  />
                  <span className="mt-1 block text-[11px] text-gray-400">
                    Dizüstünün kendi kamerası genelde 0'dır. Listeyi görmek için: <code className="font-mono">python baslat.py --kameralar</code>
                  </span>
                </div>
              )}
            </div>
            <div className="flex items-center gap-2 rounded-2xl bg-brand-navy p-3">
              <code className="min-w-0 flex-1 overflow-x-auto whitespace-nowrap font-mono text-xs text-white">{komutMetni}</code>
              <button
                type="button"
                onClick={kopyala}
                className="flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg bg-white/10 px-3 py-1.5 text-[11px] font-bold text-white transition hover:bg-white/20"
              >
                <Copy size={12} /> {kopyalandi ? 'Kopyalandı' : 'Kopyala'}
              </button>
            </div>
          </div>
        </section>

        {/* Ölçüm süreleri */}
        <section className={KART}>
          <Baslik ikon={<Timer size={18} />} baslik="Ölçüm süreleri" aciklama="Canlı Ölçüm'deki soru akışı. Kart testini etkilemez: kart testinin süreleri sabittir (Kart Testi sayfasında)." />
          {ayarlar ? (
            <div className="space-y-5">
              <SayiAlani
                etiket="Kalibrasyon"
                aciklama="İlk sorudan önce kişinin sakin oturduğu süre. Normal değerler bu sürede alınır."
                deger={ayarlar.olcum.kalibrasyon_sn}
                min={20}
                max={180}
                adim={5}
                birim="sn"
                degistir={(v) => setAyarlar({ ...ayarlar, olcum: { ...ayarlar.olcum, kalibrasyon_sn: v } })}
              />
              <SayiAlani
                etiket="Sorular arası bekleme"
                aciklama="Terleme tepkisi birkaç saniyede başlar ve yavaş söner. 12 sn'den kısa olursa tepkiler karışır."
                deger={ayarlar.olcum.soru_araligi_sn}
                min={8}
                max={60}
                birim="sn"
                degistir={(v) => setAyarlar({ ...ayarlar, olcum: { ...ayarlar.olcum, soru_araligi_sn: v } })}
              />
            </div>
          ) : (
            <p className="text-xs text-gray-400">Yükleniyor…</p>
          )}
        </section>

        {/* Karar ayarları */}
        <section className={KART}>
          <Baslik
            ikon={<Scale size={18} />}
            baslik="Karar ağırlıkları"
            aciklama="Soru-cevap oturumunun tepki skorunda her sinyalin payı; toplam %100'e ölçeklenir. Kart testini etkilemez: kart testinde sabit GSR %33, nabız %67, görüntü %0."
          />
          {ayarlar && agirlik ? (
            <div className="space-y-5">
              <SayiAlani etiket="GSR (terleme)" aciklama="En güvenilir işaret." deger={agirlik.gsr} min={0} max={1} adim={0.05} birim={`· %${yuzde(agirlik.gsr)}`} degistir={(v) => agirlikDegistir('gsr', v)} />
              <SayiAlani etiket="Nabız" aciklama="Kulak klipsi nabız alamıyorsa hesaba katılmaz." deger={agirlik.nabiz} min={0} max={1} adim={0.05} birim={`· %${yuzde(agirlik.nabiz)}`} degistir={(v) => agirlikDegistir('nabiz', v)} />
              <SayiAlani etiket="Görüntü işleme" aciklama="Tek başına karar vermez; yalnızca GSR ya da nabızla birlikte kullanılır." deger={agirlik.goruntu} min={0} max={1} adim={0.05} birim={`· %${yuzde(agirlik.goruntu)}`} degistir={(v) => agirlikDegistir('goruntu', v)} />
              {fizyolojikYok && (
                <p className="text-[11px] font-semibold text-rose-600">GSR ve nabızdan en az biri 0'dan büyük olmalı.</p>
              )}
              <SayiAlani
                etiket="Tepki eşiği"
                aciklama="Bir soruya 'tepki var' demek için skorun gürültüden kaç kat (z) büyük olması gerektiği. Büyüdükçe sistem daha temkinli olur."
                deger={ayarlar.analiz.tepki_esigi}
                min={1}
                max={4}
                adim={0.1}
                birim="z"
                degistir={(v) => setAyarlar({ ...ayarlar, analiz: { ...ayarlar.analiz, tepki_esigi: v } })}
              />
              <p className="text-[11px] text-gray-400">
                Eski oturumlar kendiliğinden değişmez; Oturum Özeti'nde yeniden analiz edilince yeni ayarlar kullanılır.
              </p>
            </div>
          ) : (
            <p className="text-xs text-gray-400">Yükleniyor…</p>
          )}
        </section>

        {/* Veri ve hesap */}
        <div className="space-y-5">
          <section className={KART}>
            <Baslik ikon={<Download size={18} />} baslik="Verileri dışa aktar" aciklama="Bütün katılımcılar, oturumlar, sorular ve sonuçlar tek bir JSON dosyasında." />
            <a
              href={tokenli(DISA_AKTAR_URL)}
              className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-brand-navy px-4 py-2.5 text-xs font-bold text-white transition hover:opacity-90"
            >
              <Download size={14} /> JSON indir
            </a>
            <p className="mt-2 text-[11px] text-gray-400">Kişisel veri içerir; paylaşmadan önce dikkat edin. Git'e eklemeyin.</p>
          </section>

          <section className={KART}>
            <Baslik ikon={<KeyRound size={18} />} baslik="Giriş şifresi" aciklama={`Kullanıcı: ${kullanici}`} />
            <form onSubmit={sifreyiDegistir} className="space-y-2.5">
              <input type="password" autoComplete="current-password" placeholder="Mevcut şifre" value={sifre.mevcut} onChange={(e) => setSifre({ ...sifre, mevcut: e.target.value })} className={GIRDI} />
              <input type="password" autoComplete="new-password" placeholder="Yeni şifre (en az 4 karakter)" value={sifre.yeni} onChange={(e) => setSifre({ ...sifre, yeni: e.target.value })} className={GIRDI} />
              <input type="password" autoComplete="new-password" placeholder="Yeni şifre (tekrar)" value={sifre.tekrar} onChange={(e) => setSifre({ ...sifre, tekrar: e.target.value })} className={GIRDI} />
              <button
                type="submit"
                disabled={!sifre.mevcut || sifre.yeni.length < 4 || !sifre.tekrar}
                className="cursor-pointer rounded-xl bg-brand-orange px-4 py-2.5 text-xs font-bold text-white transition hover:bg-orange-500 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Şifreyi değiştir
              </button>
              {sifreMesaji && (
                <p className={`text-[11px] font-semibold ${sifreMesaji.tur === 'iyi' ? 'text-emerald-700' : 'text-rose-600'}`}>{sifreMesaji.metin}</p>
              )}
              <p className="text-[11px] text-gray-400">Şifre yalnızca bu bilgisayarda değişir.</p>
            </form>
          </section>
        </div>
      </div>

      {/* Hazır sorular */}
      <section>
        <div className="mb-3 flex items-center gap-2">
          <SlidersHorizontal size={16} className="text-brand-orange" />
          <h2 className="text-lg font-bold text-brand-navy">Hazır sorular</h2>
          <span className="text-xs text-gray-500">Yeni Oturum'da ve Katılımcılar'daki "Ölç" ile bu sorular gelir. Yalnız soru-cevap oturumu için; kart testini etkilemez.</span>
        </div>
        {ayarlar ? (
          <div className="grid grid-cols-1 items-start gap-5">
            <SoruGrubu baslik="Nötr" aciklama="Cevabı belli, stres yaratmayan sorular." rozet="bg-gray-100 text-gray-600"
              sorular={ayarlar.sorular.notr} degistir={(l) => setAyarlar({ ...ayarlar, sorular: { ...ayarlar.sorular, notr: l } })} />
            <SoruGrubu baslik="Kontrol" aciklama="Herkesi biraz geren genel sorular." rozet="bg-sky-100 text-sky-700"
              sorular={ayarlar.sorular.kontrol} degistir={(l) => setAyarlar({ ...ayarlar, sorular: { ...ayarlar.sorular, kontrol: l } })} />
            <SoruGrubu baslik="Asıl" aciklama="Test edilen sorular." rozet="bg-orange-100 text-brand-orange"
              sorular={ayarlar.sorular.asil} degistir={(l) => setAyarlar({ ...ayarlar, sorular: { ...ayarlar.sorular, asil: l } })} />
          </div>
        ) : (
          <p className="text-xs text-gray-400">Yükleniyor…</p>
        )}
        {degisti && (
          <p className="mt-3 text-xs font-semibold text-amber-700">Kaydedilmemiş değişiklikler var. Sayfanın üstündeki Kaydet'e basın.</p>
        )}
      </section>
    </div>
  );
};

export default SettingsPage;
