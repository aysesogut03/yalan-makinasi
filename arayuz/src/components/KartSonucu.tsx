import React, { useEffect, useState } from 'react';
import { AlertTriangle, Spade } from 'lucide-react';
import { sessionService, KartBulmaSonucu } from '../services/api';

// Kart bulma testinin sonucu: en güçlü tepkinin çıktığı kart ve bütün kartların sıralaması.
// Sonuç "yalan söyledi" diye değil, "en güçlü tepki bu kartta" diye yazılır. Test sonunda kişi
// kartını açar; operatör gerçek kartı seçer ve isabet (doğru mu, değilse kaçıncı sırada) kaydedilir.

export const KartSonucu: React.FC<{ sonuc: KartBulmaSonucu; oturumId: number }> = ({ sonuc, oturumId }) => {
  const [gercek, setGercek] = useState<string | null>(sonuc.gercek_kart);
  const [hata, setHata] = useState('');
  useEffect(() => setGercek(sonuc.gercek_kart), [sonuc.gercek_kart, oturumId]);

  const kaydet = async (kart: string | null) => {
    setHata('');
    try {
      await sessionService.setRealCard(oturumId, kart);
      setGercek(kart);
    } catch {
      setHata('Gerçek kart kaydedilemedi. Backend sunucusu açık mı?');
    }
  };

  const puanli = sonuc.siralama.filter((o) => o.ortalama != null);
  const enBuyuk = Math.max(...puanli.map((o) => o.ortalama as number), 0);
  const enKucuk = Math.min(...puanli.map((o) => o.ortalama as number), 0);
  const genislik = (v: number | null) =>
    v == null || enBuyuk === enKucuk ? 0 : Math.max(4, Math.round(((v - enKucuk) / (enBuyuk - enKucuk)) * 100));
  const gercekSira = gercek ? sonuc.siralama.find((o) => o.kart === gercek)?.sira : undefined;
  const dogru = gercek != null && gercek === sonuc.tahmin;

  return (
    <div className="rounded-3xl border border-orange-200 bg-gradient-to-br from-orange-50 to-white p-6 shadow-card">
      <div className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-wider text-gray-500">
        <Spade size={15} className="text-brand-orange" /> Kart bulma sonucu
      </div>
      {sonuc.tahmin ? (
        <>
          <div className="mt-2 text-sm font-semibold text-gray-600">En güçlü tepki bu kartta:</div>
          <div className="text-4xl font-black capitalize text-brand-navy">{sonuc.tahmin}</div>
        </>
      ) : (
        <div className="mt-2 text-sm font-semibold text-gray-600">Hiçbir kart puanlanamadı.</div>
      )}

      {sonuc.sadece_gsr && (
        <div className="mt-3 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          <AlertTriangle size={14} className="mt-0.5 shrink-0" />
          Nabız verisi yetersizdi; sonuç yalnızca GSR ile hesaplandı.
        </div>
      )}

      <ol className="mt-4 space-y-1.5">
        {sonuc.siralama.map((o) => (
          <li key={o.kart} className="flex items-center gap-3 text-sm">
            <span className="w-5 font-mono text-xs text-gray-400">{o.sira}.</span>
            <span className={`w-24 truncate capitalize ${o.sira === 1 ? 'font-black text-brand-navy' : 'text-gray-600'}`}>{o.kart}</span>
            <div className="h-2 flex-1 overflow-hidden rounded-full bg-gray-100">
              <div className={`h-full rounded-full ${o.sira === 1 ? 'bg-brand-orange' : 'bg-gray-300'}`} style={{ width: `${genislik(o.ortalama)}%` }} />
            </div>
            <span className="w-12 text-right font-mono text-xs tabular-nums text-gray-500">{o.ortalama != null ? o.ortalama.toFixed(2) : '--'}</span>
            <span className="w-24 text-right text-[11px] text-gray-400">
              {o.gecerli_soru}/{o.soru_sayisi} soru{o.bozuk_soru ? ` · ${o.bozuk_soru} bozuk` : ''}
            </span>
            {gercek === o.kart && <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-700">Gerçek kart</span>}
          </li>
        ))}
      </ol>
      <p className="mt-2 text-[11px] text-gray-400">
        Skor: kartın sorularındaki tepkinin, kişinin diğer kart sorularına göre ne kadar güçlü olduğu (z-skoru, turların ortalaması).
        {sonuc.fark != null && ` 1. ile 2. kart arasındaki fark: ${sonuc.fark.toFixed(2)}.`}
      </p>

      {/* Kişi kartını açınca */}
      <div className="mt-4 border-t border-orange-100 pt-4">
        <div className="mb-2 text-xs font-bold text-brand-navy">Kişi kartını açsın. Gerçek kart hangisi?</div>
        <div className="flex flex-wrap gap-2">
          {sonuc.siralama.map((o) => (
            <button
              key={o.kart}
              type="button"
              onClick={() => void kaydet(gercek === o.kart ? null : o.kart)}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold capitalize transition cursor-pointer ${gercek === o.kart ? 'bg-brand-navy text-white' : 'bg-white text-gray-600 ring-1 ring-gray-200 hover:bg-gray-50'}`}
            >
              {o.kart}
            </button>
          ))}
        </div>
        {gercek && (
          <div className={`mt-3 rounded-xl px-3 py-2 text-sm font-bold ${dogru ? 'bg-emerald-50 text-emerald-700' : 'bg-gray-100 text-gray-700'}`}>
            {dogru ? 'Doğru: sistem kartı buldu.' : `Yanlış: gerçek kart ${gercekSira ?? '?'}. sırada çıktı.`}
          </div>
        )}
        {hata && <p className="mt-2 text-xs text-rose-600">{hata}</p>}
      </div>

      <p className="mt-4 text-[11px] leading-relaxed text-gray-500">
        Sistem yalanı değil vücudun tepkisini ölçer ve her seferinde doğru kartı bulmaz (beklenen isabet yaklaşık %56,
        rastgele tahmin %20). Sonuç gösteri ve araştırma amaçlıdır.
      </p>
    </div>
  );
};

export default KartSonucu;
