import React, { useEffect, useMemo, useState } from 'react';
import {
  ScanFace, Eye, EyeOff, Hand, Move, Smile, Camera, CameraOff, RefreshCw, Gauge, ListChecks, Radio, Info,
} from 'lucide-react';
import { SensorCard } from '../components/SensorCard';
import { SkorGostergesi } from '../components/GoruntuCanliKart';
import {
  BAKIS_ETIKET, BOLGE_ETIKET, GoruntuMesaji, dokunmaMetni, goruntuService, skorSeviyesi, useGoruntuStream,
} from '../services/goruntu';
import { TelefonKamerasiKarti } from '../components/TelefonKamerasiKarti';

// Görüntü İşleme sayfası: kamera görüntüsü, ifade skoru, kalibrasyon ve 15 yüz özelliği.
// Değerler backend üzerinden goruntu_isleme/server.py'den gelir (saniyede bir).

// Görüntü kalibrasyonu açılışta kendiliğinden başlamaz; testin kalibrasyonuyla aynı sürede başlar.

// goruntu_isleme/features.py: FEATURE_SPECS ile aynı sıra ve açıklamalar
const OZELLIKLER: [string, string, number][] = [
  ['blink_rate', 'Göz kırpma /dk (30 sn)', 1],
  ['blink_ms', 'Ortalama kırpma süresi (ms)', 0],
  ['gaze_away', 'Bakış kaçırma sayısı (10 sn)', 0],
  ['au_events', 'Üst yüz mikro-ifade sayısı (10 sn)', 0],
  ['touch_count', 'Dokunma sayısı: yüz, kulak, saç, boyun (10 sn)', 0],
  ['head_events', 'Evet/hayır baş hareketi (10 sn)', 0],
  ['motion_mean', 'Ortalama baş/yüz hareketi (10 sn)', 3],
  ['head_std', 'Baş yaw+pitch oynaklığı (10 sn)', 4],
  ['gaze_dev', 'Bakışın merkezden ortalama sapması (10 sn)', 4],
  ['gaze_y_std', 'Dikey bakış oynaklığı (10 sn)', 4],
  ['ear_mean', 'Ortalama göz açıklığı (10 sn)', 3],
  ['brow_std', 'Kaş hareketi oynaklığı (10 sn)', 4],
  ['mouth_std', 'Ağız açıklığı oynaklığı (10 sn)', 4],
  ['smile_std', 'Gülümseme / dudak köşesi oynaklığı (10 sn)', 4],
  ['furrow_std', 'Kaş arası (çatma) oynaklığı (10 sn)', 4],
];
const SKORDAKI = new Set(['smile_std', 'furrow_std']);

const sayi = (v: number | null | undefined, basamak = 1) =>
  typeof v === 'number' && Number.isFinite(v) ? v.toFixed(basamak) : '--';

