import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity, HeartPulse, Droplets, AlertTriangle, FileText, CheckCircle2, RefreshCw, Gauge, ListChecks,
} from 'lucide-react';
import {
  sessionService, AnalizSonucu, OturumDetay, OturumSinyali, SoruTuru,
} from '../services/api';
import { GoruntuOturumOzeti } from '../components/GoruntuOturumOzeti';
import { KartSonucu } from '../components/KartSonucu';

// Oturum Özeti: kalibrasyon (kişinin normal değerleri), soru soru tepkiler, yalan oranı ve
// GSR/nabız grafiği. Analiz backend'de yapılır (backend/analiz.py); bu sayfa açılınca analiz
// yeniden çalıştırılır. Ölçüm dosyaları bu bilgisayarda yoksa veritabanındaki son sonuç gösterilir.

const TUR_ETIKET: Record<SoruTuru, string> = { notr: 'Nötr', kontrol: 'Kontrol', asil: 'Asıl' };
const TUR_RENK: Record<SoruTuru, string> = {
  notr: 'bg-gray-100 text-gray-600',
  kontrol: 'bg-sky-100 text-sky-700',
  asil: 'bg-orange-100 text-brand-orange',
};
const TUR_CIZGI: Record<SoruTuru, string> = { notr: '#94a3b8', kontrol: '#0ea5e9', asil: '#FB7C45' };

const sayi = (v: number | null | undefined, basamak = 1) =>
  typeof v === 'number' && Number.isFinite(v) ? v.toFixed(basamak) : '--';

const zaman = (sn: number) => `${String(Math.floor(sn / 60)).padStart(2, '0')}:${String(Math.floor(sn % 60)).padStart(2, '0')}`;

// --- GSR + nabız grafiği, soruların anı dikey çizgiyle ---
const SinyalGrafigi: React.FC<{ sinyal: OturumSinyali }> = ({ sinyal }) => {
  const W = 900, H = 240, PL = 48, PR = 44, PT = 16, PB = 28;
  const { gsr, nabiz, sorular } = sinyal;
  const tMax = Math.max(gsr.length ? gsr[gsr.length - 1].t : 0, ...sorular.map((s) => s.t + 10), 10);
  const x = (t: number) => PL + (t / tMax) * (W - PL - PR);
  const olcek = (vals: number[]) => {
    if (!vals.length) return { min: 0, max: 1 };
    const min = Math.min(...vals), max = Math.max(...vals);
    const pay = (max - min) * 0.08 || 1;
    return { min: min - pay, max: max + pay };
  };
  const g = olcek(gsr.map((p) => p.mv));
  const n = olcek(nabiz.map((p) => p.bpm));
  const yG = (v: number) => PT + (1 - (v - g.min) / (g.max - g.min)) * (H - PT - PB);
  const yN = (v: number) => PT + (1 - (v - n.min) / (n.max - n.min)) * (H - PT - PB);
  const yol = (pts: [number, number][]) => pts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ');
  const adim = tMax > 600 ? 120 : tMax > 240 ? 60 : 30;
  const isaretler = Array.from({ length: Math.floor(tMax / adim) + 1 }, (_, i) => i * adim);

  if (!gsr.length) return <p className="text-xs text-gray-400">Bu oturumda grafik için GSR ölçümü yok.</p>;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="GSR ve nabız grafiği">
      {isaretler.map((t) => (
        <g key={t}>
          <line x1={x(t)} x2={x(t)} y1={PT} y2={H - PB} stroke="rgba(148,163,184,0.15)" />
          <text x={x(t)} y={H - 8} textAnchor="middle" fontSize="11" fill="#94a3b8">{zaman(t)}</text>
        </g>
      ))}
      {[g.min, (g.min + g.max) / 2, g.max].map((v) => (
        <text key={v} x={PL - 6} y={yG(v) + 4} textAnchor="end" fontSize="11" fill="#4F8CFF">{v.toFixed(0)}</text>
      ))}
      {nabiz.length > 0 && [n.min, (n.min + n.max) / 2, n.max].map((v) => (
        <text key={v} x={W - PR + 6} y={yN(v) + 4} fontSize="11" fill="#FB7C45">{v.toFixed(0)}</text>
      ))}
      {sorular.map((s) => (
        <g key={s.sira}>
          <rect x={x(s.t + 1)} width={Math.max(1, x(s.t + 6) - x(s.t + 1))} y={PT} height={H - PT - PB}
                fill={TUR_CIZGI[s.tur]} opacity={s.tepki_var ? 0.14 : 0.06} />
          <line x1={x(s.t)} x2={x(s.t)} y1={PT} y2={H - PB} stroke={TUR_CIZGI[s.tur]} strokeWidth="1.5" strokeDasharray="4 3" />
          <text x={x(s.t) + 3} y={PT + 11} fontSize="11" fontWeight="700" fill={TUR_CIZGI[s.tur]}>{s.sira}</text>
        </g>
      ))}
      <path d={yol(gsr.map((p) => [x(p.t), yG(p.mv)]))} fill="none" stroke="#4F8CFF" strokeWidth="1.8" />
      {nabiz.length > 1 && (
        <path d={yol(nabiz.map((p) => [x(p.t), yN(p.bpm)]))} fill="none" stroke="#FB7C45" strokeWidth="1.4" opacity="0.8" />
      )}
    </svg>
  );
};

