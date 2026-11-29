import React, { useEffect, useState } from 'react';
import { MessageCircleQuestion, Send, SkipForward, Timer, CheckCircle2, Plus } from 'lucide-react';
import { sessionService, PlanliSoru, Soru, SoruTuru, soruPlaniAnahtari } from '../services/api';
import { VARSAYILAN_PLAN } from '../services/soruPlani';

// Soru sorma paneli. Yeni Oturum'da hazırlanan sorular (önce 4 bilinen cevaplı soru, sonra
// merak edilen sorular) sırayla gelir; yazmak gerekmez. İlk soru 60 sn'lik kalibrasyondan,
// sonrakiler bir önceki sorudan 15 sn sonra açılır. "Soruyu sor"a basıldığı an bilgisayar
// saatiyle kaydedilir; bu zaman veri hattının CSV'lerindeki "t" ile aynı saattir, böylece
// her sorudan sonraki GSR ve nabız tepkisi bulunabilir. Listede olmayan bir soru da yazılarak
// sorulabilir.

interface SoruPaneliProps {
  running: boolean;
  elapsed: number;
}

const DINLENME_SN = 60;      // Kalibrasyon: ilk sorudan önce sakin bekleme
const SORU_ARALIGI_SN = 15;  // GSR tepkisi birkaç saniyede başlar ve yavaş söner; tepkiler karışmasın


const TURLER: { deger: SoruTuru; etiket: string; aciklama: string }[] = [
  { deger: 'notr', etiket: 'Nötr', aciklama: 'Cevabı belli, stres yaratmayan soru' },
  { deger: 'kontrol', etiket: 'Kontrol', aciklama: 'Herkesi biraz geren genel soru' },
  { deger: 'asil', etiket: 'Asıl', aciklama: 'Test edilen soru' },
];

const TUR_RENGI: Record<SoruTuru, string> = {
  notr: 'bg-gray-100 text-gray-600',
  kontrol: 'bg-sky-100 text-sky-700',
  asil: 'bg-orange-100 text-brand-orange',
};

const etiket = (tur: SoruTuru) => TURLER.find((t) => t.deger === tur)?.etiket ?? tur;

const planiOku = (kayitId: string | null): PlanliSoru[] => {
  if (!kayitId) return VARSAYILAN_PLAN;
  try {
    const ham = sessionStorage.getItem(soruPlaniAnahtari(kayitId));
    const plan = ham ? (JSON.parse(ham) as PlanliSoru[]) : null;
    return plan && plan.length ? plan : VARSAYILAN_PLAN;
  } catch {
    return VARSAYILAN_PLAN;
  }
};

const TurSecici: React.FC<{ deger: SoruTuru; degistir: (t: SoruTuru) => void; kapali?: boolean }> = ({ deger, degistir, kapali }) => (
  <div className="flex gap-1">
    {TURLER.map((t) => (
      <button
        key={t.deger}
        type="button"
        title={t.aciklama}
        disabled={kapali}
        onClick={() => degistir(t.deger)}
        className={`rounded-lg px-2.5 py-1 text-[11px] font-bold transition cursor-pointer disabled:cursor-not-allowed ${
          deger === t.deger ? 'bg-brand-navy text-white' : 'bg-gray-100 text-gray-500 hover:bg-gray-200'
        }`}
      >
        {t.etiket}
      </button>
    ))}
  </div>
);

