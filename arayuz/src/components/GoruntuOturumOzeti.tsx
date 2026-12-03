import React, { useEffect, useState } from 'react';
import { ScanFace } from 'lucide-react';
import { SoruTuru } from '../services/api';
import { BOLGE_ETIKET, GoruntuAnalizi, goruntuService } from '../services/goruntu';

// Oturum Özeti sayfasındaki görüntü işleme bölümü: ifade skoru ve göz kırpma grafiği,
// soru soru görüntü tepkisi. Analiz backend'de (backend/goruntu.py).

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

const GoruntuGrafigi: React.FC<{ analiz: GoruntuAnalizi }> = ({ analiz }) => {
  const soruZamanlari = analiz.sorular;
  const W = 900, H = 200, PL = 40, PR = 44, PT = 16, PB = 28;
  const { seri } = analiz;
  const tMax = Math.max(seri.length ? seri[seri.length - 1].t : 0, ...soruZamanlari.map((s) => s.t + 10), 10);
  const x = (t: number) => PL + (t / tMax) * (W - PL - PR);
  const yS = (v: number) => PT + (1 - v) * (H - PT - PB);
  const kirpmalar = seri.map((p) => p.kirpma).filter((v): v is number => typeof v === 'number');
  const kMax = Math.max(30, ...kirpmalar);
  const yK = (v: number) => PT + (1 - v / kMax) * (H - PT - PB);
  // Boşluklu çizgi: yüz yokken ya da kalibrasyonda değer null, çizgi orada kesilir
  const yol = (pts: (readonly [number, number] | null)[]) => {
    let d = '', ac = false;
    for (const p of pts) {
      if (!p) { ac = false; continue; }
      d += `${ac ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)} `;
      ac = true;
    }
    return d;
  };
  const adim = tMax > 600 ? 120 : tMax > 240 ? 60 : 30;
  const isaretler = Array.from({ length: Math.floor(tMax / adim) + 1 }, (_, i) => i * adim);
  const [p0, p1] = analiz.pencere_sn;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="İfade skoru ve göz kırpma grafiği">
      {isaretler.map((t) => (
        <g key={t}>
          <line x1={x(t)} x2={x(t)} y1={PT} y2={H - PB} stroke="rgba(148,163,184,0.15)" />
          <text x={x(t)} y={H - 8} textAnchor="middle" fontSize="11" fill="#94a3b8">{zaman(t)}</text>
        </g>
      ))}
      {[0, 0.5, 1].map((v) => (
        <text key={v} x={PL - 6} y={yS(v) + 4} textAnchor="end" fontSize="11" fill="#EE6C4D">{v.toFixed(1)}</text>
      ))}
      <line x1={PL} x2={W - PR} y1={yS(0.5)} y2={yS(0.5)} stroke="#f43f5e" strokeOpacity="0.25" strokeDasharray="3 4" />
      {[0, kMax / 2, kMax].map((v) => (
        <text key={v} x={W - PR + 6} y={yK(v) + 4} fontSize="11" fill="#4F8CFF">{v.toFixed(0)}</text>
      ))}
      {/* yüz görünmeyen saniyeler */}
      {seri.map((p, i) => !p.yuz && (
        <rect key={`y${i}`} x={x(p.t) - 1} width={Math.max(2, (W - PL - PR) / tMax)} y={H - PB - 4} height={4} fill="#cbd5e1" />
      ))}
      {soruZamanlari.map((s) => (
        <g key={s.sira}>
          <rect x={x(s.t + p0)} width={Math.max(1, x(s.t + p1) - x(s.t + p0))} y={PT} height={H - PT - PB}
                fill={TUR_CIZGI[s.tur]} opacity={s.tepki_var ? 0.14 : 0.05} />
          <line x1={x(s.t)} x2={x(s.t)} y1={PT} y2={H - PB} stroke={TUR_CIZGI[s.tur]} strokeWidth="1.5" strokeDasharray="4 3" />
          <text x={x(s.t) + 3} y={PT + 11} fontSize="11" fontWeight="700" fill={TUR_CIZGI[s.tur]}>{s.sira}</text>
        </g>
      ))}
      <path d={yol(seri.map((p) => (typeof p.kirpma === 'number' && p.yuz ? [x(p.t), yK(p.kirpma)] as const : null)))}
            fill="none" stroke="#4F8CFF" strokeWidth="1.4" opacity="0.7" />
      <path d={yol(seri.map((p) => (typeof p.skor === 'number' ? [x(p.t), yS(p.skor)] as const : null)))}
            fill="none" stroke="#EE6C4D" strokeWidth="2" />
    </svg>
  );
};

