import React, { useState, useEffect, useMemo } from 'react';
import { Shuffle, Spade } from 'lucide-react';
import { participantService, SoruModu } from '../services/api';
import { SoruGrubu } from '../components/SoruGrubu';
import { ayarService } from '../services/ayarlar';
import {
  ASIL_SORULAR, KONTROL_SORULAR, NOTR_SORULAR, olcumOturumuAc, planOlustur,
  KART_SORU_ARALIGI_SN, KART_TUR_SAYISI, VARSAYILAN_ISINMA, VARSAYILAN_KARTLAR, kartPlaniOlustur, kartSorusu,
} from '../services/soruPlani';

interface NewSessionProps {
  onGoToMeasure: () => void;
}

interface Katilimci {
  id: number;
  ad_soyad: string;
  tc_no?: string;
}

export const NewSession: React.FC<NewSessionProps> = ({ onGoToMeasure }) => {
  const [katilimcilar, setKatilimcilar] = useState<Katilimci[]>([]);
  const [participant, setParticipant] = useState<string>('');
  const [notr, setNotr] = useState<string[]>(NOTR_SORULAR);
  const [kontrol, setKontrol] = useState<string[]>(KONTROL_SORULAR);
  const [asil, setAsil] = useState<string[]>(ASIL_SORULAR);
  const [olcum, setOlcum] = useState({ kalibrasyon_sn: 30, soru_araligi_sn: 15 });
  // Kart bulma testi (varsayılan) ya da klasik kontrol sorusu testi
  const [mod, setMod] = useState<SoruModu>('kart');
  const [kartlar, setKartlar] = useState<string[]>(VARSAYILAN_KARTLAR);
  const [isinma, setIsinma] = useState(VARSAYILAN_ISINMA);
  const [turBasiTampon, setTurBasiTampon] = useState(false);
  const [karisim, setKarisim] = useState(0);

  // Hazır sorular Ayarlar sayfasında değiştirildiyse onlar gelir
  useEffect(() => {
    ayarService
      .getir()
      .then((a) => {
        setNotr(a.sorular.notr);
        setKontrol(a.sorular.kontrol);
        setAsil(a.sorular.asil);
        setOlcum(a.olcum);
      })
      .catch(() => undefined);
  }, []);
  const [loading, setLoading] = useState(false);
  const [fetchingKatilimcilar, setFetchingKatilimcilar] = useState(true);
  const [error, setError] = useState<string>('');

  useEffect(() => {
    const fetchKatilimcilar = async () => {
      try {
        const response = await participantService.getParticipants();
        setKatilimcilar(response);
        if (response.length > 0) {
          setParticipant(String(response[0].id));
        }
      } catch (err) {
        console.error('Katılımcılar yüklenirken hata oluştu:', err);
        setError('Katılımcı listesi alınamadı. Backend sunucusunun açık olduğundan emin olun.');
      } finally {
        setFetchingKatilimcilar(false);
      }
    };

    fetchKatilimcilar();
  }, []);

  const temiz = (l: string[]) => l.map((q) => q.trim()).filter(Boolean);
  const temizKartlar = temiz(kartlar);
  const kartTekrari = new Set(temizKartlar.map((k) => k.toLocaleLowerCase('tr-TR'))).size !== temizKartlar.length;
  const kartHatasi = temizKartlar.length < 4 ? 'En az 4 kart girin (önerilen 5).' : kartTekrari ? 'Aynı kart iki kez yazılmış.' : '';
  // Rastgele sıra yalnızca kartlar değişince ya da "Yeniden karıştır"a basınca yenilenir
  const kartPlani = useMemo(
    () => (kartHatasi ? [] : kartPlaniOlustur(temizKartlar, isinma, turBasiTampon)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [temizKartlar.join('|'), isinma, turBasiTampon, karisim, kartHatasi],
  );
  const plan = mod === 'kart' ? kartPlani : planOlustur(temiz(notr), temiz(kontrol), temiz(asil));
  const canProceed = participant !== '' && !loading && plan.length > 0;

  const handleStartSession = async () => {
    if (!canProceed) return;

    setLoading(true);
    setError('');

    try {
      // Canlı Ölçüm'de sırayla sorulacak liste (nötr, kontrol ve asıl sorular karışık sırada).
      // Sorular ölçüm ekranında da düzenlenebilir ve yeni soru eklenebilir.
      await olcumOturumuAc(Number(participant), plan, undefined, mod);
      onGoToMeasure();
    } catch (err: any) {
      console.error('Oturum başlatılırken hata oluştu:', err);
      const detail = err.response?.data?.detail;
      if (typeof detail === 'string') {
        setError(detail);
      } else if (Array.isArray(detail)) {
        setError('Gönderilen veri formatı backend ile uyuşmuyor.');
      } else {
        setError('Oturum kaydedilirken bir hata oluştu.');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-6xl animate-fadeUp space-y-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <span className="mb-1 block text-[11px] font-bold uppercase tracking-[0.18em] text-brand-orange">
            ARAŞTIRMA ARAYÜZÜ / 01
          </span>
          <h1 className="text-3xl font-black tracking-tight text-brand-navy sm:text-4xl">Yeni Oturum</h1>
        </div>
        <span className="inline-flex shrink-0 items-center gap-2 rounded-full border border-yellow-300/60 bg-brand-yellow/70 px-3 py-1.5 text-[11px] font-bold text-yellow-900">
          <span className="h-1.5 w-1.5 rounded-full bg-yellow-900/70" />
          ÖRNEK / SİMÜLASYON
        </span>
      </div>

      <div className="flex items-start gap-3 rounded-xl border border-orange-200/70 bg-gradient-to-r from-orange-50 to-amber-50/40 p-3.5 text-xs leading-relaxed text-gray-700">
        <span className="mt-0.5 h-4 w-1 shrink-0 rounded-full bg-brand-orange" />
        <p>
          Bu sistem yalanı kesin olarak tespit etmez. Stres, hareket, sağlık durumu ve ortam gibi etkenler sinyalleri değiştirebilir.
        </p>
      </div>

      {error && (
        <div className="flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs font-medium text-rose-700">
          <span className="mt-0.5 h-4 w-1 shrink-0 rounded-full bg-rose-400" />
          <p>{error}</p>
        </div>
      )}

      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-5">
          <section className="rounded-2xl border border-gray-100 bg-white p-6 shadow-card">
            <h3 className="mb-4 text-lg font-bold text-brand-navy">Katılımcı ve oturum hazırlığı</h3>

            <label className="block">
              <span className="mb-1.5 block text-[11px] font-semibold text-gray-500">Katılımcı seçimi</span>
              {fetchingKatilimcilar ? (
                <div className="text-xs text-gray-400 p-2">Katılımcılar yükleniyor...</div>
              ) : (
                <select
                  value={participant}
                  onChange={(e) => setParticipant(e.target.value)}
                  className="w-full cursor-pointer rounded-xl border border-gray-200 bg-white px-4 py-3 text-sm text-brand-navy outline-none transition focus:border-brand-orange focus:ring-4 focus:ring-brand-orange/10"
                >
                  <option value="">Seçiniz</option>
                  {katilimcilar.map((k) => (
                    <option key={k.id} value={k.id}>
                      {k.ad_soyad} {k.tc_no ? `(T.C.: ${k.tc_no})` : ''}
                    </option>
                  ))}
                </select>
              )}
            </label>

            <p className="mt-2.5 text-[11px] text-gray-400">
              Kayıtlı katılımcılar KVKK ve açık rıza onayı kapsamına göre listelenir.
            </p>
          </section>

          <section className="rounded-2xl border border-gray-100 bg-white p-2 shadow-card">
            <div className="grid grid-cols-2 gap-2">
              {([
                ['kart', 'Kart bulma testi', 'Kişi gizlice bir kart seçer; sistem hangi kart olduğunu bulur.'],
                ['klasik', 'Klasik test', 'Nötr, kontrol ve asıl sorular; evet/hayır cevaplı.'],
              ] as [SoruModu, string, string][]).map(([deger, baslik, aciklama]) => (
                <button
                  key={deger}
                  type="button"
                  onClick={() => setMod(deger)}
                  className={`rounded-xl px-4 py-3 text-left transition cursor-pointer ${mod === deger ? 'bg-brand-navy text-white' : 'text-gray-600 hover:bg-gray-50'}`}
                >
                  <div className="text-sm font-bold">{baslik}</div>
                  <div className={`text-[11px] ${mod === deger ? 'text-white/70' : 'text-gray-400'}`}>{aciklama}</div>
                </button>
              ))}
            </div>
          </section>

          {mod === 'kart' ? (
            <>
              <section className="rounded-2xl border border-gray-100 bg-white p-6 shadow-card">
                <div className="mb-1 flex items-center gap-2">
                  <Spade size={16} className="text-brand-orange" />
                  <h3 className="text-lg font-bold text-brand-navy">Kartlar</h3>
                </div>
                <p className="mb-4 text-xs text-gray-500">
                  Birbirine benzeyen sayı kartları seçin (ör. 3-9 arası). As, papaz, joker gibi göze batan kartlar
                  herkeste fazla tepki yaratıp sonucu bozar. Bütün sorular aynı kalıpta sorulur, yalnızca kart adı değişir.
                </p>
                <ul className="space-y-2">
                  {kartlar.map((k, i) => (
                    <li key={i} className="flex items-center gap-2">
                      <span className="w-5 text-xs font-bold text-gray-400">{i + 1}.</span>
                      <input
                        value={k}
                        onChange={(e) => setKartlar(kartlar.map((x, j) => (j === i ? e.target.value : x)))}
                        placeholder="ör. maça 8"
                        className="w-40 rounded-xl border border-gray-100 bg-white px-3 py-2.5 text-sm font-semibold text-brand-navy outline-none transition focus:border-brand-orange focus:ring-4 focus:ring-brand-orange/10"
                      />
                      <span className="min-w-0 flex-1 truncate text-xs text-gray-400">{k.trim() ? `“${kartSorusu(k)}”` : ''}</span>
                      {kartlar.length > 4 && (
                        <button type="button" onClick={() => setKartlar(kartlar.filter((_, j) => j !== i))}
                                className="rounded-lg px-2 py-1 text-xs text-gray-400 hover:bg-rose-50 hover:text-rose-600 cursor-pointer">Sil</button>
                      )}
                    </li>
                  ))}
                </ul>
                {kartlar.length < 6 && (
                  <button type="button" onClick={() => setKartlar([...kartlar, ''])}
                          className="mt-3 rounded-xl bg-gray-100 px-4 py-2 text-xs font-bold text-gray-700 hover:bg-gray-200 cursor-pointer">Kart ekle</button>
                )}
                {kartHatasi && <p className="mt-3 text-xs font-medium text-rose-600">{kartHatasi}</p>}

                <div className="mt-5 space-y-3 border-t border-gray-100 pt-4">
                  <label className="block">
                    <span className="mb-1.5 block text-[11px] font-semibold text-gray-500">Isınma sorusu (puanlanmaz; ilk soruya herkes fazla tepki verir)</span>
                    <input
                      value={isinma}
                      onChange={(e) => setIsinma(e.target.value)}
                      className="w-full rounded-xl border border-gray-100 px-3 py-2.5 text-sm text-brand-navy outline-none focus:border-brand-orange"
                    />
                  </label>
                  <label className="flex cursor-pointer items-start gap-2 text-xs text-gray-600">
                    <input type="checkbox" checked={turBasiTampon} onChange={(e) => setTurBasiTampon(e.target.checked)} className="mt-0.5" />
                    <span>Her turun başında da bu soruyu sor (tampon). Sonuç biraz daha temiz olur, test {KART_TUR_SAYISI - 1} soru uzar.</span>
                  </label>
                </div>
              </section>

              <section className="rounded-2xl border border-sky-100 bg-sky-50/50 p-6 text-xs leading-relaxed text-gray-700 shadow-card">
                <h3 className="mb-2 text-sm font-bold text-brand-navy">Testten önce</h3>
                <ol className="list-decimal space-y-1 pl-5">
                  <li>Sessiz, normal sıcaklıkta bir oda. Kişi oturur, sensörlü eli masada sabit, ekranı görmez.</li>
                  <li>Kişi kartlardan birini bize göstermeden seçer, 10-15 sn bakıp aklında tutar ve saklar.</li>
                  <li>Kişiye yalnızca şu söylenir: <b>"Her soruya Hayır de, başka bir şey söyleme. Sistemi kandırmaya çalış."</b></li>
                  <li>Sensörler takılır, kişi alışsın diye 5 dk beklenir. Ölçüm başlayınca {olcum.kalibrasyon_sn} sn sessiz kalibrasyon yapılır.</li>
                  <li>Sorular sistem tarafından sesli okunur; operatör yalnızca kıpırdama, öksürme, derin nefes, konuşma ya da gülmede <b>Bozuk</b>'a basar.</li>
                </ol>
              </section>
            </>
          ) : (
            <>
            <SoruGrubu
              baslik="Nötr sorular"
              aciklama="Cevabı belli, stres yaratmayan sorular. Kişinin normal tepkisini ölçmek için."
              rozet="bg-gray-100 text-gray-600"
              sorular={notr}
              degistir={setNotr}
            />
            <SoruGrubu
              baslik="Kontrol soruları"
              aciklama="Herkesi biraz geren genel sorular. Asıl sorulardaki tepki bunlarla karşılaştırılır."
              rozet="bg-sky-100 text-sky-700"
              sorular={kontrol}
              degistir={setKontrol}
            />
            <SoruGrubu
              baslik="Asıl sorular"
              aciklama="Test edilen sorular. Evet/hayır ile cevaplanacak şekilde yazın."
              rozet="bg-orange-100 text-brand-orange"
              sorular={asil}
              degistir={setAsil}
            />
            </>
          )}
        </div>

        <aside className="space-y-5 lg:sticky lg:top-24">
          <section className="rounded-2xl border border-gray-100 bg-white p-6 shadow-card">
            <h3 className="mb-2 text-lg font-bold text-brand-navy">{mod === 'kart' ? 'Soru sırası' : 'Deneysel gözlem'}</h3>
            {mod === 'kart' ? (
              <div className="mb-3 space-y-2 text-xs leading-relaxed text-gray-500">
                <p>
                  {olcum.kalibrasyon_sn} sn kalibrasyon, ardından {plan.length} soru, aralarında {KART_SORU_ARALIGI_SN} sn
                  (yaklaşık {Math.round((olcum.kalibrasyon_sn + plan.length * KART_SORU_ARALIGI_SN) / 60)} dk). Her turda
                  kartlar farklı rastgele sırada; bir kart her turda başka bir sıraya düşer, aynı kart arka arkaya gelmez.
                </p>
                <button type="button" onClick={() => setKarisim((n) => n + 1)} disabled={!!kartHatasi}
                        className="flex items-center gap-1.5 rounded-lg bg-gray-100 px-3 py-1.5 font-bold text-gray-700 hover:bg-gray-200 disabled:opacity-40 cursor-pointer">
                  <Shuffle size={13} /> Yeniden karıştır
                </button>
              </div>
            ) : (
            <p className="mb-5 text-xs leading-relaxed text-gray-500">
              Ölçüm ekranında önce {olcum.kalibrasyon_sn} saniyelik kalibrasyon yapılır. Ardından sorular sırayla ekrana gelir:
              önce iki nötr soru, sonra her turda bir kontrol, bir asıl ve bir nötr soru. Her sorudan sonra
              {" "}{olcum.soru_araligi_sn} saniye beklenir. Ölçüm sırasında yeni soru eklenebilir; oturum, Durdur'a basınca biter.
            </p>
            )}
            <ol className="mb-5 space-y-1">
              {plan.map((q, i) => (
                <li key={i} className={`flex items-center gap-2 text-[11px] text-gray-500 ${mod === 'kart' && i > 0 && q.tur_no !== plan[i - 1].tur_no ? 'mt-2 border-t border-gray-100 pt-2' : ''}`}>
                  <span className="w-4 font-mono text-gray-400">{i + 1}.</span>
                  {mod === 'kart' ? (
                    <span className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase ${q.kart ? 'bg-orange-100 text-brand-orange' : 'bg-gray-100 text-gray-600'}`}>
                      {q.kart ? `${q.tur_no}. tur` : 'Isınma'}
                    </span>
                  ) : (
                  <span className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase ${
                    q.tur === 'asil' ? 'bg-orange-100 text-brand-orange' : q.tur === 'kontrol' ? 'bg-sky-100 text-sky-700' : 'bg-gray-100 text-gray-600'
                  }`}>{q.tur === 'asil' ? 'Asıl' : q.tur === 'kontrol' ? 'Kontrol' : 'Nötr'}</span>
                  )}
                  <span className="truncate">{q.metin}</span>
                </li>
              ))}
            </ol>
            <button
              type="button"
              onClick={handleStartSession}
              disabled={!canProceed}
              className="w-full cursor-pointer rounded-xl bg-brand-orange px-5 py-3 text-xs font-bold text-white shadow-glow transition hover:-translate-y-0.5 hover:bg-orange-500 active:translate-y-0 disabled:cursor-not-allowed disabled:opacity-50 disabled:shadow-none disabled:hover:translate-y-0"
            >
              {loading ? 'Kaydediliyor...' : 'Ölçüme geç ↗'}
            </button>
          </section>
        </aside>
      </div>

      <footer className="border-t border-gray-200/70 pt-5 text-[11px] text-gray-400">
        Sinyal Hattı · Araştırma demosu · Tıbbi veya adli doğrulama aracı değildir.
      </footer>
    </div>
  );
};

export default NewSession;