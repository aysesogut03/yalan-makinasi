import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Ban, CheckCircle2, MessageCircleQuestion, Send, Spade, Timer, Volume2, VolumeX, Zap } from 'lucide-react';
import { sessionService, PlanliSoru, Soru, soruPlaniAnahtari } from '../services/api';
import { useAyarlar } from '../services/ayarlar';
import { KART_SORU_ARALIGI_SN, KART_TEKRAR_BOZUK, KART_TEKRAR_TUR_NO, kartSorusu } from '../services/soruPlani';

// KART BULMA TESTİ soru paneli (Canlı Ölçüm). Kişi gizlice bir kart seçmiştir ve her soruya
// "Hayır" der. Sorular Yeni Oturum'da hazırlanan sırayla gelir: önce ısınma, sonra her turda
// bütün kartlar. İlk soru kalibrasyondan, sonrakiler bir öncekinden 20 sn sonra açılır.
//
// - Sesli okuma: soruyu tarayıcının Türkçe sesi okur; ton ve hız her soruda aynı kalır.
// - Otomatik: süre dolunca soru kendiliğinden sorulur; operatör yalnızca izler.
// - Bozuk: kişi soru sırasında ya da hemen sonra kıpırdar, öksürür, derin nefes alır, konuşur ya
//   da gülerse operatör "Bozuk"a (ya da B tuşuna) basar; o soru hesaba katılmaz. Bir kartta 2 ya
//   da daha fazla bozuk soru varsa test sonunda o kart bir kez daha sorulur.
// Operatör kişinin hangi kartı seçtiğini bilmez ve hiçbir yere girmez.

interface Props {
  running: boolean;
  elapsed: number;
  onTestBitti?: () => void; // otomatik modda son sorudan 20 sn sonra çağrılır (ölçümü durdurmak için)
}

const planiOku = (kayitId: string | null): PlanliSoru[] => {
  if (!kayitId) return [];
  try {
    return JSON.parse(sessionStorage.getItem(soruPlaniAnahtari(kayitId)) ?? '[]') as PlanliSoru[];
  } catch {
    return [];
  }
};

const tercih = (ad: string, varsayilan: boolean) => {
  const v = localStorage.getItem(ad);
  return v == null ? varsayilan : v === '1';
};

// Tarayıcının Türkçe sesi (yoksa null). Sesler bazı tarayıcılarda geç yüklenir.
const useTurkceSes = () => {
  const [ses, setSes] = useState<SpeechSynthesisVoice | null>(null);
  const [destek] = useState(() => typeof window !== 'undefined' && 'speechSynthesis' in window);
  useEffect(() => {
    if (!destek) return;
    const bul = () => setSes(window.speechSynthesis.getVoices().find((v) => v.lang.toLowerCase().startsWith('tr')) ?? null);
    bul();
    window.speechSynthesis.addEventListener('voiceschanged', bul);
    return () => window.speechSynthesis.removeEventListener('voiceschanged', bul);
  }, [destek]);
  return { destek, ses };
};

const zaman = (sn: number | null) =>
  sn == null ? '--:--' : `${String(Math.floor(sn / 60)).padStart(2, '0')}:${String(Math.floor(sn % 60)).padStart(2, '0')}`;

