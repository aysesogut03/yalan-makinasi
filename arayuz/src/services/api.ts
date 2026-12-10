import axios from 'axios';

// Backend REST API adresi
const API_BASE_URL = 'http://localhost:8000/api';

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Oturum Token'ı varsa istek başlıklarına otomatik ekler
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Auth Servis Katmanı
export const authService = {
  login: async (username: string, password: string) => {
    const response = await api.post('/login', { username, password });
    if (response.data.access_token) {
      localStorage.setItem('token', response.data.access_token);
      localStorage.setItem('user', JSON.stringify(response.data.user));
    }
    return response.data;
  },
  logout: () => {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
  },
};

// Katılımcı Servis Katmanı
export const participantService = {
  getParticipants: async () => {
    const response = await api.get('/katilimcilar');
    return response.data;
  },
  getAll: async () => {
    const response = await api.get('/katilimcilar');
    return response.data;
  },
  create: async (data: { ad: string; soyad: string; yas?: number; cinsiyet?: string; notlar?: string }) => {
    const response = await api.post('/katilimcilar', data);
    return response.data;
  },
};

// Oturum Servis Katmanı
export const sessionService = {
  getSessions: async () => {
    const response = await api.get('/oturumlar');
    return response.data;
  },
  createSession: async (data: {
    katilimci_id: number;
    test_adi?: string;
    notlar?: string;
    ortalama_bpm?: number;
    ortalama_gsr?: number;
    yalan_skoru?: number;
  }) => {
    const response = await api.post('/oturumlar', data);
    return response.data;
  },
  saveSession: async (data: {
    katilimci_id: number;
    test_adi?: string;
    notlar?: string;
    ortalama_bpm?: number;
    ortalama_gsr?: number;
    yalan_skoru?: number;
  }) => {
    const response = await api.post('/oturumlar', data);
    return response.data;
  },
  finishSession: async (
    kayitId: string,
    data: { ortalama_bpm?: number; ortalama_gsr?: number; sure_sn: number; yalan_skoru?: number },
  ) => {
    const response = await api.put(`/oturumlar/kayit/${kayitId}`, data);
    // { data: OturumDetay, analiz: AnalizSonucu | null, analiz_hatasi: string | null }
    return response.data as { data: OturumDetay; analiz: AnalizSonucu | null; analiz_hatasi: string | null };
  },
  getActiveSession: async (kayitId: string): Promise<OturumDetay & { katilimci: Katilimci | null }> => {
    const response = await api.get(`/oturumlar/kayit/${kayitId}`);
    return response.data;
  },
  getSession: async (oturumId: number): Promise<OturumDetay> => {
    const response = await api.get(`/oturumlar/${oturumId}`);
    return response.data;
  },
  // Analizi (yeniden) çalıştırır ve sonucu veritabanına yazar. Ölçüm CSV'leri bu
  // bilgisayarda yoksa 400 döner; o zaman veritabanındaki son sonuç gösterilir.
  analyze: async (oturumId: number): Promise<AnalizSonucu> => {
    const response = await api.post(`/oturumlar/${oturumId}/analiz`);
    return response.data;
  },
  getSignal: async (oturumId: number): Promise<OturumSinyali> => {
    const response = await api.get(`/oturumlar/${oturumId}/sinyal`);
    return response.data;
  },
  askQuestion: async (
    kayitId: string,
    data: { metin: string; tur: SoruTuru; sure_sn?: number; kart?: string },
  ): Promise<Soru> => {
    const response = await api.post(`/oturumlar/kayit/${kayitId}/sorular`, data);
    return response.data.data;
  },
  answerQuestion: async (kayitId: string, sira: number, cevap: 'evet' | 'hayir'): Promise<Soru> => {
    const response = await api.put(`/oturumlar/kayit/${kayitId}/sorular/${sira}`, { cevap });
    return response.data.data;
  },
  // Kart bulma testi: operatör soruyu "bozuk" işaretler (kıpırdama, öksürük, konuşma...)
  markBroken: async (kayitId: string, sira: number, bozuk: boolean): Promise<Soru> => {
    const response = await api.put(`/oturumlar/kayit/${kayitId}/sorular/${sira}/bozuk`, { bozuk });
    return response.data.data;
  },
  // Kart bulma testi: test sonunda kişinin açtığı kart
  setRealCard: async (oturumId: number, kart: string | null): Promise<OturumDetay> => {
    const response = await api.put(`/oturumlar/${oturumId}/gercek-kart`, { kart });
    return response.data.data;
  },
};

