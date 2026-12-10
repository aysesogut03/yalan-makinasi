// Canlı Ölçüm'de sırayla sorulacak hazır sorular. Yeni Oturum sayfası bu listeyi gösterir ve
// değiştirilebilir; Katılımcılar sayfasındaki "Ölç" butonu doğrudan bu varsayılanlarla başlar.
// Sorular evet/hayır ile cevaplanır. Üç tür vardır (backend/analiz.py, kontrol sorusu tekniği):
//   nötr    cevabı belli, stres yaratmayan soru: kişinin normal tepkisini ve gürültüyü ölçer
//   kontrol herkesi biraz geren genel soru: asıl sorularla karşılaştırma ölçütü
//   asıl    test edilen soru
import { api, PlanliSoru, SoruModu, sessionService, soruModuAnahtari, soruPlaniAnahtari } from './api';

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

// =============================================================================
// KART BULMA TESTİ (Gizli Bilgi Testi)
// Kişi kartlardan birini gizlice seçer ve her soruya "Hayır" der. Önce puanlanmayan bir ısınma
// sorusu, sonra her turda bütün kartlar birer kez, her turda farklı rastgele sırayla sorulur.
// Analiz backend/analiz.py'de (kart_bulma_analizi): en güçlü tepkinin çıktığı kart bulunur.
// =============================================================================

// Birbirine benzeyen sayı kartları: as, papaz, joker gibi "göze batan" kartlar herkeste fazla
// tepki yaratıp sonucu saptırır.
export const VARSAYILAN_KARTLAR = ['kupa 3', 'maça 5', 'karo 6', 'sinek 8', 'kupa 9'];
export const VARSAYILAN_ISINMA = 'Kartın joker mi?';
export const KART_TUR_SAYISI = 3;
export const KART_SORU_ARALIGI_SN = 20;
export const KART_TEKRAR_TUR_NO = 99;
export const KART_TEKRAR_BOZUK = 2; // bir kartta bu kadar bozuk soru varsa test sonunda yeniden sorulur

// Türkçe soru eki ünlü uyumuna göre: "maça 8 mi", "kupa 9 mu", "karo 3 mü", "sinek 6 mı"
const RAKAM_UNLU: Record<string, string> = { '1': 'i', '2': 'i', '3': 'ü', '4': 'ö', '5': 'e', '6': 'ı', '7': 'i', '8': 'i', '9': 'u' };
const ONLUK_UNLU: Record<string, string> = { '1': 'o', '2': 'i', '3': 'u', '4': 'ı', '5': 'i', '6': 'ı', '7': 'i', '8': 'e', '9': 'a' };

export const soruEki = (kart: string): string => {
  const sozcuk = kart.trim().toLocaleLowerCase('tr-TR');
  let unlu: string | undefined;
  const sayi = sozcuk.match(/(\d+)$/)?.[1];
  if (sayi) {
    const son = sayi[sayi.length - 1];
    unlu = son !== '0' ? RAKAM_UNLU[son] : sayi.length > 1 ? ONLUK_UNLU[sayi[sayi.length - 2]] : undefined;
  } else {
    unlu = [...sozcuk].reverse().find((h) => 'aıoueiöü'.includes(h));
  }
  if (unlu === 'a' || unlu === 'ı') return 'mı';
  if (unlu === 'o' || unlu === 'u') return 'mu';
  if (unlu === 'ö' || unlu === 'ü') return 'mü';
  return 'mi';
};

export const kartSorusu = (kart: string) => `Kartın ${kart.trim()} ${soruEki(kart)}?`;

const karistir = <T,>(dizi: T[]): T[] => {
  const d = [...dizi];
  for (let i = d.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [d[i], d[j]] = [d[j], d[i]];
  }
  return d;
};

/**
 * Her tur için rastgele kart sırası. Kurallar: bir kart her turda farklı bir sıraya düşer
 * (seçilen kart hep aynı yerde gelmesin) ve bir turun son kartı sonraki turun ilk kartı olmaz
 * (aynı kart arka arkaya sorulmasın).
 */
export const kartTurlari = (kartlar: string[], turSayisi = KART_TUR_SAYISI): string[][] => {
  let turlar: string[][] = [];
  for (let deneme = 0; deneme < 5000; deneme++) {
    turlar = Array.from({ length: turSayisi }, () => karistir(kartlar));
    const yerFarkli = turSayisi > kartlar.length
      || kartlar.every((k) => new Set(turlar.map((t) => t.indexOf(k))).size === turSayisi);
    const ardArdaYok = turlar.every((t, i) => i === 0 || turlar[i - 1][turlar[i - 1].length - 1] !== t[0]);
    if (yerFarkli && ardArdaYok) break;
  }
  return turlar;
};

/** Kart bulma testinin soru planı: ısınma sorusu + her turda bütün kartlar (rastgele sırayla). */
export const kartPlaniOlustur = (
  kartlar: string[],
  isinma = VARSAYILAN_ISINMA,
  turBasiTampon = false,
  turSayisi = KART_TUR_SAYISI,
): PlanliSoru[] => {
  const plan: PlanliSoru[] = [];
  kartTurlari(kartlar, turSayisi).forEach((tur, i) => {
    if (isinma.trim() && (i === 0 || turBasiTampon)) plan.push({ metin: isinma.trim(), tur: 'notr', tur_no: i === 0 ? 0 : i + 1 });
    tur.forEach((kart) => plan.push({ metin: kartSorusu(kart), tur: 'asil', kart, tur_no: i + 1 }));
  });
  return plan;
};

/** Katılımcı için oturum açar, soru planını kaydeder ve Canlı Ölçüm için aktif oturumu ayarlar. */
export async function olcumOturumuAc(katilimciId: number, plan?: PlanliSoru[], notlar?: string, mod: SoruModu = 'klasik') {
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
    test_adi: mod === 'kart' ? 'Kart Bulma Testi' : 'Poligraf Biyosinyal Oturumu',
    notlar: notlar ?? `Hazırlanan soru sayısı: ${plan.length}`,
  });
  const kayitId: string = sonuc?.data?.kayit_id ?? '';
  sessionStorage.setItem('aktifOturumId', kayitId);
  sessionStorage.setItem(soruPlaniAnahtari(kayitId), JSON.stringify(plan));
  sessionStorage.setItem(soruModuAnahtari(kayitId), mod);
  return sonuc.data;
}
