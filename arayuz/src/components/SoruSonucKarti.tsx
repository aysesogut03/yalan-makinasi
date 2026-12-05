import React from 'react';
import { Loader2 } from 'lucide-react';
import type { Karar, Soru, SoruSonucu } from '../services/api';

// Son sorulan sorunun sonucu, soru panelinin en üstünde büyük olarak. Soru sorulunca tepki
// penceresi kapanana kadar (~11 sn) "ölçülüyor" yazar, sonra soruya DOĞRU / ŞÜPHELİ / YALAN
// damgası vurulur (karar kuralı: backend/analiz.py, karar_ver).

const KARAR: Record<Karar, { metin: string; zemin: string; yazi: string; aciklama: string }> = {
  dogru: { metin: 'DOĞRU', zemin: 'border-emerald-200 bg-emerald-50', yazi: 'text-emerald-600',
           aciklama: 'Belirgin tepki yok: kişinin normal değerlerine yakın.' },
  supheli: { metin: 'ŞÜPHELİ', zemin: 'border-amber-200 bg-amber-50', yazi: 'text-amber-600',
             aciklama: 'Zayıf ya da çelişkili tepki: sinyallerden biri yükseldi, diğerleri değil.' },
  yalan: { metin: 'YALAN', zemin: 'border-rose-200 bg-rose-50', yazi: 'text-rose-600',
           aciklama: 'Güçlü tepki: kişinin normal değerlerinden belirgin büyük.' },
};

// Mühür görünümlü damga: çift çerçeve, eğik, büyük harf
export const Damga: React.FC<{ karar: Karar; kucuk?: boolean }> = ({ karar, kucuk }) => {
  const k = KARAR[karar];
  return (
    <span
      className={`inline-block select-none rounded-lg border-current font-black uppercase tracking-[0.2em] ${k.yazi} ${
        kucuk ? 'border-2 px-2 py-0.5 text-[10px]' : 'border-[5px] px-6 py-2 text-4xl'
      }`}
      style={{ transform: `rotate(${kucuk ? -4 : -8}deg)`, outline: kucuk ? undefined : '2px solid currentColor', outlineOffset: kucuk ? undefined : '3px' }}
    >
      {k.metin}
    </span>
  );
};

const TUR_ADI = { notr: 'Nötr', kontrol: 'Kontrol', asil: 'Asıl' } as const;

const z = (ad: string, v: number | null) =>
  v == null ? null : <span>{ad} <b className="tabular-nums">{v >= 0 ? '+' : ''}{v.toFixed(1)}σ</b></span>;

export const SoruSonucKarti: React.FC<{ soru: Soru; sonuc: SoruSonucu | undefined }> = ({ soru, sonuc }) => {
  const ust = (
    <div className="mb-1 text-[11px] font-bold uppercase tracking-wider text-gray-400">
      Son soru · {soru.sira}. soru · {TUR_ADI[soru.tur]}
    </div>
  );
  const metin = <p className="mb-3 text-sm font-semibold text-brand-navy">“{soru.metin}”</p>;

  if (!sonuc || sonuc.durum === 'bekleniyor') {
    return (
      <div className="mb-4 rounded-2xl border border-gray-200 bg-gray-50 p-5">
        {ust}
        {metin}
        <div className="flex items-center gap-2 text-lg font-black text-gray-500">
          <Loader2 size={20} className="animate-spin" />
          Tepki ölçülüyor{sonuc?.durum === 'bekleniyor' ? ` · ${sonuc.kalan_sn} sn` : '…'}
        </div>
      </div>
    );
  }

  if (sonuc.durum === 'hata') {
    return (
      <div className="mb-4 rounded-2xl border border-gray-200 bg-gray-50 p-5">
        {ust}
        {metin}
        <div className="text-sm font-bold text-gray-600">Sonuç hesaplanamadı: {sonuc.mesaj}</div>
      </div>
    );
  }

  const ayrinti = [z('GSR', sonuc.gsr_z), z('Nabız', sonuc.nabiz_z), z('Görüntü', sonuc.goruntu_z)].filter(Boolean);
  const ayrintiSatiri = ayrinti.length > 0 && (
    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-gray-600">
      <span className="text-gray-400">Normale göre sapma:</span>
      {ayrinti.map((a, i) => <React.Fragment key={i}>{a}</React.Fragment>)}
    </div>
  );
  const uyari = sonuc.uyarilar.length > 0 && (
    <div className="mt-2 text-[11px] text-amber-700">{sonuc.uyarilar[0]}</div>
  );

  if (sonuc.karar) {
    const k = KARAR[sonuc.karar];
    return (
      <div className={`mb-4 flex flex-wrap items-center gap-6 rounded-2xl border p-5 ${k.zemin}`}>
        <div className="min-w-0 flex-1">
          {ust}
          {metin}
          <div className="text-xs text-gray-600">{k.aciklama}</div>
          {ayrintiSatiri}
          {uyari}
        </div>
        <div className="flex shrink-0 items-center justify-center px-4 py-3">
          <Damga karar={sonuc.karar} />
        </div>
      </div>
    );
  }

  // Ölçülemeyen soru: sinyal yetersizdi, damga vurulamaz
  return (
    <div className="mb-4 rounded-2xl border border-gray-200 bg-gray-50 p-5">
      {ust}
      {metin}
      <div className="text-2xl font-black text-gray-500">Ölçülemedi</div>
      <div className="mt-1 text-xs text-gray-600">Bu soruda sinyal yetersizdi (elektrot ya da nabız sensörü); karar verilemedi.</div>
      {uyari}
    </div>
  );
};

export default SoruSonucKarti;
