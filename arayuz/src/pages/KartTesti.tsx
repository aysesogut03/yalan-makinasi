import React, { useCallback, useEffect, useMemo, useState } from 'react';
import qrcode from 'qrcode-generator';
import {
  Activity, AlertTriangle, Camera, CheckCircle2, Copy, Cpu, UserPlus, Droplets, Flag, HeartPulse, History, Play, RefreshCw, Smartphone, Spade, Square,
} from 'lucide-react';
import { SensorCard } from '../components/SensorCard';
import { KartTestiGrafigi, KartPencereleri } from '../components/KartTestiGrafik';
import { KartTestiSonucu } from '../components/KartTestiSonucu';
import {
  EtkinKartTesti, hataMetni, KartAyarlari, KartOlayi, KartSinyali, KartTestiSonucu as Sonuc, KayitliKartTesti,
  kartTestiService, useKartTestiStream,
} from '../services/kartTesti';
import type { BaglantiDurumu } from '../services/websocket';
import type { Hazirlik } from '../services/hazirlik';
import { useGoruntuStream } from '../services/goruntu';
import { KameraKarti } from './VisionPage';

// Kart testi (veri_hatti/kart_testi_kararlari.txt, 6. bölüm): hazırlık, test sırasında ilerleme ve
// "bozuldu" düğmesi, tüm test ve kart pencereleri grafikleri, bitiş ve sonuç. Akış backend'de yürür;
// kişinin telefonu yalnızca yönerge, "+", kart ve mola yazısı gösterir, sonucu asla göstermez.
// ESP32 veri işlemez: kesilmeler (veri, elektrot, nabız) backend'de ham akıştan bulunur, burada gösterilir.

const BITMIS = ['bitti', 'iptal', 'hata'];
const DURUM_ETIKET: Record<string, string> = {
  telefon_bekleniyor: 'Telefon bekleniyor',
  hazir: 'Başlamaya hazır',
  kalibrasyon: 'Kalibrasyon',
  suruyor: 'Test sürüyor',
  bitis: 'Test bitti',
  degerlendiriliyor: 'Değerlendiriliyor',
};
const ASAMA_ETIKET: Record<string, string> = {
  hazirlik: 'Hazırlık ("+" ekranda)',
  bekleme: 'Kart arası ("+" ekranda)',
  tampon: 'Tampon kart ekranda (sayılmaz)',
  kart: 'Kart ekranda',
  son_kart: 'Son kartın tepkisi bekleniyor',
  mola: 'Mola',
  sakinlesme: 'Telefon döndü, kişi sakinleşiyor',
  telefon_bekleniyor: 'Telefon yeniden bağlanıyor',
};
const AYAR_ALANLARI: { alan: keyof KartAyarlari; ad: string; birim: string; min: number; max: number; adim: number }[] = [
  { alan: 'tur_sayisi', ad: 'Tur', birim: 'tur', min: 1, max: 10, adim: 1 },
  { alan: 'aralik_sn', ad: 'Kartlar arası', birim: 'sn', min: 10, max: 60, adim: 1 },
  { alan: 'kart_suresi_sn', ad: 'Kart süresi', birim: 'sn', min: 1, max: 10, adim: 0.5 },
  { alan: 'mola_sn', ad: 'Mola', birim: 'sn', min: 0, max: 300, adim: 5 },
  { alan: 'kalibrasyon_sn', ad: 'Kalibrasyon', birim: 'sn', min: 30, max: 300, adim: 5 },
];
const GECMIS_UZUNLUK = 60;

const giris = 'w-full rounded-xl border border-gray-200 bg-white px-4 py-3 text-sm text-brand-navy outline-none transition focus:border-brand-orange focus:ring-4 focus:ring-brand-orange/10';
const birincil = 'flex items-center justify-center gap-2 rounded-xl bg-brand-orange px-5 py-2.5 text-xs font-bold text-white shadow-glow transition hover:bg-orange-500 disabled:cursor-not-allowed disabled:opacity-50 disabled:shadow-none cursor-pointer';
const ikincil = 'flex items-center gap-1.5 rounded-xl border border-gray-200 bg-white px-3 py-2 text-xs font-bold text-brand-navy hover:bg-gray-50 disabled:opacity-50 cursor-pointer';
// Telefon adresinin QR kodu (kişi adresi yazmadan kamerayla açar); bu bilgisayarda üretilir, dışarı gitmez
const qrAdresi = (metin: string) => {
  const qr = qrcode(0, 'M');
  qr.addData(metin);
  qr.make();
  return qr.createDataURL(5, 2);
};
// Kayıtlı testlerdeki en büyük K numarasının bir fazlası (K1, K2… → sıradaki kişi)
const sonrakiKisiKodu = (testler: KayitliKartTesti[]) =>
  `K${Math.max(0, ...testler.map((t) => Number(/^K(\d+)$/i.exec(t.kisi_kodu)?.[1] ?? 0))) + 1}`;
const tarih = (sn: number) => new Date(sn * 1000).toLocaleString('tr-TR', { dateStyle: 'short', timeStyle: 'short' });

