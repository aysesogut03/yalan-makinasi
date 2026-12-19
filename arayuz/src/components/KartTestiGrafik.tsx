import React, { useState } from 'react';
import type { KartOlayi, KartSinyali, PencereGosterimi } from '../services/kartTesti';

// Kart testi grafikleri (Oturum Özeti'ndeki SinyalGrafigi ile aynı çizim dili). Yalnızca gösterim
// içindir: tahmin her zaman backend'de veri hattının koduyla hesaplanır.

const GSR = '#4F8CFF';
const NABIZ = '#FB7C45';
export const KART_RENK = ['#EE6C4D', '#4F8CFF', '#2DD4A7', '#a855f7', '#eab308'];

const zaman = (sn: number) => `${String(Math.floor(sn / 60)).padStart(2, '0')}:${String(Math.floor(sn % 60)).padStart(2, '0')}`;
const yol = (pts: [number, number][]) => pts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ');
const olcek = (vals: number[]) => {
  if (!vals.length) return { min: 0, max: 1 };
  const min = Math.min(...vals), max = Math.max(...vals);
  const pay = (max - min) * 0.08 || 1;
  return { min: min - pay, max: max + pay };
};

// Grafikte aşama çizgisi olarak gösterilen olaylar; kesilmeler kırmızı işaretle
const ASAMA: Record<string, (a: string | null) => string> = {
  kalibrasyon: () => 'Kalibrasyon',
  tur: (a) => `Tur ${a}`,
  mola: () => 'Mola',
  bitis: () => 'Bitiş',
};
const KESILME: Record<string, string> = {
  veri_kesildi: 'Veri kesildi',
  elektrot_kesildi: 'Elektrot çıktı',
  nabiz_kesildi: 'Nabız kesildi',
  telefon_koptu: 'Telefon koptu',
};

// --- Testin tamamı: GSR + nabız, kart anları kesikli çizgi, aşamalar ve kesilmeler ---
export const KartTestiGrafigi: React.FC<{ sinyal: KartSinyali; olaylar: KartOlayi[] }> = ({ sinyal, olaylar }) => {
  const W = 900, H = 260, PL = 48, PR = 44, PT = 30, PB = 28;
  const { bas } = sinyal;
  // Test açılmadan önceki pay (backend 30 sn ekler) çizilmez
  const gsr = sinyal.gsr.filter((p) => p[0] >= 0);
  const nabiz = sinyal.nabiz.filter((p) => p[0] >= 0);
  const kartlar = sinyal.gosterimler.map((g) => ({ ...g, x: Number(g.t) - bas }));
  const olay = olaylar.map((o) => ({ ...o, x: o.t - bas })).filter((o) => o.x >= 0);
  const tMax = Math.max(gsr.length ? gsr[gsr.length - 1][0] : 0, ...kartlar.map((k) => k.x + 10), ...olay.map((o) => o.x), 10);
  const x = (t: number) => PL + (t / tMax) * (W - PL - PR);
  const g = olcek(gsr.map((p) => p[1]));
  const n = olcek(nabiz.map((p) => p[1]));
  const yG = (v: number) => PT + (1 - (v - g.min) / (g.max - g.min)) * (H - PT - PB);
  const yN = (v: number) => PT + (1 - (v - n.min) / (n.max - n.min)) * (H - PT - PB);
  const adim = tMax > 600 ? 120 : tMax > 240 ? 60 : 30;
  const isaretler = Array.from({ length: Math.floor(tMax / adim) + 1 }, (_, i) => i * adim);

  // Birbirine çok yakın aşamalarda (ör. kısa mola) yalnızca ilkinin adı yazılır, çizgiler kalır
  let sonYazi = -Infinity;
  const asamalar = olay.filter((o) => ASAMA[o.tur]).map((o) => {
    const yazili = x(o.x) - sonYazi > 60;
    if (yazili) sonYazi = x(o.x);
    return { ...o, yazili };
  });

  if (!gsr.length) return <p className="text-xs text-gray-400">Bu testte grafik için GSR ölçümü yok.</p>;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Kart testi GSR ve nabız grafiği">
      {isaretler.map((t) => (
        <g key={t}>
          <line x1={x(t)} x2={x(t)} y1={PT} y2={H - PB} stroke="rgba(148,163,184,0.15)" />
          <text x={x(t)} y={H - 8} textAnchor="middle" fontSize="11" fill="#94a3b8">{zaman(t)}</text>
        </g>
      ))}
      {[g.min, (g.min + g.max) / 2, g.max].map((v) => (
        <text key={v} x={PL - 6} y={yG(v) + 4} textAnchor="end" fontSize="11" fill={GSR}>{v.toFixed(0)}</text>
      ))}
      {nabiz.length > 0 && [n.min, (n.min + n.max) / 2, n.max].map((v) => (
        <text key={v} x={W - PR + 6} y={yN(v) + 4} fontSize="11" fill={NABIZ}>{v.toFixed(0)}</text>
      ))}
      {asamalar.map((o, i) => (
        <g key={`a${i}`}>
          <line x1={x(o.x)} x2={x(o.x)} y1={PT - 12} y2={H - PB} stroke="#131B31" strokeWidth="1" opacity="0.35" />
          {o.yazili && <text x={x(o.x) + 3} y={PT - 4} fontSize="10" fontWeight="700" fill="#131B31" opacity="0.6">{ASAMA[o.tur](o.ayrinti)}</text>}
        </g>
      ))}
      {kartlar.map((k, i) => {
        const sayilan = k.sira > 0 && !k.iptal;
        const renk = sayilan ? '#EE6C4D' : '#94a3b8';
        return (
          <g key={i}>
            {sayilan && <rect x={x(k.x + 1)} width={Math.max(1, x(k.x + 6) - x(k.x + 1))} y={PT} height={H - PT - PB} fill={renk} opacity={0.08} />}
            <line x1={x(k.x)} x2={x(k.x)} y1={PT} y2={H - PB} stroke={renk} strokeWidth="1.3" strokeDasharray="4 3" />
            <text x={x(k.x) + 2} y={PT + 11} fontSize="10" fontWeight="700" fill={renk}>{k.sira > 0 ? k.sira : 'T'}</text>
          </g>
        );
      })}
      {olay.filter((o) => KESILME[o.tur]).map((o, i) => (
        <g key={`k${i}`}>
          <title>{KESILME[o.tur]}</title>
          <line x1={x(o.x)} x2={x(o.x)} y1={PT} y2={H - PB} stroke="#e11d48" strokeWidth="1.5" />
          <circle cx={x(o.x)} cy={PT} r="4" fill="#e11d48" />
        </g>
      ))}
      <path d={yol(gsr.map((p) => [x(p[0]), yG(p[1])]))} fill="none" stroke={GSR} strokeWidth="1.8" />
      {nabiz.length > 1 && (
        <path d={yol(nabiz.map((p) => [x(p[0]), yN(p[1])]))} fill="none" stroke={NABIZ} strokeWidth="1.4" opacity="0.8" />
      )}
    </svg>
  );
};

