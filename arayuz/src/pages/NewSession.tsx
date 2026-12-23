import React, { useState, useEffect } from 'react';
import { participantService } from '../services/api';
import { SoruGrubu } from '../components/SoruGrubu';
import { ayarService } from '../services/ayarlar';
import { ASIL_SORULAR, KONTROL_SORULAR, NOTR_SORULAR, olcumHazirla, planOlustur } from '../services/soruPlani';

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
  const [olcum, setOlcum] = useState({ kalibrasyon_sn: 60, soru_araligi_sn: 15 });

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
  const plan = planOlustur(temiz(notr), temiz(kontrol), temiz(asil));
  const canProceed = participant !== '' && !loading && plan.length > 0;

  const handleStartSession = async () => {
    if (!canProceed) return;

    setLoading(true);
    setError('');

    try {
      // Canlı Ölçüm'de sırayla sorulacak liste (nötr, kontrol ve asıl sorular karışık sırada).
      // Sorular ölçüm ekranında da düzenlenebilir ve yeni soru eklenebilir. Oturum veri tabanına
      // ancak Canlı Ölçüm'de "Ölçümü Başlat"a basınca yazılır.
      await olcumHazirla(Number(participant), plan);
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
          <b className="mt-1 block text-brand-navy">Soru-cevap oturumu deneme amaçlıdır; asıl test Kart Testi sayfasındadır.</b>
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
        </div>

        <aside className="space-y-5 lg:sticky lg:top-24">
          <section className="rounded-2xl border border-gray-100 bg-white p-6 shadow-card">
            <h3 className="mb-2 text-lg font-bold text-brand-navy">Deneysel gözlem</h3>
            <p className="mb-5 text-xs leading-relaxed text-gray-500">
              "Ölçümü Başlat"a basınca kamera açılır ve kalibrasyon başlar: elektrotlar ve nabız sensörü takılı,
              sinyal temizken {olcum.kalibrasyon_sn} saniye beklenir (sinyal kesilirse süre baştan başlar). Ardından sorular sırayla ekrana gelir:
              önce iki nötr soru, sonra her turda bir kontrol, bir asıl ve bir nötr soru. Her sorudan sonra
              {" "}{olcum.soru_araligi_sn} saniye beklenir. Ölçüm sırasında yeni soru eklenebilir; oturum, Durdur'a basınca biter.
            </p>
            <ol className="mb-5 space-y-1">
              {plan.map((q, i) => (
                <li key={i} className="flex items-center gap-2 text-[11px] text-gray-500">
                  <span className="w-4 font-mono text-gray-400">{i + 1}.</span>
                  <span className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase ${
                    q.tur === 'asil' ? 'bg-orange-100 text-brand-orange' : q.tur === 'kontrol' ? 'bg-sky-100 text-sky-700' : 'bg-gray-100 text-gray-600'
                  }`}>{q.tur === 'asil' ? 'Asıl' : q.tur === 'kontrol' ? 'Kontrol' : 'Nötr'}</span>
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