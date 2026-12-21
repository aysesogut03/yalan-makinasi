import { useEffect, useState } from 'react';
import { api, tokenli } from './api';

// Kart testi (veri_hatti/kart_testi_kararlari.txt). Akış backend'de yürür (backend/kart_testi_akisi.py);
// tahmin veri hattının kodundan gelir (veri_hatti/kalite/kart_degerlendir.py). Arayüz yalnızca
// yönlendirir ve gösterir: burada hiçbir skor hesaplanmaz.

export interface KartAyarlari {
  kartlar: string[];
  tur_sayisi: number;
  aralik_sn: number;
  kart_suresi_sn: number;
  mola_sn: number;
  kalibrasyon_sn: number;
  cevap: 'sessiz' | 'sesli';
}

export type KartTestiDurumu =
  | 'telefon_bekleniyor' | 'hazir' | 'kalibrasyon' | 'suruyor'
  | 'bitis' | 'degerlendiriliyor' | 'bitti' | 'iptal' | 'hata';

export interface KartGosterimi {
  no?: number;
  t: string | number;
  sira: number;          // 0 = tampon (puanlanmaz)
  tur: number;
  secenek?: string;
  kart: string;
  iptal: number;         // 1 = tahmine girmez
  tampon?: number;
  gecikme_ms?: string | number | null;
}

export interface KartOlayi {
  t: number;
  tur: string;
  ayrinti: string | null;
}

export interface KartSonucuSatiri {
  kart: string;
  soru_sayisi: number;
  gsr_mv: number | null;
  nabiz_bpm: number | null;
  gsr_z: number | null;
  nabiz_z: number | null;
  skor: number | null;
  karar: string;
}

export interface KartTestiSonucu {
  tahmin: string | null;
  gecersiz?: string[];
  kartlar: KartSonucuSatiri[];
  sayilan_soru?: number;
  skor1: number | null;
  skor2: number | null;
  fark: number | null;
  guven: 'dusuk' | 'orta' | 'yuksek' | null;
  gsr_siralama?: string[];
  nabiz_siralama?: string[];
  tahmin_3tur: string | null;
  tahmin_5tur: string | null;
  tur_tahminleri?: { tur: number; tahmin: string | null }[];   // her tur sonunda verilecek tahmin
  gizli_sira: number | null;
  dogru: number | null;
  gsr_sira: number | null;
  nabiz_sira: number | null;
  nabiz_kalitesi: string | null;
  gsr_kalitesi: string | null;
  // Görüntü: yalnızca gösterilir, tahmine girmez (ağırlık 0)
  goruntu_kartlar?: { kart: string; gosterim: number; olay: number | null; hareket: number | null }[];
  goruntu_siralama?: string[];
}

export interface CanliSinyal {
  gsr?: number;
  heartRate?: number | null;
  elektrot?: boolean;
  nabiz_kesik?: boolean;
  atimsiz_sn?: number | null;
}

export interface OnKontrol {
  gsr_ortanca_mv: number | null;
  atim_sayisi: number;
  sure_sn: number;
  sorunlar: string[];
}

export interface EtkinKartTesti {
  kayit_id: string;
  kisi_kodu: string;
  durum: KartTestiDurumu;
  asama: string | null;
  tur: number;
  tur_sayisi: number;
  gosterilen: number;
  sayilan: number;
  kalan_sn: number | null;
  ayar: KartAyarlari;
  telefon_adresleri: string[];
  telefon_bagli: boolean;
  veri_var: boolean;
  sinyal: CanliSinyal;
  goruntu: {
    bagli: boolean; kaydediliyor: boolean; yuz_var: boolean; kaydedilen: number;
    kaynak?: string | null; telefon_kamerasi_bagli?: boolean | null;   // kaynak 'tarayici': telefon kamerası
  } | null;
  on_kontrol: OnKontrol | null;
  uyarilar: string[];
  gosterimler: KartGosterimi[];
  olaylar: KartOlayi[];
  sonuc: KartTestiSonucu | null;
  hata: string | null;
}

export interface KayitliKartTesti {
  id: number;
  kayit_id: string;
  kisi_kodu: string;
  baslangic: number;
  bitis: number | null;
  durum: 'suruyor' | 'bitti' | 'iptal';
  kartlar: string[];
  tur_sayisi: number;
  gizli_kart: string | null;
  on_kontrol: OnKontrol | null;
  tahmin?: string | null;
  gizli_sira?: number | null;
  dogru?: number | null;
  guven?: string | null;
  gosterimler?: (KartGosterimi & { gsr_tepki: number | null; nabiz_tepki: number | null })[];
  olaylar?: KartOlayi[];
  sonuc?: KartTestiSonucu | null;
}

export type GoruntuOlayi = 'kirpma' | 'bakis_kacirma' | 'mikro_ifade' | 'dokunma' | 'bas_jesti';

export interface GoruntuTepkisi {
  olay: number;             // saniyedeki olay: kart sonrası (3..6) - kart sırası (0..3), toparlanma
  olay_sirasinda?: number;  // kart sırası (0..3) - taban (-8..-2)
  olay_sonra?: number;      // kart sonrası (3..6) - taban
  hareket: number | null;   // kart sırasındaki ortalama baş hareketi - taban
  turler: Record<GoruntuOlayi, number>;
}

