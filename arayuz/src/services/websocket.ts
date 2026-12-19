import { useCallback, useEffect, useState } from 'react';
import { tokenli } from './api';

export interface OlcumData {
  timestamp: number;
  heartRate: number | null;   // Kulak klipsi nabız alamıyorsa null
  gsr: number;
  elektrot: boolean | null;   // GSR elektrotları parmakta mı (backend eski sürümse null)
  alinma: number;             // bu bilgisayarda alındığı an (ms); veri kesilince bayat sayılır
}

export type BaglantiDurumu = 'baglaniyor' | 'bagli' | 'kapali';

const WS_URL = 'ws://localhost:8000/ws';
const MAX_NOKTA = 120;

export function useOlcumStream(active: boolean = true) {
  const [data, setData] = useState<OlcumData[]>([]);
  const [status, setStatus] = useState<BaglantiDurumu>('kapali');
  // Veri hattı karta bağlanamıyorsa nedeni (ör. "COM3 bulunamadı") ve bilgisayardaki portlar
  const [esp32Hata, setEsp32Hata] = useState<string | null>(null);
  const [portlar, setPortlar] = useState<string[]>([]);

  useEffect(() => {
    if (!active) return;
    let kapali = false;
    let yeniden: ReturnType<typeof setTimeout> | undefined;
    let ws: WebSocket | null = null;

    const baglan = () => {
      setStatus('baglaniyor');
      ws = new WebSocket(tokenli(WS_URL));
      ws.onmessage = (e) => {
        try {
          const m = JSON.parse(e.data);
          if (m.durum === 'veri_yok') {
            setStatus('baglaniyor');
            setEsp32Hata(typeof m.esp32_hata === 'string' ? m.esp32_hata : null);
            setPortlar(Array.isArray(m.portlar) ? m.portlar : []);
            return;
          }
          setStatus('bagli');
          setEsp32Hata(null);
          if (typeof m.gsr !== 'number') return;
          const sayiYaDaNull = (v: unknown) => (typeof v === 'number' ? v : null);
          const nokta: OlcumData = {
            timestamp: m.timestamp,
            heartRate: sayiYaDaNull(m.heartRate),
            gsr: m.gsr,
            elektrot: typeof m.elektrot === 'boolean' ? m.elektrot : null,
            alinma: Date.now(),
          };
          setData((prev) => [...prev.slice(-(MAX_NOKTA - 1)), nokta]);
        } catch {
          return;
        }
      };
      ws.onclose = () => {
        setStatus('kapali');
        if (!kapali) yeniden = setTimeout(baglan, 2000);
      };
      ws.onerror = () => ws?.close();
    };

    baglan();
    return () => {
      kapali = true;
      clearTimeout(yeniden);
      ws?.close();
    };
  }, [active]);

  const clear = useCallback(() => setData([]), []);
  return { data, status, clear, esp32Hata, portlar };
}