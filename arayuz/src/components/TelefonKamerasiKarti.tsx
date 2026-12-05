import React, { useState } from 'react';
import { Copy, Smartphone } from 'lucide-react';
import type { GoruntuDurumu } from '../services/goruntu';

// Telefonun tarayıcısı kamera olarak kullanılırken (python baslat.py --goruntu --kamera tarayici):
// telefonda açılacak adres, QR kodu ve bağlantı durumu. Adres her açılışta değişen bir anahtar içerir.
export const TelefonKamerasiKarti: React.FC<{ durum: GoruntuDurumu }> = ({ durum }) => {
  const [kopyalandi, setKopyalandi] = useState(false);
  const [qrHata, setQrHata] = useState(false);
  const url = durum.telefon_url;
  if (durum.kaynak !== 'tarayici' || !url) return null;
  const bagli = !!durum.telefon_bagli;

  const kopyala = async () => {
    try {
      await navigator.clipboard.writeText(url);
      setKopyalandi(true);
      setTimeout(() => setKopyalandi(false), 1500);
    } catch {
      setKopyalandi(false);
    }
  };

  return (
    <div className="flex flex-col gap-5 rounded-3xl border border-gray-100 bg-white p-6 shadow-card sm:flex-row sm:items-center">
      {!qrHata && durum.telefon_qr_url && (
        <img
          src={`${durum.telefon_qr_url}?u=${encodeURIComponent(url)}`}
          alt="Telefon kamerası adresinin QR kodu"
          onError={() => setQrHata(true)}
          className="h-40 w-40 shrink-0 self-center rounded-2xl border border-gray-100 bg-white"
        />
      )}
      <div className="min-w-0 flex-1">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-orange-50 text-brand-orange">
            <Smartphone size={18} />
          </span>
          <h3 className="text-base font-bold text-brand-navy">Telefon kamerası</h3>
          <span className={`ml-auto inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-bold ${
            bagli ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'
          }`}>
            <span className={`h-1.5 w-1.5 rounded-full ${bagli ? 'bg-emerald-500' : 'bg-amber-500'}`} />
            {bagli ? 'Telefon bağlı' : 'Telefon bekleniyor'}
          </span>
        </div>
        <ol className="mb-3 list-decimal space-y-1 pl-4 text-xs leading-relaxed text-gray-600">
          <li>Telefon bu bilgisayarla aynı Wi-Fi'da olsun.</li>
          <li>QR kodu telefonun kamerasıyla okutun ya da adresi telefonun tarayıcısında açın.</li>
          <li>"Bağlantı gizli değil" uyarısında <b>Gelişmiş › Devam et</b>, sonra kamera iznini verin.</li>
          <li>Ölçüm bitene kadar sayfayı ve telefon ekranını açık tutun.</li>
        </ol>
        <div className="flex items-center gap-2 rounded-2xl bg-brand-navy p-2.5">
          <code className="min-w-0 flex-1 overflow-x-auto whitespace-nowrap font-mono text-[11px] text-white">{url}</code>
          <button
            type="button"
            onClick={kopyala}
            className="flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg bg-white/10 px-3 py-1.5 text-[11px] font-bold text-white transition hover:bg-white/20"
          >
            <Copy size={12} /> {kopyalandi ? 'Kopyalandı' : 'Kopyala'}
          </button>
        </div>
        <p className="mt-2 text-[11px] text-gray-400">
          Adres her başlatmada değişir. Telefon bağlanmıyorsa Windows güvenlik duvarında Python'a izin verin (8443 portu).
        </p>
      </div>
    </div>
  );
};

export default TelefonKamerasiKarti;