// --- Kamera görüntüsü ---
export const KameraKarti: React.FC<{ son: GoruntuMesaji | null; videoUrl?: string; kayitOturumId: number | null; telefon?: boolean }> = ({
  son, videoUrl, kayitOturumId, telefon,
}) => {
  const [hata, setHata] = useState(false);
  const [deneme, setDeneme] = useState(0);
  const bagli = !!son;

  // Görüntü kesilirse birkaç saniyede bir yeniden dene
  useEffect(() => {
    if (!hata || !bagli) return;
    const id = setTimeout(() => { setHata(false); setDeneme((d) => d + 1); }, 4000);
    return () => clearTimeout(id);
  }, [hata, bagli]);

  const v = son?.vision;
  const goster = bagli && videoUrl && !son?.sahte && !hata;

  return (
    <div className="relative flex aspect-[4/3] w-full items-center justify-center overflow-hidden rounded-3xl bg-gradient-to-br from-brand-navy via-[#111a30] to-[#0d1426] shadow-card">
      <div className="pointer-events-none absolute -right-16 -top-16 h-56 w-56 rounded-full bg-brand-orange/15 blur-3xl" />
      {goster ? (
        <img
          key={deneme}
          src={`${videoUrl}?d=${deneme}`}
          alt="Canlı kamera görüntüsü (yüz ağı çizili)"
          onError={() => setHata(true)}
          className="h-full w-full object-contain"
        />
      ) : (
        <div className="relative px-6 text-center text-slate-400">
          <CameraOff size={36} className="mx-auto mb-3 text-slate-500" />
          <p className="text-sm font-bold text-slate-200">
            {!bagli ? (telefon ? 'Telefon kamerası bekleniyor' : 'Görüntü işleme kapalı') : son?.sahte ? 'Sahte sunucu: kamera görüntüsü yok' : 'Kamera görüntüsü alınamıyor'}
          </p>
          <p className="mt-1 text-[11px] leading-relaxed">
            {!bagli && telefon
              ? 'Telefonda adresi açın ya da QR kodu okutun; görüntü kendiliğinden gelir.'
              : !bagli
              ? 'Proje kökünde: python baslat.py --goruntu (Windows) ya da --sahte-goruntu (kamerasız deneme)'
              : son?.sahte
                ? 'Değerler rastgele üretiliyor; yalnızca arayüzü denemek içindir.'
                : 'Yeniden bağlanılıyor…'}
          </p>
        </div>
      )}

      {bagli && v && (
        <>
          <div className="absolute left-3 top-3 flex flex-wrap gap-2">
            <span className={`inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-[10px] font-extrabold uppercase tracking-wider ${
              v.face_detected ? 'bg-emerald-400 text-emerald-950' : 'bg-rose-500 text-white'
            }`}>
              <span className={`h-1.5 w-1.5 rounded-full ${v.face_detected ? 'bg-emerald-950/70' : 'bg-white/80'}`} />
              {v.face_detected ? 'Yüz algılandı' : 'Yüz yok'}
            </span>
            {kayitOturumId != null && (
              <span className="inline-flex items-center gap-1.5 rounded-md bg-white/10 px-2 py-1 text-[10px] font-extrabold uppercase tracking-wider text-white ring-1 ring-white/15 backdrop-blur">
                <span className="relative flex h-1.5 w-1.5">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-rose-400 opacity-70" />
                  <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-rose-500" />
                </span>
                Oturum #{kayitOturumId} kaydediliyor
              </span>
            )}
          </div>
          <span className="absolute right-3 top-3 rounded-md bg-black/40 px-2 py-1 font-mono text-[10px] font-bold text-slate-200 backdrop-blur">
            {sayi(son.fps, 0)} FPS
          </span>
          <div className="absolute inset-x-3 bottom-3 flex flex-wrap gap-2">
            <span className="rounded-md bg-black/40 px-2 py-1 text-[11px] font-semibold text-slate-100 backdrop-blur">
              Bakış: <strong>{BAKIS_ETIKET[v.gaze_dir] ?? v.gaze_dir}</strong>
            </span>
            {v.head_gesture && (
              <span className="rounded-md bg-sky-500/80 px-2 py-1 text-[11px] font-bold text-white backdrop-blur">
                Baş: {v.head_gesture === 'evet' ? 'evet (sallama)' : 'hayır (çevirme)'}
              </span>
            )}
            {v.face_touch && (
              <span className="rounded-md bg-rose-500/90 px-2 py-1 text-[11px] font-bold text-white backdrop-blur">
                {dokunmaMetni(v.touch_region)}
              </span>
            )}
          </div>
        </>
      )}
    </div>
  );
};

// --- Küçük olay kartı ---
const OlayKarti: React.FC<{ etiket: string; deger: React.ReactNode; alt?: string; icon: React.ReactNode; vurgu?: boolean }> = ({
  etiket, deger, alt, icon, vurgu,
}) => (
  <div className={`rounded-2xl border p-4 shadow-card transition ${vurgu ? 'border-rose-200 bg-rose-50/60' : 'border-gray-100 bg-white'}`}>
    <div className="mb-2 flex items-center gap-2 text-[11px] font-bold uppercase tracking-wider text-gray-400">
      <span className={vurgu ? 'text-rose-500' : 'text-brand-orange'}>{icon}</span> {etiket}
    </div>
    <div className="text-xl font-black tabular-nums text-brand-navy">{deger}</div>
    {alt && <div className="mt-0.5 text-[11px] text-gray-400">{alt}</div>}
  </div>
);