export const SessionSummary: React.FC = () => {
  const [oturumlar, setOturumlar] = useState<OturumDetay[]>([]);
  const [seciliId, setSeciliId] = useState<number | null>(null);
  const [oturum, setOturum] = useState<OturumDetay | null>(null);
  const [analiz, setAnaliz] = useState<AnalizSonucu | null>(null);
  const [analizHatasi, setAnalizHatasi] = useState('');
  const [sinyal, setSinyal] = useState<OturumSinyali | null>(null);
  const [yukleniyor, setYukleniyor] = useState(true);
  const [hata, setHata] = useState('');
  const [yenileme, setYenileme] = useState(0);

  // Oturum listesi; açılışta en son oturum (ya da Canlı Ölçüm'den yeni bitirilen) seçilir
  useEffect(() => {
    sessionService.getSessions()
      .then((liste: OturumDetay[]) => {
        setOturumlar(liste);
        const istenen = Number(sessionStorage.getItem('sonOturumId'));
        const secilecek = liste.find((o) => o.id === istenen) ?? liste[liste.length - 1];
        setSeciliId(secilecek ? secilecek.id : null);
        if (!secilecek) setYukleniyor(false);
      })
      .catch(() => {
        setHata('Oturumlar alınamadı. Backend sunucusu açık mı?');
        setYukleniyor(false);
      });
  }, []);

  const yukle = useCallback(async (id: number) => {
    setYukleniyor(true);
    setHata('');
    setAnalizHatasi('');
    setAnaliz(null);
    setSinyal(null);
    setYenileme((n) => n + 1);
    try {
      try {
        setAnaliz(await sessionService.analyze(id));
      } catch (err: any) {
        setAnalizHatasi(err?.response?.data?.detail ?? 'Analiz yapılamadı.');
      }
      setOturum(await sessionService.getSession(id));
      try {
        setSinyal(await sessionService.getSignal(id));
      } catch {
        setSinyal(null);
      }
    } catch {
      setHata('Oturum bilgisi alınamadı.');
    } finally {
      setYukleniyor(false);
    }
  }, []);

  useEffect(() => {
    if (seciliId != null) void yukle(seciliId);
  }, [seciliId, yukle]);

  const oturumuKapat = async () => {
    if (!oturum) return;
    await sessionService.finishSession(oturum.kayit_id, { sure_sn: oturum.sure_sn ?? 0 });
    await yukle(oturum.id);
  };

  // Tablo: analiz varsa ayrıntılı (mV, BPM, uyarılar), yoksa veritabanındaki skorlar
  const satirlar = useMemo(() => {
    if (analiz) return analiz.sorular;
    return (oturum?.sorular ?? []).map((s) => ({
      sira: s.sira, tur: s.tur, metin: s.metin, cevap: s.cevap, kart: s.kart ?? null, bozuk: !!s.bozuk,
      gsr_tepki_mv: null, nabiz_tepki_bpm: null, gsr_z: s.gsr_tepki ?? null, nabiz_z: s.nabiz_tepki ?? null, goruntu_z: null as number | null | undefined,
      skor: s.skor ?? null, tepki_var: s.tepki_var == null ? null : s.tepki_var === 1, uyarilar: [] as string[],
    }));
  }, [analiz, oturum]);

  if (yukleniyor && !oturum) {
    return <div className="py-12 text-center text-xs text-gray-400">Oturum analiz ediliyor…</div>;
  }
  if (hata && !oturum) {
    return <div className="py-12 text-center text-xs text-rose-600">{hata}</div>;
  }
  if (!oturum) {
    return (
      <div className="mx-auto mt-12 max-w-xl rounded-3xl border border-gray-100 bg-white p-12 text-center shadow-card">
        <Activity className="mx-auto mb-3 text-brand-orange" size={32} />
        <h3 className="text-base font-bold text-brand-navy">Oturum bulunamadı</h3>
        <p className="mt-1 text-xs text-gray-400">Özet için önce Yeni Oturum'dan bir test yapıp Durdur'a basın.</p>
      </div>
    );
  }

  const skor = oturum.yalan_skoru;
  const asillar = satirlar.filter((s) => s.tur === 'asil' && s.tepki_var !== null);
  const tepkiliAsil = asillar.filter((s) => s.tepki_var).length;
  const skorVar = typeof skor === 'number';
  const yuksek = skorVar && skor >= 60;
  const orta = skorVar && skor >= 40 && skor < 60;
  const kartRengi = !skorVar ? 'bg-gray-50 border-gray-200' : yuksek ? 'bg-rose-50/60 border-rose-200'
    : orta ? 'bg-amber-50/60 border-amber-200' : 'bg-emerald-50/60 border-emerald-200';
  const kal = analiz?.kalibrasyon;
  const kartModu = !!analiz?.kart_bulma || (oturum.sorular ?? []).some((q) => q.kart);
  const uyarilar = analiz?.uyarilar ?? [];

  return (
    <div className="max-w-6xl animate-fadeUp space-y-6">
      {/* Başlık + oturum seçimi */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <span className="mb-1 block text-xs font-bold uppercase tracking-[0.18em] text-brand-orange">
            ARAŞTIRMA ARAYÜZÜ / 03
          </span>
          <h1 className="text-3xl font-black tracking-tight text-brand-navy">Oturum Özeti ve Analiz</h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={seciliId ?? ''}
            onChange={(e) => {
              sessionStorage.setItem('sonOturumId', e.target.value);
              setSeciliId(Number(e.target.value));
            }}
            className="rounded-xl border border-gray-200 bg-white px-3 py-2 text-xs font-semibold text-brand-navy"
          >
            {[...oturumlar].reverse().map((o) => (
              <option key={o.id} value={o.id}>
                #{o.id} · {o.ad_soyad} · {new Date(o.baslangic * 1000).toLocaleString('tr-TR', { dateStyle: 'short', timeStyle: 'short' })}
                {o.durum === 'devam' ? ' (bitmemiş)' : ''}
              </option>
            ))}
          </select>
          <button
            onClick={() => seciliId != null && void yukle(seciliId)}
            disabled={yukleniyor}
            className="flex items-center gap-1.5 rounded-xl border border-gray-200 bg-white px-3 py-2 text-xs font-bold text-brand-navy hover:bg-gray-50 disabled:opacity-50 cursor-pointer"
          >
            <RefreshCw size={13} className={yukleniyor ? 'animate-spin' : ''} /> Yeniden analiz et
          </button>
        </div>
      </div>

      {oturum.durum === 'devam' && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-800">
          Bu oturum bitirilmemiş (Canlı Ölçüm'de Durdur'a basılmamış).
          <button onClick={oturumuKapat} className="rounded-lg bg-amber-600 px-3 py-1.5 font-bold text-white hover:bg-amber-700 cursor-pointer">
            Oturumu kapat
          </button>
        </div>
      )}
      {analizHatasi && (
        <div className="rounded-2xl border border-gray-200 bg-gray-50 px-4 py-3 text-xs text-gray-600">
          <strong>Analiz yapılamadı:</strong> {analizHatasi}
          {oturum.yalan_skoru != null && ' Aşağıda veritabanındaki son analiz sonucu gösteriliyor.'}
        </div>
      )}
      {uyarilar.length > 0 && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-800">
          <div className="mb-1 flex items-center gap-1.5 font-bold"><AlertTriangle size={14} /> Sonucun güvenilirliğini etkileyenler</div>
          <ul className="list-disc space-y-0.5 pl-5">{uyarilar.map((u) => <li key={u}>{u}</li>)}</ul>
        </div>
      )}

      {analiz?.kart_bulma && <KartSonucu sonuc={analiz.kart_bulma} oturumId={oturum.id} />}

      {/* Oturum bilgisi + skor */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <div className={`space-y-2 rounded-3xl border border-gray-100 bg-white p-6 shadow-card ${kartModu ? 'lg:col-span-3' : 'lg:col-span-2'}`}>
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-gray-400">
            <FileText size={16} className="text-brand-orange" /> Oturum #{oturum.id}
          </div>
          <h2 className="text-2xl font-black text-brand-navy">{oturum.ad_soyad}</h2>
          <p className="text-xs text-gray-500">
            {new Date(oturum.baslangic * 1000).toLocaleString('tr-TR')} · Süre {oturum.sure_sn ? zaman(oturum.sure_sn) : '--'} ·{' '}
            {oturum.soru_sayisi} soru
          </p>
          <div className="grid grid-cols-2 gap-3 border-t border-gray-100 pt-3 sm:grid-cols-4">
            <div>
              <div className="flex items-center gap-1 text-[11px] font-bold text-gray-400"><HeartPulse size={13} className="text-[#FB7C45]" /> Ort. nabız</div>
              <div className="text-lg font-black tabular-nums text-brand-navy">{sayi(oturum.ortalama_bpm, 0)} <span className="text-[11px] text-gray-400">BPM</span></div>
            </div>
            <div>
              <div className="flex items-center gap-1 text-[11px] font-bold text-gray-400"><Droplets size={13} className="text-[#4F8CFF]" /> Ort. GSR</div>
              <div className="text-lg font-black tabular-nums text-brand-navy">{sayi(oturum.ortalama_gsr, 0)} <span className="text-[11px] text-gray-400">mV</span></div>
            </div>
            <div>
              <div className="flex items-center gap-1 text-[11px] font-bold text-gray-400"><Gauge size={13} /> Normal nabız</div>
              <div className="text-lg font-black tabular-nums text-brand-navy">
                {sayi(oturum.normal_bpm, 0)}<span className="text-[11px] text-gray-400"> ±{sayi(oturum.normal_bpm_std, 0)}</span>
              </div>
            </div>
            <div>
              <div className="flex items-center gap-1 text-[11px] font-bold text-gray-400"><Gauge size={13} /> Normal GSR</div>
              <div className="text-lg font-black tabular-nums text-brand-navy">
                {sayi(oturum.normal_gsr, 0)}<span className="text-[11px] text-gray-400"> ±{sayi(oturum.normal_gsr_std, 0)} mV</span>
              </div>
            </div>
          </div>
          {kal && (
            <p className="text-[11px] text-gray-400">
              Normal değerler ilk sorudan önceki {sayi(kal.dinlenme_sn, 0)} saniyelik dinlenmeden hesaplandı.
            </p>
          )}
        </div>

        {!kartModu && (
        <div className={`flex flex-col justify-between rounded-3xl border p-6 shadow-card ${kartRengi}`}>
          <div>
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold uppercase tracking-wider text-gray-500">Tepki skoru</span>
              {yuksek ? <AlertTriangle size={18} className="text-rose-500" /> : <CheckCircle2 size={18} className="text-emerald-500" />}
            </div>
            <div className="mt-2 text-4xl font-black tabular-nums text-brand-navy">{skorVar ? Math.round(skor) : '--'}<span className="text-lg text-gray-400">/100</span></div>
            <div className="mt-1 text-xs font-semibold text-gray-600">
              {asillar.length ? `${asillar.length} asıl sorunun ${tepkiliAsil} tanesinde belirgin tepki` : 'Analiz edilmiş asıl soru yok'}
            </div>
          </div>
          <p className="mt-4 text-[11px] leading-relaxed text-gray-600">
            50 = asıl sorulara kontrol sorularıyla aynı düzeyde tepki. Yükseldikçe asıl sorulardaki tepki kontrol
            sorularınkinden daha güçlü.{' '}
            {analiz?.agirliklar
              ? analiz.goruntu_kullanildi
                ? `Hesaba katılan: GSR %${Math.round(analiz.agirliklar.gsr * 100)}, nabız %${Math.round(analiz.agirliklar.nabiz * 100)}, görüntü %${Math.round(analiz.agirliklar.goruntu * 100)}.`
                : 'Bu oturumda görüntü işleme kapalıydı; yalnızca GSR ve nabız kullanıldı.'
              : ''}
          </p>
        </div>
        )}
      </div>

      {/* Grafik */}
      <div className="rounded-3xl border border-gray-100 bg-white p-6 shadow-card">
        <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1">
          <Activity size={16} className="text-brand-orange" />
          <h3 className="text-base font-bold text-brand-navy">Sinyaller ve sorular</h3>
          <span className="flex items-center gap-1 text-[11px] text-gray-500"><span className="h-0.5 w-4 bg-[#4F8CFF]" /> GSR (mV, düşüş = terleme)</span>
          <span className="flex items-center gap-1 text-[11px] text-gray-500"><span className="h-0.5 w-4 bg-[#FB7C45]" /> Nabız (BPM)</span>
          <span className="text-[11px] text-gray-400">Kesikli çizgi: soru anı · gölge: tepkinin arandığı 1-6 sn</span>
        </div>
        {sinyal ? <SinyalGrafigi sinyal={sinyal} /> : (
          <p className="text-xs text-gray-400">Ölçüm dosyaları bu bilgisayarda olmadığı için grafik gösterilemiyor.</p>
        )}
      </div>

      {/* Görüntü işleme */}
      <GoruntuOturumOzeti oturumId={oturum.id} yenile={yenileme} />

      {/* Soru soru sonuçlar */}
      <div className="rounded-3xl border border-gray-100 bg-white p-6 shadow-card">
        <div className="mb-4 flex items-center gap-2">
          <ListChecks size={16} className="text-brand-orange" />
          <h3 className="text-base font-bold text-brand-navy">Soru soru tepkiler</h3>
          {kartModu && (
            <span className="ml-auto text-[11px] text-gray-400">
              Skor = 0,33 × GSR z + 0,67 × nabız düşüşü z (diğer kart sorularına göre); bozuk ve ısınma soruları sayılmaz
            </span>
          )}
          {analiz && !kartModu && (
            <span className="ml-auto text-[11px] text-gray-400">
              Asıl soru eşiği: skor ≥ {sayi(analiz.asil_esigi, 1)}
              {analiz.kontrol_ortalama_skor != null && ` (kontrol ort. ${sayi(analiz.kontrol_ortalama_skor, 1)})`}
            </span>
          )}
        </div>
        {satirlar.length === 0 ? (
          <p className="text-xs text-gray-400">Bu oturumda soru sorulmamış.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="text-[11px] uppercase tracking-wider text-gray-400">
                  <th className="pb-3 font-bold">#</th>
                  <th className="pb-3 font-bold">Tür</th>
                  <th className="pb-3 font-bold">Soru</th>
                  <th className="pb-3 font-bold">{kartModu ? 'Durum' : 'Cevap'}</th>
                  <th className="pb-3 text-right font-bold">GSR tepki</th>
                  <th className="pb-3 text-right font-bold">{kartModu ? 'Nabız (z: düşüş)' : 'Nabız'}</th>
                  <th className="pb-3 text-right font-bold">Görüntü</th>
                  <th className="pb-3 text-right font-bold">Skor</th>
                  <th className="pb-3 pl-4 font-bold">Sonuç</th>
                </tr>
              </thead>
              <tbody>
                {satirlar.map((s) => (
                  <tr key={s.sira} className="border-t border-gray-100 align-top">
                    <td className="py-3 font-mono text-xs text-gray-400">{s.sira}</td>
                    <td className="py-3">
                      {kartModu ? (
                        <span className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ${s.kart ? TUR_RENK.asil : TUR_RENK.notr}`}>{s.kart ? 'Kart' : 'Isınma'}</span>
                      ) : (
                        <span className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ${TUR_RENK[s.tur]}`}>{TUR_ETIKET[s.tur]}</span>
                      )}
                    </td>
                    <td className="py-3 pr-3 text-brand-navy">
                      {s.metin}
                      {s.uyarilar.length > 0 && <div className="mt-0.5 text-[11px] text-amber-700">{s.uyarilar.join(' · ')}</div>}
                    </td>
                    <td className="py-3 text-xs text-gray-600">
                      {kartModu ? (s.bozuk ? <span className="font-bold text-rose-600">Bozuk</span> : '--')
                        : s.cevap === 'evet' ? 'Evet' : s.cevap === 'hayir' ? 'Hayır' : '--'}
                    </td>
                    <td className="py-3 text-right tabular-nums text-gray-600">
                      {s.gsr_tepki_mv != null ? `${sayi(s.gsr_tepki_mv)} mV` : ''}
                      <div className="text-[11px] text-gray-400">z {sayi(s.gsr_z)}</div>
                    </td>
                    <td className="py-3 text-right tabular-nums text-gray-600">
                      {s.nabiz_tepki_bpm != null ? `${s.nabiz_tepki_bpm > 0 ? '+' : ''}${sayi(s.nabiz_tepki_bpm)}` : '--'}
                      <div className="text-[11px] text-gray-400">z {sayi(s.nabiz_z)}</div>
                    </td>
                    <td className="py-3 text-right tabular-nums text-gray-600">
                      {s.goruntu_z != null ? <span className="text-[11px] text-gray-400">z {sayi(s.goruntu_z)}</span> : '--'}
                    </td>
                    <td className="py-3 text-right font-bold tabular-nums text-brand-navy">{sayi(s.skor)}</td>
                    <td className="py-3 pl-4">
                      {kartModu ? (
                        s.tepki_var ? (
                          <span className="rounded-full bg-orange-100 px-2.5 py-1 text-[11px] font-bold text-brand-orange">En güçlü kart</span>
                        ) : <span className="text-xs text-gray-400">{s.skor == null ? 'Sayılmadı' : '--'}</span>
                      ) : s.tepki_var == null ? (
                        <span className="text-xs text-gray-400">Ölçülemedi</span>
                      ) : s.tepki_var ? (
                        <span className={`rounded-full px-2.5 py-1 text-[11px] font-bold ${s.tur === 'asil' ? 'bg-rose-100 text-rose-700' : 'bg-amber-100 text-amber-700'}`}>
                          Tepki var
                        </span>
                      ) : (
                        <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-bold text-emerald-700">Tepki yok</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <footer className="pt-2 text-[11px] text-gray-400">
        Bu sistem yalanı değil stres tepkisini ölçer. Sonuçlar araştırma amaçlıdır; tıbbi veya adli kesinlik taşımaz.
      </footer>
    </div>
  );
};

export default SessionSummary;
