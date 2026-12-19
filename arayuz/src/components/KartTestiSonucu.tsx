import React from 'react';
import { AlertTriangle, Spade } from 'lucide-react';
import { GUVEN_ETIKET, KartTestiSonucu as Sonuc } from '../services/kartTesti';

// Kart testinin sonucu: en güçlü tepkinin çıktığı kart, güven, sıralama. Sonuç "yalan" diye değil
// "en güçlü tepki bu kartta" diye yazılır. Bütün sayılar backend'den (veri hattının değerlendirmesi)
// gelir; burada hesaplanan tek şey çubukların genişliğidir. Bu ekran telefonda hiç gösterilmez.

const KALITE: Record<string, string> = {
  uygun: 'uygun', zayif: 'zayıf', guvenilmez: 'güvenilmez', uretilmis: 'üretilmiş atım', olculemedi: 'ölçülemedi',
};
const sayi = (v: number | null | undefined, b = 2) => (typeof v === 'number' && Number.isFinite(v) ? v.toFixed(b) : '--');

export const KartTestiSonucu: React.FC<{
  sonuc: Sonuc;
  gizli: string | null;
  onGizli: (kart: string | null) => void;
  bekliyor?: boolean;
}> = ({ sonuc, gizli, onGizli, bekliyor }) => {
  const puanli = sonuc.kartlar.filter((k) => k.skor != null);
  const enBuyuk = Math.max(...puanli.map((k) => k.skor as number), 0);
  const enKucuk = Math.min(...puanli.map((k) => k.skor as number), 0);
  const genislik = (v: number | null) =>
    v == null || enBuyuk === enKucuk ? 0 : Math.max(4, Math.round(((v - enKucuk) / (enBuyuk - enKucuk)) * 100));
  const guven = sonuc.guven ? GUVEN_ETIKET[sonuc.guven] : null;
  const kaliteSorunu = [
    sonuc.gsr_kalitesi && sonuc.gsr_kalitesi !== 'uygun' && `GSR kalitesi ${KALITE[sonuc.gsr_kalitesi] ?? sonuc.gsr_kalitesi}`,
    sonuc.nabiz_kalitesi && sonuc.nabiz_kalitesi !== 'uygun' && `nabız kalitesi ${KALITE[sonuc.nabiz_kalitesi] ?? sonuc.nabiz_kalitesi}`,
  ].filter(Boolean) as string[];

  return (
    <div className="rounded-3xl border border-orange-200 bg-gradient-to-br from-orange-50 to-white p-6 shadow-card">
      <div className="flex flex-wrap items-center gap-2 text-[11px] font-bold uppercase tracking-wider text-gray-500">
        <Spade size={15} className="text-brand-orange" /> Kart testi sonucu
        {guven && <span className={`ml-auto rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ${guven.renk}`}>Güven: {guven.ad}</span>}
      </div>
      {sonuc.tahmin ? (
        <>
          <div className="mt-2 text-sm font-semibold text-gray-600">En güçlü tepki bu kartta:</div>
          <div className="text-4xl font-black capitalize text-brand-navy">{sonuc.tahmin}</div>
          <div className="mt-1 text-xs text-gray-500">
            1. ile 2. kart arasındaki fark {sayi(sonuc.fark)}
            {guven && ` · denemelerde bu güven grubunda isabet ${guven.yuzde}`}
            {sonuc.sayilan_soru != null && ` · ${sonuc.sayilan_soru} kart gösterimi sayıldı`}
          </div>
        </>
      ) : (
        <div className="mt-2 text-sm font-semibold text-gray-600">Hiçbir kart puanlanamadı.</div>
      )}

      {kaliteSorunu.length > 0 && (
        <div className="mt-3 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          <AlertTriangle size={14} className="mt-0.5 shrink-0" />
          Kayıtta {kaliteSorunu.join(', ')}; sonuca daha az güvenin.
        </div>
      )}

      <ol className="mt-4 space-y-1.5">
        {sonuc.kartlar.map((k, i) => (
          <li key={k.kart} className="flex items-center gap-3 text-sm">
            <span className="w-5 font-mono text-xs text-gray-400">{i + 1}.</span>
            <span className={`w-20 truncate capitalize ${i === 0 && k.skor != null ? 'font-black text-brand-navy' : 'text-gray-600'}`}>{k.kart}</span>
            <div className="h-2 flex-1 overflow-hidden rounded-full bg-gray-100">
              <div className={`h-full rounded-full ${i === 0 && k.skor != null ? 'bg-brand-orange' : 'bg-gray-300'}`} style={{ width: `${genislik(k.skor)}%` }} />
            </div>
            <span className="w-12 text-right font-mono text-xs tabular-nums text-gray-500">{sayi(k.skor)}</span>
            <span className="hidden w-40 text-right text-[11px] text-gray-400 sm:inline">
              GSR z {sayi(k.gsr_z, 1)} · nabız z {sayi(k.nabiz_z, 1)} · {k.soru_sayisi} kez
            </span>
            <span className="w-20 text-right">
              {gizli === k.kart && <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-700">Gerçek kart</span>}
            </span>
          </li>
        ))}
      </ol>
      <p className="mt-2 text-[11px] text-gray-400">
        Skor: kartın tepkisinin diğer dört karta göre ne kadar güçlü olduğu (z, GSR %33 + nabız %67). Görüntü işleme sonuca katılmaz (ağırlık 0); aşağıda ayrıca gösterilir.
      </p>

      <div className="mt-4 grid grid-cols-2 gap-3 border-t border-orange-100 pt-4 sm:grid-cols-5">
        {[
          ['Yalnız GSR sırası', sonuc.gsr_siralama?.join(', ')],
          ['Yalnız nabız sırası', sonuc.nabiz_siralama?.join(', ')],
          ['3. tur sonunda tahmin', sonuc.tahmin_3tur],
          ['5. tur sonunda tahmin', sonuc.tahmin_5tur],
          ['Yalnız görüntü sırası (tahmine katılmaz)', sonuc.goruntu_siralama?.join(', ')],
        ].map(([ad, deger]) => (
          <div key={ad}>
            <div className="text-[11px] font-bold text-gray-400">{ad}</div>
            <div className="text-xs font-semibold capitalize text-brand-navy">{deger || '--'}</div>
          </div>
        ))}
      </div>

      {/* Kişi kartını açınca */}
      <div className="mt-4 border-t border-orange-100 pt-4">
        <div className="mb-2 text-xs font-bold text-brand-navy">Kişi kartını açsın. Gerçek kart hangisi?</div>
        <div className="flex flex-wrap gap-2">
          {sonuc.kartlar.map((k) => (
            <button
              key={k.kart}
              type="button"
              disabled={bekliyor}
              onClick={() => onGizli(gizli === k.kart ? null : k.kart)}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold capitalize transition cursor-pointer disabled:opacity-50 ${gizli === k.kart ? 'bg-brand-navy text-white' : 'bg-white text-gray-600 ring-1 ring-gray-200 hover:bg-gray-50'}`}
            >
              {k.kart}
            </button>
          ))}
        </div>
        {gizli && sonuc.gizli_sira != null && (
          <div className={`mt-3 rounded-xl px-3 py-2 text-sm font-bold ${sonuc.dogru ? 'bg-emerald-50 text-emerald-700' : 'bg-gray-100 text-gray-700'}`}>
            {sonuc.dogru ? 'Tahmin doğru: gerçek kart 1. sırada.' : `Tahmin tutmadı: gerçek kart ${sonuc.gizli_sira}. sırada.`}
            <span className="ml-2 text-xs font-medium opacity-70">
              (yalnız GSR ile {sonuc.gsr_sira ?? '--'}., yalnız nabızla {sonuc.nabiz_sira ?? '--'}.)
            </span>
          </div>
        )}
      </div>
    </div>
  );
};
