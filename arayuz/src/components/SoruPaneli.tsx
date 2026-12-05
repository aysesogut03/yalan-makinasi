import React, { useEffect, useState } from 'react';
import { MessageCircleQuestion, Send, SkipForward, Timer, CheckCircle2, Plus, Pencil, Trash2, Check, Loader2 } from 'lucide-react';
import { sessionService, PlanliSoru, Soru, SoruSonucu, SoruTuru, soruPlaniAnahtari } from '../services/api';
import { KararRozeti } from './KararRozeti';
import { SoruSonucKarti } from './SoruSonucKarti';
import { VARSAYILAN_PLAN } from '../services/soruPlani';
import { useAyarlar } from '../services/ayarlar';

// Soru sorma paneli. Yeni Oturum'da hazırlanan sorular (nötr, kontrol ve asıl, karışık sırada)
// sırayla gelir; yazmak gerekmez. İlk soru kalibrasyon bitince (Canlı Ölçüm, services/kalibrasyon.ts:
// sinyal temizken geçen süre), sonrakiler bir önceki sorudan 15 sn sonra açılır. "Soruyu sor"a basıldığı an bilgisayar saatiyle kaydedilir; bu zaman
// veri hattının CSV'lerindeki "t" ile aynı saattir, böylece her sorudan sonraki GSR ve nabız
// tepkisi bulunabilir. Ölçüm sırasında sıradaki sorular düzenlenebilir, silinebilir ve yeni soru
// eklenebilir. Hazır sorular bitince oturum durmaz: operatör Durdur'a basana kadar soru sorulabilir.
// Her sorunun sonucu, tepki penceresi kapanınca (~9 sn) backend'den alınıp sorunun yanında
// gösterilir: asıl sorularda Doğru / Şüpheli / Yalan, diğerlerinde tepki var / yok. Bu anlık
// sonuç o ana kadarki ölçümlerle hesaplanır; Durdur'dan sonra Oturum Özeti bütün oturumu
// yeniden analiz eder, kesin sonuç oradadır.

interface SoruPaneliProps {
  running: boolean;
  elapsed: number;
  kalibrasyonTamam: boolean;   // ilk soru ancak kalibrasyon bitince açılır
}

// Varsayılan; Ayarlar sayfasından değiştirilebilir (backend kapalıysa bu kullanılır)
const VARSAYILAN_SORU_ARALIGI_SN = 15;  // GSR tepkisi birkaç saniyede başlar ve yavaş söner; tepkiler karışmasın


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