export type SoruTuru = 'notr' | 'kontrol' | 'asil';

export interface Soru {
  sira: number;
  metin: string;
  tur: SoruTuru;
  t: number;
  sure_sn: number | null;
  cevap: 'evet' | 'hayir' | null;
  gsr_tepki?: number | null;   // z-skoru
  nabiz_tepki?: number | null; // z-skoru
  skor?: number | null;
  tepki_var?: number | null;   // 1 / 0 / null (analiz edilmedi)
  kart?: string | null;        // kart bulma testinde sorulan kart
  bozuk?: number;              // 1: operatör bozuk işaretledi
}

export interface Katilimci {
  id: number;
  ad: string;
  soyad: string;
  ad_soyad: string;
  yas: number | null;
  cinsiyet: string | null;
  test_sayisi: number;
}

// Yeni Oturum'da hazırlanan, Canlı Ölçüm'de sırayla sorulacak sorular
export interface PlanliSoru {
  metin: string;
  tur: SoruTuru;
  kart?: string;   // kart bulma testi: sorulan kart (ısınma/tampon sorusunda yok)
  tur_no?: number; // kart bulma testi: 0 ısınma, 1-3 tur, 99 test sonunda yeniden sorulan
}

export type SoruModu = 'kart' | 'klasik';

export const soruPlaniAnahtari = (kayitId: string) => `soruPlani_${kayitId}`;
export const soruModuAnahtari = (kayitId: string) => `soruModu_${kayitId}`;

export interface OturumDetay {
  id: number;
  kayit_id: string;
  katilimci_id: number;
  ad_soyad: string;
  test_adi: string | null;
  notlar: string | null;
  klasor_adi: string | null;
  baslangic: number;
  bitis: number | null;
  sure_sn: number | null;
  durum: 'devam' | 'bitti';
  ortalama_bpm: number | null;
  ortalama_gsr: number | null;
  normal_bpm: number | null;
  normal_bpm_std: number | null;
  normal_gsr: number | null;
  normal_gsr_std: number | null;
  yalan_orani: number | null;
  yalan_skoru: number | null;
  tahmin_kart?: string | null;
  gercek_kart?: string | null;
  soru_sayisi: number;
  sorular: Soru[];
}

export interface AnalizSorusu {
  sira: number;
  tur: SoruTuru;
  metin: string;
  cevap: 'evet' | 'hayir' | null;
  gsr_tepki_mv: number | null;
  nabiz_tepki_bpm: number | null;
  gsr_z: number | null;
  nabiz_z: number | null;
  goruntu_z?: number | null;   // görüntü işleme (ifade hareketliliği) z-skoru
  skor: number | null;
  tepki_var: boolean | null;
  uyarilar: string[];
  kart?: string | null;
  bozuk?: boolean;
}

export interface KartSiralamasi {
  kart: string;
  ortalama: number | null;
  soru_sayisi: number;
  gecerli_soru: number;
  bozuk_soru: number;
  sira: number;
}

export interface KartBulmaSonucu {
  tahmin: string | null;
  fark: number | null;          // 1. ve 2. kartın ortalama skor farkı
  siralama: KartSiralamasi[];
  sadece_gsr: boolean;          // nabız verisi kötüydü, yalnızca GSR kullanıldı
  nabiz_orani: number;
  gecerli_soru: number;
  bozuk_soru: number;
  gercek_kart: string | null;
}

export interface AnalizSonucu {
  kalibrasyon: {
    dinlenme_sn: number;
    normal_gsr: number | null;
    normal_gsr_std: number | null;
    normal_bpm: number | null;
    normal_bpm_std: number | null;
  };
  ortalama_bpm: number | null;
  ortalama_gsr: number | null;
  kontrol_ortalama_skor: number | null;
  asil_esigi: number | null;
  mod?: 'kart';
  kart_bulma?: KartBulmaSonucu;
  yalan_orani: number | null;
  yalan_skoru: number | null;
  agirliklar?: { gsr: number; nabiz: number; goruntu: number };
  goruntu_kullanildi?: boolean;
  sorular: AnalizSorusu[];
  uyarilar: string[];
}

export interface OturumSinyali {
  gsr: { t: number; mv: number }[];
  nabiz: { t: number; bpm: number }[];
  sorular: { sira: number; tur: SoruTuru; metin: string; t: number; tepki_var: number | null }[];
}