import React, { useState } from 'react';
import { GORUNTU_OLAY, degisimYazisi } from '../services/kartTesti';
import type { GoruntuOlayi, KartOlayi, KartSinyali, PencereGosterimi } from '../services/kartTesti';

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
  const W = 900, PL = 48, PR = 44, PT = 30, PB = 28;
  const { bas } = sinyal;
  // Görüntü bandı (tahmine girmez): grafiğin altında olay işaretleri, yüzün görünmediği anlar gri
  const gSeri = sinyal.goruntu?.seri ?? [];
  const BANT = gSeri.length ? 30 : 0;
  const H = 260 + BANT, ALT = 260 - PB;
  // Test açılmadan önceki pay (backend 30 sn ekler) çizilmez
  const gsr = sinyal.gsr.filter((p) => p[0] >= 0);
  const nabiz = sinyal.nabiz.filter((p) => p[0] >= 0);
  const kartlar = sinyal.gosterimler.map((g) => ({ ...g, x: Number(g.t) - bas }));
  const olay = olaylar.map((o) => ({ ...o, x: o.t - bas })).filter((o) => o.x >= 0);
  const tMax = Math.max(gsr.length ? gsr[gsr.length - 1][0] : 0, ...kartlar.map((k) => k.x + 10), ...olay.map((o) => o.x), 10);
  const x = (t: number) => PL + (t / tMax) * (W - PL - PR);
  const g = olcek(gsr.map((p) => p[1]));
  const n = olcek(nabiz.map((p) => p[1]));
  const yG = (v: number) => PT + (1 - (v - g.min) / (g.max - g.min)) * (ALT - PT);
  const yN = (v: number) => PT + (1 - (v - n.min) / (n.max - n.min)) * (ALT - PT);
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
          <line x1={x(t)} x2={x(t)} y1={PT} y2={ALT} stroke="rgba(148,163,184,0.15)" />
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
          <line x1={x(o.x)} x2={x(o.x)} y1={PT - 12} y2={ALT} stroke="#131B31" strokeWidth="1" opacity="0.35" />
          {o.yazili && <text x={x(o.x) + 3} y={PT - 4} fontSize="10" fontWeight="700" fill="#131B31" opacity="0.6">{ASAMA[o.tur](o.ayrinti)}</text>}
        </g>
      ))}
      {kartlar.map((k, i) => {
        const sayilan = k.sira > 0 && !k.iptal;
        const renk = sayilan ? '#EE6C4D' : '#94a3b8';
        return (
          <g key={i}>
            {sayilan && <rect x={x(k.x + 1)} width={Math.max(1, x(k.x + 6) - x(k.x + 1))} y={PT} height={ALT - PT} fill={renk} opacity={0.08} />}
            <line x1={x(k.x)} x2={x(k.x)} y1={PT} y2={ALT} stroke={renk} strokeWidth="1.3" strokeDasharray="4 3" />
            <text x={x(k.x) + 2} y={PT + 11} fontSize="10" fontWeight="700" fill={renk}>{k.sira > 0 ? k.sira : 'T'}</text>
          </g>
        );
      })}
      {olay.filter((o) => KESILME[o.tur]).map((o, i) => (
        <g key={`k${i}`}>
          <title>{KESILME[o.tur]}</title>
          <line x1={x(o.x)} x2={x(o.x)} y1={PT} y2={ALT} stroke="#e11d48" strokeWidth="1.5" />
          <circle cx={x(o.x)} cy={PT} r="4" fill="#e11d48" />
        </g>
      ))}
      {BANT > 0 && (
        <g>
          <text x={PL - 6} y={ALT + 19} textAnchor="end" fontSize="10" fill="#94a3b8">Görüntü</text>
          <rect x={PL} width={W - PL - PR} y={ALT + 8} height={16} rx="3" fill="#f8fafc" />
          {gSeri.filter((p) => !p[1] && p[0] <= tMax).map((p, i) => (
            <rect key={`y${i}`} x={x(p[0])} width={Math.max(1, x(1) - x(0))} y={ALT + 8} height={16} fill="#cbd5e1" />
          ))}
          {(sinyal.goruntu?.olaylar ?? []).filter((o) => o[0] <= tMax).map((o, i) => (
            <line key={`g${i}`} x1={x(o[0])} x2={x(o[0])} y1={ALT + 10} y2={ALT + 22} stroke={GORUNTU_OLAY[o[1]]?.renk ?? '#94a3b8'} strokeWidth="1.5" />
          ))}
        </g>
      )}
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

