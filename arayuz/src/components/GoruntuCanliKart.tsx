import React from 'react';
import { ScanFace, Eye, EyeOff, Smile, Hand } from 'lucide-react';
import { dokunmaMetni, skorSeviyesi, useGoruntuStream } from '../services/goruntu';
import { KameraAcilis } from '../services/api';

// Yarım daire gösterge: ifade hareketliliği skoru (0-1)
export const SkorGostergesi: React.FC<{ skor: number | null; kucuk?: boolean }> = ({ skor, kucuk }) => {
  const seviye = skorSeviyesi(skor);
  const R = 70, CX = 90, CY = 86;
  const oran = typeof skor === 'number' ? Math.max(0, Math.min(1, skor)) : 0;
  const yay = (a0: number, a1: number) => {
    const p = (a: number) => [CX - R * Math.cos(Math.PI * a), CY - R * Math.sin(Math.PI * a)];
    const [x0, y0] = p(a0), [x1, y1] = p(a1);
    return `M${x0.toFixed(1)},${y0.toFixed(1)} A${R},${R} 0 0 1 ${x1.toFixed(1)},${y1.toFixed(1)}`;
  };
  return (
    <div className={kucuk ? 'w-28' : 'mx-auto w-full max-w-[220px]'}>
      <svg viewBox="0 0 180 100" className="h-auto w-full" role="img" aria-label={`İfade skoru ${skor ?? 'yok'}`}>
        <path d={yay(0, 1)} fill="none" stroke="#F1F0EA" strokeWidth="14" strokeLinecap="round" />
        {/* eşikler: 0,25 ve 0,5 */}
        <path d={yay(0, 0.25)} fill="none" stroke="#10b981" strokeOpacity="0.18" strokeWidth="14" />
        <path d={yay(0.25, 0.5)} fill="none" stroke="#f59e0b" strokeOpacity="0.18" strokeWidth="14" />
        <path d={yay(0.5, 1)} fill="none" stroke="#f43f5e" strokeOpacity="0.14" strokeWidth="14" />
        {oran > 0.005 && (
          <path d={yay(0, oran)} fill="none" stroke={seviye.renk} strokeWidth="14" strokeLinecap="round"
                style={{ transition: 'all 0.7s ease-out' }} />
        )}
        <text x={CX} y={CY - 6} textAnchor="middle" fontSize={kucuk ? 30 : 28} fontWeight="900" fill="#131B31">
          {typeof skor === 'number' ? skor.toFixed(2) : '--'}
        </text>
      </svg>
    </div>
  );
};

// Canlı Ölçüm sayfasındaki görüntü işleme şeridi. Görüntü sunucusu kapalıysa tek satır gösterir.
// acilis: "Ölçümü Başlat"ta backend'in kamerayı açma sonucu (açılıyor / açılamadı ve nedeni).
export const GoruntuCanliKart: React.FC<{ onGoToVision?: () => void; acilis?: KameraAcilis | null }> = ({ onGoToVision, acilis }) => {
  const { son, baglanti, durum } = useGoruntuStream(true);
  const v = son?.vision;

  if (baglanti !== 'bagli' || !son || !v) {
    const aciliyor = acilis && acilis.durum !== 'acilamadi';
    return (
      <div className={`flex flex-wrap items-center gap-3 rounded-2xl border px-5 py-3 text-xs shadow-card ${
        acilis?.durum === 'acilamadi' ? 'border-rose-200 bg-rose-50 text-rose-700' : 'border-gray-100 bg-white text-gray-400'
      }`}>
        <ScanFace size={16} className={aciliyor ? 'animate-pulse text-brand-orange' : 'text-gray-300'} />
        {aciliyor
          ? 'Kamera açılıyor… Görüntü kalibrasyonu kamera hazır olunca kendiliğinden başlayacak.'
          : acilis?.durum === 'acilamadi'
            ? <span><b>Kamera açılamadı:</b> {acilis.hata} Ölçüm kamerasız sürer; yüz değerleri kaydedilmez.</span>
            : durum?.kaynak === 'tarayici'
              ? 'Telefon kamerası bekleniyor: telefonda adresi açın (QR kodu Görüntü İşleme sayfasında). Bağlanana kadar yüz değerleri kaydedilmez.'
              : 'Görüntü işleme kapalı: yüz değerleri bu oturuma kaydedilmeyecek.'}
        {onGoToVision && (
          <button onClick={onGoToVision} className="ml-auto font-bold text-brand-orange hover:underline cursor-pointer">
            Görüntü İşleme
          </button>
        )}
      </div>
    );
  }

  const seviye = skorSeviyesi(son.vision_score);
  const kutu = 'flex items-center gap-2.5 rounded-xl bg-[#F8F7F2] px-3 py-2';
  return (
    <div className="flex flex-wrap items-center gap-4 rounded-2xl border border-gray-100 bg-white px-5 py-3 shadow-card">
      <div className="flex items-center gap-3">
        <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-orange-50 text-brand-orange">
          <ScanFace size={18} />
        </span>
        <div>
          <div className="text-[11px] font-bold uppercase tracking-wider text-gray-400">Görüntü işleme</div>
          <div className="flex items-center gap-2">
            <span className="text-lg font-black tabular-nums text-brand-navy">
              {son.calibrating ? `${son.calibration_left} sn` : son.vision_score != null ? son.vision_score.toFixed(2) : '--'}
            </span>
            <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${seviye.zemin}`}>
              {son.calibrating ? 'Kalibrasyon' : !v.face_detected ? 'Yüz yok' : seviye.ad}
            </span>
          </div>
        </div>
      </div>
      <div className="flex flex-wrap gap-2 text-xs text-gray-600">
        <span className={kutu}><Eye size={14} className="text-[#4F8CFF]" /><strong className="tabular-nums text-brand-navy">{v.blink_rate.toFixed(0)}</strong> kırpma/dk</span>
        <span className={kutu}><EyeOff size={14} className="text-[#8B5CF6]" /><strong className="tabular-nums text-brand-navy">{v.gaze_away}</strong> bakış kaçırma</span>
        <span className={kutu}><Smile size={14} className="text-brand-orange" /><strong className="tabular-nums text-brand-navy">{v.au_events}</strong> mikro ifade</span>
        {v.face_touch && (
          <span className="flex items-center gap-2 rounded-xl bg-rose-50 px-3 py-2 font-bold text-rose-700">
            <Hand size={14} /> {dokunmaMetni(v.touch_region)}
          </span>
        )}
      </div>
      {onGoToVision && (
        <button onClick={onGoToVision} className="ml-auto text-xs font-bold text-brand-orange hover:underline cursor-pointer">
          Ayrıntılar
        </button>
      )}
    </div>
  );
};

export default GoruntuCanliKart;
