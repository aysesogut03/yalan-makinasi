import { useEffect, useState } from 'react';
import { api, tokenli } from './api';
import type { SoruTuru } from './api';

// Görüntü işleme: kameradan yüz değerleri (goruntu_isleme/server.py). Backend görüntü sunucusunu
// okur ve buraya aktarır (backend/goruntu.py); canlı kamera görüntüsü doğrudan görüntü
// sunucusundan (/video) gelir.

export type BakisYonu = 'merkez' | 'sag' | 'sol' | 'yukari' | 'asagi';

export interface GoruntuMesaji {
  tur: 'goruntu';
  t: number;
  vision: {
    face_detected: boolean;
    blink_rate: number;
    blink_ms: number | null;
    gaze_away: number;
    gaze_dir: BakisYonu | string;
    au_events: number;
    last_event?: string | null;
    face_touch: boolean;
    touch_count?: number;
    touch_region: string | null;
    head_events?: number;
    head_gesture: 'evet' | 'hayir' | null;
    motion: number;
    head_yaw: number;
    head_pitch: number;
  };
  vision_score: number | null;
  score_mode?: string;
  features: Record<string, number>;
  features_valid: boolean;
  calibrating: boolean;
  calibration_left: number;
  calibration_total?: number;   // istenen kalibrasyon süresi (testin kalibrasyonuyla aynı)
  calibrated?: boolean;          // baz çizgisi alındı mı
  fps: number;
  blind?: boolean;
  sahte?: boolean;
}

export interface GoruntuDurumu {
  bagli: boolean;
  adres: string;
  video_url: string;
  kayit_oturum_id: number | null;
  kaydedilen: number;
  son: GoruntuMesaji | null;
  sunucu_acik?: boolean;
  hata?: string | null; // görüntü sunucusu açık ama kamera açılamadı / telefon bağlı değil
  // Kamera kaynağı: bilgisayar kamerası, telefon uygulaması adresi ya da telefonun tarayıcısı
  kaynak?: 'kamera' | 'adres' | 'tarayici' | null;
  telefon_url?: string | null;   // telefonda açılacak adres (--kamera tarayici)
  telefon_bagli?: boolean | null;
  telefon_qr_url?: string;       // bu adresin QR kodu (PNG)
}

export interface GoruntuSoruSonucu {
  sira: number;
  tur: SoruTuru;
  metin: string;
  t: number; // oturum başından itibaren saniye
  ifade_skoru: number | null;
  ifade_z: number | null;
  kirpma_dk: number | null;
  kirpma_z: number | null;
  bakis_kacirma: number | null;
  mikro_ifade: number | null;
  yuze_dokunma: boolean;
  dokunma_bolgesi: string | null;
  bas_jesti: 'evet' | 'hayir' | null;
  yuz_orani: number | null;
  tepki_var: boolean | null;
  uyarilar: string[];
}

export interface GoruntuAnalizi {
  satir_sayisi: number;
  yuz_orani: number | null;
  normal: { ifade_skoru: number | null; ifade_skoru_std: number | null; kirpma_dk: number | null; kirpma_dk_std: number | null; satir: number };
  ortalama: { ifade_skoru: number | null; kirpma_dk: number | null; hareket: number | null };
  toplam_dokunma: number;
  asil_soru: number;
  tepkili_asil: number;
  esik_z: number;
  pencere_sn: [number, number];
  seri: { t: number; skor: number | null; kirpma: number | null; bakis: number | null; mikro: number | null; hareket: number | null; yuz: boolean; dokunma: boolean }[];
  sorular: GoruntuSoruSonucu[];
}

export const goruntuService = {
  durum: async (): Promise<GoruntuDurumu> => (await api.get('/goruntu/durum')).data,
  kalibreEt: async () => (await api.post('/goruntu/kalibre')).data,
  oturumAnalizi: async (oturumId: number): Promise<GoruntuAnalizi> =>
    (await api.get(`/oturumlar/${oturumId}/goruntu`)).data,
};

