import React from 'react';
import { CheckCircle2, Droplets, HeartPulse, Loader2 } from 'lucide-react';
import type { NormalDegerler } from '../services/api';

// Kalibrasyon süresi dolunca ekranın ortasında açılan pencere: kişinin kalibrasyon boyunca
// ölçülen ortalama GSR'ı ve nabzı. "Sorulara geç" ile kapanır; değerler sayfanın üstündeki
// kişi kartında ölçüm boyunca kalır.

const Kutu: React.FC<{
  baslik: string; ikon: React.ReactNode; renk: string;
  ortalama: number | null | undefined; std: number | null | undefined; birim: string;
  sayi: number | undefined; olcumAdi: string; yoksa: string;
}> = ({ baslik, ikon, renk, ortalama, std, birim, sayi, olcumAdi, yoksa }) => (
  <div className="flex-1 rounded-2xl border border-gray-100 bg-white p-5 text-center shadow-card">
    <div className="mb-2 flex items-center justify-center gap-2 text-[11px] font-bold uppercase tracking-wider" style={{ color: renk }}>
      {ikon} {baslik}
    </div>
    {ortalama != null ? (
      <>
        <div className="text-5xl font-black tabular-nums text-brand-navy">
          {Math.round(ortalama)}<span className="ml-1 text-lg font-bold text-gray-400">{birim}</span>
        </div>
        <div className="mt-1 text-xs text-gray-500">
          {std != null && <>doğal dalgalanma ±{Math.round(std)} {birim} · </>}{sayi} {olcumAdi}
        </div>
      </>
    ) : (
      <div className="py-3 text-sm font-semibold text-rose-600">{yoksa}</div>
    )}
  </div>
);

export const KalibrasyonSonucu: React.FC<{
  normal: NormalDegerler | null;
  hata?: string;
  sureSn: number;
  kapat: () => void;
}> = ({ normal, hata, sureSn, kapat }) => (
  <div className="fixed inset-0 z-50 flex items-center justify-center bg-brand-navy/40 p-4 backdrop-blur-sm">
    <div className="w-full max-w-xl animate-fadeUp rounded-3xl bg-[#F8F7F2] p-6 shadow-2xl">
      <div className="mb-1 flex items-center gap-2 text-emerald-700">
        <CheckCircle2 size={20} />
        <span className="text-sm font-black uppercase tracking-wider">Kalibrasyon tamamlandı</span>
      </div>
      <h2 className="mb-5 text-2xl font-black text-brand-navy">Kişinin ortalama değerleri</h2>

      {normal ? (
        <div className="flex flex-col gap-3 sm:flex-row">
          <Kutu baslik="Ortalama GSR" ikon={<Droplets size={14} />} renk="#4F8CFF"
                ortalama={normal.ortalama_gsr ?? normal.normal_gsr} std={normal.normal_gsr_std} birim="mV"
                sayi={normal.gsr_olcum_sayisi} olcumAdi="ölçüm" yoksa="Hesaplanamadı: elektrotlar parmakta değildi." />
          <Kutu baslik="Ortalama nabız" ikon={<HeartPulse size={14} />} renk="#FB7C45"
                ortalama={normal.ortalama_bpm ?? normal.normal_bpm} std={normal.normal_bpm_std} birim="BPM"
                sayi={normal.nabiz_olcum_sayisi} olcumAdi="atım" yoksa="Hesaplanamadı: nabız alınamadı." />
        </div>
      ) : hata ? (
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm font-semibold text-rose-700">{hata}</div>
      ) : (
        <div className="flex items-center gap-2 rounded-2xl bg-white p-5 text-sm font-semibold text-gray-500">
          <Loader2 size={18} className="animate-spin" /> Ortalamalar hesaplanıyor…
        </div>
      )}

      <p className="mt-4 text-xs leading-relaxed text-gray-500">
        {sureSn} sn'lik sakin ölçümden hesaplandı. Sorulardan sonraki tepkiler bu değerlere göre değerlendirilir;
        değerler ölçüm boyunca sayfanın üstünde görünmeye devam eder.
      </p>
      <button
        type="button"
        onClick={kapat}
        className="mt-5 w-full rounded-xl bg-brand-orange px-5 py-3 text-sm font-bold text-white shadow-glow transition hover:bg-orange-500 cursor-pointer"
      >
        Sorulara geç
      </button>
    </div>
  </div>
);

export default KalibrasyonSonucu;
