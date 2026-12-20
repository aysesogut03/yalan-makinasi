// Teste hazır mı? (backend/hazirlik.py): ESP, nabız, GSR ve kamera durumu; test açık olmasa da.
// App bunu 2 sn'de bir sorar: üst çubuktaki "Veri hattı" rozeti bütün sayfalarda buradan beslenir,
// Kart Testi sayfası da aynı sonucu "Hazır mı?" kutusunda gösterir.
import { useEffect, useState } from 'react';
import { api } from './api';
import type { BaglantiDurumu } from './websocket';

export interface Hazirlik {
  esp: { okuyucu: boolean; veri: boolean };
  nabiz: { klips: boolean; bpm: number | null; atim_30sn: number; kacan_30sn: number; atimsiz_sn: number | null } | null;
  gsr: { elektrot: boolean; mv: number; egim_mv_sn: number | null; oturdu: boolean | null } | null;
  kamera: { bagli: boolean; yuz_var: boolean };
  eksikler: string[];
  hazir: boolean;
}

export const veriHattiDurumu = (h: Hazirlik | null): BaglantiDurumu =>
  !h ? 'kapali' : h.esp.veri ? 'bagli' : h.esp.okuyucu ? 'baglaniyor' : 'kapali';

// etkin: yalnızca giriş yapılmışken sorulur (girişsiz istek 401 alır, api.ts sayfayı yeniler)
export function useHazirlik(etkin: boolean, aralikMs = 2000): Hazirlik | null {
  const [durum, setDurum] = useState<Hazirlik | null>(null);
  useEffect(() => {
    if (!etkin) { setDurum(null); return; }
    let bitti = false;
    const sor = () => api.get<Hazirlik>('/hazirlik')
      .then((r) => { if (!bitti) setDurum(r.data); })
      .catch(() => { if (!bitti) setDurum(null); });   // backend kapalı: bağlı değil
    sor();
    const id = setInterval(sor, aralikMs);
    return () => { bitti = true; clearInterval(id); };
  }, [etkin, aralikMs]);
  return durum;
}