export const GoruntuOturumOzeti: React.FC<{ oturumId: number; yenile?: number }> = ({ oturumId, yenile }) => {
  const [analiz, setAnaliz] = useState<GoruntuAnalizi | null>(null);
  const [hata, setHata] = useState('');

  useEffect(() => {
    let iptal = false;
    setAnaliz(null);
    setHata('');
    goruntuService.oturumAnalizi(oturumId)
      .then((a) => { if (!iptal) setAnaliz(a); })
      .catch(() => { if (!iptal) setHata('Görüntü analizi alınamadı.'); });
    return () => { iptal = true; };
  }, [oturumId, yenile]);

  const baslik = (
    <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1">
      <ScanFace size={16} className="text-brand-orange" />
      <h3 className="text-base font-bold text-brand-navy">Görüntü işleme</h3>
      {analiz && analiz.satir_sayisi > 0 && (
        <>
          <span className="flex items-center gap-1 text-[11px] text-gray-500"><span className="h-0.5 w-4 bg-[#EE6C4D]" /> İfade skoru (0-1)</span>
          <span className="flex items-center gap-1 text-[11px] text-gray-500"><span className="h-0.5 w-4 bg-[#4F8CFF]" /> Göz kırpma (/dk)</span>
          <span className="text-[11px] text-gray-400">Gölge: tepkinin arandığı {analiz.pencere_sn[0]}-{analiz.pencere_sn[1]} sn · gri: yüz görünmedi</span>
        </>
      )}
    </div>
  );

  if (hata || !analiz) {
    return (
      <div className="rounded-3xl border border-gray-100 bg-white p-6 shadow-card">
        {baslik}
        <p className="text-xs text-gray-400">{hata || 'Görüntü analizi yükleniyor…'}</p>
      </div>
    );
  }
  if (analiz.satir_sayisi === 0) {
    return (
      <div className="rounded-3xl border border-gray-100 bg-white p-6 shadow-card">
        {baslik}
        <p className="text-xs text-gray-400">Bu oturumda görüntü işleme açık değildi; yüz değeri kaydedilmedi.</p>
      </div>
    );
  }

  return (
    <div className="space-y-5 rounded-3xl border border-gray-100 bg-white p-6 shadow-card">
      {baslik}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        {[
          ['Ort. ifade skoru', sayi(analiz.ortalama.ifade_skoru, 2), ''],
          ['Normal ifade', sayi(analiz.normal.ifade_skoru, 2), `±${sayi(analiz.normal.ifade_skoru_std, 2)}`],
          ['Ort. göz kırpma', sayi(analiz.ortalama.kirpma_dk, 0), '/dk'],
          ['Yüz görünme', analiz.yuz_orani != null ? `%${Math.round(analiz.yuz_orani * 100)}` : '--', ''],
          ['Asıl soruda tepki', analiz.asil_soru ? `${analiz.tepkili_asil}/${analiz.asil_soru}` : '--', ''],
        ].map(([etiket, deger, ek]) => (
          <div key={etiket}>
            <div className="text-[11px] font-bold text-gray-400">{etiket}</div>
            <div className="text-lg font-black tabular-nums text-brand-navy">{deger}<span className="text-[11px] text-gray-400"> {ek}</span></div>
          </div>
        ))}
      </div>

      <GoruntuGrafigi analiz={analiz} />

      {analiz.sorular.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="text-[11px] uppercase tracking-wider text-gray-400">
                <th className="pb-3 font-bold">#</th>
                <th className="pb-3 font-bold">Tür</th>
                <th className="pb-3 font-bold">Soru</th>
                <th className="pb-3 text-right font-bold">İfade</th>
                <th className="pb-3 text-right font-bold">Kırpma</th>
                <th className="pb-3 text-right font-bold">Bakış / mikro</th>
                <th className="pb-3 pl-4 font-bold">Olaylar</th>
                <th className="pb-3 pl-4 font-bold">Sonuç</th>
              </tr>
            </thead>
            <tbody>
              {analiz.sorular.map((s) => (
                <tr key={s.sira} className="border-t border-gray-100 align-top">
                  <td className="py-3 font-mono text-xs text-gray-400">{s.sira}</td>
                  <td className="py-3">
                    <span className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ${TUR_RENK[s.tur]}`}>{TUR_ETIKET[s.tur]}</span>
                  </td>
                  <td className="py-3 pr-3 text-brand-navy">
                    {s.metin}
                    {s.uyarilar.length > 0 && <div className="mt-0.5 text-[11px] text-amber-700">{s.uyarilar.join(' · ')}</div>}
                  </td>
                  <td className="py-3 text-right tabular-nums text-gray-600">
                    {sayi(s.ifade_skoru, 2)}
                    <div className="text-[11px] text-gray-400">z {sayi(s.ifade_z)}</div>
                  </td>
                  <td className="py-3 text-right tabular-nums text-gray-600">
                    {sayi(s.kirpma_dk, 0)}
                    <div className="text-[11px] text-gray-400">z {sayi(s.kirpma_z)}</div>
                  </td>
                  <td className="py-3 text-right tabular-nums text-gray-600">{s.bakis_kacirma ?? '--'} / {s.mikro_ifade ?? '--'}</td>
                  <td className="py-3 pl-4 text-[11px] text-gray-600">
                    {[
                      s.yuze_dokunma && `yüze dokunma${s.dokunma_bolgesi ? ` (${BOLGE_ETIKET[s.dokunma_bolgesi] ?? s.dokunma_bolgesi})` : ''}`,
                      s.bas_jesti && `baş: ${s.bas_jesti === 'evet' ? 'evet' : 'hayır'}`,
                    ].filter(Boolean).join(' · ') || '--'}
                  </td>
                  <td className="py-3 pl-4">
                    {s.tepki_var == null ? (
                      <span className="text-xs text-gray-400">Ölçülemedi</span>
                    ) : s.tepki_var ? (
                      <span className={`rounded-full px-2.5 py-1 text-[11px] font-bold ${s.tur === 'asil' ? 'bg-rose-100 text-rose-700' : 'bg-amber-100 text-amber-700'}`}>
                        Artış var
                      </span>
                    ) : (
                      <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-bold text-emerald-700">Artış yok</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-[11px] leading-relaxed text-gray-400">
        Normal değerler ilk asıl sorudan önceki {analiz.normal.satir} saniyeden alındı. "Artış var": sorudan sonraki ifade skoru
        normalin {analiz.esik_z} standart sapma üstünde. Görüntü z-skoru, tepki skoruna GSR ve nabızla birlikte %20 ağırlıkla katılır; tek başına karar vermez.
      </p>
    </div>
  );
};

export default GoruntuOturumOzeti;