export const SoruPaneli: React.FC<SoruPaneliProps> = ({ running, elapsed }) => {
  const kayitId = sessionStorage.getItem('aktifOturumId');
  const [plan, setPlan] = useState<PlanliSoru[]>(() => planiOku(kayitId));
  const [siradaki, setSiradaki] = useState(0);  // plandaki sıradaki sorunun yeri
  const [sorular, setSorular] = useState<Soru[]>([]);
  const [ekMetin, setEkMetin] = useState('');
  const [ekTur, setEkTur] = useState<SoruTuru>('kontrol');
  const [ekAcik, setEkAcik] = useState(false);
  const [hata, setHata] = useState('');
  const [gonderiliyor, setGonderiliyor] = useState(false);

  // Yeni bir oturum açılınca ("Ölçüme geç") plan baştan yüklenir. Durdur'a basılınca
  // (kayitId silinir) sorulan sorular ekranda kalır.
  useEffect(() => {
    if (!kayitId) return;
    setPlan(planiOku(kayitId));
    setSiradaki(0);
    setSorular([]);
  }, [kayitId]);

  const kapali = !running || !kayitId;

  // Bekleme: ilk soru kalibrasyondan, sonrakiler son sorudan belli bir süre sonra
  const sonSoru = sorular[sorular.length - 1];
  const gecen = sonSoru?.sure_sn != null ? elapsed - sonSoru.sure_sn : null;
  const kalanSn = !running ? null
    : !sonSoru ? Math.max(0, DINLENME_SN - elapsed)
    : Math.max(0, Math.ceil(SORU_ARALIGI_SN - (gecen ?? SORU_ARALIGI_SN)));
  const hazir = !kapali && kalanSn === 0;
  const planBitti = siradaki >= plan.length;
  const mevcut = planBitti ? null : plan[siradaki];

  const kaydet = async (metin: string, tur: SoruTuru) => {
    if (!kayitId || gonderiliyor) return false;
    setGonderiliyor(true);
    setHata('');
    try {
      const soru = await sessionService.askQuestion(kayitId, { metin, tur, sure_sn: elapsed });
      setSorular((s) => [...s, soru]);
      return true;
    } catch (err) {
      console.error('Soru kaydedilemedi:', err);
      setHata('Soru kaydedilemedi. Backend sunucusu açık mı?');
      return false;
    } finally {
      setGonderiliyor(false);
    }
  };

  const planliSoruyuSor = async () => {
    if (!mevcut || !hazir) return;
    if (await kaydet(mevcut.metin, mevcut.tur)) setSiradaki((i) => i + 1);
  };

  const ekSoruSor = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ekMetin.trim() || !hazir) return;
    if (await kaydet(ekMetin.trim(), ekTur)) setEkMetin('');
  };

  const mevcutTurunuDegistir = (tur: SoruTuru) =>
    setPlan((p) => p.map((q, i) => (i === siradaki ? { ...q, tur } : q)));

  const cevapla = async (sira: number, cevap: 'evet' | 'hayir') => {
    if (!kayitId) return;
    try {
      const guncel = await sessionService.answerQuestion(kayitId, sira, cevap);
      setSorular((s) => s.map((q) => (q.sira === sira ? guncel : q)));
    } catch (err) {
      console.error('Cevap kaydedilemedi:', err);
      setHata('Cevap kaydedilemedi.');
    }
  };

  const zaman = (sn: number | null) =>
    sn == null ? '--:--' : `${String(Math.floor(sn / 60)).padStart(2, '0')}:${String(Math.floor(sn % 60)).padStart(2, '0')}`;

  // Bekleme mesajı
  let durumMetni = '';
  if (!kayitId) durumMetni = 'Soru sormak için önce Yeni Oturum ekranından katılımcı seçip "Ölçüme geç" ile başlayın.';
  else if (!running) durumMetni = 'Sorular, ölçümü başlatınca sırayla gelecek.';
  else if (!sonSoru && kalanSn) durumMetni = `Kalibrasyon: kişi sakin otursun, konuşmasın. İlk soru ${kalanSn} sn sonra açılacak.`;
  else if (kalanSn) durumMetni = `Bir önceki sorunun tepkisi bekleniyor. Sıradaki soru ${kalanSn} sn sonra açılacak.`;

  const ilerleme = !sonSoru ? 1 - (kalanSn ?? DINLENME_SN) / DINLENME_SN : 1 - (kalanSn ?? SORU_ARALIGI_SN) / SORU_ARALIGI_SN;

  return (
    <div className="rounded-3xl border border-gray-100 bg-white p-6 shadow-card">
      <div className="mb-4 flex items-center gap-2">
        <MessageCircleQuestion size={16} className="text-brand-orange" />
        <h3 className="text-base font-bold text-brand-navy">Sorular</h3>
        <span className="ml-auto text-xs font-semibold text-gray-400">
          {Math.min(siradaki, plan.length)}/{plan.length} hazır soru · toplam {sorular.length} soru soruldu
        </span>
      </div>

      {/* Sıradaki soru */}
      {mevcut ? (
        <div className={`rounded-2xl border p-5 transition ${hazir ? 'border-brand-orange/40 bg-orange-50/40' : 'border-gray-100 bg-gray-50/60'}`}>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-gray-400">
              Sıradaki soru · {siradaki + 1}/{plan.length}
            </span>
            <span className="ml-auto"><TurSecici deger={mevcut.tur} degistir={mevcutTurunuDegistir} kapali={gonderiliyor} /></span>
          </div>
          <p className={`text-xl font-bold leading-snug ${hazir ? 'text-brand-navy' : 'text-gray-400'}`}>{mevcut.metin}</p>

          {!hazir && (
            <div className="mt-4">
              <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-amber-800">
                <Timer size={14} /> {durumMetni}
              </div>
              {running && (
                <div className="h-1.5 overflow-hidden rounded-full bg-gray-200">
                  <div className="h-full rounded-full bg-amber-400 transition-all duration-700" style={{ width: `${Math.round(ilerleme * 100)}%` }} />
                </div>
              )}
            </div>
          )}

          <div className="mt-4 flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={planliSoruyuSor}
              disabled={!hazir || gonderiliyor}
              className="flex items-center gap-2 rounded-xl bg-brand-orange px-5 py-2.5 text-sm font-bold text-white transition hover:bg-orange-500 disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
            >
              <Send size={15} /> Soruyu sor
            </button>
            <button
              type="button"
              onClick={() => setSiradaki((i) => i + 1)}
              disabled={gonderiliyor}
              className="flex items-center gap-1.5 rounded-xl px-3 py-2.5 text-xs font-bold text-gray-500 hover:bg-gray-100 cursor-pointer"
            >
              <SkipForward size={14} /> Atla
            </button>
            {hazir && (
              <span className="text-[11px] text-gray-500">Soruyu sesli okumaya başlarken basın.</span>
            )}
          </div>
        </div>
      ) : (
        <div className="flex items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-semibold text-emerald-700">
          <CheckCircle2 size={16} /> Hazırlanan sorular bitti.
          {running && ' Son sorunun tepkisi için 15 sn bekleyip Durdur\'a basın.'}
        </div>
      )}

      {/* Sonraki sorular */}
      {plan.length > siradaki + 1 && (
        <ol className="mt-3 space-y-1">
          {plan.slice(siradaki + 1).map((q, i) => (
            <li key={`${siradaki + 1 + i}-${q.metin}`} className="flex items-center gap-2 text-xs text-gray-400">
              <span className="w-5 font-mono">{siradaki + 2 + i}.</span>
              <span className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase ${TUR_RENGI[q.tur]}`}>{etiket(q.tur)}</span>
              <span className="truncate">{q.metin}</span>
            </li>
          ))}
        </ol>
      )}

      {/* Listede olmayan soru */}
      <div className="mt-4 border-t border-gray-100 pt-3">
        {!ekAcik ? (
          <button type="button" onClick={() => setEkAcik(true)} className="flex items-center gap-1.5 text-xs font-bold text-gray-500 hover:text-brand-navy cursor-pointer">
            <Plus size={14} /> Listede olmayan bir soru sor
          </button>
        ) : (
          <form onSubmit={ekSoruSor} className="space-y-2">
            <TurSecici deger={ekTur} degistir={setEkTur} />
            <div className="flex gap-2">
              <input
                value={ekMetin}
                onChange={(e) => setEkMetin(e.target.value)}
                disabled={kapali}
                placeholder="Soruyu yazın…"
                className="min-w-0 flex-1 rounded-xl border border-gray-200 px-4 py-2.5 text-sm outline-none focus:border-brand-orange disabled:bg-gray-50"
              />
              <button
                type="submit"
                disabled={!hazir || !ekMetin.trim() || gonderiliyor}
                className="flex items-center gap-2 rounded-xl bg-brand-navy px-4 py-2.5 text-xs font-bold text-white transition disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
              >
                <Send size={14} /> Sor
              </button>
            </div>
            {!hazir && running && kayitId && <p className="text-[11px] text-gray-400">Bekleme bitince sorulabilir.</p>}
          </form>
        )}
      </div>

      {!mevcut && durumMetni && <p className="mt-3 text-xs text-gray-400">{durumMetni}</p>}
      {mevcut && !running && <p className="mt-3 text-xs text-gray-400">{durumMetni}</p>}
      {hata && <p className="mt-3 text-xs font-medium text-rose-600">{hata}</p>}

      {/* Sorulanlar */}
      {sorular.length > 0 && (
        <div className="mt-4">
          <div className="mb-1 text-[11px] font-bold uppercase tracking-wider text-gray-400">Sorulanlar · kişinin cevabını işaretleyin</div>
          <ul className="divide-y divide-gray-100">
            {[...sorular].reverse().map((q) => (
              <li key={q.sira} className="flex flex-wrap items-center gap-3 py-2.5 text-sm">
                <span className="w-6 font-mono text-xs text-gray-400">{q.sira}.</span>
                <span className="font-mono text-xs tabular-nums text-gray-400">{zaman(q.sure_sn)}</span>
                <span className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ${TUR_RENGI[q.tur]}`}>{etiket(q.tur)}</span>
                <span className="min-w-0 flex-1 text-brand-navy">{q.metin}</span>
                <div className="flex gap-1">
                  {(['evet', 'hayir'] as const).map((c) => (
                    <button
                      key={c}
                      type="button"
                      onClick={() => cevapla(q.sira, c)}
                      className={`rounded-lg px-2.5 py-1 text-[11px] font-bold transition cursor-pointer ${
                        q.cevap === c ? 'bg-brand-navy text-white' : 'bg-gray-100 text-gray-500 hover:bg-gray-200'
                      }`}
                    >
                      {c === 'evet' ? 'Evet' : 'Hayır'}
                    </button>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};

export default SoruPaneli;
