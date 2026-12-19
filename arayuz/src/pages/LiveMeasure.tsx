import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Play, Square, Activity, Droplets, HeartPulse, UserRound } from 'lucide-react';
import { SensorCard } from '../components/SensorCard';
import { LiveChart } from '../components/LiveChart';
import { SoruPaneli } from '../components/SoruPaneli';
import { GoruntuCanliKart } from '../components/GoruntuCanliKart';
import { KalibrasyonKarti } from '../components/KalibrasyonKarti';
import { KalibrasyonSonucu } from '../components/KalibrasyonSonucu';
import { BaglantiDurumu, useOlcumStream } from '../services/websocket';
import { participantService, sessionService, Katilimci, KameraAcilis, NormalDegerler, OturumDetay } from '../services/api';
import { bekleyenOlcum, bekleyenOlcumuAc } from '../services/soruPlani';
import { useKalibrasyon } from '../services/kalibrasyon';
import { useAyarlar } from '../services/ayarlar';

const VARSAYILAN_KALIBRASYON_SN = 60;

const normalOturumdan = (o: OturumDetay): NormalDegerler => ({
  dinlenme_sn: o.kalibrasyon_bas && o.kalibrasyon_son ? o.kalibrasyon_son - o.kalibrasyon_bas : 0,
  normal_gsr: o.normal_gsr, normal_gsr_std: o.normal_gsr_std,
  normal_bpm: o.normal_bpm, normal_bpm_std: o.normal_bpm_std,
});

const normalYazi = (v: number | null | undefined, std: number | null | undefined, birim: string) =>
  v == null ? '--' : `${Math.round(v)}${std != null ? ` ±${Math.round(std)}` : ''} ${birim}`;

interface LiveMeasureProps {
  onDurum?: (durum: BaglantiDurumu) => void;
  onGoToVision?: () => void;
}

