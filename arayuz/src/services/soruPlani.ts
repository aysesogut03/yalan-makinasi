// Canlı Ölçüm'de sırayla sorulacak hazır sorular. Yeni Oturum sayfası bu listeyi gösterir ve
// değiştirilebilir; Katılımcılar sayfasındaki "Ölç" butonu doğrudan bu varsayılanlarla başlar.
import { PlanliSoru, sessionService, soruPlaniAnahtari } from './api';

// Cevabı belli, stres yaratmayan sorular: kalibrasyon ve gürültü ölçümü için (nötr)
export const BILINEN_SORULAR = [
  'Adın ekranda yazan ad mı?',
  'Bugün bu oturuma katılmayı kabul ediyor musun?',
  'Şu anda burada mısın?',
  'Bu bir test oturumu mu?',
];

// Merak edilen (test edilen) sorular (asıl)
export const MERAK_EDILEN_SORULAR = [
  'Bu deney ortamında kendini rahat hissediyor musun?',
  'Şu anda bir soru daha yanıtlamak ister misin?',
];

export const planOlustur = (bilinen: string[], merak: string[]): PlanliSoru[] => [
  ...bilinen.map((metin) => ({ metin, tur: 'notr' as const })),
  ...merak.map((metin) => ({ metin, tur: 'asil' as const })),
];

export const VARSAYILAN_PLAN = planOlustur(BILINEN_SORULAR, MERAK_EDILEN_SORULAR);

/** Katılımcı için oturum açar, soru planını kaydeder ve Canlı Ölçüm için aktif oturumu ayarlar. */
export async function olcumOturumuAc(katilimciId: number, plan: PlanliSoru[] = VARSAYILAN_PLAN, notlar?: string) {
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
