import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, Spade } from 'lucide-react';
import { KartTestiSonucu } from './KartTestiSonucu';
import { Grafikler } from './KartTestiGrafikleri';
import { hataMetni, kartTestiService } from '../services/kartTesti';
import type { KartSinyali, KartTestiSonucu as Sonuc, KayitliKartTesti } from '../services/kartTesti';

// Oturum Özeti'ndeki kart testi özeti: açılınca son biten kart testi, üstteki listeden başkası seçilir.
// Oturum Geçmişi'nden gelindiyse (acilacakId) o test açılır; durdurulan testse nedeni yazılır.
// Sonuç ve grafikler Kart Testi sayfasındakilerin aynısıdır (aynı bileşenler, aynı backend değerlendirmesi).
const tarih = (sn: number) => new Date(sn * 1000).toLocaleString('tr-TR', { dateStyle: 'short', timeStyle: 'short' });

export const KartTestiOzeti: React.FC<{ acilacakId?: string | null }> = ({ acilacakId = null }) => {
  const [testler, setTestler] = useState<KayitliKartTesti[] | null>(null);
  const [seciliId, setSeciliId] = useState<string | null>(null);
  const [secili, setSecili] = useState<KayitliKartTesti | null>(null);
  const [sonuc, setSonuc] = useState<Sonuc | null>(null);
  const [sinyal, setSinyal] = useState<KartSinyali | null>(null);
  const [bekliyor, setBekliyor] = useState(false);
  const [hata, setHata] = useState('');

  useEffect(() => {
    kartTestiService.liste()
      .then((l) => {
        const biten = l.filter((t) => t.durum === 'bitti' || t.kayit_id === acilacakId).sort((a, b) => b.baslangic - a.baslangic);
        setTestler(biten);
        const acilacak = biten.find((t) => t.kayit_id === acilacakId) ?? biten[0];
        if (acilacak) setSeciliId(acilacak.kayit_id);
      })
      .catch(() => setTestler([]));
  }, [acilacakId]);

  const yukle = useCallback(async (id: string) => {
    setBekliyor(true);
    setHata('');
    try {
      const d = await kartTestiService.getir(id);
      setSecili(d);
      setSonuc(d.sonuc ?? null);
      const s = await kartTestiService.sinyal(id).catch(() => null);
      setSinyal(s);
      if (s && d.durum === 'bitti') setSonuc(await kartTestiService.degerlendir(id, d.gizli_kart).catch(() => d.sonuc ?? null));
    } catch {
      setHata('Kart testi alınamadı.');
    } finally {
      setBekliyor(false);
    }
  }, []);
  useEffect(() => {
    if (seciliId) void yukle(seciliId);
  }, [seciliId, yukle]);

  const gizliDegisti = async (kart: string | null) => {
    if (!seciliId) return;
    setBekliyor(true);
    try {
      setSonuc(await kartTestiService.degerlendir(seciliId, kart));
      setSecili((s) => (s ? { ...s, gizli_kart: kart } : s));
    } catch (err) {
      setHata(hataMetni(err, 'Yeniden değerlendirilemedi.'));
    } finally {
      setBekliyor(false);
    }
  };

  if (testler == null) return <div className="py-6 text-center text-xs text-gray-400">Kart testleri yükleniyor…</div>;
  if (!testler.length) return null;

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 text-xl font-black text-brand-navy">
          <Spade size={18} className="text-brand-orange" /> Kart testi özeti
        </h2>
        <select
          value={seciliId ?? ''}
          onChange={(e) => setSeciliId(e.target.value)}
          className="rounded-xl border border-gray-200 bg-white px-3 py-2 text-xs font-semibold text-brand-navy"
        >
          {testler.map((t) => (
            <option key={t.kayit_id} value={t.kayit_id}>
              {t.kisi_kodu} · {tarih(t.baslangic)}{t.tahmin ? ` · tahmin ${t.tahmin}` : ''}
            </option>
          ))}
        </select>
      </div>
      {secili && (
        <div className="flex flex-wrap gap-x-6 gap-y-1 rounded-2xl border border-gray-100 bg-white px-5 py-3 text-xs text-gray-600 shadow-card">
          <span>Kişi <b className="text-brand-navy">{secili.kisi_kodu}</b></span>
          <span>{tarih(secili.baslangic)}</span>
          <span>{secili.tur_sayisi} tur</span>
          <span className="capitalize">{secili.kartlar.join(', ')}</span>
          {secili.on_kontrol && (
            <span>Ön kontrol: GSR {secili.on_kontrol.gsr_ortanca_mv ?? '--'} mV, {secili.on_kontrol.atim_sayisi} atım</span>
          )}
        </div>
      )}
      {hata && <div className="rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700">{hata}</div>}
      {sonuc && secili ? (
        <KartTestiSonucu sonuc={sonuc} gizli={secili.gizli_kart} onGizli={(k) => void gizliDegisti(k)} bekliyor={bekliyor} />
      ) : bekliyor ? (
        <div className="py-6 text-center text-xs text-gray-400">Yükleniyor…</div>
      ) : secili ? (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 px-5 py-4 text-xs text-amber-800">
          <div className="flex items-center gap-1.5 text-sm font-black">
            <AlertTriangle size={16} /> Bu test {secili.durum === 'iptal' ? 'durduruldu' : 'bitmedi'}; tahmin yok
          </div>
          {(secili.on_kontrol?.sorunlar.length ?? 0) > 0 && (
            <ul className="mt-1 list-disc space-y-0.5 pl-5">
              {secili.on_kontrol?.sorunlar.map((sorun) => <li key={sorun}>{sorun}</li>)}
            </ul>
          )}
        </div>
      ) : null}
      {secili && (
        <Grafikler sinyal={sinyal} olaylar={secili.olaylar ?? []} kartlar={secili.kartlar} tahmin={sonuc?.tahmin} bitti />
      )}
    </section>
  );
};