const isaretliSn = (t: number) => (t > 0 ? `+${t}` : `${t}`);
const aralik = (a: [number, number]) => `${isaretliSn(a[0])}…${isaretliSn(a[1])} sn`;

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
        <text x={(x(once[0]) + x(once[1])) / 2} y={PT + 11} textAnchor="middle" fontSize="10" fontWeight="700" fill="#64748b">{aralik(once)}</text>
        <text x={(x(sonra[0]) + x(sonra[1])) / 2} y={PT + 11} textAnchor="middle" fontSize="10" fontWeight="700" fill={renk}>{aralik(sonra)}</text>
        {[-8, -6, -3, 0, 3, 6, 9].filter((t) => t >= t0 && t <= t1).map((t) => (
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

// --- Görüntü olayları penceresi (tahmine girmez): her satırda kart anına göre olay işaretleri ---
type GoruntuSatiri = { ad: string; renk: string; olaylar: [number, GoruntuOlayi][]; gosterim: number; deger: string; toparlanma: number | null };

const GoruntuPenceresi: React.FC<{ izgara: number[]; once: [number, number]; sirasinda?: [number, number]; sonra: [number, number]; satirlar: GoruntuSatiri[] }> = ({ izgara, once, sirasinda, sonra, satirlar }) => {
  const W = 900, PL = 90, PR = 20, SATIR = 22, PT = 6, PB = 24;
  const H = PT + satirlar.length * SATIR + PB;
  const t0 = izgara[0], t1 = izgara[izgara.length - 1];
  const x = (t: number) => PL + ((t - t0) / (t1 - t0)) * (W - PL - PR);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Görüntü olayları kart penceresi">
      <rect x={x(once[0])} width={x(once[1]) - x(once[0])} y={PT} height={H - PT - PB} fill="#94a3b8" opacity="0.12" />
      {sirasinda && <rect x={x(sirasinda[0])} width={x(sirasinda[1]) - x(sirasinda[0])} y={PT} height={H - PT - PB} fill="#eab308" opacity="0.12" />}
      <rect x={x(sonra[0])} width={x(sonra[1]) - x(sonra[0])} y={PT} height={H - PT - PB} fill="#a855f7" opacity="0.10" />
      {[-8, -6, -3, 0, 3, 6, 9].filter((t) => t >= t0 && t <= t1).map((t) => (
        <text key={t} x={x(t)} y={H - 8} textAnchor="middle" fontSize="11" fill="#94a3b8">{t > 0 ? `+${t}` : t} sn</text>
      ))}
      <line x1={x(0)} x2={x(0)} y1={PT} y2={H - PB} stroke="#131B31" strokeWidth="1.2" strokeDasharray="4 3" />
      {satirlar.map((r, i) => {
        const y = PT + i * SATIR;
        return (
          <g key={r.ad}>
            <text x={PL - 8} y={y + 15} textAnchor="end" fontSize="11" fontWeight="700" fill={r.renk} style={{ textTransform: 'capitalize' }}>{r.ad}</text>
            <line x1={PL} x2={W - PR} y1={y + SATIR - 1} y2={y + SATIR - 1} stroke="rgba(148,163,184,0.15)" />
            {r.olaylar.map((o, j) => (
              <line key={j} x1={x(o[0])} x2={x(o[0])} y1={y + 4} y2={y + SATIR - 4} stroke={GORUNTU_OLAY[o[1]]?.renk ?? '#94a3b8'}
                    strokeWidth="2" opacity={r.gosterim > 1 ? 0.6 : 1} />
            ))}
          </g>
        );
      })}
    </svg>
  );
};

const GoruntuTablosu: React.FC<{ satirlar: GoruntuSatiri[]; bolgeler: { ad: string; renk: string; a: [number, number] }[] }> = ({ satirlar, bolgeler }) => (
  <div className="mt-3 overflow-x-auto">
    <table className="w-full text-xs">
      <thead>
        <tr className="text-[11px] text-gray-400">
          <th className="py-1 pr-3 text-left font-bold">Kart</th>
          {bolgeler.map((b) => (
            <th key={b.ad} className="px-3 py-1 text-center font-bold">
              <span className="mr-1 inline-block h-2 w-2 rounded-sm align-middle" style={{ background: b.renk, opacity: 0.6 }} />
              {b.ad} <span className="font-normal">({isaretliSn(b.a[0])}…{isaretliSn(b.a[1])} sn)</span>
            </th>
          ))}
          <th className="px-3 py-1 text-center font-bold">Toparlanma <span className="font-normal">(tüm olaylar)</span></th>
        </tr>
      </thead>
      <tbody>
        {satirlar.map((r) => (
          <tr key={r.ad} className="border-t border-gray-100">
            <td className="py-1.5 pr-3 font-bold capitalize" style={{ color: r.renk }}>{r.ad}</td>
            {bolgeler.map((b) => {
              const icinde = r.olaylar.filter((o) => o[0] >= b.a[0] && o[0] < b.a[1]);
              const hiz = r.gosterim ? icinde.length / ((b.a[1] - b.a[0]) * r.gosterim) : 0;
              const turler = (Object.keys(GORUNTU_OLAY) as GoruntuOlayi[])
                .map((k) => ({ k, n: icinde.filter((o) => o[1] === k).length })).filter((t) => t.n > 0);
              return (
                <td key={b.ad} className="px-3 py-1.5 text-center align-top">
                  <div><b className="text-brand-navy">{icinde.length} olay</b> <span className="text-gray-400">({hiz.toFixed(2)}/sn)</span></div>
                  <div className="mt-0.5 flex flex-wrap justify-center gap-x-2 text-[11px]">
                    {turler.length ? turler.map((t) => (
                      <span key={t.k} style={{ color: GORUNTU_OLAY[t.k].renk }}>{GORUNTU_OLAY[t.k].ad.toLocaleLowerCase('tr')} {t.n}</span>
                    )) : <span className="text-gray-300">olay yok</span>}
                  </div>
                </td>
              );
            })}
            <td className="px-3 py-1.5 text-center font-semibold text-brand-navy">
              {r.toparlanma == null ? 'yüz görünmedi' : `${isaretli(r.toparlanma, 2)}/sn`}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);

const isaretli = (v: number | null | undefined, b: number) => (v == null ? '--' : `${v > 0 ? '+' : ''}${v.toFixed(b)}`);

// --- Kart pencereleri: kart anı (0) çevresinde -8…+9 sn. Tek gösterim ya da beş kartın ortalaması ---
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

  const goruntuVar = (sinyal.goruntu?.seri.length ?? 0) > 0;
  const goruntuSatirlari: GoruntuSatiri[] = tek
    ? [{ ad: tek.kart, renk: renk(tek.kart), olaylar: tek.goruntu_olaylari ?? [], gosterim: 1,
         toparlanma: tek.goruntu_tepki?.olay ?? null,
         deger: tek.goruntu_tepki ? `kart sırası ${isaretli(tek.goruntu_tepki.olay_sirasinda, 2)} · sonrası ${isaretli(tek.goruntu_tepki.olay_sonra, 2)} olay/sn · hareket ${isaretli(tek.goruntu_tepki.hareket, 3)}` : 'yüz görünmedi' }]
    : kartlar.map((kart) => {
        const liste = sayilan.filter((g) => g.kart === kart);
        const tepkiler = liste.map((g) => g.goruntu_tepki).filter(Boolean) as NonNullable<PencereGosterimi['goruntu_tepki']>[];
        const ort = tepkiler.length ? tepkiler.reduce((a, t) => a + t.olay, 0) / tepkiler.length : null;
        return { ad: kart, renk: renk(kart), olaylar: liste.flatMap((g) => g.goruntu_olaylari ?? []), gosterim: liste.length, toparlanma: ort,
                 deger: ort == null ? 'yüz görünmedi' : `ort. toparlanma ${isaretli(ort, 2)}/sn (${tepkiler.length})` };
      });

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
            {tek.gsr_tepki != null && ` · GSR ${degisimYazisi(tek.gsr_tepki, 'mV')}${tek.gsr_tepki > 0 ? ' (terleme)' : ''}`}
            {tek.nabiz_tepki != null && ` · nabız ${degisimYazisi(tek.nabiz_tepki, 'BPM')}`}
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
      {goruntuVar && (
        <div className="mt-5">
          <div className="mb-1 flex flex-wrap items-center gap-x-4 gap-y-1">
            <span className="text-[11px] font-bold uppercase tracking-wider text-gray-400">Görüntü olayları <span className="normal-case">(tahmine katılmaz)</span></span>
            {(Object.keys(GORUNTU_OLAY) as GoruntuOlayi[]).map((k) => (
              <span key={k} className="flex items-center gap-1 text-[11px] text-gray-500">
                <span className="h-3 w-0.5" style={{ background: GORUNTU_OLAY[k].renk }} /> {GORUNTU_OLAY[k].ad}
              </span>
            ))}
          </div>
          <GoruntuPenceresi izgara={izgara} once={p.goruntu_once} sirasinda={p.goruntu_sirasinda} sonra={p.goruntu_sonra} satirlar={goruntuSatirlari} />
          <GoruntuTablosu satirlar={goruntuSatirlari} bolgeler={[
            { ad: 'Önce (taban)', renk: '#94a3b8', a: p.goruntu_once },
            ...(p.goruntu_sirasinda ? [{ ad: 'Kart ekranda', renk: '#eab308', a: p.goruntu_sirasinda }] : []),
            { ad: 'Kart sonrası', renk: '#a855f7', a: p.goruntu_sonra },
          ]} />
          <p className="mt-2 text-[11px] text-gray-400">
            Her hücre: o bölgedeki toplam olay{tek ? '' : ' (kartın 5 gösteriminin toplamı)'}, parantezde saniyede kaç olay (bölgeler farklı uzunlukta, bunu kıyaslayın); altında türlere göre dağılımı. Toparlanma = kart sonrası eksi kart ekranda, saniyede olay.
            Kart ekrandayken göz kırpma azalır, kart gidince artar (toparlanma). Görüntü tahmine katılmaz.
          </p>
        </div>
      )}
    </div>
  );
};