// Skor seviyeleri goruntu_isleme/README.md 5. bölümle aynı
export const skorSeviyesi = (skor: number | null | undefined) => {
  if (typeof skor !== 'number') return { ad: 'Bekleniyor', renk: '#94a3b8', zemin: 'bg-gray-100 text-gray-500' };
  if (skor < 0.25) return { ad: 'Sakin', renk: '#10b981', zemin: 'bg-emerald-50 text-emerald-700' };
  if (skor < 0.5) return { ad: 'Artmış', renk: '#f59e0b', zemin: 'bg-amber-50 text-amber-700' };
  return { ad: 'Yüksek', renk: '#f43f5e', zemin: 'bg-rose-50 text-rose-700' };
};

export const BAKIS_ETIKET: Record<string, string> = {
  merkez: 'Merkez', sag: 'Sağ', sol: 'Sol', yukari: 'Yukarı', asagi: 'Aşağı',
};
export const BOLGE_ETIKET: Record<string, string> = {
  agiz: 'ağız', burun: 'burun', goz: 'göz', cene: 'çene', alin: 'alın', yanak: 'yanak',
  kulak: 'kulak', sac: 'saç', boyun: 'boyun',
};

// Kulak, saç ve boyun yüzün dışında: "yüze dokunma" yerine kendi adlarıyla yazılır
const YUZ_DISI: Record<string, string> = { kulak: 'Kulağa', sac: 'Saça', boyun: 'Boyna' };

/** "Yüze dokunuyor (ağız)", "Kulağa dokunuyor" ya da ad hâli: "yüze dokunma (ağız)", "kulağa dokunma" */
export const dokunmaMetni = (bolge: string | null | undefined, ad = false) => {
  const son = ad ? 'dokunma' : 'dokunuyor';
  const disi = bolge ? YUZ_DISI[bolge] : undefined;
  const metin = disi ? `${disi} ${son}` : `Yüze ${son}${bolge ? ` (${BOLGE_ETIKET[bolge] ?? bolge})` : ''}`;
  return ad ? metin.charAt(0).toLocaleLowerCase('tr') + metin.slice(1) : metin;
};

const WS_URL = 'ws://localhost:8000/ws/goruntu';
const MAX_NOKTA = 120;

export type GoruntuBaglantisi = 'backend_yok' | 'goruntu_yok' | 'bagli';

/** Backend'in /ws/goruntu akışı: saniyede bir durum. Son ~2 dakikanın geçmişini de tutar. */
export function useGoruntuStream(active: boolean = true) {
  const [durum, setDurum] = useState<GoruntuDurumu | null>(null);
  const [baglanti, setBaglanti] = useState<GoruntuBaglantisi>('backend_yok');
  const [gecmis, setGecmis] = useState<GoruntuMesaji[]>([]);

  useEffect(() => {
    if (!active) return;
    let kapali = false;
    let yeniden: ReturnType<typeof setTimeout> | undefined;
    let ws: WebSocket | null = null;

    const baglan = () => {
      ws = new WebSocket(tokenli(WS_URL));
      ws.onmessage = (e) => {
        try {
          const d: GoruntuDurumu = JSON.parse(e.data);
          setDurum(d);
          setBaglanti(d.bagli && d.son ? 'bagli' : 'goruntu_yok');
          const son = d.son;
          if (son && typeof son.t === 'number') {
            setGecmis((prev) =>
              prev.length && prev[prev.length - 1].t === son.t ? prev : [...prev.slice(-(MAX_NOKTA - 1)), son],
            );
          }
        } catch {
          return;
        }
      };
      ws.onclose = () => {
        setBaglanti('backend_yok');
        if (!kapali) yeniden = setTimeout(baglan, 2000);
      };
      ws.onerror = () => ws?.close();
    };

    baglan();
    return () => {
      kapali = true;
      clearTimeout(yeniden);
      ws?.close();
    };
  }, [active]);

  return { durum, son: durum?.son ?? null, baglanti, gecmis };
}
