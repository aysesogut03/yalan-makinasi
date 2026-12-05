import React from 'react';
import { CheckCircle2, Gauge, AlertTriangle } from 'lucide-react';
import { KalibrasyonDurumu, NABIZSIZ_TEKLIF_SN, OTURMA_SURESI } from '../services/kalibrasyon';
import type { NormalDegerler } from '../services/api';

const deger = (v: number | null | undefined, std: number | null | undefined, birim: string) =>
  v == null ? '--' : `${Math.round(v)}${std != null ? ` ± ${Math.round(std)}` : ''} ${birim}`;

// Canlı Ölçüm'deki kalibrasyon kartı: süre yalnızca sinyal temizken ilerler; ilerlemiyorsa nedeni yazar.
// Kalibrasyon bitince kişinin normal (ortalama) değerlerini gösterir.

export const KalibrasyonKarti: React.FC<{ k: KalibrasyonDurumu; normal?: NormalDegerler | null; kaydedilemedi?: string }> = ({ k, normal, kaydedilemedi }) => {
  if (k.asama === 'tamam') {
    return (
      <div className="rounded-2xl border border-emerald-200 bg-emerald-50 px-5 py-4 text-xs font-medium text-emerald-800">
        <div className="flex items-center gap-2">
          <CheckCircle2 size={16} />
          Kalibrasyon tamamlandı ({k.sayilan} sn temiz ölçüm{k.nabizsiz && ', nabızsız'}). Sorulara geçebilirsiniz.
        </div>
        {normal ? (
          <div className="mt-3 flex flex-wrap gap-3">
            <div className="rounded-xl bg-white px-4 py-2">
              <div className="text-[10px] font-bold uppercase tracking-wider text-gray-400">Ortalama GSR</div>
              <div className="text-lg font-black tabular-nums text-brand-navy">{deger(normal.ortalama_gsr ?? normal.normal_gsr, normal.normal_gsr_std, 'mV')}</div>
            </div>
            <div className="rounded-xl bg-white px-4 py-2">
              <div className="text-[10px] font-bold uppercase tracking-wider text-gray-400">Ortalama nabız</div>
              <div className="text-lg font-black tabular-nums text-brand-navy">{deger(normal.ortalama_bpm ?? normal.normal_bpm, normal.normal_bpm_std, 'BPM')}</div>
            </div>
            <p className="basis-full text-[11px] text-emerald-900/70">
              Kişinin kalibrasyondaki ortalama değerleri ve doğal dalgalanması. Her sorudaki tepki bu değerlere göre ölçülür.
            </p>
          </div>
        ) : !kaydedilemedi ? (
          <div className="mt-2 text-[11px] text-emerald-900/70">Normal değerler hesaplanıyor…</div>
        ) : null}
        {kaydedilemedi && <div className="mt-2 font-bold text-rose-700">{kaydedilemedi}</div>}
      </div>
    );
  }

  const oran = k.asama === 'olcuyor' ? k.sayilan / k.hedef : 0;
  const baslik =
    k.asama === 'olcuyor' ? `Kalibrasyon: ${k.hedef - k.sayilan} sn kaldı`
      : k.asama === 'oturuyor' ? `Sinyal oturuyor (${OTURMA_SURESI - k.oturma} sn)`
        : 'Kalibrasyon için sinyal bekleniyor';

  return (
    <div className={`rounded-2xl border px-5 py-4 shadow-card ${k.neden ? 'border-amber-200 bg-amber-50' : 'border-gray-100 bg-white'}`}>
      <div className="flex flex-wrap items-center gap-3">
        <span className={`flex h-9 w-9 items-center justify-center rounded-xl ${k.neden ? 'bg-amber-100 text-amber-700' : 'bg-orange-50 text-brand-orange'}`}>
          {k.neden ? <AlertTriangle size={18} /> : <Gauge size={18} />}
        </span>
        <div className="min-w-0 flex-1">
          <div className="text-sm font-black text-brand-navy">{baslik}</div>
          <div className="text-xs text-gray-600">
            {k.neden
              ? <><b className="text-amber-800">{k.neden}</b> Sinyal düzelince sayım devam eder; birkaç saniyeden uzun kesintide baştan başlar.</>
              : 'Kişi sakin otursun, konuşmasın ve elini kıpırdatmasın.'}
          </div>
        </div>
        {k.neden?.startsWith('Nabız') && k.nabizYokSn >= NABIZSIZ_TEKLIF_SN && (
          <button
            type="button"
            onClick={k.nabizsizDevam}
            className="rounded-xl border border-amber-300 bg-white px-3 py-2 text-[11px] font-bold text-amber-800 hover:bg-amber-100 cursor-pointer"
            title="Nabız sensörü çalışmıyorsa yalnızca GSR ile kalibre edilir; nabız tepkisi analize girmez"
          >
            Nabız olmadan devam et
          </button>
        )}
      </div>
      <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-gray-100">
        <div className="h-full rounded-full bg-brand-orange transition-all duration-700" style={{ width: `${Math.round(oran * 100)}%` }} />
      </div>
    </div>
  );
};

export default KalibrasyonKarti;