export const KartSoruPaneli: React.FC<Props> = ({ running, elapsed, onTestBitti }) => {
  const kayitId = sessionStorage.getItem('aktifOturumId');
  const ayarlar = useAyarlar();
  const DINLENME_SN = ayarlar?.olcum.kalibrasyon_sn ?? 60;
  const ARALIK_SN = KART_SORU_ARALIGI_SN;

  const [plan, setPlan] = useState<PlanliSoru[]>(() => planiOku(kayitId));
  const [siradaki, setSiradaki] = useState(0);
  const [sorular, setSorular] = useState<Soru[]>([]);
  const [tekrarlanan, setTekrarlanan] = useState<string[]>([]);
  const [sesli, setSesli] = useState(() => tercih('kartSesli', true));
  const [otomatik, setOtomatik] = useState(() => tercih('kartOtomatik', true));
  const [hata, setHata] = useState('');
  const [gonderiliyor, setGonderiliyor] = useState(false);
  const soruluyor = useRef(false);
  const bittiBildirildi = useRef(false);
  const { destek: sesDestegi, ses } = useTurkceSes();

  useEffect(() => {
    if (!kayitId) return;
    setPlan(planiOku(kayitId));
    setSiradaki(0);
    setSorular([]);
    setTekrarlanan([]);
    bittiBildirildi.current = false;
  }, [kayitId]);

  useEffect(() => localStorage.setItem('kartSesli', sesli ? '1' : '0'), [sesli]);
  useEffect(() => localStorage.setItem('kartOtomatik', otomatik ? '1' : '0'), [otomatik]);

  const kapali = !running || !kayitId;
  const sonSoru = sorular[sorular.length - 1];
  const gecen = sonSoru?.sure_sn != null ? elapsed - sonSoru.sure_sn : null;
  const kalanSn = !running ? null
    : !sonSoru ? Math.max(0, DINLENME_SN - elapsed)
    : Math.max(0, Math.ceil(ARALIK_SN - (gecen ?? ARALIK_SN)));
  const hazir = !kapali && kalanSn === 0;
  const planBitti = plan.length > 0 && siradaki >= plan.length;
  const mevcut = planBitti ? null : plan[siradaki] ?? null;
  const kartliPlan = plan.filter((q) => q.kart);
  const turSayisi = Math.max(0, ...kartliPlan.filter((q) => q.tur_no !== KART_TEKRAR_TUR_NO).map((q) => q.tur_no ?? 0));
  const testBitti = planBitti && hazir;

  const oku = useCallback((metin: string) => {
    if (!sesli || !sesDestegi) return;
    const u = new SpeechSynthesisUtterance(metin);
    u.lang = 'tr-TR';
    if (ses) u.voice = ses;
    u.rate = 0.9;
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(u);
  }, [sesli, sesDestegi, ses]);

  const sor = useCallback(async () => {
    if (!mevcut || !hazir || !kayitId || soruluyor.current) return;
    soruluyor.current = true;
    setGonderiliyor(true);
    setHata('');
    // Ses ve zaman kaydı aynı anda başlar: tepki bu andan sonraki saniyelerde aranır
    oku(mevcut.metin);
    try {
      const soru = await sessionService.askQuestion(kayitId, {
        metin: mevcut.metin, tur: mevcut.tur, sure_sn: elapsed, kart: mevcut.kart,
      });
      setSorular((s) => [...s, soru]);
      setSiradaki((i) => i + 1);
    } catch (err) {
      console.error('Soru kaydedilemedi:', err);
      setHata('Soru kaydedilemedi. Backend sunucusu açık mı?');
      setOtomatik(false);
    } finally {
      soruluyor.current = false;
      setGonderiliyor(false);
    }
  }, [mevcut, hazir, kayitId, elapsed, oku]);

  // Otomatik: süre dolunca sıradaki soru kendiliğinden sorulur
  useEffect(() => {
    if (otomatik && hazir && mevcut && !gonderiliyor) void sor();
  }, [otomatik, hazir, mevcut, gonderiliyor, sor]);

  // Plan bitince: 2+ bozuk sorusu olan kartlar bir kez daha sorulur
  useEffect(() => {
    if (!planBitti) return;
    const bozukSayisi: Record<string, number> = {};
    sorular.forEach((q) => {
      if (q.kart && q.bozuk) bozukSayisi[q.kart] = (bozukSayisi[q.kart] ?? 0) + 1;
    });
    const yeni = Object.entries(bozukSayisi)
      .filter(([k, n]) => n >= KART_TEKRAR_BOZUK && !tekrarlanan.includes(k))
      .map(([k]) => k);
    if (!yeni.length) return;
    setTekrarlanan((t) => [...t, ...yeni]);
    setPlan((p) => {
      const ek = yeni.map((kart) => ({ metin: kartSorusu(kart), tur: 'asil' as const, kart, tur_no: KART_TEKRAR_TUR_NO }));
      const guncel = [...p, ...ek];
      if (kayitId) sessionStorage.setItem(soruPlaniAnahtari(kayitId), JSON.stringify(guncel));
      return guncel;
    });
  }, [planBitti, sorular, tekrarlanan, kayitId]);

  // Otomatik modda son sorudan 20 sn sonra test kendiliğinden biter
  useEffect(() => {
    if (testBitti && otomatik && running && !bittiBildirildi.current) {
      bittiBildirildi.current = true;
      onTestBitti?.();
    }
  }, [testBitti, otomatik, running, onTestBitti]);

  const bozukDegistir = useCallback(async (sira: number, bozuk: boolean) => {
    if (!kayitId) return;
    try {
      const guncel = await sessionService.markBroken(kayitId, sira, bozuk);
      setSorular((s) => s.map((q) => (q.sira === sira ? guncel : q)));
    } catch (err) {
      console.error('Bozuk işareti kaydedilemedi:', err);
      setHata('Bozuk işareti kaydedilemedi.');
    }
  }, [kayitId]);

  // B tuşu: son soruyu bozuk işaretler / işareti kaldırır
  useEffect(() => {
    const tus = (e: KeyboardEvent) => {
      const hedef = e.target as HTMLElement | null;
      if (hedef && ['INPUT', 'TEXTAREA', 'SELECT'].includes(hedef.tagName)) return;
      if ((e.key === 'b' || e.key === 'B') && sonSoru && kayitId) void bozukDegistir(sonSoru.sira, !sonSoru.bozuk);
    };
    window.addEventListener('keydown', tus);
    return () => window.removeEventListener('keydown', tus);
  }, [sonSoru, kayitId, bozukDegistir]);

  if (!plan.length) {
    return (
      <div className="rounded-3xl border border-gray-100 bg-white p-6 text-xs text-gray-500 shadow-card">
        Kart bulma testi için soru planı bulunamadı. Yeni Oturum ekranından kartları girip "Ölçüme geç"e basın.
      </div>
    );
  }

  const ilerleme = !sonSoru ? 1 - (kalanSn ?? DINLENME_SN) / DINLENME_SN : 1 - (kalanSn ?? ARALIK_SN) / ARALIK_SN;
  const turEtiketi = (q: PlanliSoru | Soru) => {
    const no = 'tur_no' in q ? q.tur_no : undefined;
    if (!q.kart) return 'Isınma';
    if (no === KART_TEKRAR_TUR_NO) return 'Tekrar';
    return no ? `${no}. tur` : 'Kart';
  };
  const durum = !kayitId ? 'Önce Yeni Oturum ekranından katılımcı seçip "Ölçüme geç" ile başlayın.'
    : !running ? 'Ölçümü başlatınca önce kalibrasyon yapılır, sonra sorular sırayla gelir.'
    : !sonSoru && kalanSn ? `Kalibrasyon: kişi sakin otursun, konuşmasın, kıpırdamasın. İlk soru ${kalanSn} sn sonra.`
    : kalanSn ? `Tepki bekleniyor. Sıradaki soru ${kalanSn} sn sonra${otomatik ? ' kendiliğinden sorulacak' : ' açılacak'}.`
    : '';
  const sorulanKart = sorular.filter((q) => q.kart).length;

  return (
    <div className="rounded-3xl border border-gray-100 bg-white p-6 shadow-card">
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Spade size={16} className="text-brand-orange" />
        <h3 className="text-base font-bold text-brand-navy">Kart bulma testi</h3>
        <span className="ml-auto text-xs font-semibold text-gray-400">
          {mevcut?.kart && mevcut.tur_no !== KART_TEKRAR_TUR_NO ? `Tur ${mevcut.tur_no}/${turSayisi} · ` : ''}
          {sorulanKart}/{kartliPlan.length} kart sorusu
        </span>
      </div>

      {/* Ayarlar: sesli okuma ve otomatik sorma */}
      <div className="mb-4 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setSesli((v) => !v)}
          disabled={!sesDestegi}
          className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[11px] font-bold transition cursor-pointer disabled:cursor-not-allowed disabled:opacity-40 ${sesli && sesDestegi ? 'bg-brand-navy text-white' : 'bg-gray-100 text-gray-500'}`}
        >
          {sesli && sesDestegi ? <Volume2 size={13} /> : <VolumeX size={13} />} Soruları sistem okusun
        </button>
        <button
          type="button"
          onClick={() => setOtomatik((v) => !v)}
          className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[11px] font-bold transition cursor-pointer ${otomatik ? 'bg-brand-navy text-white' : 'bg-gray-100 text-gray-500'}`}
        >
          <Zap size={13} /> Otomatik sor
        </button>
        {sesli && sesDestegi && !ses && (
          <span className="self-center text-[11px] text-amber-700">Bu tarayıcıda Türkçe ses bulunamadı; varsayılan sesle okunacak.</span>
        )}
        {!sesDestegi && (
          <span className="self-center text-[11px] text-amber-700">Tarayıcı sesli okumayı desteklemiyor: soruları hep aynı kişi, aynı ton ve hızla okusun.</span>
        )}
      </div>

      {/* Sıradaki soru */}
      {mevcut ? (
        <div className={`rounded-2xl border p-5 transition ${hazir ? 'border-brand-orange/40 bg-orange-50/40' : 'border-gray-100 bg-gray-50/60'}`}>
          <div className="mb-2 flex items-center gap-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-gray-400">
              Sıradaki soru · {siradaki + 1}/{plan.length}
            </span>
            <span className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ${mevcut.kart ? 'bg-orange-100 text-brand-orange' : 'bg-gray-100 text-gray-600'}`}>
              {turEtiketi(mevcut)}{!mevcut.kart && ' · puanlanmaz'}
            </span>
          </div>
          <p className={`text-xl font-bold leading-snug ${hazir ? 'text-brand-navy' : 'text-gray-400'}`}>{mevcut.metin}</p>

          {!hazir && durum && (
            <div className="mt-4">
              <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-amber-800">
                <Timer size={14} /> {durum}
              </div>
              {running && (
                <div className="h-1.5 overflow-hidden rounded-full bg-gray-200">
                  <div className="h-full rounded-full bg-amber-400 transition-all duration-700" style={{ width: `${Math.round(ilerleme * 100)}%` }} />
                </div>
              )}
            </div>
          )}

          {!otomatik && (
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => void sor()}
                disabled={!hazir || gonderiliyor}
                className="flex items-center gap-2 rounded-xl bg-brand-orange px-5 py-2.5 text-sm font-bold text-white transition hover:bg-orange-500 disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
              >
                <Send size={15} /> Soruyu sor
              </button>
              {hazir && !sesli && <span className="text-[11px] text-gray-500">Soruyu sesli okumaya başlarken basın.</span>}
            </div>
          )}
        </div>
      ) : (
        <div className="flex items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-semibold text-emerald-700">
          <CheckCircle2 size={16} className="shrink-0" />
          {!running
            ? <span>Test bitti. Bozuk işaretleri Oturum Özeti'nde yeniden analiz edilince hesaba katılır.</span>
            : testBitti
            ? <span>Bütün sorular soruldu. {otomatik ? 'Ölçüm durduruluyor, sonuç hesaplanıyor…' : "Durdur'a basın; sonuç hesaplanacak."}</span>
            : <span>Bütün sorular soruldu. Son sorunun tepkisi için {kalanSn ?? ARALIK_SN} sn bekleniyor.</span>}
        </div>
      )}

      {/* Bozuk düğmesi: son sorulan soru için */}
      {sonSoru && running && (
        <div className="mt-4 flex flex-wrap items-center gap-3 rounded-2xl border border-gray-100 px-4 py-3">
          <div className="min-w-0 flex-1 text-xs text-gray-500">
            Son soru: <span className="font-semibold text-brand-navy">{sonSoru.metin}</span>
            <div className="text-[11px] text-gray-400">Kişi kıpırdadı, öksürdü, derin nefes aldı, konuştu ya da güldüyse bozuk işaretleyin (kısayol: B).</div>
          </div>
          <button
            type="button"
            onClick={() => void bozukDegistir(sonSoru.sira, !sonSoru.bozuk)}
            className={`flex items-center gap-2 rounded-xl px-5 py-3 text-sm font-bold transition cursor-pointer ${sonSoru.bozuk ? 'bg-rose-600 text-white' : 'bg-rose-50 text-rose-700 hover:bg-rose-100'}`}
          >
            <Ban size={16} /> {sonSoru.bozuk ? 'Bozuk işaretlendi' : 'Bozuk'}
          </button>
        </div>
      )}

      {hata && <p className="mt-3 text-xs font-medium text-rose-600">{hata}</p>}

      {/* Sonraki sorular */}
      {plan.length > siradaki + 1 && (
        <details className="mt-4">
          <summary className="cursor-pointer text-[11px] font-bold uppercase tracking-wider text-gray-400">
            Sonraki sorular ({plan.length - siradaki - 1})
          </summary>
          <ol className="mt-2 space-y-1">
            {plan.slice(siradaki + 1).map((q, k) => (
              <li key={`${siradaki + 1 + k}`} className="flex items-center gap-2 text-xs text-gray-500">
                <span className="w-5 font-mono text-gray-400">{siradaki + 2 + k}.</span>
                <span className="w-14 text-[10px] font-bold uppercase text-gray-400">{turEtiketi(q)}</span>
                <span className="truncate">{q.metin}</span>
              </li>
            ))}
          </ol>
        </details>
      )}

      {/* Sorulanlar */}
      {sorular.length > 0 && (
        <div className="mt-4">
          <div className="mb-1 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-gray-400">
            <MessageCircleQuestion size={13} /> Sorulanlar · bozuk olanı işaretleyin
          </div>
          <ul className="divide-y divide-gray-100">
            {[...sorular].reverse().map((q) => (
              <li key={q.sira} className={`flex flex-wrap items-center gap-3 py-2 text-sm ${q.bozuk ? 'opacity-60' : ''}`}>
                <span className="w-6 font-mono text-xs text-gray-400">{q.sira}.</span>
                <span className="font-mono text-xs tabular-nums text-gray-400">{zaman(q.sure_sn)}</span>
                <span className={`min-w-0 flex-1 text-brand-navy ${q.bozuk ? 'line-through' : ''}`}>
                  {q.metin}{!q.kart && <span className="ml-2 text-[10px] font-bold uppercase text-gray-400">ısınma</span>}
                </span>
                <button
                  type="button"
                  onClick={() => void bozukDegistir(q.sira, !q.bozuk)}
                  className={`rounded-lg px-2.5 py-1 text-[11px] font-bold transition cursor-pointer ${q.bozuk ? 'bg-rose-600 text-white' : 'bg-gray-100 text-gray-500 hover:bg-rose-50 hover:text-rose-700'}`}
                >
                  {q.bozuk ? 'Bozuk' : 'Bozuk değil'}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};

export default KartSoruPaneli;