export const VisionPage: React.FC = () => {
  const { durum, son, baglanti, gecmis } = useGoruntuStream(true);
  const [mesaj, setMesaj] = useState('');
  const [bekliyor, setBekliyor] = useState(false);

  const v = son?.vision;
  const seviye = skorSeviyesi(son?.vision_score);
  const kartDurumu = baglanti !== 'bagli' ? 'Kapalı' : !v?.face_detected ? 'Yüz yok' : 'Canlı';

  const seri = useMemo(() => {
    const al = (f: (m: GoruntuMesaji) => number | null | undefined) =>
      gecmis.slice(-40).map(f).filter((x): x is number => typeof x === 'number');
    return {
      kirpma: al((m) => m.vision.blink_rate),
      bakis: al((m) => m.vision.gaze_away),
      mikro: al((m) => m.vision.au_events),
      hareket: al((m) => m.vision.motion),
      skor: al((m) => m.vision_score),
    };
  }, [gecmis]);

  const kalibreEt = async () => {
    setBekliyor(true);
    setMesaj('');
    try {
      await goruntuService.kalibreEt();
      setMesaj('Kalibrasyon başladı (Ayarlar\'daki kalibrasyon süresi kadar): kişiye kontrol soruları sorun, doğru cevap versin.');
    } catch (err: any) {
      setMesaj(err?.response?.data?.detail ?? 'Kalibrasyon başlatılamadı. Backend açık mı?');
    } finally {
      setBekliyor(false);
    }
  };

  const kalan = son?.calibrating ? son.calibration_left : 0;
  const toplam = son?.calibration_total || 45;
  const kalibre = !!son?.calibrated;
  const ilerleme = son?.calibrating ? Math.min(100, ((toplam - kalan) / toplam) * 100) : kalibre ? 100 : 0;

  return (
    <div className="max-w-6xl animate-fadeUp space-y-6">
      {/* Başlık */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <span className="mb-1 block text-xs font-bold uppercase tracking-[0.18em] text-brand-orange">
            ARAŞTIRMA ARAYÜZÜ / 06
          </span>
          <h1 className="text-3xl font-black tracking-tight text-brand-navy">Görüntü İşleme</h1>
        </div>
        <div className="flex items-center gap-3">
          <div className={`flex items-center gap-2 rounded-full border px-3 py-1.5 text-[11px] font-bold ${
            baglanti === 'bagli' ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
              : baglanti === 'goruntu_yok' ? 'border-amber-200 bg-amber-50 text-amber-700'
                : 'border-gray-200 bg-white text-gray-500'
          }`}>
            <Radio size={13} />
            {baglanti === 'bagli' ? (son?.sahte ? 'Sahte görüntü sunucusu' : durum?.kaynak === 'tarayici' ? 'Telefon kamerası · bağlı' : 'Kamera · bağlı')
              : baglanti === 'goruntu_yok' ? (durum?.kaynak === 'tarayici' ? 'Telefon bekleniyor' : durum?.hata ? 'Kamera açılamadı' : 'Görüntü sunucusu kapalı') : 'Backend bağlı değil'}
          </div>
          <button
            onClick={kalibreEt}
            disabled={baglanti !== 'bagli' || bekliyor}
            className="flex items-center gap-2 rounded-xl bg-brand-orange px-5 py-3 text-xs font-bold text-white shadow-glow transition hover:-translate-y-0.5 hover:bg-orange-500 disabled:translate-y-0 disabled:cursor-not-allowed disabled:opacity-50 disabled:shadow-none cursor-pointer"
          >
            <RefreshCw size={14} className={bekliyor ? 'animate-spin' : ''} />
            Yeniden kalibre et
          </button>
        </div>
      </div>

      {durum && <TelefonKamerasiKarti durum={durum} />}
      {baglanti === 'goruntu_yok' && durum?.hata && durum.kaynak !== 'tarayici' && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-800">
          {durum.hata} Görüntü sunucusu birkaç saniyede bir yeniden deniyor.
        </div>
      )}
      {baglanti === 'goruntu_yok' && !durum?.hata && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-800">
          Backend çalışıyor ama görüntü işleme sunucusuna ({durum?.adres ?? 'http://127.0.0.1:8001'}) ulaşamıyor.
          Proje kökünde <code className="rounded bg-amber-100 px-1">python baslat.py --goruntu</code> (Windows, kamera) ya da{' '}
          <code className="rounded bg-amber-100 px-1">--sahte-goruntu</code> (kamerasız deneme) ile açın.
        </div>
      )}
      {baglanti === 'backend_yok' && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-800">
          Backend'e bağlanılamıyor (ws://localhost:8000/ws/goruntu). Backend sunucusu açık mı?
        </div>
      )}
      {mesaj && (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800">{mesaj}</div>
      )}

      {/* Kamera + skor */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <KameraKarti son={son} videoUrl={durum?.video_url} kayitOturumId={durum?.kayit_oturum_id ?? null} telefon={durum?.kaynak === 'tarayici'} />
        </div>

        <div className="flex flex-col gap-5">
          <div className="rounded-3xl border border-gray-100 bg-white p-6 shadow-card">
            <div className="mb-1 flex items-center justify-between">
              <span className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-wider text-gray-400">
                <Gauge size={15} className="text-brand-orange" /> İfade hareketliliği
              </span>
              <span className={`rounded-full px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide ${seviye.zemin}`}>
                {son?.calibrating ? 'Kalibrasyon' : seviye.ad}
              </span>
            </div>
            <SkorGostergesi skor={son?.vision_score ?? null} />
            <p className="text-center text-[11px] leading-relaxed text-gray-400">
              Ağız ve kaş oynaklığının kişinin kendi baz çizgisine göre sapması (0-1).
              Sakin &lt; 0,25 · Artmış &lt; 0,5 · Yüksek ≥ 0,5
            </p>
          </div>

          <div className="rounded-3xl border border-gray-100 bg-white p-6 shadow-card">
            <div className="mb-3 flex items-center justify-between">
              <span className="text-[11px] font-bold uppercase tracking-wider text-gray-400">Kalibrasyon</span>
              <span className="font-mono text-xs font-black tabular-nums text-brand-navy">
                {son?.calibrating ? `${kalan} sn kaldı` : baglanti !== 'bagli' ? '--' : kalibre ? 'Tamam' : 'Test başlayınca'}
              </span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-gray-100">
              <div
                className={`h-full rounded-full transition-all duration-700 ${son?.calibrating ? 'bg-brand-orange' : 'bg-emerald-400'}`}
                style={{ width: `${baglanti === 'bagli' ? ilerleme : 0}%` }}
              />
            </div>
            <p className="mt-3 text-[11px] leading-relaxed text-gray-500">
              Test başlayınca sensörlerin kalibrasyonuyla aynı sürede yapılır; kişiye basit kontrol soruları sorulur ve <strong>doğru</strong> cevap verir.
              Baz çizgisi sessiz oturuşla değil konuşurken alınır.
            </p>
          </div>
        </div>
      </div>

      {/* Ana değerler */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <SensorCard label="Göz kırpma" value={v ? sayi(v.blink_rate, 0) : undefined} unit="/dk"
                    color="#4F8CFF" history={seri.kirpma} icon={<Eye size={18} />} status={kartDurumu} />
        <SensorCard label="Bakış kaçırma" value={v ? v.gaze_away : undefined} unit="/10 sn"
                    color="#8B5CF6" history={seri.bakis} icon={<EyeOff size={18} />} status={kartDurumu} />
        <SensorCard label="Mikro ifade" value={v ? v.au_events : undefined} unit="/10 sn"
                    color="#EE6C4D" history={seri.mikro} icon={<Smile size={18} />} status={kartDurumu} />
        <SensorCard label="Baş hareketi" value={v ? sayi(v.motion, 2) : undefined} unit="yüz/sn"
                    color="#2DD4A7" history={seri.hareket} icon={<Move size={18} />} status={kartDurumu} />
      </div>

      {/* Davranış olayları */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <OlayKarti etiket="Dokunma (yüz, kulak, saç, boyun)" icon={<Hand size={15} />} vurgu={!!v?.face_touch}
                   deger={v ? (v.face_touch ? 'Şu an' : 'Yok') : '--'}
                   alt={v?.touch_region ? `Bölge: ${BOLGE_ETIKET[v.touch_region] ?? v.touch_region}` : `Son 10 sn: ${v?.touch_count ?? 0}`} />
        <OlayKarti etiket="Baş jesti" icon={<ScanFace size={15} />}
                   deger={v?.head_gesture === 'evet' ? 'Evet' : v?.head_gesture === 'hayir' ? 'Hayır' : '--'}
                   alt={`Son 10 sn: ${v?.head_events ?? 0} hareket`} />
        <OlayKarti etiket="Kırpma süresi" icon={<Eye size={15} />}
                   deger={v?.blink_ms != null ? <>{v.blink_ms}<span className="text-xs text-gray-400"> ms</span></> : '--'}
                   alt="Ortalama kapanma süresi" />
        <OlayKarti etiket="Baş açısı" icon={<Camera size={15} />}
                   deger={v ? <span className="text-base">{sayi(v.head_yaw, 2)} / {sayi(v.head_pitch, 2)}</span> : '--'}
                   alt="Yatay (yaw) / dikey (pitch)" />
      </div>

      {/* Özellik tablosu */}
      <div className="rounded-3xl border border-gray-100 bg-white p-6 shadow-card">
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <ListChecks size={16} className="text-brand-orange" />
          <h3 className="text-base font-bold text-brand-navy">Yüz özellikleri (15)</h3>
          <span className={`ml-auto rounded-full px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide ${
            son?.features_valid ? 'bg-emerald-50 text-emerald-700' : 'bg-gray-100 text-gray-500'
          }`}>
            {son?.features_valid ? '10 sn pencere dolu' : 'Pencere doluyor'}
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="text-[11px] uppercase tracking-wider text-gray-400">
                <th className="pb-3 font-bold">Özellik</th>
                <th className="pb-3 font-bold">Açıklama</th>
                <th className="pb-3 text-right font-bold">Değer</th>
              </tr>
            </thead>
            <tbody>
              {OZELLIKLER.map(([ad, aciklama, basamak]) => (
                <tr key={ad} className="border-t border-gray-100">
                  <td className="py-2.5 font-mono text-xs text-brand-navy">
                    {ad}
                    {SKORDAKI.has(ad) && (
                      <span className="ml-2 rounded bg-orange-100 px-1.5 py-0.5 font-sans text-[10px] font-bold text-brand-orange">skorda</span>
                    )}
                  </td>
                  <td className="py-2.5 text-xs text-gray-500">{aciklama}</td>
                  <td className="py-2.5 text-right font-bold tabular-nums text-brand-navy">{sayi(son?.features?.[ad], basamak)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="flex items-start gap-2 rounded-2xl border border-gray-200 bg-white px-4 py-3 text-[11px] leading-relaxed text-gray-500">
        <Info size={14} className="mt-0.5 shrink-0 text-gray-400" />
        <span>
          Görüntü işleme yalan hükmü vermez; yalnızca ölçülen davranışı bildirir. 3 kişilik kör testte görüntü değerleri yalanla
          zayıf ve kişiye bağlı bir ilişki gösterdi. Kamera görüntüsü kaydedilmez; oturum açıkken yalnızca saniyelik sayısal
          değerler veri tabanına yazılır.
        </span>
      </div>
    </div>
  );
};

export default VisionPage;