// Her kartın, sayılan gösterimlerinde, kart öncesi pencereye göre değişiminin ortalaması (yalnızca çizim)
const ortalamaEgri = (gosterimler: PencereGosterimi[], alan: 'gsr' | 'nabiz', izgara: number[], once: [number, number]) => {
  const egriler = gosterimler.map((g) => {
    const seri = g[alan];
    const taban = seri.filter((v, i) => v != null && izgara[i] >= once[0] && izgara[i] <= once[1]) as number[];
    if (!taban.length) return null;
    const ort = taban.reduce((a, b) => a + b, 0) / taban.length;
    return seri.map((v) => (v == null ? null : v - ort));
  }).filter(Boolean) as (number | null)[][];
  if (!egriler.length) return null;
  return izgara.map((_, i) => {
    const d = egriler.map((e) => e[i]).filter((v) => v != null) as number[];
    return d.length ? d.reduce((a, b) => a + b, 0) / d.length : null;
  });
};

const Pencere: React.FC<{
  baslik: string; birim: string; renk: string; izgara: number[];
  once: [number, number]; sonra: [number, number];
  egriler: { kart: string; renk: string; kalin: boolean; deger: (number | null)[] }[];
}> = ({ baslik, birim, renk, izgara, once, sonra, egriler }) => {
  const W = 440, H = 220, PL = 40, PR = 22, PT = 12, PB = 26;
  const t0 = izgara[0], t1 = izgara[izgara.length - 1];
  const x = (t: number) => PL + ((t - t0) / (t1 - t0)) * (W - PL - PR);
  const s = olcek(egriler.flatMap((e) => e.deger.filter((v) => v != null) as number[]));
  const y = (v: number) => PT + (1 - (v - s.min) / (s.max - s.min)) * (H - PT - PB);
  const parcalar = (deger: (number | null)[]) => {
    const sonuc: [number, number][][] = [[]];
    deger.forEach((v, i) => (v == null ? sonuc.push([]) : sonuc[sonuc.length - 1].push([x(izgara[i]), y(v)])));
    return sonuc.filter((p) => p.length > 1);
  };
  return (
    <div>
      <div className="mb-1 text-[11px] font-bold uppercase tracking-wider text-gray-400">{baslik} <span className="normal-case">({birim})</span></div>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={`${baslik} kart penceresi`}>
        <rect x={x(once[0])} width={x(once[1]) - x(once[0])} y={PT} height={H - PT - PB} fill="#94a3b8" opacity="0.12" />
        <rect x={x(sonra[0])} width={x(sonra[1]) - x(sonra[0])} y={PT} height={H - PT - PB} fill={renk} opacity="0.12" />
        {[-6, -3, 0, 3, 6, 9].filter((t) => t >= t0 && t <= t1).map((t) => (
          <text key={t} x={x(t)} y={H - 8} textAnchor="middle" fontSize="11" fill="#94a3b8">{t > 0 ? `+${t}` : t} sn</text>
        ))}
        {s.min < 0 && s.max > 0 && <line x1={PL} x2={W - PR} y1={y(0)} y2={y(0)} stroke="rgba(148,163,184,0.35)" />}
        {[s.min, s.max].map((v) => (
          <text key={v} x={PL - 6} y={y(v) + 4} textAnchor="end" fontSize="11" fill="#94a3b8">{v > 0 ? '+' : ''}{v.toFixed(1)}</text>
        ))}
        <line x1={x(0)} x2={x(0)} y1={PT} y2={H - PB} stroke="#131B31" strokeWidth="1.2" strokeDasharray="4 3" />
        {egriler.map((e) => parcalar(e.deger).map((p, i) => (
          <path key={`${e.kart}${i}`} d={yol(p)} fill="none" stroke={e.renk} strokeWidth={e.kalin ? 2.8 : 1.4} opacity={e.kalin ? 1 : 0.75} />
        )))}
      </svg>
    </div>
  );
};

