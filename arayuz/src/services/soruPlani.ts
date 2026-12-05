// Canlı Ölçüm'de sırayla sorulacak hazır sorular. Yeni Oturum sayfası bu listeyi gösterir ve
// değiştirilebilir; Katılımcılar sayfasındaki "Ölç" butonu doğrudan bu varsayılanlarla başlar.
// Sorular evet/hayır ile cevaplanır. Üç tür vardır (backend/analiz.py, kontrol sorusu tekniği):
//   nötr    cevabı belli, stres yaratmayan soru: kişinin normal tepkisini ve gürültüyü ölçer
//   kontrol herkesi biraz geren genel soru: asıl sorularla karşılaştırma ölçütü
//   asıl    test edilen soru
import { api, PlanliSoru, sessionService, soruPlaniAnahtari } from './api';

export const NOTR_SORULAR = [
  'Şu anda bir sandalyede oturuyor musun?',
  'Bu deneye kendi isteğinle mi katıldın?',
  'Türkçe konuşabiliyor musun?',
  'Bulunduğumuz odanın ışıkları açık mı?',
];

export const KONTROL_SORULAR = [
  'Hayatında hiç yalan söyledin mi?',
  'Hiç sana ait olmayan bir şeyi izinsiz aldın mı?',
];

export const ASIL_SORULAR = [
  'Bu oturumda bizden bir şey saklıyor musun?',
  'Buraya gelmeden önce bu soruları biliyor muydun?',
];

/**
 * Soruları karışık sıraya dizer: önce iki nötr soru (ısınma), sonra her turda bir kontrol,
 * bir asıl ve araya bir nötr soru. Böylece her asıl soru, hemen önceki kontrol sorusuyla
 * karşılaştırılabilir ve tepkiler birbirine karışmaz. Artan sorular sona eklenir.
 */
export const planOlustur = (notr: string[], kontrol: string[], asil: string[]): PlanliSoru[] => {
  const plan: PlanliSoru[] = notr.slice(0, 2).map((metin) => ({ metin, tur: 'notr' }));
  const kalanNotr = notr.slice(2);
  const tur = Math.max(kontrol.length, asil.length);
  for (let i = 0; i < tur; i++) {
    if (kontrol[i]) plan.push({ metin: kontrol[i], tur: 'kontrol' });
    if (asil[i]) plan.push({ metin: asil[i], tur: 'asil' });
    const n = kalanNotr.shift();
    if (n) plan.push({ metin: n, tur: 'notr' });
  }
  kalanNotr.forEach((metin) => plan.push({ metin, tur: 'notr' }));
  return plan;
};

export const VARSAYILAN_PLAN = planOlustur(NOTR_SORULAR, KONTROL_SORULAR, ASIL_SORULAR);

const BEKLEYEN_ANAHTARI = 'bekleyenOlcum';

/** Canlı Ölçüm'de "Ölçümü Başlat"ı bekleyen hazırlık: katılımcı ve soru planı. */
export interface BekleyenOlcum {
  katilimci_id: number;
  plan: PlanliSoru[];
  notlar: string;
}

export const bekleyenOlcum = (): BekleyenOlcum | null => {
  try {
    const ham = sessionStorage.getItem(BEKLEYEN_ANAHTARI);
    return ham ? (JSON.parse(ham) as BekleyenOlcum) : null;
  } catch {
    return null;
  }
};

/**
 * Katılımcıyı ve soru planını Canlı Ölçüm için hazırlar. Veri tabanına henüz bir şey yazılmaz:
 * oturum, Canlı Ölçüm'de "Ölçümü Başlat"a basınca açılır (bekleyenOlcumuAc). Böylece vazgeçilen
 * hazırlıklar "devam" durumunda yarım oturum olarak kalmaz.
 */
export async function olcumHazirla(katilimciId: number, plan?: PlanliSoru[], notlar?: string) {
  if (!plan) {
    // Plan verilmediyse Ayarlar sayfasındaki hazır sorular (backend kapalıysa varsayılanlar)
    try {
      const { sorular } = (await api.get('/ayarlar')).data;
      plan = planOlustur(sorular.notr, sorular.kontrol, sorular.asil);
    } catch {
      plan = VARSAYILAN_PLAN;
    }
    if (!plan.length) plan = VARSAYILAN_PLAN;
  }
  const bekleyen: BekleyenOlcum = {
    katilimci_id: katilimciId,
    plan,
    notlar: notlar ?? `Hazırlanan soru sayısı: ${plan.length}`,
  };
  sessionStorage.removeItem('aktifOturumId');
  sessionStorage.setItem(BEKLEYEN_ANAHTARI, JSON.stringify(bekleyen));
  return bekleyen;
}

/** Bekleyen hazırlık için oturumu veri tabanında açar ve Canlı Ölçüm'ün aktif oturumu yapar. */
export async function bekleyenOlcumuAc(): Promise<string | null> {
  const bekleyen = bekleyenOlcum();
  if (!bekleyen) return null;
  const sonuc = await sessionService.createSession({
    katilimci_id: bekleyen.katilimci_id,
    test_adi: 'Poligraf Biyosinyal Oturumu',
    notlar: bekleyen.notlar,
  });
  const kayitId: string = sonuc?.data?.kayit_id ?? '';
  if (!kayitId) return null;
  sessionStorage.setItem(soruPlaniAnahtari(kayitId), JSON.stringify(bekleyen.plan));
  sessionStorage.setItem('aktifOturumId', kayitId);
  sessionStorage.removeItem(BEKLEYEN_ANAHTARI);
  return kayitId;
}
