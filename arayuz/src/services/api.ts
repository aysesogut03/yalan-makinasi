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

// Token geçersiz ya da süresi dolmuşsa (backend 401) giriş ekranına dönülür
api.interceptors.response.use(undefined, (error) => {
  if (error?.response?.status === 401 && localStorage.getItem('token')) {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    window.location.reload();
  }
  return Promise.reject(error);
});

/** Başlık eklenemeyen adreslere (websocket, indirme bağlantısı) token'ı ?token= ile ekler. */
export const tokenli = (url: string) =>
  `${url}${url.includes('?') ? '&' : '?'}token=${encodeURIComponent(localStorage.getItem('token') ?? '')}`;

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
  get: async (id: number): Promise<Katilimci> => {
    const response = await api.get(`/katilimcilar/${id}`);
    return response.data;
  },
};

// Kalibrasyondan çıkan, kişinin normal (dinlenme) değerleri
export interface NormalDegerler {
  dinlenme_sn: number;
  ortalama_gsr?: number | null;     // kalibrasyondaki aritmetik ortalama (ekranda gösterilen)
  ortalama_bpm?: number | null;
  gsr_olcum_sayisi?: number;
  nabiz_olcum_sayisi?: number;
  normal_gsr: number | null;
  normal_gsr_std: number | null;
  normal_bpm: number | null;
  normal_bpm_std: number | null;
}

// "Ölçümü Başlat"ta kameranın durumu: zaten açık, şimdi açılıyor ya da açılamadı (nedeniyle)
export interface KameraAcilis {
  durum: 'acik' | 'aciliyor' | 'acilamadi';
  hata?: string;
}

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
  // Ölçümü başlatır: kamerayı açar ve görüntü kalibrasyonunu başlatır
  startMeasurement: async (kayitId: string): Promise<{ kamera: KameraAcilis }> => {
    const response = await api.post(`/oturumlar/kayit/${kayitId}/baslat`);
    return response.data;
  },
  // Kalibrasyon bitti: son sure_sn saniye, kişinin normal değerlerinin hesaplanacağı aralıktır.
  // Dönen normal değerler (ortanca ± yayılım) Canlı Ölçüm'de gösterilir.
  saveCalibration: async (kayitId: string, sureSn: number): Promise<{ oturum: OturumDetay; normal: NormalDegerler | null }> => {
    const response = await api.post(`/oturumlar/kayit/${kayitId}/kalibrasyon`, { sure_sn: sureSn });
    return response.data;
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
    data: { metin: string; tur: SoruTuru; sure_sn?: number },
  ): Promise<Soru> => {
    const response = await api.post(`/oturumlar/kayit/${kayitId}/sorular`, data);
    return response.data.data;
  },
  answerQuestion: async (kayitId: string, sira: number, cevap: 'evet' | 'hayir'): Promise<Soru> => {
    const response = await api.put(`/oturumlar/kayit/${kayitId}/sorular/${sira}`, { cevap });
    return response.data.data;
  },
  // Ölçüm sürerken tek sorunun anlık sonucu; tepki penceresi kapanana kadar "bekleniyor" döner
  getQuestionResult: async (kayitId: string, sira: number): Promise<SoruSonucu> => {
    const response = await api.get(`/oturumlar/kayit/${kayitId}/sorular/${sira}/sonuc`);
    return response.data;
  },
};

// Asıl sorulara verilen karar; nötr/kontrol sorularda ve ölçülemeyen sorularda null
export type Karar = 'dogru' | 'supheli' | 'yalan';

export type SoruSonucu =
  | { durum: 'bekleniyor'; kalan_sn: number }
  | { durum: 'hata'; mesaj: string }
  | {
      durum: 'hazir';
      sira: number;
      tur: SoruTuru;
      karar: Karar | null;
      skor: number | null;
      tepki_var: boolean | null;
      gsr_z: number | null;
      nabiz_z: number | null;
      goruntu_z: number | null;
      asil_esigi: number;
      uyarilar: string[];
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
}

export const soruPlaniAnahtari = (kayitId: string) => `soruPlani_${kayitId}`;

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
  kalibrasyon_bas?: number | null;
  kalibrasyon_son?: number | null;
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
  karar?: Karar | null;
  uyarilar: string[];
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
  asil_esigi: number;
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