// --- Kart pencereleri: kart anı (0) çevresinde -6…+9 sn. Tek gösterim ya da beş kartın ortalaması ---
type Egri = { kart: string; renk: string; kalin: boolean; deger: (number | null)[] };

export const KartPencereleri: React.FC<{ sinyal: KartSinyali; kartlar: string[]; tahmin?: string | null; bitti: boolean }> = ({ sinyal, kartlar, tahmin, bitti }) => {
  const [secim, setSecim] = useState<number | null>(null);   // null = ortalama (bitince) / son gösterim (sürerken)
  const hazirlar = sinyal.gosterimler.filter((g) => g.hazir);
  const sayilan = hazirlar.filter((g) => g.sira > 0 && !g.iptal);
  const { izgara, pencereler: p } = sinyal;
  const tek = secim != null ? hazirlar[secim] : bitti ? null : hazirlar[hazirlar.length - 1];
  const renk = (kart: string) => KART_RENK[Math.max(0, kartlar.indexOf(kart)) % KART_RENK.length];
  const egriler = (alan: 'gsr' | 'nabiz', once: [number, number]): Egri[] =>
    (tek ? [{ kart: tek.kart, liste: [tek] }] : kartlar.map((kart) => ({ kart, liste: sayilan.filter((g) => g.kart === kart) })))
      .map(({ kart, liste }) => ({ kart, renk: renk(kart), kalin: kart === tahmin || !!tek, deger: ortalamaEgri(liste, alan, izgara, once) }))
      .filter((e) => e.deger) as Egri[];

  if (!hazirlar.length) return <p className="text-xs text-gray-400">Henüz penceresi tamamlanan kart gösterimi yok (kart anından 9 sn sonra hazır olur).</p>;

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2">
        <select
          value={secim ?? ''}
          onChange={(e) => setSecim(e.target.value === '' ? null : Number(e.target.value))}
          className="rounded-xl border border-gray-200 bg-white px-3 py-2 text-xs font-semibold text-brand-navy"
        >
          <option value="">{bitti ? 'Beş kartın ortalaması' : 'Son gösterim'}</option>
          {hazirlar.map((g, i) => (
            <option key={i} value={i}>
              Tur {g.tur} · {g.sira > 0 ? `${g.sira}. kart` : 'tampon'} · {g.kart}{g.iptal ? ' (sayılmaz)' : ''}
            </option>
          ))}
        </select>
        {tek ? (
          <span className="text-[11px] text-gray-500">
            <b className="capitalize text-brand-navy">{tek.kart}</b>
            {tek.gsr_tepki != null && ` · GSR tepkisi ${tek.gsr_tepki.toFixed(1)} mV`}
            {tek.nabiz_tepki != null && ` · nabız tepkisi ${tek.nabiz_tepki > 0 ? '+' : ''}${tek.nabiz_tepki.toFixed(1)} BPM`}
            {tek.iptal ? ' · tahmine girmez' : ''}
          </span>
        ) : kartlar.map((k) => (
          <span key={k} className={`flex items-center gap-1 text-[11px] capitalize ${k === tahmin ? 'font-bold text-brand-navy' : 'text-gray-500'}`}>
            <span className="h-0.5 w-4" style={{ background: renk(k) }} /> {k}
            <span className="text-gray-400">({sayilan.filter((g) => g.kart === k).length})</span>
          </span>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Pencere baslik="GSR değişimi" birim="mV, düşüş = terleme" renk={GSR} izgara={izgara}
                 once={p.gsr_once} sonra={p.gsr_sonra} egriler={egriler('gsr', p.gsr_once)} />
        <Pencere baslik="Nabız değişimi" birim="BPM" renk={NABIZ} izgara={izgara}
                 once={p.nabiz_once} sonra={p.nabiz_sonra} egriler={egriler('nabiz', p.nabiz_once)} />
      </div>
    </div>
  );
};
