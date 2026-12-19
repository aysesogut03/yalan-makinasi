import { useEffect, useRef, useState } from 'react';
import { OlcumData } from './websocket';

// Kalibrasyon: kişinin normal (dinlenme) GSR'ı ve nabzı. Süre yalnızca sinyal temizken işler:
// veri geliyor, GSR elektrotları parmakta ve nabız alınıyor. Elektrot yeni takıldığında GSR bir
// süre oynar; bu yüzden sinyal temizlendikten sonra OTURMA_SN beklenir, sonra sayım başlar.
// Sinyal KESINTI_TOLERANS_SN'den uzun bozulursa sayım baştan başlar: normal değerler kesintisiz,
// temiz bir aralıktan hesaplanır. Süre dolunca aralık backend'e bildirilir (analiz onu kullanır).

const OTURMA_SN = 5;              // elektrot takıldıktan sonra GSR'ın oturması için
const KESINTI_TOLERANS_SN = 2;    // bundan kısa bozulmalar (tek bir kayıp nokta) sayımı sıfırlamaz
const BAYAT_MS = 3000;            // bu süredir yeni ölçüm gelmediyse veri kesilmiş sayılır
export const NABIZSIZ_TEKLIF_SN = 15;  // elektrotlar tamam ama nabız bu kadar süredir yoksa

export type KalibrasyonAsamasi = 'bekliyor' | 'oturuyor' | 'olcuyor' | 'tamam';

export interface KalibrasyonDurumu {
  asama: KalibrasyonAsamasi;
  sayilan: number;          // temiz geçen saniye (hedefe doğru)
  hedef: number;
  oturma: number;           // OTURMA_SN'ye doğru
  neden: string | null;     // sayım neden ilerlemiyor
  nabizYokSn: number;       // elektrotlar tamamken nabzın alınamadığı süre
  nabizsiz: boolean;        // operatör nabızsız kalibrasyonu seçti
  nabizsizDevam: () => void;
}

function sorun(son: OlcumData | undefined, baglantiVar: boolean, nabizsiz: boolean): string | null {
  if (!baglantiVar || !son || Date.now() - son.alinma > BAYAT_MS) return 'Devreden veri gelmiyor.';
  if (son.elektrot === false) return 'GSR elektrotları parmakta değil.';
  if (son.heartRate == null && !nabizsiz) return 'Nabız alınamıyor: kulak klipsi yerinde mi?';
  return null;
}

/**
 * running true olunca kalibrasyonu baştan başlatır. Hedef süre kadar temiz sinyal birikince
 * tamamlandi(sureSn) bir kez çağrılır.
 */
export function useKalibrasyon(
  running: boolean,
  son: OlcumData | undefined,
  baglantiVar: boolean,
  hedef: number,
  tamamlandi: (sureSn: number) => void,
  oncedenSn: number | null = null,   // oturum daha önce kalibre olduysa (sayfa yenilendi) süresi; yeniden yapılmaz
): KalibrasyonDurumu {
  const [asama, setAsama] = useState<KalibrasyonAsamasi>('bekliyor');
  const [sayilan, setSayilan] = useState(0);
  const [oturma, setOturma] = useState(0);
  const [neden, setNeden] = useState<string | null>(null);
  const [nabizYokSn, setNabizYokSn] = useState(0);
  const [nabizsiz, setNabizsiz] = useState(false);

  // Zamanlayıcı her saniye en güncel değerleri okusun (yeniden kurulmadan)
  const guncel = useRef({ son, baglantiVar, hedef, tamamlandi, nabizsiz, oncedenSn });
  guncel.current = { son, baglantiVar, hedef, tamamlandi, nabizsiz, oncedenSn };
  const sayac = useRef({ sayilan: 0, oturma: 0, kotu: 0, nabizYok: 0, bitti: false });

  useEffect(() => {
    // Yeni ölçüm: her şey baştan
    sayac.current = { sayilan: 0, oturma: 0, kotu: 0, nabizYok: 0, bitti: false };
    setAsama('bekliyor');
    setSayilan(0);
    setOturma(0);
    setNeden(null);
    setNabizYokSn(0);
    setNabizsiz(false);
    if (!running) return;
    const onceki = guncel.current.oncedenSn;
    if (onceki != null) {            // aynı oturuma dönüldü: kalibrasyon yapılmış, normal değerler kayıtlı
      sayac.current.bitti = true;
      setSayilan(onceki);
      setAsama('tamam');
      return;
    }

    const id = setInterval(() => {
      const c = sayac.current;
      if (c.bitti) return;
      const g = guncel.current;
      const sorunVar = sorun(g.son, g.baglantiVar, g.nabizsiz);
      const elektrotTamam = !!g.son && g.son.elektrot !== false && Date.now() - g.son.alinma <= BAYAT_MS;
      c.nabizYok = elektrotTamam && g.son?.heartRate == null ? c.nabizYok + 1 : 0;

      if (sorunVar) {
        c.kotu += 1;
        if (c.kotu > KESINTI_TOLERANS_SN) {
          c.sayilan = 0;
          c.oturma = 0;
        }
      } else {
        c.kotu = 0;
        if (c.oturma < OTURMA_SN) c.oturma += 1;
        else c.sayilan += 1;
      }

      setNeden(sorunVar);
      setNabizYokSn(c.nabizYok);
      setSayilan(c.sayilan);
      setOturma(c.oturma);
      if (c.sayilan >= g.hedef) {
        c.bitti = true;
        setAsama('tamam');
        g.tamamlandi(c.sayilan);
      } else {
        setAsama(c.sayilan > 0 ? 'olcuyor' : c.oturma > 0 ? 'oturuyor' : 'bekliyor');
      }
    }, 1000);
    return () => clearInterval(id);
  }, [running]);

  return {
    asama, sayilan, hedef, oturma, neden, nabizYokSn, nabizsiz,
    nabizsizDevam: () => setNabizsiz(true),
  };
}

export const OTURMA_SURESI = OTURMA_SN;