export const SoruPaneli: React.FC<SoruPaneliProps> = ({ running, elapsed, kalibrasyonTamam }) => {
  const kayitId = sessionStorage.getItem('aktifOturumId');
  const ayarlar = useAyarlar();
  const SORU_ARALIGI_SN = ayarlar?.olcum.soru_araligi_sn ?? VARSAYILAN_SORU_ARALIGI_SN;
  const [plan, setPlan] = useState<PlanliSoru[]>(() => planiOku(kayitId));
  const [siradaki, setSiradaki] = useState(0);  // plandaki sıradaki sorunun yeri
  const [sorular, setSorular] = useState<Soru[]>([]);
  const [ekMetin, setEkMetin] = useState('');
  const [ekTur, setEkTur] = useState<SoruTuru>('kontrol');
  const [duzenlenen, setDuzenlenen] = useState<number | null>(null);
  const [duzenMetin, setDuzenMetin] = useState('');
  const [hata, setHata] = useState('');
  const [gonderiliyor, setGonderiliyor] = useState(false);
  const [sonuclar, setSonuclar] = useState<Record<number, SoruSonucu>>({});

  // Yeni bir oturum açılınca ("Ölçüme geç") plan baştan yüklenir. Durdur'a basılınca
  // (kayitId silinir) sorulan sorular ekranda kalır.
  useEffect(() => {
    if (!kayitId) return;
    setPlan(planiOku(kayitId));
    setSiradaki(0);
    setSorular([]);
    setSonuclar({});
    setDuzenlenen(null);
  }, [kayitId]);

  // Sonucu henüz gelmemiş sorular için backend'e 2 sn'de bir sorulur. Sonuç (ya da hata)
  // gelince o soru için bir daha sorulmaz.
  const bekleyenler = sorular.filter((q) => {
    const d = sonuclar[q.sira]?.durum;
    return d !== 'hazir' && d !== 'hata';
  }).map((q) => q.sira);
  const bekleyenAnahtar = bekleyenler.join(',');
  useEffect(() => {
    if (!kayitId || !bekleyenler.length) return;
    let iptal = false;
    const sor = async () => {
      for (const sira of bekleyenler) {
        try {
          const sonuc = await sessionService.getQuestionResult(kayitId, sira);
          if (!iptal) setSonuclar((s) => ({ ...s, [sira]: sonuc }));
        } catch (err) {
          console.error('Soru sonucu alınamadı:', err);
        }
      }
    };
    sor();
    const zamanlayici = setInterval(sor, 2000);
    return () => {
      iptal = true;
      clearInterval(zamanlayici);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [kayitId, bekleyenAnahtar]);

  // Plan değişiklikleri sayfa yenilense de kaybolmasın
  const planiDegistir = (f: (p: PlanliSoru[]) => PlanliSoru[]) =>
    setPlan((p) => {
      const yeni = f(p);
      if (kayitId) sessionStorage.setItem(soruPlaniAnahtari(kayitId), JSON.stringify(yeni));
      return yeni;
    });

  const kapali = !running || !kayitId;

  // Bekleme: ilk soru kalibrasyon bitince, sonrakiler son sorudan belli bir süre sonra
  const sonSoru = sorular[sorular.length - 1];
  const gecen = sonSoru?.sure_sn != null ? elapsed - sonSoru.sure_sn : null;
  const kalibrasyonBekleniyor = running && !sonSoru && !kalibrasyonTamam;
  const kalanSn = !running || kalibrasyonBekleniyor ? null
    : !sonSoru ? 0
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
    if (await kaydet(mevcut.metin, mevcut.tur)) {
      setSiradaki((i) => i + 1);
      setDuzenlenen(null);
    }
  };

  // Yeni soru: "Şimdi sor" hemen sorar (bekleme bittiyse), "Listeye ekle" sıranın sonuna koyar
  const ekSoruSor = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ekMetin.trim() || !hazir) return;
    if (await kaydet(ekMetin.trim(), ekTur)) setEkMetin('');
  };

  const listeyeEkle = () => {
    const metin = ekMetin.trim();
    if (!metin) return;
    planiDegistir((p) => [...p, { metin, tur: ekTur }]);
    setEkMetin('');
  };

  const turuDegistir = (i: number, tur: SoruTuru) =>
    planiDegistir((p) => p.map((q, j) => (j === i ? { ...q, tur } : q)));

  const sil = (i: number) => {
    planiDegistir((p) => p.filter((_, j) => j !== i));
    setDuzenlenen(null);
  };

  const duzenlemeyeBasla = (i: number) => {
    setDuzenlenen(i);
    setDuzenMetin(plan[i].metin);
  };

  const duzenlemeyiBitir = () => {
    const metin = duzenMetin.trim();
    if (duzenlenen != null && metin) planiDegistir((p) => p.map((q, j) => (j === duzenlenen ? { ...q, metin } : q)));
    setDuzenlenen(null);
  };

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
  else if (kalibrasyonBekleniyor) durumMetni = 'Kalibrasyon sürüyor: ilk soru kalibrasyon bitince açılacak (yukarıdaki kart).';
  else if (kalanSn) durumMetni = `Bir önceki sorunun tepkisi bekleniyor. Sıradaki soru ${kalanSn} sn sonra açılacak.`;

  const ilerleme = !sonSoru ? (kalibrasyonTamam ? 1 : 0) : 1 - (kalanSn ?? SORU_ARALIGI_SN) / SORU_ARALIGI_SN;

  return (
    <div className="rounded-3xl border border-gray-100 bg-white p-6 shadow-card">
      <div className="mb-4 flex items-center gap-2">
        <MessageCircleQuestion size={16} className="text-brand-orange" />
        <h3 className="text-base font-bold text-brand-navy">Sorular</h3>
        <span className="ml-auto text-xs font-semibold text-gray-400">
          {Math.min(siradaki, plan.length)}/{plan.length} hazır soru · {sorular.length} soru soruldu
        </span>
      </div>

      {/* Son sorulan sorunun sonucu: büyük, tepki penceresi kapanınca Doğru / Şüpheli / Yalan */}
      {sonSoru && <SoruSonucKarti soru={sonSoru} sonuc={sonuclar[sonSoru.sira]} />}

      {/* Sıradaki soru */}
      {mevcut ? (
        <div className={`rounded-2xl border p-5 transition ${hazir ? 'border-brand-orange/40 bg-orange-50/40' : 'border-gray-100 bg-gray-50/60'}`}>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-gray-400">
              Sıradaki soru · {siradaki + 1}/{plan.length}
            </span>
            <span className="ml-auto"><TurSecici deger={mevcut.tur} degistir={(t) => turuDegistir(siradaki, t)} kapali={gonderiliyor} /></span>
          </div>
          {duzenlenen === siradaki ? (
            <div className="flex gap-2">
              <input
                autoFocus
                value={duzenMetin}
                onChange={(e) => setDuzenMetin(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && duzenlemeyiBitir()}
                className="min-w-0 flex-1 rounded-xl border border-gray-200 px-4 py-2.5 text-base font-bold text-brand-navy outline-none focus:border-brand-orange"
              />
              <button type="button" onClick={duzenlemeyiBitir} title="Kaydet" className="rounded-xl bg-brand-navy px-3 text-white cursor-pointer">
                <Check size={16} />
              </button>
            </div>
          ) : (
            <p className={`text-xl font-bold leading-snug ${hazir ? 'text-brand-navy' : 'text-gray-400'}`}>{mevcut.metin}</p>
          )}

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
            {duzenlenen !== siradaki && (
              <button
                type="button"
                onClick={() => duzenlemeyeBasla(siradaki)}
                disabled={gonderiliyor}
                className="flex items-center gap-1.5 rounded-xl px-3 py-2.5 text-xs font-bold text-gray-500 hover:bg-gray-100 cursor-pointer"
              >
                <Pencil size={13} /> Düzenle
              </button>
            )}
            {hazir && (
              <span className="text-[11px] text-gray-500">Soruyu sesli okumaya başlarken basın.</span>
            )}
          </div>
        </div>
      ) : (
        <div className="flex items-center gap-2 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-semibold text-emerald-700">
          <CheckCircle2 size={16} className="shrink-0" />
          <span>
            Hazırlanan sorular bitti. Aşağıdan yeni soru sorabilir ya da listeye ekleyebilirsiniz.
            {running && ` Bitirmek için son sorudan ${SORU_ARALIGI_SN} sn sonra Durdur'a basın.`}
          </span>
        </div>
      )}

      {/* Sonraki sorular: düzenlenebilir, türü değiştirilebilir, silinebilir */}
      {plan.length > siradaki + 1 && (
        <ol className="mt-3 space-y-1">
          {plan.slice(siradaki + 1).map((q, k) => {
            const i = siradaki + 1 + k;
            return (
              <li key={`${i}-${q.metin}`} className="group flex items-center gap-2 text-xs text-gray-500">
                <span className="w-5 font-mono text-gray-400">{i + 1}.</span>
                <button
                  type="button"
                  title="Türü değiştir"
                  onClick={() => turuDegistir(i, q.tur === 'notr' ? 'kontrol' : q.tur === 'kontrol' ? 'asil' : 'notr')}
                  className={`rounded px-1.5 py-0.5 text-[9px] font-bold uppercase cursor-pointer ${TUR_RENGI[q.tur]}`}
                >
                  {etiket(q.tur)}
                </button>
                {duzenlenen === i ? (
                  <>
                    <input
                      autoFocus
                      value={duzenMetin}
                      onChange={(e) => setDuzenMetin(e.target.value)}
                      onKeyDown={(e) => e.key === 'Enter' && duzenlemeyiBitir()}
                      className="min-w-0 flex-1 rounded-lg border border-gray-200 px-2 py-1 text-xs text-brand-navy outline-none focus:border-brand-orange"
                    />
                    <button type="button" onClick={duzenlemeyiBitir} title="Kaydet" className="rounded p-1 text-brand-navy hover:bg-gray-100 cursor-pointer">
                      <Check size={13} />
                    </button>
                  </>
                ) : (
                  <>
                    <span className="min-w-0 flex-1 truncate">{q.metin}</span>
                    <button type="button" onClick={() => duzenlemeyeBasla(i)} title="Düzenle" className="rounded p-1 text-gray-400 opacity-60 hover:bg-gray-100 hover:text-brand-navy group-hover:opacity-100 cursor-pointer">
                      <Pencil size={12} />
                    </button>
                  </>
                )}
                <button type="button" onClick={() => sil(i)} title="Sil" className="rounded p-1 text-gray-400 opacity-60 hover:bg-rose-50 hover:text-rose-600 group-hover:opacity-100 cursor-pointer">
                  <Trash2 size={12} />
                </button>
              </li>
            );
          })}
        </ol>
      )}

      {/* Yeni soru: her zaman açık; hazır sorular bitince de soru sorulmaya devam edilir */}
      <form onSubmit={ekSoruSor} className="mt-4 space-y-2 border-t border-gray-100 pt-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-gray-400">
            <Plus size={13} /> Yeni soru
          </span>
          <span className="ml-auto"><TurSecici deger={ekTur} degistir={setEkTur} /></span>
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            value={ekMetin}
            onChange={(e) => setEkMetin(e.target.value)}
            placeholder="Soruyu yazın (evet/hayır ile cevaplanacak şekilde)…"
            className="min-w-0 flex-1 rounded-xl border border-gray-200 px-4 py-2.5 text-sm outline-none focus:border-brand-orange"
          />
          <button
            type="submit"
            disabled={!hazir || !ekMetin.trim() || gonderiliyor}
            title={hazir ? 'Bu soruyu şimdi sor' : 'Bekleme bitince sorulabilir'}
            className="flex items-center gap-2 rounded-xl bg-brand-navy px-4 py-2.5 text-xs font-bold text-white transition disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
          >
            <Send size={14} /> Şimdi sor
          </button>
          <button
            type="button"
            onClick={listeyeEkle}
            disabled={!ekMetin.trim()}
            className="flex items-center gap-1.5 rounded-xl bg-gray-100 px-3 py-2.5 text-xs font-bold text-gray-600 transition hover:bg-gray-200 disabled:cursor-not-allowed disabled:opacity-40 cursor-pointer"
          >
            <Plus size={14} /> Listeye ekle
          </button>
        </div>
        {!hazir && running && kayitId && (
          <p className="text-[11px] text-gray-400">"Şimdi sor" bekleme bitince açılır; "Listeye ekle" her zaman kullanılabilir.</p>
        )}
      </form>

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
                <span className="min-w-0 flex-1 text-brand-navy">
                  {q.metin}
                  {(() => {
                    const r = sonuclar[q.sira];
                    if (r?.durum === 'hata') return <span className="block text-[11px] text-rose-600">{r.mesaj}</span>;
                    if (r?.durum === 'hazir' && r.uyarilar.length > 0)
                      return <span className="block text-[11px] text-amber-700">{r.uyarilar[0]}</span>;
                    return null;
                  })()}
                </span>
                <span className="w-28 text-right">
                  {(() => {
                    const r = sonuclar[q.sira];
                    if (r?.durum === 'hazir') return <KararRozeti tur={r.tur} karar={r.karar} tepkiVar={r.tepki_var} skor={r.skor} />;
                    if (r?.durum === 'hata') return <span className="text-xs text-gray-400">Hesaplanamadı</span>;
                    if (!kayitId) return null;
                    return (
                      <span className="inline-flex items-center gap-1 text-[11px] text-gray-400">
                        <Loader2 size={12} className="animate-spin" />
                        {r?.durum === 'bekleniyor' ? `${r.kalan_sn} sn` : 'Ölçülüyor'}
                      </span>
                    );
                  })()}
                </span>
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
