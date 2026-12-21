import React from 'react';
import { AlertTriangle, Spade } from 'lucide-react';
import { GUVEN_ETIKET, KartTestiSonucu as Sonuc, degisimYazisi } from '../services/kartTesti';

// Kart testinin sonucu: en güçlü tepkinin çıktığı kart, güven, sıralama. Sonuç "yalan" diye değil
// "en güçlü tepki bu kartta" diye yazılır. Bütün sayılar backend'den (veri hattının değerlendirmesi)
// gelir; burada hesaplanan tek şey çubukların genişliğidir. Bu ekran telefonda hiç gösterilmez.

const KALITE: Record<string, string> = {
  uygun: 'uygun', zayif: 'zayıf', guvenilmez: 'güvenilmez', uretilmis: 'üretilmiş atım', olculemedi: 'ölçülemedi',
};
const FARK_OLCEGI = 1.2;   // fark çubuğunun sağ ucu (üstü uca yapışır)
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
  const gecersiz = sonuc.gecersiz ?? [];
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
      {gecersiz.length > 0 ? (
        <div className="mt-3 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          <div className="flex items-center gap-1.5 text-sm font-black">
            <AlertTriangle size={16} /> TEST GEÇERSİZ, tahmin verilmez:
          </div>
          <ul className="mt-1.5 list-disc space-y-0.5 pl-5">
            {gecersiz.map((neden) => <li key={neden}>{neden}</li>)}
          </ul>
          <p className="mt-2 font-semibold">Sensörü düzeltip testi yeniden yapın.</p>
        </div>
      ) : sonuc.tahmin ? (
        <div className="mt-2 flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="text-sm font-semibold text-gray-600">En güçlü tepki bu kartta:</div>
            <div className="text-4xl font-black capitalize text-brand-navy">{sonuc.tahmin}</div>
            <div className="mt-1 text-xs text-gray-500">
              {guven && `Denemelerde bu güven grubunda isabet ${guven.yuzde}`}
              {sonuc.sayilan_soru != null && ` · ${sonuc.sayilan_soru} kart gösterimi sayıldı`}
            </div>
          </div>
          {/* 1. ile 2. kartın skor farkı: güven buna göre belirlenir (fark < 0,3 düşük, 0,3-0,7 orta, ≥ 0,7 yüksek) */}
          {sonuc.fark != null && (
            <div className="w-full max-w-xs rounded-2xl bg-white px-4 py-3 ring-1 ring-orange-100">
              <div className="flex items-baseline justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-gray-400">1. ile 2. kart arası fark</span>
                <span className="text-2xl font-black tabular-nums text-brand-navy">{sayi(sonuc.fark)}</span>
              </div>
              <div className="relative mt-2 h-2 rounded-full bg-gradient-to-r from-gray-200 via-amber-200 to-emerald-300">
                <span className="absolute top-1/2 h-4 w-1 -translate-y-1/2 rounded-full bg-brand-navy"
                      style={{ left: `calc(${Math.min(100, (sonuc.fark / FARK_OLCEGI) * 100)}% - 2px)` }} />
              </div>
              <div className="relative mt-1 h-3 text-[10px] tabular-nums text-gray-400">
                <span className="absolute left-0">0</span>
                <span className="absolute -translate-x-1/2" style={{ left: `${(0.3 / FARK_OLCEGI) * 100}%` }}>0,3</span>
                <span className="absolute -translate-x-1/2" style={{ left: `${(0.7 / FARK_OLCEGI) * 100}%` }}>0,7</span>
                <span className="absolute right-0">{FARK_OLCEGI}+</span>
              </div>
              <div className="mt-1 text-[11px] capitalize text-gray-500">
                {sonuc.kartlar[0]?.kart} {sayi(sonuc.skor1)} · {sonuc.kartlar[1]?.kart} {sayi(sonuc.skor2)}
              </div>
            </div>
          )}
        </div>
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
            <span className={`w-20 truncate capitalize ${gecersiz.length === 0 && i === 0 && k.skor != null ? 'font-black text-brand-navy' : 'text-gray-600'}`}>{k.kart}</span>
            <div className="h-2 flex-1 overflow-hidden rounded-full bg-gray-100">
              <div className={`h-full rounded-full ${gecersiz.length === 0 && i === 0 && k.skor != null ? 'bg-brand-orange' : 'bg-gray-300'}`} style={{ width: `${genislik(k.skor)}%` }} />
            </div>
            <span className="w-12 text-right font-mono text-xs tabular-nums text-gray-500">{sayi(k.skor)}</span>
            <span className="w-14 text-right font-mono text-[11px] tabular-nums text-gray-400" title="Bir üstteki karttan skor farkı">
              {i > 0 && k.skor != null && sonuc.kartlar[i - 1].skor != null ? `−${((sonuc.kartlar[i - 1].skor as number) - k.skor).toFixed(2)}` : ''}
            </span>
            <span className="hidden w-48 text-right text-[11px] leading-tight text-gray-400 sm:inline">
              GSR z {sayi(k.gsr_z, 1)} · nabız z {sayi(k.nabiz_z, 1)} · {k.soru_sayisi} kez
              <br />ort. GSR {degisimYazisi(k.gsr_mv, 'mV')} · nabız {degisimYazisi(k.nabiz_bpm, 'BPM')}
            </span>
            <span className="w-20 text-right">
              {gizli === k.kart && <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-700">Gerçek kart</span>}
            </span>
          </li>
        ))}
      </ol>
      <p className="mt-2 text-[11px] text-gray-400">
        Skor: kartın tepkisinin diğer dört karta göre ne kadar güçlü olduğu (z, GSR %33 + nabız %67). Sağdaki gri sayı: bir üstteki karttan fark. Görüntü işleme sonuca katılmaz (ağırlık 0); aşağıda ayrıca gösterilir.
      </p>

      <div className="mt-4 grid grid-cols-2 gap-3 border-t border-orange-100 pt-4 sm:grid-cols-4">
        {[
          ['Yalnız GSR sırası', sonuc.gsr_siralama?.join(', ')],
          ['Yalnız nabız sırası', sonuc.nabiz_siralama?.join(', ')],
        ].map(([ad, deger]) => (
          <div key={ad}>
            <div className="text-[11px] font-bold text-gray-400">{ad}</div>
            <div className="text-xs font-semibold capitalize text-brand-navy">{deger || '--'}</div>
          </div>
        ))}
        <div className="col-span-2">
          <div className="text-[11px] font-bold text-gray-400">Her tur sonunda tahmin</div>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {(sonuc.tur_tahminleri ?? [
              ...(sonuc.tahmin_3tur !== undefined ? [{ tur: 3, tahmin: sonuc.tahmin_3tur }] : []),
              ...(sonuc.tahmin_5tur !== undefined ? [{ tur: 5, tahmin: sonuc.tahmin_5tur }] : []),
            ]).map((t) => (
              <span key={t.tur}
                    className={`rounded-lg px-2 py-1 text-xs font-semibold capitalize ${gizli && t.tahmin === gizli ? 'bg-emerald-100 text-emerald-800' : 'bg-gray-100 text-brand-navy'}`}>
                <span className="font-bold text-gray-400">{t.tur}. tur</span> {t.tahmin || '--'}
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* Kişi kartını açınca */}
      <div className="mt-4 border-t border-orange-100 pt-4">
        <div className="mb-2 text-xs font-bold text-brand-navy">Şimdi kişi kartını söylesin. Gerçek kart hangisi?</div>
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