export const LiveMeasure: React.FC<LiveMeasureProps> = ({ onDurum, onGoToVision }) => {
  const [running, setRunning] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [kayitMesaji, setKayitMesaji] = useState('');
  // Ölçülen kişi: aktif oturumun katılımcısı (sayfa yenilense de backend'den alınır)
  const [aktif, setAktif] = useState<(OturumDetay & { katilimci: Katilimci | null }) | null>(null);
  // "Ölçümü Başlat"ı bekleyen hazırlık (Yeni Oturum / Katılımcılar'dan): oturum henüz açılmadı
  const [bekleyenKisi, setBekleyenKisi] = useState<Katilimci | null>(null);
  const [aktifYok, setAktifYok] = useState(false);
  const [baslatHatasi, setBaslatHatasi] = useState('');
  const [baslatiliyor, setBaslatiliyor] = useState(false);
  const [kameraAcilis, setKameraAcilis] = useState<KameraAcilis | null>(null);
  const [kalibrasyonHatasi, setKalibrasyonHatasi] = useState('');
  const [normal, setNormal] = useState<NormalDegerler | null>(null);   // kalibrasyondan: kişinin ortalaması
  // Kalibrasyon süresi dolunca ortalamaları gösteren pencere (kaç sn'lik ölçümden)
  const [sonucPenceresi, setSonucPenceresi] = useState<number | null>(null);
  useEffect(() => {
    const kayitId = sessionStorage.getItem('aktifOturumId');
    if (kayitId) {
      sessionService.getActiveSession(kayitId)
        .then((o) => {
          setAktif(o);
          if (o.normal_gsr != null || o.normal_bpm != null) setNormal(normalOturumdan(o));
        })
        .catch(() => setAktifYok(true));
      return;
    }
    const bekleyen = bekleyenOlcum();
    if (!bekleyen) {
      setAktifYok(true);
      return;
    }
    participantService.get(bekleyen.katilimci_id)
      .then((k) => setBekleyenKisi(k))
      .catch(() => setAktifYok(true));
  }, []);
  const { data: rawStream, status, clear, esp32Hata, portlar } = useOlcumStream(running);

  // Gelen canlı veriyi güvenli formata dönüştürme
  const dataStream = useMemo(() => {
    if (!Array.isArray(rawStream)) return [];
    return rawStream.map((d: any) => ({
      timestamp: d?.timestamp || Date.now(),
      heartRate: typeof d?.heartRate === 'number' ? d.heartRate : null,
      gsr: Number(d?.gsr ?? 0),
      elektrot: typeof d?.elektrot === 'boolean' ? d.elektrot : null,
      alinma: Number(d?.alinma ?? 0),
    }));
  }, [rawStream]);

  useEffect(() => {
    onDurum?.(status);
  }, [status, onDurum]);

  useEffect(() => () => onDurum?.('kapali'), [onDurum]);

  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, [running]);

  const last = dataStream[dataStream.length - 1];

  // Kalibrasyon: süre yalnızca elektrotlar takılı ve nabız alınırken işler (services/kalibrasyon.ts)
  const ayarlar = useAyarlar();
  const kalibrasyonBitti = useCallback((sureSn: number) => {
    const kayitId = sessionStorage.getItem('aktifOturumId');
    if (!kayitId) return;
    setSonucPenceresi(sureSn);
    sessionService.saveCalibration(kayitId, sureSn).then((r) => {
      if (r.normal) setNormal(r.normal);
      else setKalibrasyonHatasi('Normal değerler hesaplanamadı: bu oturuma bağlı ölçüm kaydı bulunamadı.');
    }).catch((err) => {
      console.error('Kalibrasyon kaydedilemedi:', err);
      setKalibrasyonHatasi('Kalibrasyon aralığı kaydedilemedi; analiz ilk sorudan önceki bütün süreyi kullanacak.');
    });
  }, []);
  // Sayfa yenilenip aynı oturuma dönüldüyse ve kalibrasyon yapılmışsa yeniden yapılmaz
  const oncedenKalibrasyon = aktif?.kalibrasyon_bas != null && aktif?.kalibrasyon_son != null
    ? Math.round(aktif.kalibrasyon_son - aktif.kalibrasyon_bas) : null;
  const kalibrasyon = useKalibrasyon(
    running, last, status === 'bagli', ayarlar?.olcum.kalibrasyon_sn ?? VARSAYILAN_KALIBRASYON_SN, kalibrasyonBitti,
    oncedenKalibrasyon,
  );

  const kartDurumu = !running
    ? 'Beklemede'
    : status !== 'bagli'
      ? 'Bağlanıyor'
      : last
        ? 'Canlı'
        : 'Hesaplanıyor';

  // Boş (null) değerler grafikten çıkarılır: nabız yokken 0 çizilmesin
  const sayilar = (vals: (number | null)[]) => vals.filter((v): v is number => typeof v === 'number');
  const series = (pick: (d: any) => number | null) => sayilar(dataStream.slice(-30).map(pick));

  const stats = useMemo(() => {
    const calc = (vals: number[]) => {
      if (!vals.length) return { min: '--', max: '--', avg: '--' };
      const min = Math.min(...vals);
      const max = Math.max(...vals);
      const avg = vals.reduce((a, b) => a + b, 0) / vals.length;
      return { min: min.toFixed(1), max: max.toFixed(1), avg: avg.toFixed(1) };
    };
    return {
      Nabız: calc(sayilar(dataStream.map((d) => d.heartRate))),
      GSR: calc(dataStream.map((d) => d.gsr)),
    };
  }, [dataStream]);

  const sonucuKaydet = async () => {
    const kayitId = sessionStorage.getItem('aktifOturumId');
    if (!kayitId) {
      setKayitMesaji('Kayıt için önce Yeni Oturum ekranından "Ölçüme geç" ile başlayın.');
      return;
    }
    // Ekrana ölçüm gelmemiş olsa da oturum bitirilir; yoksa "devam" durumunda kalır.
    const ortalama = (vals: number[]) =>
      vals.length ? Math.round((vals.reduce((a, b) => a + b, 0) / vals.length) * 10) / 10 : undefined;
    setKayitMesaji('Oturum kaydediliyor ve analiz ediliyor…');
    try {
      const sonuc = await sessionService.finishSession(kayitId, {
        ortalama_bpm: ortalama(sayilar(dataStream.map((d) => d.heartRate))),
        ortalama_gsr: ortalama(dataStream.map((d) => d.gsr)),
        sure_sn: elapsed,
      });
      sessionStorage.removeItem('aktifOturumId');
      sessionStorage.setItem('sonOturumId', String(sonuc.data.id));
      if (sonuc.analiz && sonuc.analiz.yalan_skoru != null) {
        const asil = sonuc.analiz.sorular.filter((s) => s.tur === 'asil' && s.tepki_var !== null);
        const tepkili = asil.filter((s) => s.tepki_var).length;
        setKayitMesaji(
          `Oturum kaydedildi ve analiz edildi: tepki skoru ${Math.round(sonuc.analiz.yalan_skoru)}/100, ` +
          `${asil.length} asıl sorunun ${tepkili} tanesinde belirgin tepki. Ayrıntılar Oturum Özeti sayfasında.`,
        );
      } else {
        setKayitMesaji(
          `Oturum kaydedildi. ${sonuc.analiz_hatasi ? `Analiz yapılamadı: ${sonuc.analiz_hatasi}` : 'Tepki skoru için asıl soru gerekli.'}`,
        );
      }
    } catch (err) {
      console.error('Oturum sonucu kaydedilemedi:', err);
      setKayitMesaji('Oturum sonuçları kaydedilemedi. Backend sunucusunun açık olduğundan emin olun.');
    }
  };

  // Başlat: bekleyen hazırlık varsa oturum şimdi açılır, kamera açılır ve kalibrasyon başlar
  const baslat = async () => {
    setBaslatHatasi('');
    setKalibrasyonHatasi('');
    if (oncedenKalibrasyon == null) {   // aynı oturuma dönüşte kalibrasyon sonucu korunur
      setNormal(null);
      setSonucPenceresi(null);
    }
    setBaslatiliyor(true);
    try {
      let kayitId = sessionStorage.getItem('aktifOturumId');
      if (!kayitId && bekleyenOlcum()) {
        kayitId = await bekleyenOlcumuAc();
        if (kayitId) {
          setAktif(await sessionService.getActiveSession(kayitId));
          setBekleyenKisi(null);
        }
      }
      if (kayitId) {
        try {
          setKameraAcilis((await sessionService.startMeasurement(kayitId)).kamera);
        } catch (err) {
          console.error('Kamera açılamadı:', err);
          setKameraAcilis({ durum: 'acilamadi', hata: 'Kamera açma isteği backend\'e ulaşmadı.' });
        }
      }
    } catch (err) {
      console.error('Oturum açılamadı:', err);
      setBaslatHatasi('Oturum açılamadı. Backend sunucusu açık mı?');
      return;
    } finally {
      setBaslatiliyor(false);
    }
    clear();
    // Aynı oturuma dönüşte süre kalibrasyonun başından sayılır (sıfırlanmaz)
    setElapsed(oncedenKalibrasyon != null && aktif?.kalibrasyon_bas != null
      ? Math.max(0, Math.round(Date.now() / 1000 - aktif.kalibrasyon_bas)) : 0);
    setKayitMesaji('');
    setRunning(true);
  };

  const toggle = () => {
    if (baslatiliyor) return;
    if (running) {
      void sonucuKaydet();
      setKameraAcilis(null);
      setRunning(false);
    } else {
      void baslat();
    }
  };

  const kayitIdVar = !!sessionStorage.getItem('aktifOturumId');

  // Sensör kartlarında: kişinin kalibrasyondaki normali ve şu anki değerin ondan farkı
  const normalSatiri = (simdi: number | null | undefined, n: number | null | undefined, birim: string) => {
    if (n == null) return undefined;
    const fark = running && simdi != null ? Math.round(simdi - n) : null;
    return (
      <span>
        Ortalama <b className="tabular-nums text-brand-navy">{Math.round(n)} {birim}</b>
        {fark != null && (
          <span className={`ml-2 tabular-nums font-bold ${fark === 0 ? 'text-gray-400' : 'text-brand-orange'}`}>
            {fark > 0 ? '+' : ''}{fark} {birim}
          </span>
        )}
      </span>
    );
  };

  const mm = String(Math.floor(elapsed / 60)).padStart(2, '0');
  const ss = String(elapsed % 60).padStart(2, '0');

  return (
    <div className="max-w-6xl animate-fadeUp space-y-6">
      {/* Başlık + kontrol */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <span className="mb-1 block text-xs font-bold uppercase tracking-[0.18em] text-brand-orange">
            ARAŞTIRMA ARAYÜZÜ / 04
          </span>
          <h1 className="text-3xl font-black tracking-tight text-brand-navy">Canlı Ölçüm</h1>
        </div>

        <div className="flex items-center gap-3">
          <div className="rounded-xl border border-gray-200 bg-white px-4 py-2 text-center shadow-card">
            <div className="text-[10px] font-bold uppercase tracking-wider text-gray-400">Süre</div>
            <div className="font-mono text-lg font-black tabular-nums text-brand-navy">
              {mm}:{ss}
            </div>
          </div>
          <button
            onClick={toggle}
            className={`flex items-center gap-2 rounded-xl px-5 py-3 text-xs font-bold text-white transition hover:-translate-y-0.5 cursor-pointer ${
              running ? 'bg-rose-500 hover:bg-rose-600' : 'bg-brand-orange shadow-glow hover:bg-orange-500'
            }`}
          >
            {running ? <Square size={14} /> : <Play size={14} />}
            {running ? 'Durdur' : baslatiliyor ? 'Başlatılıyor…' : 'Ölçümü Başlat'}
          </button>
        </div>
      </div>

      {/* Ölçülen kişi */}
      {aktif ? (
        <div className="flex flex-wrap items-center gap-4 rounded-2xl border border-gray-100 bg-white px-5 py-4 shadow-card">
          <div className="flex h-11 w-11 items-center justify-center rounded-full bg-brand-navy text-white">
            <UserRound size={20} />
          </div>
          <div className="min-w-0">
            <div className="text-[11px] font-bold uppercase tracking-wider text-gray-400">Ölçülen kişi</div>
            <div className="truncate text-xl font-black text-brand-navy">{aktif.katilimci?.ad_soyad ?? aktif.ad_soyad}</div>
          </div>
          <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-gray-500">
            {aktif.katilimci?.yas != null && <span><strong className="text-brand-navy">{aktif.katilimci.yas}</strong> yaş</span>}
            {aktif.katilimci?.cinsiyet && <span>{aktif.katilimci.cinsiyet}</span>}
            <span>Oturum <strong className="text-brand-navy">#{aktif.id}</strong></span>
            {aktif.katilimci && <span>{aktif.katilimci.test_sayisi}. testi</span>}
          </div>
          {/* Kalibrasyondan gelen normal değerler: ölçüm boyunca burada kalır */}
          <div className="flex items-center gap-2 rounded-xl border border-emerald-100 bg-emerald-50/60 px-3 py-2">
            <span className="text-[10px] font-bold uppercase leading-tight tracking-wider text-emerald-800/70">Ortalama<br />değerler</span>
            {normal ? (
              <>
                <span className="rounded-lg bg-white px-2.5 py-1 text-xs text-gray-500">
                  GSR <b className="tabular-nums text-brand-navy">{normalYazi(normal.ortalama_gsr ?? normal.normal_gsr, normal.normal_gsr_std, 'mV')}</b>
                </span>
                <span className="rounded-lg bg-white px-2.5 py-1 text-xs text-gray-500">
                  Nabız <b className="tabular-nums text-brand-navy">{normalYazi(normal.ortalama_bpm ?? normal.normal_bpm, normal.normal_bpm_std, 'BPM')}</b>
                </span>
              </>
            ) : (
              <span className="text-xs text-gray-500">
                {running && kalibrasyon.asama !== 'tamam' ? 'Kalibrasyon sürüyor…' : 'Kalibrasyondan sonra burada görünecek'}
              </span>
            )}
          </div>
          <span className={`ml-auto rounded-full px-3 py-1 text-[11px] font-bold ${
            running ? 'bg-emerald-50 text-emerald-700' : sessionStorage.getItem('aktifOturumId') ? 'bg-gray-100 text-gray-500' : 'bg-blue-50 text-blue-700'
          }`}>
            {running ? 'Ölçülüyor' : sessionStorage.getItem('aktifOturumId') ? 'Başlamayı bekliyor' : 'Tamamlandı'}
          </span>
        </div>
      ) : bekleyenKisi ? (
        <div className="flex flex-wrap items-center gap-4 rounded-2xl border border-gray-100 bg-white px-5 py-4 shadow-card">
          <div className="flex h-11 w-11 items-center justify-center rounded-full bg-brand-navy text-white">
            <UserRound size={20} />
          </div>
          <div className="min-w-0">
            <div className="text-[11px] font-bold uppercase tracking-wider text-gray-400">Ölçülecek kişi</div>
            <div className="truncate text-xl font-black text-brand-navy">{bekleyenKisi.ad_soyad}</div>
          </div>
          <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-gray-500">
            {bekleyenKisi.yas != null && <span><strong className="text-brand-navy">{bekleyenKisi.yas}</strong> yaş</span>}
            {bekleyenKisi.cinsiyet && <span>{bekleyenKisi.cinsiyet}</span>}
            <span>{bekleyenKisi.test_sayisi + 1}. testi</span>
          </div>
          <span className="ml-auto rounded-full bg-gray-100 px-3 py-1 text-[11px] font-bold text-gray-500">
            Başlamayı bekliyor: elektrotları ve nabız sensörünü takıp "Ölçümü Başlat"a basın
          </span>
        </div>
      ) : aktifYok ? (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-800">
          Aktif oturum yok: ölçüm bir katılımcıya kaydedilmeyecek. Önce Yeni Oturum ekranından katılımcı seçip "Ölçüme geç"e basın.
        </div>
      ) : null}

      {baslatHatasi && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700">{baslatHatasi}</div>
      )}

      {/* Kalibrasyon: ilk soru, sinyal temizken kalibrasyon süresi dolunca açılır */}
      {running && kayitIdVar && <KalibrasyonKarti k={kalibrasyon} normal={normal} kaydedilemedi={kalibrasyonHatasi} />}

      {running && !last && esp32Hata && (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700">
          <b>ESP32 bağlı değil:</b> {esp32Hata}. Sistem birkaç saniyede bir yeniden deniyor; kart takılınca ölçüm kendiliğinden başlar.
          {portlar.length > 0 && <> Bu bilgisayardaki portlar: <b>{portlar.join(', ')}</b> (Ayarlar'dan doğru portla başlatma komutunu alabilirsiniz).</>}
        </div>
      )}

      {running && !last && !esp32Hata && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-800">
          {status === 'bagli'
            ? 'Veri hattına bağlandı. Biyosinyal verileri aktarılıyor…'
            : 'Veri hattından canlı kayıt bekleniyor… Sistem python baslat.py ile mi başlatıldı?'}
        </div>
      )}

      {kayitMesaji && (
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800">
          {kayitMesaji}
        </div>
      )}

      {/* Sensör kartları */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <SensorCard
          label="Nabız"
          value={last?.heartRate != null ? last.heartRate.toFixed(0) : undefined}
          unit="BPM"
          color="#FB7C45"
          history={series((d) => d.heartRate)}
          icon={<HeartPulse size={18} />}
          status={kartDurumu}
          alt={normalSatiri(last?.heartRate, normal?.ortalama_bpm ?? normal?.normal_bpm, 'BPM')}
        />
        <SensorCard
          label="GSR"
          value={last ? last.gsr.toFixed(1) : undefined}
          unit="mV"
          color="#4F8CFF"
          history={series((d) => d.gsr)}
          icon={<Droplets size={18} />}
          status={kartDurumu}
          alt={normalSatiri(last?.gsr, normal?.ortalama_gsr ?? normal?.normal_gsr, 'mV')}
        />
      </div>

      {/* Görüntü işleme (kamera) */}
      <GoruntuCanliKart onGoToVision={onGoToVision} acilis={running ? kameraAcilis : null} />

      {/* Soru sorma */}
      <SoruPaneli running={running} elapsed={elapsed} kalibrasyonTamam={kalibrasyon.asama === 'tamam'} />

      {/* Ana grafik */}
      <LiveChart dataStream={dataStream} />

      {/* Özet İstatistik Tablosu */}
      <div className="rounded-3xl border border-gray-100 bg-white p-6 shadow-card">
        <div className="mb-4 flex items-center gap-2">
          <Activity size={16} className="text-brand-orange" />
          <h3 className="text-base font-bold text-brand-navy">Oturum Özeti (Anlık)</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="text-[11px] uppercase tracking-wider text-gray-400">
                <th className="pb-3 font-bold">Sinyal</th>
                <th className="pb-3 font-bold">Min</th>
                <th className="pb-3 font-bold">Ortalama</th>
                <th className="pb-3 font-bold">Maks</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(stats).map(([name, s]) => (
                <tr key={name} className="border-t border-gray-100">
                  <td className="py-3 font-semibold text-brand-navy">{name}</td>
                  <td className="py-3 tabular-nums text-gray-600">{s.min}</td>
                  <td className="py-3 tabular-nums font-bold text-brand-navy">{s.avg}</td>
                  <td className="py-3 tabular-nums text-gray-600">{s.max}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {sonucPenceresi != null && (
        <KalibrasyonSonucu normal={normal} hata={kalibrasyonHatasi} sureSn={sonucPenceresi} kapat={() => setSonucPenceresi(null)} />
      )}

      <p className="text-[11px] text-gray-400">
        Bu sistem yalanı kesin olarak tespit etmez. Değerler yalnızca araştırma amaçlıdır.
      </p>
    </div>
  );
};

export default LiveMeasure;