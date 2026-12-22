import React, { useEffect, useState } from 'react';
import { ChevronRight, Spade } from 'lucide-react';
import { GUVEN_ETIKET, kartTestiService } from '../services/kartTesti';
import type { KayitliKartTesti } from '../services/kartTesti';

// Oturum Geçmişi'ndeki kart testleri listesi. Kart testleri oturumlardan ayrı tabloda tutulur
// (kişi adla değil kodla). Satıra tıklayınca testin sonucu Oturum Özeti'nde açılır.
// 'suruyor' kalmış eski testler sistem kapanınca yarım kalmıştır
const DURUM_ADI: Record<string, string> = { bitti: 'Bitti', iptal: 'Durduruldu', suruyor: 'Bitmedi' };
const tarih = (sn: number) => new Date(sn * 1000).toLocaleString('tr-TR', { dateStyle: 'short', timeStyle: 'short' });

export const KartTestleriListesi: React.FC<{ onAc?: (kayitId: string) => void }> = ({ onAc }) => {
  const [testler, setTestler] = useState<KayitliKartTesti[] | null>(null);
  const [hata, setHata] = useState(false);
  useEffect(() => {
    kartTestiService.liste().then(setTestler).catch(() => setHata(true));
  }, []);
  const bilinen = (testler ?? []).filter((t) => t.durum === 'bitti' && t.gizli_kart);

  return (
    <div className="rounded-3xl border border-gray-100 bg-white p-6 shadow-card">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 text-base font-bold text-brand-navy">
          <Spade size={16} className="text-brand-orange" /> Kart testleri
        </h3>
        {testler && (
          <span className="text-xs font-bold text-gray-500">
            {testler.length} test · gerçek kartı bilinen {bilinen.length} · doğru {bilinen.filter((t) => t.dogru === 1).length}
          </span>
        )}
      </div>
      {hata ? (
        <div className="py-8 text-center text-xs text-gray-400">Kart testleri alınamadı.</div>
      ) : testler == null ? (
        <div className="py-8 text-center text-xs text-gray-400">Yükleniyor...</div>
      ) : testler.length === 0 ? (
        <div className="py-8 text-center text-xs text-gray-400">Henüz kart testi yok.</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-gray-100 text-[11px] uppercase tracking-wider text-gray-400">
                <th className="pb-3 font-bold">Tarih</th>
                <th className="pb-3 font-bold">Kişi</th>
                <th className="pb-3 font-bold">Tur</th>
                <th className="pb-3 font-bold">Durum</th>
                <th className="pb-3 font-bold">Tahmin</th>
                <th className="pb-3 font-bold">Güven</th>
                <th className="pb-3 font-bold">Gerçek kart</th>
                <th className="pb-3 font-bold">Sonuç</th>
                {onAc && <th className="pb-3" />}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {testler.map((t) => (
                <tr key={t.kayit_id} onClick={() => onAc?.(t.kayit_id)}
                    className={`transition hover:bg-gray-50/70 ${onAc ? 'cursor-pointer' : ''}`}>
                  <td className="py-3 font-mono text-xs text-gray-500">{tarih(t.baslangic)}</td>
                  <td className="py-3 font-bold text-brand-navy">{t.kisi_kodu}</td>
                  <td className="py-3 text-gray-600">{t.tur_sayisi}</td>
                  <td className="py-3 text-xs text-gray-500">{DURUM_ADI[t.durum] ?? t.durum}</td>
                  <td className="py-3 font-semibold capitalize text-brand-navy">{t.tahmin ?? '--'}</td>
                  <td className="py-3 text-xs text-gray-500">{t.guven ? GUVEN_ETIKET[t.guven]?.ad ?? t.guven : '--'}</td>
                  <td className="py-3 capitalize text-gray-700">{t.gizli_kart ?? '--'}</td>
                  <td className="py-3">
                    {t.gizli_kart && t.tahmin ? (
                      <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-bold ${t.dogru === 1 ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'}`}>
                        {t.dogru === 1 ? 'Doğru' : `Yanlış${t.gizli_sira ? ` (gerçek kart ${t.gizli_sira}.)` : ''}`}
                      </span>
                    ) : <span className="text-xs text-gray-400">--</span>}
                  </td>
                  {onAc && (
                    <td className="py-3 text-right">
                      <button type="button" className="inline-flex items-center gap-1 text-xs font-bold text-brand-orange cursor-pointer">Ayrıntı <ChevronRight size={13} /></button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
