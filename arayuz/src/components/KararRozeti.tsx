import React from 'react';
import type { Karar, SoruTuru } from '../services/api';
import { Damga } from './SoruSonucKarti';

// Soru başına sonuç damgası (soru listesinde ve Oturum Özeti'nde): Doğru / Şüpheli / Yalan.
// Karar kuralı: backend/analiz.py, karar_ver.

const KARAR: Record<Karar, { metin: string; renk: string; aciklama: string }> = {
  dogru: { metin: 'Doğru', renk: 'bg-emerald-50 text-emerald-700', aciklama: 'Belirgin tepki yok' },
  supheli: { metin: 'Şüpheli', renk: 'bg-amber-100 text-amber-800', aciklama: 'Zayıf ya da çelişkili tepki' },
  yalan: { metin: 'Yalan', renk: 'bg-rose-100 text-rose-700', aciklama: 'Güçlü tepki: kişinin normalinden ve kontrol sorularından büyük' },
};

export const KararRozeti: React.FC<{
  tur: SoruTuru;
  karar: Karar | null | undefined;
  tepkiVar: boolean | null | undefined;
  skor?: number | null;
}> = ({ karar, tepkiVar, skor }) => {
  if (karar) {
    return (
      <span title={`${KARAR[karar].aciklama}${skor != null ? ` · Skor ${skor.toFixed(2)}` : ''}`}>
        <Damga karar={karar} kucuk />
      </span>
    );
  }
  if (tepkiVar == null) return <span className="text-xs text-gray-400">Ölçülemedi</span>;
  // Eski kayıtlarda karar olmayabilir: yalnızca tepki gösterilir
  return (
    <span className="rounded-full bg-gray-100 px-2.5 py-1 text-[11px] font-bold text-gray-500">
      {tepkiVar ? 'Tepki var' : 'Tepki yok'}
    </span>
  );
};

export default KararRozeti;