// --- Bağlantı ve kesilme rozetleri: veri, elektrot, nabız, telefon ---
const Rozet: React.FC<{ iyi: boolean; children: React.ReactNode }> = ({ iyi, children }) => (
  <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-bold ${iyi ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'}`}>
    <span className={`h-1.5 w-1.5 rounded-full ${iyi ? 'bg-emerald-500' : 'bg-rose-500'}`} />
    {children}
  </span>
);

// --- Hazır mı? Test açılmadan önce: ESP, nabız, GSR, kamera (backend/hazirlik.py, 2 sn'de bir) ---
const HazirlikOgesi: React.FC<{ iyi: boolean | null; ikon: React.ReactNode; ad: string; deger: string; ayrinti: string }> = (
  { iyi, ikon, ad, deger, ayrinti },
) => (
  <div className="rounded-xl border border-gray-100 bg-gray-50/60 px-4 py-3">
    <div className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-wider text-gray-400">
      <span className={`h-1.5 w-1.5 rounded-full ${iyi === null ? 'bg-gray-300' : iyi ? 'bg-emerald-500' : 'bg-rose-500'}`} />
      {ikon} {ad}
    </div>
    <div className="mt-1 text-lg font-black tabular-nums text-brand-navy">{deger}</div>
    <div className="text-[11px] text-gray-500">{ayrinti}</div>
  </div>
);

const HazirMi: React.FC<{ h: Hazirlik | null }> = ({ h }) => {
  const n = h?.nabiz, g = h?.gsr;
  return (
    <section className="rounded-2xl border border-gray-100 bg-white p-6 shadow-card">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-black text-brand-navy">Hazır mı?</h3>
        {h && (h.hazir ? (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-[11px] font-bold text-emerald-700">
            <CheckCircle2 size={13} /> Teste hazır
          </span>
        ) : (
          <span className="rounded-full bg-amber-50 px-3 py-1 text-[11px] font-bold text-amber-700">Düzeltilmesi gereken var</span>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <HazirlikOgesi
          iyi={h ? h.esp.veri : false} ikon={<Cpu size={12} />} ad="ESP"
          deger={!h ? 'Bağlı değil' : h.esp.veri ? 'Veri geliyor' : h.esp.okuyucu ? 'Veri gelmiyor' : 'Bağlı değil'}
          ayrinti={!h ? 'Backend yanıt vermiyor' : h.esp.okuyucu ? 'Veri hattı açık' : 'Veri hattı kapalı (baslat.py)'}
        />
        <HazirlikOgesi
          iyi={n ? n.klips && n.kacan_30sn <= 2 : h?.esp.veri ? false : null} ikon={<HeartPulse size={12} />} ad="Nabız"
          deger={n?.bpm != null ? `${n.bpm} BPM` : n ? (n.klips ? 'Hesaplanıyor' : 'Klips takılı değil') : '--'}
          ayrinti={n ? `Son 30 sn: ${n.atim_30sn} atım, ${n.kacan_30sn} kaçan` : 'Veri yok'}
        />
        <HazirlikOgesi
          iyi={g ? g.elektrot && g.oturdu !== false : h?.esp.veri ? false : null} ikon={<Droplets size={12} />} ad="GSR"
          deger={g ? (g.elektrot ? `${g.mv} mV` : 'Elektrot takılı değil') : '--'}
          ayrinti={!g ? 'Veri yok' : !g.elektrot ? `${g.mv} mV (açık devre)` : g.oturdu == null ? 'Oturuyor mu bakılıyor'
            : g.oturdu ? 'Oturdu' : `Hâlâ kayıyor (${g.egim_mv_sn! > 0 ? '+' : ''}${g.egim_mv_sn} mV/sn)`}
        />
        <HazirlikOgesi
          iyi={h?.kamera.bagli ? h.kamera.yuz_var : null} ikon={<Camera size={12} />} ad="Kamera"
          deger={!h?.kamera.bagli ? 'Bağlı değil' : h.kamera.yuz_var ? 'Yüz görünüyor' : 'Yüz görünmüyor'}
          ayrinti="Test için şart değil"
        />
      </div>
      {h && !h.hazir && (
        <ul className="mt-4 list-disc space-y-0.5 rounded-xl border border-amber-200 bg-amber-50 py-3 pl-8 pr-4 text-xs text-amber-800">
          {h.eksikler.map((e) => <li key={e}>{e}</li>)}
        </ul>
      )}
    </section>
  );
};

const BaglantiDurumu: React.FC<{ test: EtkinKartTesti }> = ({ test }) => {
  const s = test.sinyal ?? {};
  const veri = test.veri_var && s.gsr != null;
  return (
    <div className="flex flex-wrap gap-2">
      <Rozet iyi={test.telefon_bagli}>Telefon {test.telefon_bagli ? 'bağlı' : 'bağlı değil'}</Rozet>
      <Rozet iyi={veri}>ESP verisi {veri ? 'geliyor' : 'kesildi'}</Rozet>
      {veri && <Rozet iyi={s.elektrot !== false}>GSR elektrotları {s.elektrot === false ? 'parmakta değil' : 'takılı'}</Rozet>}
      {veri && (
        <Rozet iyi={!s.nabiz_kesik}>
          {s.nabiz_kesik
            ? `Nabız kesildi${s.atimsiz_sn != null ? ` (${Math.round(s.atimsiz_sn)} sn atım yok)` : ''}: kulak klipsi yerinde mi?`
            : 'Nabız alınıyor'}
        </Rozet>
      )}
      {test.goruntu && (test.durum === 'bitis' || test.goruntu.kaydedilen > 0 && !test.goruntu.kaydediliyor ? (
        <Rozet iyi={test.goruntu.kaydedilen > 0}>
          {test.goruntu.kaydedilen > 0 ? `Kamera kaydı bitti (${test.goruntu.kaydedilen} satır)` : 'Kamera kaydı yok'}
        </Rozet>
      ) : (
        <Rozet iyi={test.goruntu.bagli && test.goruntu.yuz_var}>
          {!test.goruntu.bagli ? 'Kamera bağlı değil (görüntü kaydedilmiyor)'
            : test.goruntu.kaynak === 'tarayici' && !test.goruntu.telefon_kamerasi_bagli
              ? 'Telefon kamerası bekleniyor (adres ve QR kodu Görüntü İşleme sayfasında)'
            : !test.goruntu.yuz_var ? 'Kamera: yüz görünmüyor'
              : test.goruntu.kaydediliyor ? 'Kamera kaydediyor: yüz görünüyor' : 'Kamera hazır: yüz görünüyor (kayıt test başlayınca)'}
        </Rozet>
      ))}
    </div>
  );
};

// --- Hazırlık: kişi kodu ve ayarlar ---
const HazirlikFormu: React.FC<{ onAcildi: (t: EtkinKartTesti) => void; sonrakiKod: string }> = ({ onAcildi, sonrakiKod }) => {
  const [varsayilan, setVarsayilan] = useState<KartAyarlari | null>(null);
  const [ayar, setAyar] = useState<KartAyarlari | null>(null);
  const [kartMetni, setKartMetni] = useState('');
  const [kisiKodu, setKisiKodu] = useState('');
  const [hata, setHata] = useState('');
  const [bekliyor, setBekliyor] = useState(false);

  useEffect(() => {
    kartTestiService.varsayilan()
      .then((v) => { setVarsayilan(v); setAyar(v); setKartMetni(v.kartlar.join(', ')); })
      .catch(() => setHata('Kart testi ayarları alınamadı. Backend sunucusu açık mı?'));
  }, []);

  const ac = async () => {
    if (!ayar || !varsayilan) return;
    setHata('');
    setBekliyor(true);
    const kartlar = kartMetni.split(',').map((k) => k.trim().toLocaleLowerCase('tr')).filter(Boolean);
    const degisiklik: Partial<KartAyarlari> = {};
    AYAR_ALANLARI.forEach(({ alan }) => {
      if (ayar[alan] !== varsayilan[alan]) (degisiklik as any)[alan] = ayar[alan];
    });
    if (kartlar.join(',') !== varsayilan.kartlar.join(',')) degisiklik.kartlar = kartlar;
    try {
      onAcildi(await kartTestiService.ac(kisiKodu.trim(), degisiklik));
    } catch (err) {
      setHata(hataMetni(err, 'Test açılamadı.'));
    } finally {
      setBekliyor(false);
    }
  };

  return (
    <section className="rounded-2xl border border-gray-100 bg-white p-6 shadow-card">
      <h3 className="mb-1 text-lg font-bold text-brand-navy">Yeni kart testi</h3>
      <p className="mb-4 text-xs text-gray-500">
        Kişi beş karttan birini aklında tutar; kartlar telefonda tek tek gösterilir, kişi hepsine sessizce "hayır" der.
        Ayarlar kararlaştırılan değerlerle dolu gelir; yalnızca gerekirse değiştirin.
      </p>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-[200px_minmax(0,1fr)]">
        <label className="block">
          <span className="mb-1.5 block text-[11px] font-semibold text-gray-500">Kişi kodu (isim yazılmaz)</span>
          <input value={kisiKodu} onChange={(e) => setKisiKodu(e.target.value.toUpperCase())} placeholder={sonrakiKod} className={giris} />
          <button type="button" onClick={() => setKisiKodu(sonrakiKod)} className={`${ikincil} mt-2`}>
            <UserPlus size={13} /> Yeni kişi ({sonrakiKod})
          </button>
        </label>
        <label className="block">
          <span className="mb-1.5 block text-[11px] font-semibold text-gray-500">Kartlar (virgülle, 5 kart)</span>
          <input value={kartMetni} onChange={(e) => setKartMetni(e.target.value)} className={giris} />
        </label>
      </div>
      {ayar && (
        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-5">
          {AYAR_ALANLARI.map(({ alan, ad, birim, min, max, adim }) => (
            <label key={alan} className="block">
              <span className="mb-1.5 block text-[11px] font-semibold text-gray-500">{ad} ({birim})</span>
              <input
                type="number" min={min} max={max} step={adim} value={ayar[alan] as number}
                onChange={(e) => setAyar({ ...ayar, [alan]: Number(e.target.value) })}
                className={`${giris} tabular-nums ${varsayilan && ayar[alan] !== varsayilan[alan] ? 'border-amber-300 bg-amber-50' : ''}`}
              />
            </label>
          ))}
        </div>
      )}
      {hata && <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700">{hata}</div>}
      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button onClick={() => void ac()} disabled={bekliyor || !ayar || !kisiKodu.trim()} className={birincil}>
          <Spade size={14} /> Testi aç
        </button>
        <span className="text-[11px] text-gray-400">Açılınca telefon adresi çıkar; veri hattı (python baslat.py) açık olmalı.</span>
      </div>
    </section>
  );
};

// --- Etkin test: telefon, ilerleme, bozuldu ---
const EtkinTest: React.FC<{ test: EtkinKartTesti; onTest: (t: EtkinKartTesti) => void }> = ({ test, onTest }) => {
  const [hata, setHata] = useState('');
  const [bilgi, setBilgi] = useState('');
  const [bekliyor, setBekliyor] = useState(false);
  const [bozulanlar, setBozulanlar] = useState<number[]>([]);

  const yap = async (is: () => Promise<EtkinKartTesti | void>, yedek: string) => {
    setHata('');
    setBekliyor(true);
    try {
      const t = await is();
      if (t) onTest(t);
    } catch (err) {
      setHata(hataMetni(err, yedek));
    } finally {
      setBekliyor(false);
    }
  };
  const bozuldu = () => yap(async () => {
    const { sira } = await kartTestiService.bozuldu();
    setBilgi(sira ? `${sira}. kart bozuldu olarak işaretlendi; tahmine girmeyecek.` : 'İşaretlenecek kart yok (son karttan bu yana kartlar arası süre geçti).');
  }, 'İşaretlenemedi.');
  const durdur = () => {
    if (window.confirm('Test durdurulsun mu? Bu test sonuçlanmaz.')) void yap(kartTestiService.durdur, 'Durdurulamadı.');
  };

  const sayilanlar = test.gosterimler.filter((g) => g.sira > 0);
  const turdaki = sayilanlar.filter((g) => g.tur === test.tur).length;
  const son = test.gosterimler[test.gosterimler.length - 1];
  const kartSayisi = test.ayar.kartlar.length;
  const toplam = test.tur_sayisi * kartSayisi;
  const telefonAsamasi = ['telefon_bekleniyor', 'hazir'].includes(test.durum);
  const lanAdresi = test.telefon_adresleri.find((a) => !a.includes('localhost')) ?? test.telefon_adresleri[0];
  const qr = useMemo(() => (lanAdresi ? qrAdresi(lanAdresi) : ''), [lanAdresi]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-4 rounded-2xl border border-gray-100 bg-white px-5 py-4 shadow-card">
        <div className="flex h-11 w-11 items-center justify-center rounded-full bg-brand-navy text-white">
          <Spade size={20} />
        </div>
        <div className="min-w-0">
          <div className="text-[11px] font-bold uppercase tracking-wider text-gray-400">Kişi kodu</div>
          <div className="truncate text-xl font-black text-brand-navy">{test.kisi_kodu}</div>
        </div>
        <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-gray-500">
          <span><strong className="text-brand-navy">{test.tur_sayisi}</strong> tur</span>
          <span><strong className="text-brand-navy">{test.ayar.aralik_sn}</strong> sn aralık</span>
          <span className="capitalize">{test.ayar.kartlar.join(', ')}</span>
        </div>
        <span className="ml-auto rounded-full bg-orange-50 px-3 py-1 text-[11px] font-bold text-brand-orange">
          {DURUM_ETIKET[test.durum] ?? test.durum}
        </span>
      </div>

      <BaglantiDurumu test={test} />

      {test.uyarilar.length > 0 && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-800">
          <div className="mb-1 flex items-center gap-1.5 font-bold"><AlertTriangle size={14} /> Uyarılar</div>
          <ul className="list-disc space-y-0.5 pl-5">{test.uyarilar.map((u, i) => <li key={i}>{u}</li>)}</ul>
        </div>
      )}
      {hata && <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700">{hata}</div>}

      {telefonAsamasi && (
        <section className="rounded-2xl border border-gray-100 bg-white p-6 shadow-card">
          <div className="flex items-center gap-2">
            <Smartphone size={16} className="text-brand-orange" />
            <h3 className="text-base font-bold text-brand-navy">Kişinin telefonu</h3>
          </div>
          <p className="mt-1 text-xs text-gray-500">
            Telefon bilgisayarla aynı ağda olsun (okul Wi-Fi'ı engellerse telefonun hotspot'u). Adresi telefonda açıp
            Başla'ya dokunun. Rahatsız Etmeyin açık, otomatik kilit kapalı olsun. Telefonda sonuç asla görünmez.
            {lanAdresi?.startsWith('https') && (
              <> İlk açılışta "bağlantı gizli değil" uyarısı çıkar: Gelişmiş › Devam et. Görüntü işleme telefon
              kamerasıyla açıksa Başla'da kamera izni sorulur; görüntü kişiye gösterilmez, izin verilmese de test sürer.</>
            )}
          </p>
          {lanAdresi && (
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <img src={qr} alt="Telefon adresinin QR kodu" className="h-36 w-36 rounded-xl ring-1 ring-gray-200" />
              <code className="rounded-xl bg-gray-50 px-4 py-3 text-lg font-black tracking-tight text-brand-navy ring-1 ring-gray-200">{lanAdresi}</code>
              <button onClick={() => void navigator.clipboard?.writeText(lanAdresi)} className={ikincil}><Copy size={13} /> Kopyala</button>
            </div>
          )}
          <div className="mt-5 flex flex-wrap items-center gap-3">
            <button onClick={() => void yap(kartTestiService.baslat, 'Başlatılamadı.')} disabled={bekliyor || test.durum !== 'hazir'} className={birincil}>
              <Play size={14} /> Testi başlat
            </button>
            <span className="text-[11px] text-gray-400">
              {test.durum === 'hazir'
                ? `Başlayınca önce ${test.ayar.kalibrasyon_sn} sn kalibrasyon: kişi sakin otursun.`
                : 'Telefon bağlanınca başlatılabilir.'}
            </span>
          </div>
        </section>
      )}

      {['kalibrasyon', 'suruyor'].includes(test.durum) && (
        <section className="rounded-2xl border border-gray-100 bg-white p-6 shadow-card">
          <div className="flex flex-wrap items-end gap-6">
            <div>
              <div className="text-[11px] font-bold uppercase tracking-wider text-gray-400">Aşama</div>
              <div className="text-xl font-black text-brand-navy">
                {test.durum === 'kalibrasyon' ? 'Kalibrasyon: kişi sakin otursun' : ASAMA_ETIKET[test.asama ?? ''] ?? test.asama}
              </div>
              {test.durum === 'suruyor' && ['kart', 'tampon'].includes(test.asama ?? '') && son && (
                <div className="text-xs capitalize text-gray-500">Ekranda: {son.kart}</div>
              )}
            </div>
            {test.durum === 'suruyor' && (
              <div>
                <div className="text-[11px] font-bold uppercase tracking-wider text-gray-400">İlerleme</div>
                <div className="text-xl font-black tabular-nums text-brand-navy">Tur {test.tur}/{test.tur_sayisi} · {turdaki}/{kartSayisi}</div>
              </div>
            )}
            <div>
              <div className="text-[11px] font-bold uppercase tracking-wider text-gray-400">Kalan</div>
              <div className="text-xl font-black tabular-nums text-brand-navy">{test.kalan_sn != null ? `${test.kalan_sn} sn` : '--'}</div>
            </div>
            <div className="ml-auto flex gap-2">
              {test.durum === 'suruyor' && (
                <button onClick={() => void bozuldu()} disabled={bekliyor} className={birincil}>
                  <Flag size={14} /> Bu kart bozuldu
                </button>
              )}
              <button onClick={durdur} disabled={bekliyor} className={ikincil}><Square size={13} /> Durdur</button>
            </div>
          </div>
          {test.durum === 'suruyor' && (
            <div className="mt-4 h-2 overflow-hidden rounded-full bg-gray-100">
              <div className="h-full rounded-full bg-brand-orange transition-all" style={{ width: `${Math.round((sayilanlar.length / toplam) * 100)}%` }} />
            </div>
          )}
          {bilgi && <div className="mt-3 text-xs font-medium text-emerald-700">{bilgi}</div>}
          <p className="mt-3 text-[11px] text-gray-400">
            "Bu kart bozuldu": ani ses, öksürük, kıpırdama olduysa basın; son gösterilen kart tahmine girmez.
          </p>
        </section>
      )}

      {test.durum === 'bitis' && (
        <section className="rounded-2xl border border-gray-100 bg-white p-6 shadow-card">
          <h3 className="text-base font-bold text-brand-navy">Test bitti: sonuçtan önce bir soru</h3>
          <p className="mt-1 text-xs text-gray-500">Kişi kartını henüz söylemesin: önce tahmin gösterilir, gerçek kart sonra sonuç ekranında seçilir.</p>
          <div className="mt-4">
            <div className="mb-2 text-xs font-bold text-brand-navy">Bozulan kart var mı? (ani ses, öksürük, kıpırdama)</div>
            <div className="flex flex-wrap gap-2">
              {sayilanlar.map((g) => {
                const onceden = !!g.iptal;
                const secili = onceden || bozulanlar.includes(g.sira);
                return (
                  <button
                    key={g.sira} type="button" disabled={onceden}
                    title={onceden ? 'Test sırasında işaretlendi ya da gösterilemedi' : undefined}
                    onClick={() => setBozulanlar((b) => (b.includes(g.sira) ? b.filter((s) => s !== g.sira) : [...b, g.sira]))}
                    className={`rounded-lg px-3 py-1.5 text-xs font-bold capitalize transition cursor-pointer disabled:cursor-default ${secili ? 'bg-brand-navy text-white disabled:opacity-60' : 'bg-white text-gray-600 ring-1 ring-gray-200 hover:bg-gray-50'}`}
                  >
                    {g.sira}. {g.kart}
                  </button>
                );
              })}
            </div>
          </div>
          <button
            onClick={() => void yap(() => kartTestiService.bitir(bozulanlar, null), 'Değerlendirilemedi.')}
            disabled={bekliyor} className={`${birincil} mt-5`}
          >
            <Activity size={14} /> Sonucu göster
          </button>
        </section>
      )}

      {test.durum === 'degerlendiriliyor' && (
        <div className="py-6 text-center text-xs text-gray-400">Test değerlendiriliyor…</div>
      )}
    </div>
  );
};

// --- Grafik kartları (tüm test + kart pencereleri) ---
// Testin geneli (test açılmadan önceki pay hariç): ortalama nabız ve aralığı, GSR aralığı
const TestOzeti: React.FC<{ sinyal: KartSinyali }> = ({ sinyal }) => {
  const nb = sinyal.nabiz.filter((p) => p[0] >= 0).map((p) => p[1]);
  const gs = sinyal.gsr.filter((p) => p[0] >= 0).map((p) => p[1]);
  if (!nb.length && !gs.length) return null;
  const ort = (v: number[]) => v.reduce((a, b) => a + b, 0) / v.length;
  const enk = (v: number[]) => v.reduce((a, b) => Math.min(a, b), Infinity);
  const enb = (v: number[]) => v.reduce((a, b) => Math.max(a, b), -Infinity);
  return (
    <div className="mb-3 flex flex-wrap gap-x-6 gap-y-1 text-xs text-gray-600">
      {nb.length > 0 && <span>Ortalama nabız <b className="text-brand-navy">{ort(nb).toFixed(0)} BPM</b> ({enk(nb).toFixed(0)}–{enb(nb).toFixed(0)})</span>}
      {gs.length > 0 && <span>GSR ortalama <b className="text-brand-navy">{ort(gs).toFixed(0)} mV</b> ({enk(gs).toFixed(0)}–{enb(gs).toFixed(0)}, düşük = terli)</span>}
    </div>
  );
};

// Operatör için canlı kamera (yüz ağı çizili). Yalnız bu ekranda; kişinin telefonunda gösterilmez, kaydedilmez.
const KameraOnizleme: React.FC = () => {
  const { durum, son } = useGoruntuStream(true);
  return (
    <div className="rounded-3xl border border-gray-100 bg-white p-4 shadow-card">
      <div className="mb-2 flex items-center gap-2 text-xs font-bold text-brand-navy">
        <Camera size={14} className="text-brand-orange" /> Kamera (yalnız operatör görür)
      </div>
      <div className="mx-auto max-w-sm">
        <KameraKarti son={son} videoUrl={durum?.video_url} kayitOturumId={null} telefon={durum?.kaynak === 'tarayici'} />
      </div>
    </div>
  );
};

export const Grafikler: React.FC<{ sinyal: KartSinyali | null; olaylar: KartOlayi[]; kartlar: string[]; tahmin?: string | null; bitti: boolean }> = ({ sinyal, olaylar, kartlar, tahmin, bitti }) => (
  <>
    <div className="rounded-3xl border border-gray-100 bg-white p-6 shadow-card">
      <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1">
        <Activity size={16} className="text-brand-orange" />
        <h3 className="text-base font-bold text-brand-navy">Tüm test</h3>
        <span className="flex items-center gap-1 text-[11px] text-gray-500"><span className="h-0.5 w-4 bg-[#4F8CFF]" /> GSR (mV, düşüş = terleme)</span>
        <span className="flex items-center gap-1 text-[11px] text-gray-500"><span className="h-0.5 w-4 bg-[#FB7C45]" /> Nabız (BPM)</span>
        <span className="text-[11px] text-gray-400">Kesikli: kart anı (T = tampon, gri = sayılmaz) · kırmızı: kesilme · alt bant: görüntü olayları (gri = yüz yok)</span>
      </div>
      {sinyal && <TestOzeti sinyal={sinyal} />}
      {sinyal ? <KartTestiGrafigi sinyal={sinyal} olaylar={olaylar} /> : (
        <p className="text-xs text-gray-400">Ölçüm dosyaları bu bilgisayarda olmadığı için grafik gösterilemiyor.</p>
      )}
    </div>
    {sinyal && (
      <div className="rounded-3xl border border-gray-100 bg-white p-6 shadow-card">
        <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1">
          <Spade size={16} className="text-brand-orange" />
          <h3 className="text-base font-bold text-brand-navy">Kart pencereleri</h3>
          <span className="text-[11px] text-gray-400">
            Kart anının 8 sn öncesinden 9 sn sonrasına · gölge: tahminde kullanılan pencereler (önce gri, sonra renkli)
          </span>
        </div>
        <KartPencereleri sinyal={sinyal} kartlar={kartlar} tahmin={tahmin} bitti={bitti} />
      </div>
    )}
  </>
);

export const KartTesti: React.FC<{ onDurum?: (durum: BaglantiDurumu) => void; hazirlik?: Hazirlik | null; acilacakId?: string | null }> = ({ onDurum, hazirlik = null, acilacakId = null }) => {
  const { test, bagli, setTest } = useKartTestiStream();
  const [gecmis, setGecmis] = useState<KayitliKartTesti[]>([]);
  const [seciliId, setSeciliId] = useState<string | null>(acilacakId);   // Oturum Geçmişi'nden gelinirse o test açılır
  const [secili, setSecili] = useState<KayitliKartTesti | null>(null);
  const [sonuc, setSonuc] = useState<Sonuc | null>(null);
  const [sinyal, setSinyal] = useState<KartSinyali | null>(null);
  const [canliSinyal, setCanliSinyal] = useState<KartSinyali | null>(null);
  const [gsrGecmis, setGsrGecmis] = useState<number[]>([]);
  const [nabizGecmis, setNabizGecmis] = useState<number[]>([]);
  const [hata, setHata] = useState('');
  const [bekliyor, setBekliyor] = useState(false);

  const etkin = test && !BITMIS.includes(test.durum) ? test : null;
  const sonDurum = test?.durum;

  // Üst çubuktaki rozet (Canlı Ölçüm'deki anlamıyla): test sürerken veri geliyor mu
  const rozet: BaglantiDurumu = !etkin ? 'kapali' : etkin.veri_var && etkin.sinyal?.gsr != null ? 'bagli' : 'baglaniyor';
  useEffect(() => {
    onDurum?.(rozet);
  }, [rozet, onDurum]);
  useEffect(() => () => onDurum?.('kapali'), [onDurum]);

  const listeyiYukle = useCallback(() => {
    kartTestiService.liste().then(setGecmis).catch(() => setHata('Kart testleri alınamadı. Backend sunucusu açık mı?'));
  }, []);
  useEffect(listeyiYukle, [listeyiYukle]);

  // Test bitince sonucu otomatik aç
  useEffect(() => {
    if (sonDurum === 'bitti' && test) {
      setSeciliId(test.kayit_id);
      listeyiYukle();
    } else if (sonDurum && BITMIS.includes(sonDurum)) {
      listeyiYukle();
    }
  }, [sonDurum, test?.kayit_id, listeyiYukle]);

  // Seçili (biten ya da geçmiş) testin ayrıntısı ve grafiği
  const yukle = useCallback(async (id: string) => {
    setBekliyor(true);
    setHata('');
    try {
      const d = await kartTestiService.getir(id);
      setSecili(d);
      setSonuc(d.sonuc ?? null);
      const s = await kartTestiService.sinyal(id).catch(() => null);
      setSinyal(s);
      // Ölçüm dosyaları bu bilgisayardaysa sonuç yeniden değerlendirilir (veritabanında yalnız GSR /
      // yalnız nabız sıralamasının tamamı yok); değilse veritabanındaki son sonuç gösterilir.
      if (s && d.durum === 'bitti') setSonuc(await kartTestiService.degerlendir(id, d.gizli_kart).catch(() => d.sonuc ?? null));
    } catch {
      setHata('Test bilgisi alınamadı.');
    } finally {
      setBekliyor(false);
    }
  }, []);
  useEffect(() => {
    if (seciliId) void yukle(seciliId);
  }, [seciliId, yukle]);

  // Test sürerken canlı sinyal kartları (saniyede bir) ve grafikler (5 sn'de bir)
  useEffect(() => {
    const s = etkin?.sinyal;
    if (!s) return;
    if (s.gsr != null) setGsrGecmis((g) => [...g.slice(-(GECMIS_UZUNLUK - 1)), s.gsr as number]);
    if (s.heartRate != null && !s.nabiz_kesik) setNabizGecmis((g) => [...g.slice(-(GECMIS_UZUNLUK - 1)), s.heartRate as number]);
  }, [etkin?.sinyal]);
  const grafikDurumu = etkin && ['kalibrasyon', 'suruyor', 'bitis'].includes(etkin.durum) ? etkin.kayit_id : null;
  useEffect(() => {
    if (!grafikDurumu) {
      setCanliSinyal(null);
      return;
    }
    const al = () => kartTestiService.sinyal(grafikDurumu).then(setCanliSinyal).catch(() => undefined);
    void al();
    const zamanlayici = setInterval(al, 5000);
    return () => clearInterval(zamanlayici);
  }, [grafikDurumu]);

  const gizliDegisti = async (kart: string | null) => {
    if (!seciliId) return;
    setBekliyor(true);
    setHata('');
    try {
      setSonuc(await kartTestiService.degerlendir(seciliId, kart));
      setSecili((s) => (s ? { ...s, gizli_kart: kart } : s));
      listeyiYukle();
    } catch (err) {
      setHata(hataMetni(err, 'Yeniden değerlendirilemedi.'));
    } finally {
      setBekliyor(false);
    }
  };

  const s = etkin?.sinyal ?? {};
  const seciliEtkin = secili && test?.kayit_id === secili.kayit_id && test.durum === 'bitti';

  return (
    <div className="max-w-6xl animate-fadeUp space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <span className="mb-1 block text-xs font-bold uppercase tracking-[0.18em] text-brand-orange">
            ARAŞTIRMA ARAYÜZÜ / 07
          </span>
          <h1 className="text-3xl font-black tracking-tight text-brand-navy">Kart Testi</h1>
        </div>
        {!etkin && (
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={seciliId ?? ''}
              onChange={(e) => setSeciliId(e.target.value || null)}
              className="rounded-xl border border-gray-200 bg-white px-3 py-2 text-xs font-semibold text-brand-navy"
            >
              <option value="">Yeni test</option>
              {gecmis.map((t) => (
                <option key={t.kayit_id} value={t.kayit_id}>
                  {t.kisi_kodu} · {tarih(t.baslangic)} · {t.durum === 'bitti' ? (t.tahmin ?? 'sonuçsuz') : t.durum}
                </option>
              ))}
            </select>
            {seciliId && (
              <button onClick={() => void yukle(seciliId)} disabled={bekliyor} className={ikincil}>
                <RefreshCw size={13} className={bekliyor ? 'animate-spin' : ''} /> Yenile
              </button>
            )}
          </div>
        )}
      </div>

      {!bagli && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-800">
          Backend'e bağlanılamıyor; kart testinin durumu alınamıyor. Sistem python baslat.py ile mi başlatıldı?
        </div>
      )}
      {hata && <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700">{hata}</div>}

      {etkin ? (
        <>
          {['telefon_bekleniyor', 'hazir'].includes(etkin.durum) && <HazirMi h={hazirlik} />}
          <EtkinTest test={etkin} onTest={setTest} />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <SensorCard
              label="Nabız" unit="BPM" color="#FB7C45" icon={<HeartPulse size={18} />} history={nabizGecmis}
              value={s.heartRate != null && !s.nabiz_kesik ? s.heartRate.toFixed(0) : undefined}
              status={!etkin.veri_var ? 'Veri yok' : s.nabiz_kesik ? 'Kesildi' : 'Canlı'}
            />
            <SensorCard
              label="GSR" unit="mV" color="#4F8CFF" icon={<Droplets size={18} />} history={gsrGecmis}
              value={s.gsr != null && etkin.veri_var && s.elektrot !== false ? s.gsr.toFixed(0) : undefined}
              status={!etkin.veri_var ? 'Veri yok' : s.elektrot === false ? 'Elektrot yok' : 'Canlı'}
            />
          </div>
          {etkin.goruntu && <KameraOnizleme />}
          {grafikDurumu && (
            <Grafikler sinyal={canliSinyal} olaylar={etkin.olaylar} kartlar={etkin.ayar.kartlar} bitti={false} />
          )}
        </>
      ) : (
        <>
          {test && ['iptal', 'hata'].includes(test.durum) && !seciliId && (
            test.durum === 'iptal' && test.on_kontrol && test.on_kontrol.sorunlar.length > 0 ? (
              <div className="rounded-2xl border border-amber-200 bg-amber-50 px-5 py-4 text-xs text-amber-800">
                <div className="mb-1 flex items-center gap-1.5 text-sm font-black">
                  <AlertTriangle size={16} /> Son test ({test.kisi_kodu}) sensör ön kontrolündeki sorun yüzünden durduruldu
                </div>
                <ul className="list-disc space-y-0.5 pl-5">
                  {test.on_kontrol.sorunlar.map((sorun) => <li key={sorun}>{sorun}</li>)}
                </ul>
                <p className="mt-2 font-semibold">Sensörü düzeltip testi yeniden başlatın.</p>
              </div>
            ) : (
              <div className="rounded-2xl border border-gray-200 bg-gray-50 px-4 py-3 text-xs text-gray-600">
                Son test ({test.kisi_kodu}) {test.durum === 'iptal' ? 'durduruldu' : `hatayla bitti: ${test.hata ?? ''}`}; sonuçlanmadı.
              </div>
            )
          )}
          {!seciliId && <HazirMi h={hazirlik} />}
          {!seciliId && <HazirlikFormu sonrakiKod={sonrakiKisiKodu(gecmis)} onAcildi={(t) => { setTest(t); setGsrGecmis([]); setNabizGecmis([]); }} />}

          {seciliId && secili && (
            <>
              <div className="flex flex-wrap items-center gap-4 rounded-2xl border border-gray-100 bg-white px-5 py-4 shadow-card">
                <div className="flex h-11 w-11 items-center justify-center rounded-full bg-brand-navy text-white"><History size={20} /></div>
                <div className="min-w-0">
                  <div className="text-[11px] font-bold uppercase tracking-wider text-gray-400">Kişi kodu</div>
                  <div className="truncate text-xl font-black text-brand-navy">{secili.kisi_kodu}</div>
                </div>
                <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-gray-500">
                  <span>{tarih(secili.baslangic)}</span>
                  <span><strong className="text-brand-navy">{secili.tur_sayisi}</strong> tur</span>
                  <span className="capitalize">{secili.kartlar.join(', ')}</span>
                  {secili.on_kontrol && (
                    <span>Ön kontrol: GSR {secili.on_kontrol.gsr_ortanca_mv ?? '--'} mV, {secili.on_kontrol.atim_sayisi} atım</span>
                  )}
                </div>
                <button onClick={() => setSeciliId(null)} className={`${ikincil} ml-auto`}><Spade size={13} /> Yeni test</button>
              </div>
              {seciliEtkin && test.uyarilar.length > 0 && (
                <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-800">
                  <div className="mb-1 flex items-center gap-1.5 font-bold"><AlertTriangle size={14} /> Test sırasında</div>
                  <ul className="list-disc space-y-0.5 pl-5">{test.uyarilar.map((u, i) => <li key={i}>{u}</li>)}</ul>
                </div>
              )}
              {sonuc ? (
                <KartTestiSonucu sonuc={sonuc} gizli={secili.gizli_kart} onGizli={(k) => void gizliDegisti(k)} bekliyor={bekliyor} />
              ) : secili.on_kontrol && secili.on_kontrol.sorunlar.length > 0 ? (
                <div className="rounded-2xl border border-amber-200 bg-amber-50 px-5 py-4 text-xs text-amber-800">
                  <div className="mb-1 flex items-center gap-1.5 text-sm font-black">
                    <AlertTriangle size={16} /> Sensör ön kontrolündeki sorun yüzünden durduruldu
                  </div>
                  <ul className="list-disc space-y-0.5 pl-5">
                    {secili.on_kontrol.sorunlar.map((sorun) => <li key={sorun}>{sorun}</li>)}
                  </ul>
                  <p className="mt-2 font-semibold">Sensörü düzeltip testi yeniden başlatın.</p>
                </div>
              ) : (
                <div className="rounded-2xl border border-gray-200 bg-gray-50 px-4 py-3 text-xs text-gray-600">
                  Bu test sonuçlanmamış ({secili.durum}).
                </div>
              )}
              <Grafikler sinyal={sinyal} olaylar={secili.olaylar ?? []} kartlar={secili.kartlar} tahmin={sonuc?.tahmin} bitti />
            </>
          )}
        </>
      )}

      <footer className="pt-2 text-[11px] text-gray-400">
        Bu sistem yalanı değil stres tepkisini ölçer. Sonuçlar araştırma amaçlıdır; tıbbi veya adli kesinlik taşımaz.
      </footer>
    </div>
  );
};

export default KartTesti;
