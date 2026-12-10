import React, { useEffect, useMemo, useState } from 'react';
import { Play, Square, Activity, Droplets, HeartPulse, UserRound } from 'lucide-react';
import { SensorCard } from '../components/SensorCard';
import { LiveChart } from '../components/LiveChart';
import { SoruPaneli } from '../components/SoruPaneli';
import { KartSoruPaneli } from '../components/KartSoruPaneli';
import { KartSonucu } from '../components/KartSonucu';
import { GoruntuCanliKart } from '../components/GoruntuCanliKart';
import { BaglantiDurumu, useOlcumStream } from '../services/websocket';
import { sessionService, Katilimci, KartBulmaSonucu, OturumDetay, soruModuAnahtari } from '../services/api';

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
  const [aktifYok, setAktifYok] = useState(false);
  // Soru modu oturum açılırken seçildi (Yeni Oturum); Durdur'dan sonra da aynı panel kalsın
  const [mod] = useState(() => {
    const k = sessionStorage.getItem('aktifOturumId');
    return k ? sessionStorage.getItem(soruModuAnahtari(k)) ?? 'klasik' : 'klasik';
  });
  const [kartSonuc, setKartSonuc] = useState<{ sonuc: KartBulmaSonucu; oturumId: number } | null>(null);
  useEffect(() => {
    const kayitId = sessionStorage.getItem('aktifOturumId');
    if (!kayitId) {
      setAktifYok(true);
      return;
    }
    sessionService.getActiveSession(kayitId)
      .then((o) => setAktif(o))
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
      if (sonuc.analiz?.kart_bulma) {
        setKartSonuc({ sonuc: sonuc.analiz.kart_bulma, oturumId: sonuc.data.id });
        setKayitMesaji('Oturum kaydedildi ve analiz edildi. Sonuç aşağıda; ayrıntılar Oturum Özeti sayfasında.');
      } else if (sonuc.analiz && sonuc.analiz.yalan_skoru != null) {
        const asil = sonuc.analiz.sorular.filter((s) => s.tur === 'asil' && s.tepki_var !== null);
        const tepkili = asil.filter((s) => s.tepki_var).length;
        setKayitMesaji(
          `Oturum kaydedildi ve analiz edildi: tepki skoru ${Math.round(sonuc.analiz.yalan_skoru)}/100, ` +
          `${asil.length} asıl sorunun ${tepkili} tanesinde belirgin tepki. Ayrıntılar Oturum Özeti sayfasında.`,
        );
      } else {
        setKayitMesaji(
          `Oturum kaydedildi. ${sonuc.analiz_hatasi ? `Analiz yapılamadı: ${sonuc.analiz_hatasi}` : 'Yalan skoru için asıl soru gerekli.'}`,
        );
      }
    } catch (err) {
      console.error('Oturum sonucu kaydedilemedi:', err);
      setKayitMesaji('Oturum sonuçları kaydedilemedi. Backend sunucusunun açık olduğundan emin olun.');
    }
  };

  const toggle = () => {
    if (running) {
      void sonucuKaydet();
    } else {
      clear();
      setElapsed(0);
      setKayitMesaji('');
      setKartSonuc(null);
    }
    setRunning((r) => !r);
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
            {running ? 'Durdur' : 'Ölçümü Başlat'}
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
          <span className={`ml-auto rounded-full px-3 py-1 text-[11px] font-bold ${
            running ? 'bg-emerald-50 text-emerald-700' : sessionStorage.getItem('aktifOturumId') ? 'bg-gray-100 text-gray-500' : 'bg-blue-50 text-blue-700'
          }`}>
            {running ? 'Ölçülüyor' : sessionStorage.getItem('aktifOturumId') ? 'Başlamayı bekliyor' : 'Tamamlandı'}
          </span>
        </div>
      ) : aktifYok ? (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-800">
          Aktif oturum yok: ölçüm bir katılımcıya kaydedilmeyecek. Önce Yeni Oturum ekranından katılımcı seçip "Ölçüme geç"e basın.
        </div>
      ) : null}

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
        />
        <SensorCard
          label="GSR"
          value={last ? last.gsr.toFixed(1) : undefined}
          unit="mV"
          color="#4F8CFF"
          history={series((d) => d.gsr)}
          icon={<Droplets size={18} />}
          status={kartDurumu}
        />
      </div>

      {/* Görüntü işleme (kamera) */}
      <GoruntuCanliKart onGoToVision={onGoToVision} />

      {/* Kart bulma sonucu (test bitince) */}
      {kartSonuc && <KartSonucu sonuc={kartSonuc.sonuc} oturumId={kartSonuc.oturumId} />}

      {/* Soru sorma */}
      {mod === 'kart' ? (
        <KartSoruPaneli running={running} elapsed={elapsed} onTestBitti={() => running && toggle()} />
      ) : (
        <SoruPaneli running={running} elapsed={elapsed} />
      )}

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

      <p className="text-[11px] text-gray-400">
        Bu sistem yalanı kesin olarak tespit etmez. Değerler yalnızca araştırma amaçlıdır.
      </p>
    </div>
  );
};

export default LiveMeasure;