export interface PencereGosterimi extends KartGosterimi {
  hazir: boolean;
  gsr_tepki: number | null;
  nabiz_tepki: number | null;
  gsr: (number | null)[];
  nabiz: (number | null)[];
  goruntu_olaylari: [number, GoruntuOlayi][];   // kart anına göre sn
  goruntu_tepki: GoruntuTepkisi | null;
}

export interface KartSinyali {
  bas: number;
  gsr: [number, number][];      // [oturum başından sn, mV]
  nabiz: [number, number][];    // [sn, BPM]
  izgara: number[];             // kart anına göre sn (-8 … +9)
  pencereler: {
    gsr_once: [number, number]; gsr_sonra: [number, number]; nabiz_once: [number, number]; nabiz_sonra: [number, number];
    goruntu_once: [number, number]; goruntu_sirasinda?: [number, number]; goruntu_sonra: [number, number];
  };
  goruntu: { seri: [number, number, number | null][]; olaylar: [number, GoruntuOlayi][] };   // [sn, yüz var, hareket]
  gosterimler: PencereGosterimi[];
}

export const kartTestiService = {
  varsayilan: async (): Promise<KartAyarlari> => (await api.get('/kart-testi/varsayilan')).data,
  ac: async (kisiKodu: string, degisiklik: Partial<KartAyarlari>): Promise<EtkinKartTesti> =>
    (await api.post('/kart-testi', { kisi_kodu: kisiKodu, degisiklik })).data,
  aktif: async (): Promise<EtkinKartTesti | null> => (await api.get('/kart-testi/aktif')).data,
  baslat: async (): Promise<EtkinKartTesti> => (await api.post('/kart-testi/aktif/baslat')).data,
  bozuldu: async (): Promise<{ sira: number | null }> => (await api.post('/kart-testi/aktif/bozuldu')).data,
  durdur: async (): Promise<EtkinKartTesti> => (await api.post('/kart-testi/aktif/durdur')).data,
  bitir: async (bozulanlar: number[], gizli: string | null): Promise<EtkinKartTesti> =>
    (await api.post('/kart-testi/aktif/bitir', { bozulanlar, gizli })).data,
  liste: async (): Promise<KayitliKartTesti[]> => (await api.get('/kart-testleri')).data,
  getir: async (kayitId: string): Promise<KayitliKartTesti> => (await api.get(`/kart-testleri/${kayitId}`)).data,
  sinyal: async (kayitId: string): Promise<KartSinyali> => (await api.get(`/kart-testleri/${kayitId}/sinyal`)).data,
  degerlendir: async (kayitId: string, gizli: string | null): Promise<KartTestiSonucu> =>
    (await api.post(`/kart-testleri/${kayitId}/degerlendir`, { gizli })).data,
};

/** API hatasının backend'in yazdığı nedeni (409 gibi), yoksa genel metin. */
export const hataMetni = (err: any, yedek: string) => err?.response?.data?.detail ?? yedek;

const WS_URL = 'ws://localhost:8000/ws/kart-testi';

/** Backend'in /ws/kart-testi akışı: saniyede bir etkin testin durumu (yoksa null). */
export function useKartTestiStream() {
  const [test, setTest] = useState<EtkinKartTesti | null>(null);
  const [bagli, setBagli] = useState(false);

  useEffect(() => {
    let kapali = false;
    let yeniden: ReturnType<typeof setTimeout> | undefined;
    let ws: WebSocket | null = null;

    const baglan = () => {
      ws = new WebSocket(tokenli(WS_URL));
      ws.onopen = () => setBagli(true);
      ws.onmessage = (e) => {
        try {
          setTest(JSON.parse(e.data).test ?? null);
        } catch {
          return;
        }
      };
      ws.onclose = () => {
        setBagli(false);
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
  }, []);

  return { test, bagli, setTest };
}

// Tepki "önce − sonra" diye hesaplanır: artı = değer düştü. Ekranda işaret yerine "düştü / yükseldi" yazılır.
export const degisimYazisi = (v: number | null | undefined, birim: string, b = 1) =>
  v == null || !Number.isFinite(v) ? '--' : Math.abs(v) < 0.05 ? `değişmedi` : `${Math.abs(v).toFixed(b)} ${birim} ${v > 0 ? 'düştü' : 'yükseldi'}`;

export const GUVEN_ETIKET: Record<string, { ad: string; renk: string; yuzde: string }> = {
  dusuk: { ad: 'Düşük', renk: 'bg-gray-100 text-gray-600', yuzde: '~%48' },
  orta: { ad: 'Orta', renk: 'bg-amber-100 text-amber-800', yuzde: '~%70' },
  yuksek: { ad: 'Yüksek', renk: 'bg-emerald-100 text-emerald-800', yuzde: '~%91' },
};

export const GORUNTU_OLAY: Record<GoruntuOlayi, { ad: string; renk: string }> = {
  kirpma: { ad: 'Göz kırpma', renk: '#64748b' },
  bakis_kacirma: { ad: 'Bakış kaçırma', renk: '#0ea5e9' },
  mikro_ifade: { ad: 'Kaş hareketi', renk: '#a855f7' },
  dokunma: { ad: 'Yüze dokunma', renk: '#f59e0b' },
  bas_jesti: { ad: 'Baş jesti', renk: '#10b981' },
};
