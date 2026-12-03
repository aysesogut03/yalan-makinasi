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

/** Katılımcı için oturum açar, soru planını kaydeder ve Canlı Ölçüm için aktif oturumu ayarlar. */
export async function olcumOturumuAc(katilimciId: number, plan?: PlanliSoru[], notlar?: string) {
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
  const sonuc = await sessionService.createSession({
    katilimci_id: katilimciId,
    test_adi: 'Poligraf Biyosinyal Oturumu',
    notlar: notlar ?? `Hazırlanan soru sayısı: ${plan.length}`,
  });
  const kayitId: string = sonuc?.data?.kayit_id ?? '';
  sessionStorage.setItem('aktifOturumId', kayitId);
  sessionStorage.setItem(soruPlaniAnahtari(kayitId), JSON.stringify(plan));
  return sonuc.data;
}
