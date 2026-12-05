import { useEffect, useState } from 'react';
import { api } from './api';

// Ayarlar sayfasının değerleri (backend/ayarlar.py, bu bilgisayarda backend/ayarlar.json'da saklanır)

export interface Ayarlar {
  olcum: { kalibrasyon_sn: number; soru_araligi_sn: number };
  analiz: { agirliklar: { gsr: number; nabiz: number; goruntu: number }; tepki_esigi: number };
  sorular: { notr: string[]; kontrol: string[]; asil: string[] };
}

export interface SistemDurumu {
  veritabani: { nerede: string; postgres: boolean; katilimci: number; oturum: number };
  esp32: { canli: boolean; kaynak: string | null; sahte: boolean; klasor: string | null; hata: string | null; adres: string | null };
  seri_portlar: { ad: string; aciklama: string }[] | null;
  goruntu: {
    bagli: boolean; sunucu_acik?: boolean; hata?: string | null; adres: string; fps: number | null;
    kaynak?: string | null; telefon_url?: string | null; telefon_bagli?: boolean | null; telefon_qr_url?: string;
  };
  kayitlar: { dizin: string; sayi: number; boyut_mb: number };
}

export const DISA_AKTAR_URL = 'http://localhost:8000/api/disa-aktar';

export const ayarService = {
  getir: async (): Promise<Ayarlar & { varsayilan: Ayarlar }> => (await api.get('/ayarlar')).data,
  kaydet: async (a: Partial<Ayarlar>): Promise<Ayarlar> => (await api.put('/ayarlar', a)).data,
  sifirla: async (): Promise<Ayarlar> => (await api.post('/ayarlar/varsayilan')).data,
  sifreDegistir: async (kullanici: string, mevcut: string, yeni: string) =>
    (await api.post('/ayarlar/sifre', { kullanici, mevcut, yeni })).data,
  sistem: async (): Promise<SistemDurumu> => (await api.get('/sistem')).data,
};

/** Ayarları bir kez okur; backend kapalıysa null kalır (sayfalar kendi varsayılanlarını kullanır). */
export function useAyarlar() {
  const [ayarlar, setAyarlar] = useState<Ayarlar | null>(null);
  useEffect(() => {
    let iptal = false;
    ayarService.getir().then((a) => !iptal && setAyarlar(a)).catch(() => undefined);
    return () => {
      iptal = true;
    };
  }, []);
  return ayarlar;
}
