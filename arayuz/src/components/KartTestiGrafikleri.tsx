import React from 'react';
import { Activity, Spade } from 'lucide-react';
import { KartTestiGrafigi, KartPencereleri } from './KartTestiGrafik';
import type { KartOlayi, KartSinyali } from '../services/kartTesti';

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
