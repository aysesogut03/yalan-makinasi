import React, { useState } from 'react';
import { Trash2 } from 'lucide-react';

// Bir soru grubu: sorular yerinde düzenlenir, silinir, yenisi eklenir.
export const SoruGrubu: React.FC<{
  baslik: string;
  aciklama: string;
  rozet: string;
  sorular: string[];
  degistir: (s: string[]) => void;
}> = ({ baslik, aciklama, rozet, sorular, degistir }) => {
  const [yeni, setYeni] = useState('');
  const ekle = () => {
    const t = yeni.trim();
    if (!t) return;
    degistir([...sorular, t]);
    setYeni('');
  };
  return (
    <section className="rounded-2xl border border-gray-100 bg-white p-6 shadow-card">
      <div className="mb-1 flex items-center gap-2">
        <h3 className="text-lg font-bold text-brand-navy">{baslik}</h3>
        <span className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ${rozet}`}>{sorular.length} soru</span>
      </div>
      <p className="mb-4 text-xs text-gray-500">{aciklama}</p>
      <ul className="space-y-2">
        {sorular.map((q, i) => (
          <li key={i} className="flex items-center gap-2">
            <span className="w-5 text-xs font-bold text-gray-400">{i + 1}.</span>
            <input
              value={q}
              onChange={(e) => degistir(sorular.map((x, j) => (j === i ? e.target.value : x)))}
              className="min-w-0 flex-1 rounded-xl border border-gray-100 bg-white px-3 py-2.5 text-xs text-gray-700 outline-none transition focus:border-brand-orange focus:ring-4 focus:ring-brand-orange/10"
            />
            <button
              type="button"
              title="Soruyu sil"
              onClick={() => degistir(sorular.filter((_, j) => j !== i))}
              className="shrink-0 cursor-pointer rounded-lg p-2 text-gray-400 transition hover:bg-rose-50 hover:text-rose-600"
            >
              <Trash2 size={14} />
            </button>
          </li>
        ))}
      </ul>
      <div className="mt-3 flex gap-2.5">
        <input
          value={yeni}
          onChange={(e) => setYeni(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && ekle()}
          placeholder="Yeni soru yazın…"
          className="min-w-0 flex-1 rounded-xl border border-gray-200 bg-white px-4 py-2.5 text-sm text-brand-navy outline-none transition focus:border-brand-orange focus:ring-4 focus:ring-brand-orange/10"
        />
        <button
          type="button"
          onClick={ekle}
          className="shrink-0 cursor-pointer rounded-xl bg-gray-100 px-4 py-2.5 text-xs font-bold text-gray-700 transition hover:bg-gray-200"
        >
          Soru ekle
        </button>
      </div>
    </section>
  );
};
