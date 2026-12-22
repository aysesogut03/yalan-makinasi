// YALAN MAKİNESİ (POLİGRAF) - v8.3 (Yalnızca ölçüm ve veri aktarımı)
//
// AMAÇ: ESP32 yalnızca sensörleri okur, seri porttan gönderir ve ekranda canlı
//       ölçümleri gösterir. Karar/yorum (stres, yalan, kalibrasyon, soru) PC tarafındadır.
// Donanım: ESP32 Shield + ILI9341 + Grove kulak klipsi (veya MAX30102) + GSR
//
// v8.1: ekran 180 derece döndürüldü, yeni tasarım, GSR grafiği otomatik ölçekli
// v8.2: nabız grafiği yeniden atım atım dalga (v7.5 gibi)
// v8.3: nabız dalgası tam genişlik 12.6 sn (v7.5 gibi), sayılan atım yeşil, atılan sinyal kırmızı işaret, ATIM/ATILAN sayaçları, GSR grafiği aynı hızda
// 22 Aralık: ekran 90 derece sola döndürüldü (setRotation 2). Yerleşim yatay (320x240) çizildiği için
//            dik ekranda sağ taraf kesilir; yatay görünüm için setRotation(3) yapın.
//
// v7.5'ten farkları:
//  1) BEKLIYOR ve ESP içi 15 sn KALIBRASYON durumları kaldırıldı; açılıştan hemen sonra
//     I satırının ardından S ve B satırları kesintisiz akar (nabız/elektrot yoksa bile).
//  2) Olay satırları eklendi (E,seq,ms,KOD): nabız 2.5 sn gelmezse NABIZ_YOK, geri
//     gelince NABIZ_GELDI; GSR açık devre (~1900 mV üstü) olunca GSR_ACIK, düzelince
//     GSR_GELDI (aynı kod arka arkaya tekrarlanmaz).
//  3) TESHIS 0 yapıldı; '#' ile başlayan teşhis satırları gönderilmiyor.
//  4) S satırındaki sahte ivme/jiroskop alanları (ax,ay,az,gx,gy,gz) 0 gönderiliyor.
//  5) Ekran sadeleştirildi: stres/yalan/kalibrasyon/soru yazıları kaldırıldı; yalnızca
//     NABIZ (BPM + ~10 sn grafik) ve GSR (mV + ~10 sn grafik) parça parça güncelleniyor.
//  6) BOOT soru düğmesi ve SoruDurumu / soru sonucu mantığı kaldırıldı.
//  7) Ölçüm çekirdeğine (GSR 8x/EMA 0.05, KulakDedektoru, kulakGorevi, sensorGorevi,
//     50 Hz döngü ve I/S/B protokol biçimleri) dokunulmadı.

#include <SPI.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>
#include "MAX30105.h"

// --- EKRAN PİNLERİ (Mavi Şerit) ---
#define TFT_CS    5
#define TFT_DC    14
#define TFT_RST   4

// --- SENSÖR PİNLERİ ---
#define GSR_PIN   34

// --- NABIZ SENSÖRÜ SEÇİMİ ---
#define SENSOR_MAX30102 1
#define SENSOR_KULAK    2          // Grove Ear-clip (her atımda dijital HIGH darbe)
#define SENSOR_TIPI     SENSOR_KULAK
#define KULAK_PIN       27         // klips alıcısının SIG (sarı) kablosu

// --- VERİ HATTI PROTOKOLÜ (v1) VE OLAY AYARLARI ---
#define OLCUM_HZ          50
#define EKRAN_ARALIGI_MS  200
#define NABIZ_YOK_MS      2500     // bu süreden uzun atım gelmezse NABIZ_YOK olayı
#define GSR_ACIK_ESIK_MV  1900.0f  // elektrot açık devre üst eşiği (mV); bu modülde açık devre ~1955 mV
#define GSR_GELDI_ESIK_MV 1850.0f  // elektrot geri dönüş alt eşiği (50 mV histerezis)

// --- EKRAN GRAFİK YERLEŞİMİ VE RENKLERİ (320x240, yatay) ---
#define RENK_ARKA          0x0863   // koyu lacivert/siyah arka plan
#define RENK_UST_BAR       0x10E6   // üst başlık şeridi
#define RENK_GRAF_ARKA     0x0042   // grafik içi koyu zemin
#define RENK_IZGARA        0x2189   // ince çerçeve ve orta çizgi
#define RENK_METIN_SOLUK   0x8D17   // ikincil bilgi yazısı
#define RENK_NABIZ         0x07FF   // camgöbeği (NABIZ vurgusu)
#define RENK_NABIZ_CERCEVE 0x04B5   // NABIZ grafik çerçevesi
#define RENK_GSR           0xFDC4   // sarı/turuncu (GSR vurgusu)
#define RENK_GSR_CERCEVE   0xABA3   // GSR grafik çerçevesi
#define RENK_YESIL         0x374E   // VERI AKIYOR ve sayılan atım
#define RENK_KIRMIZI       0xFA28   // uyarı, atılan sinyal ve kalp atımı
#define RENK_KALP_SONUK    0x3905   // sönük kalp simgesi

#define UST_BAR_H          26

#define GRAF_X             2
#define GRAF_W             316      // tam genişlik: 40 ms/px -> 12.64 sn pencere
#define GRAF_BOSLUK_PX     3        // kayan çizginin önünde silinen sütun sayısı

#define NABIZ_SATIR_Y      28
#define NABIZ_KALP_X       77
#define NABIZ_KALP_Y       45
#define NABIZ_GRAF_Y       64
#define NABIZ_GRAF_H       70
#define NABIZ_ISARET_Y     (NABIZ_GRAF_Y + 7)
#define NABIZ_TEPE_Y       (NABIZ_GRAF_Y + 14)
#define NABIZ_TABAN_Y      (NABIZ_GRAF_Y + NABIZ_GRAF_H - 6)

#define GSR_SATIR_Y        139
#define GSR_GRAF_Y         175
#define GSR_GRAF_H         62

#define SAYAC_PENCERE_SN   60       // ATIM ve ATILAN sayaçları için son 60 sn
#define TEPE_ONAY_MS       200      // tepe başlangıcından sonra atım sayacı bekleme süresi

#define GSR_BOS            (-1)
#define GSR_MIN_ARALIK     40       // otomatik ölçek en az 40 mV aralık
#define GSR_OLCEK_ARALIK_MS 1000    // tam grafik yeniden çizimi en çok saniyede bir
#define KALP_YANMA_MS      150      // her atımda kalp kırmızı yanma süresi

// 1 = seri porta saniyede bir '#' ile başlayan teşhis satırı yazar (normalde 0)
#define TESHIS 0

// =========================================================================
// ==== ALGORITMA BASLANGIC ====  (Arduino'ya bağımlı değil, PC'de test edilebilir)
// =========================================================================
#include <stdint.h>
#include <math.h>

class NabizDedektoru {
public:
  static const int PENCERE = 100;     // 2 sn @ 50 Hz
  static const int IBI_SAYISI = 16;   // sadece sahte atım kontrolü için referans
  static const int YERLESME = 75;     // parmak konunca 1.5 sn bekle

  float ornekMs = 20.0f;              // örnek süresi (çalışırken ölçülüp düzeltilir)
  uint32_t parmakAcikEsik = 50000;
  uint32_t parmakKapaliEsik = 30000;

  // --- çıktılar ---
  bool parmakVar = false;
  bool yerlesti = false;
  bool gecerli = false;               // BPM güvenilir mi
  float bpm = 0;                      // ANLIK BPM: son iki atım arası (ortalama yok)
  float bpmHam = 0;                   // referans: son atımların kırpılmış ortalaması (sadece teşhis)
  int kalite = 0;                     // 0-100: kabul edilen atım oranı
  float dalga = 0, dalgaOrta = 0, genlik = 0;
  float perfuzyon = 0;                // AC/DC (%)
  float sonAtimGecikmeOrnek = 0;      // kabul edilen atım kaç örnek önceydi

  NabizDedektoru() { tumunuSifirla(); }

  // Parmak yeni konduğunda veya LED gücü değiştiğinde filtreyi temiz başlat
  void yerlesmeyiYenidenBaslat() {
    yerlesmeSayaci = 0; yerlesti = false; pDolu = 0; arama = false;
  }

  // Her yeni IR örneğinde çağır. Kabul edilmiş bir atım bulunduysa true döner.
  bool ornekEkle(uint32_t ir) {
    ornekNo++;
    float x = (float)ir;

    // --- parmak algılama (histerezisli) ---
    if (!parmakVar) {
      if (ir > parmakAcikEsik) {
        parmakVar = true;
        oncekiX = x; dc = x;
        yerlesmeyiYenidenBaslat();
      } else return false;
    } else if (ir < parmakKapaliEsik) {
      tumunuSifirla();
      return false;
    }

    // --- hareket algılama: tek örnekte %3'ten fazla sıçrama ---
    if (yerlesti && fabsf(x - oncekiX) > dc * 0.03f) hareketSayaci = 40;  // 0.8 sn
    oncekiX = x;

    // --- filtre: 0.5-4 Hz Butterworth bant geçiren (2 biquad, 50 Hz) ---
    // Nefes/basınç kaynaklı taban kaymasını ve yüksek frekans gürültüyü atar.
    dc += (x - dc) * (yerlesti ? 0.02f : 0.2f);    // sadece perfüzyon/hareket için
    float u = x0 - x;                              // ters çevir: atım tepesi yukarı
    float y = biquad(0, u, 0.0365748358f, 0.0731496717f, 0.0365748358f, -1.4203508209f, 0.5833591230f);
    y       = biquad(1, y, 1.0f, -2.0f, 1.0f, -1.9162609215f, 0.9208643588f);
    pencere[ornekNo % PENCERE] = y;
    dalga = y;

    if (!yerlesti) {
      // yerleşme boyunca filtre hep "şu anki değerden" sıfırlanır -> sıçrama yok
      x0 = x; z[0][0] = z[0][1] = z[1][0] = z[1][1] = 0;
      if (++yerlesmeSayaci >= YERLESME) { yerlesti = true; pDolu = 0; }
      return false;
    }
    if (pDolu < PENCERE) pDolu++;

    // --- son 2 sn'nin min/max değeri ---
    float mn = y, mx = y;
    for (int k = 1; k < pDolu; k++) {
      float v = pencere[(ornekNo - k) % PENCERE];
      if (v < mn) mn = v;
      if (v > mx) mx = v;
    }
    genlik = mx - mn;
    dalgaOrta = (mx + mn) * 0.5f;
    perfuzyon = (dc > 0) ? genlik / dc * 100.0f : 0;

    bayatlikKontrol();

    if (hareketSayaci > 0) { hareketSayaci--; arama = false; return false; }
    if (pDolu < 50) return false;                         // en az 1 sn veri
    if (genlik < dc * 0.0005f) { arama = false; return false; }  // sinyal yok

    // --- tepe arama ---
    float esik = mn + 0.6f * genlik;
    if (!arama) {
      bool refrakterBitti = !sonAtimVar || (float)(ornekNo - sonAtimNo) * ornekMs >= 300.0f;
      if (y > esik && refrakterBitti) {
        arama = true; tepeDeger = y; tepeNo = ornekNo; aramaBas = ornekNo;
      }
      return false;
    }
    if (y > tepeDeger) { tepeDeger = y; tepeNo = ornekNo; return false; }
    if (y < tepeDeger - 0.4f * genlik) {
      arama = false;
      // parabolik interpolasyon ile tepe konumunu örnek altı hassasiyetle bul
      float y0 = pencere[(tepeNo - 1) % PENCERE];
      float y1 = pencere[tepeNo % PENCERE];
      float y2 = pencere[(tepeNo + 1) % PENCERE];
      float payda = y0 - 2.0f * y1 + y2;
      float kesir = 0;
      if (payda < 0) kesir = 0.5f * (y0 - y2) / payda;
      if (kesir > 0.5f) kesir = 0.5f;
      if (kesir < -0.5f) kesir = -0.5f;
      return atimIsle(tepeNo, kesir);
    }
    if (ornekNo - aramaBas > 50) arama = false;            // 1 sn'de bitmediyse vazgeç
    return false;
  }

private:
  uint32_t ornekNo = 0;
  float dc = 0, x0 = 0, oncekiX = 0;
  float z[2][2] = {{0, 0}, {0, 0}};

  float biquad(int i, float g, float b0, float b1, float b2, float a1, float a2) {
    float c = b0 * g + z[i][0];          // Direct Form II transposed
    z[i][0] = b1 * g - a1 * c + z[i][1];
    z[i][1] = b2 * g - a2 * c;
    return c;
  }
  float pencere[PENCERE];
  int pDolu = 0, yerlesmeSayaci = 0, hareketSayaci = 0;
  bool arama = false;
  float tepeDeger = 0;
  uint32_t tepeNo = 0, aramaBas = 0;
  bool sonAtimVar = false;
  uint32_t sonAtimNo = 0;
  float sonAtimKesir = 0;
  uint32_t sonKabulNo = 0;
  float ibi[IBI_SAYISI];
  int ibiN = 0, ibiIdx = 0, retSayaci = 0;
  float kaliteF = 0;

  void tumunuSifirla() {
    parmakVar = yerlesti = gecerli = arama = sonAtimVar = false;
    bpm = 0; bpmHam = 0; kalite = 0; kaliteF = 0; genlik = 0; dalga = 0; dalgaOrta = 0; perfuzyon = 0;
    pDolu = 0; yerlesmeSayaci = 0; hareketSayaci = 0;
    ibiN = 0; ibiIdx = 0; retSayaci = 0;
    for (int i = 0; i < PENCERE; i++) pencere[i] = 0;
  }

  void sonAtimiAyarla(uint32_t no, float kesir) { sonAtimNo = no; sonAtimKesir = kesir; sonAtimVar = true; }

  void kaliteGuncelle(bool kabul) {
    kaliteF = kaliteF * 0.8f + (kabul ? 100.0f : 0.0f) * 0.2f;
    kalite = (int)(kaliteF + 0.5f);
  }

  void bayatlikKontrol() {
    if (ibiN == 0) return;
    float gecen = (float)(ornekNo - sonKabulNo) * ornekMs;
    if (gecen > 3000) { gecerli = false; kaliteF *= 0.98f; kalite = (int)kaliteF; }
    if (gecen > 6000) { ibiN = 0; ibiIdx = 0; }
  }

  int siraliKopya(float *d) {
    for (int i = 0; i < ibiN; i++) d[i] = ibi[i];
    for (int i = 1; i < ibiN; i++) {           // insertion sort
      float v = d[i]; int j = i - 1;
      while (j >= 0 && d[j] > v) { d[j + 1] = d[j]; j--; }
      d[j + 1] = v;
    }
    return ibiN;
  }

  bool atimIsle(uint32_t no, float kesir) {
    sonAtimGecikmeOrnek = (float)(ornekNo - no) - kesir;
    if (!sonAtimVar) { sonAtimiAyarla(no, kesir); return false; }

    float ibiMs = ((float)(int32_t)(no - sonAtimNo) + (kesir - sonAtimKesir)) * ornekMs;
    if (ibiMs < 300.0f) return false;                          // 200 BPM üstü: yok say
    if (ibiMs > 2000.0f) { sonAtimiAyarla(no, kesir); return false; }  // boşluk: yeniden başla

    if (ibiN >= 3) {
      float s[IBI_SAYISI];
      int n = siraliKopya(s);
      float medyan = s[n / 2];
      float oran = ibiMs / medyan;
      if (oran < 0.7f || oran > 1.3f) {
        kaliteGuncelle(false);
        if (++retSayaci >= 4) {                 // nabız gerçekten değişmiş olabilir
          ibiN = 0; ibiIdx = 0; retSayaci = 0;
          sonAtimiAyarla(no, kesir);
          return false;
        }
        // erken gelen = sahte tepe -> son gerçek atımı koru
        // geç gelen   = atım kaçmış  -> buradan yeniden say
        if (oran > 1.3f) sonAtimiAyarla(no, kesir);
        return false;
      }
    }

    ibi[ibiIdx] = ibiMs;
    ibiIdx = (ibiIdx + 1) % IBI_SAYISI;
    if (ibiN < IBI_SAYISI) ibiN++;
    retSayaci = 0;
    sonAtimiAyarla(no, kesir);
    sonKabulNo = ornekNo;
    kaliteGuncelle(true);

    if (ibiN >= 3) {
      float s[IBI_SAYISI];
      int n = siraliKopya(s);
      int kirp = n / 5;
      float t = 0;
      for (int i = kirp; i < n - kirp; i++) t += s[i];
      bpmHam = 60000.0f / (t / (n - 2 * kirp));
    }
    // Her atımda anlık BPM: ortalama yok. (Sahte atımlar yukarıda zaten elendi.)
    bpm = 60000.0f / ibiMs;
    if (ibiN >= 3) {
      gecerli = true;
    }
    return true;
  }
};

// Kulak klipsi: sensör atımı kendisi algılar, biz sadece kenar zamanlarını doğrularız.
// Sahte/kaçan atım kuralları MAX30102 tarafıyla aynı.
class KulakDedektoru {
public:
  static const int IBI_SAYISI = 16;
  bool gecerli = false;
  float bpm = 0, bpmHam = 0;
  int kalite = 0;
  uint32_t sonKenarMs = 0;
  bool kenarVar = false;

  // Her yükselen kenarda çağır. Kabul edilmiş atımsa true.
  bool kenarEkle(uint32_t t) {
    if (kenarSayisi < 1000) kenarSayisi++;
    if (!kenarVar) { kenarVar = true; sonAtimMs = t; sonKenarMs = t; return false; }
    sonKenarMs = t;
    float ibiMs = (float)(t - sonAtimMs);
    if (ibiMs < 300.0f) return false;                       // 200 BPM üstü: parazit
    if (ibiMs > 2000.0f) { sonAtimMs = t; return false; }   // boşluk
    if (ibiN >= 3) {
      float s[IBI_SAYISI]; siraliKopya(s);
      float oran = ibiMs / s[ibiN / 2];
      if (oran < 0.7f || oran > 1.3f) {
        kaliteGuncelle(false);
        if (++retSayaci >= 4) { ibiN = 0; ibiIdx = 0; retSayaci = 0; sonAtimMs = t; return false; }
        if (oran > 1.3f) sonAtimMs = t;
        return false;
      }
    }
    ibi[ibiIdx] = ibiMs; ibiIdx = (ibiIdx + 1) % IBI_SAYISI;
    if (ibiN < IBI_SAYISI) ibiN++;
    retSayaci = 0; sonAtimMs = t;
    kaliteGuncelle(true);
    bpm = 60000.0f / ibiMs;                                   // ANLIK
    if (ibiN >= 3) {
      float s[IBI_SAYISI]; siraliKopya(s);
      int kirp = ibiN / 5; float top = 0;
      for (int i = kirp; i < ibiN - kirp; i++) top += s[i];
      bpmHam = 60000.0f / (top / (ibiN - 2 * kirp));
      gecerli = true;
    }
    return true;
  }

  // Düzenli çağır: uzun süre darbe gelmezse geçersiz say
  void zamanKontrol(uint32_t simdi) {
    if (!kenarVar) return;
    uint32_t gecen = simdi - sonKenarMs;
    if (gecen > 3000) { gecerli = false; kaliteF *= 0.98f; kalite = (int)kaliteF; }
    if (gecen > 6000) { kenarVar = false; kenarSayisi = 0; ibiN = 0; ibiIdx = 0; retSayaci = 0; kaliteF = 0; kalite = 0; bpm = 0; }
  }
  // En az 3 darbe gelmeden "sensör takılı" sayma (tek parazit darbesi başlatmasın)
  bool sinyalVar(uint32_t simdi) const { return kenarVar && kenarSayisi >= 3 && (simdi - sonKenarMs) < 2500; }

private:
  uint32_t sonAtimMs = 0;
  int kenarSayisi = 0;
  float ibi[IBI_SAYISI];
  int ibiN = 0, ibiIdx = 0, retSayaci = 0;
  float kaliteF = 0;
  void kaliteGuncelle(bool k) { kaliteF = kaliteF * 0.8f + (k ? 20.0f : 0.0f); kalite = (int)(kaliteF + 0.5f); }
  void siraliKopya(float *d) {
    for (int i = 0; i < ibiN; i++) d[i] = ibi[i];
    for (int i = 1; i < ibiN; i++) { float v = d[i]; int j = i - 1; while (j >= 0 && d[j] > v) { d[j + 1] = d[j]; j--; } d[j + 1] = v; }
  }
};
// ==== ALGORITMA BITIS ====

Adafruit_ILI9341 tft = Adafruit_ILI9341(TFT_CS, TFT_DC, TFT_RST);
MAX30105 particleSensor;
NabizDedektoru dedektor;

// --- SENSÖR GÖREVİ İLE PAYLAŞILAN DURUM ---
struct NabizOzeti {
  uint32_t ir;
  bool parmak, yerlesti, gecerli;
  float bpm;
  int kalite;
  float dalga, orta, genlik, perfuzyon;
  uint32_t atimSayaci;
  float ornekMs;
  float bpmHam;
  uint8_t led;
  uint32_t red;
};
NabizOzeti ozetPaylasilan = {};
portMUX_TYPE ozetKilidi = portMUX_INITIALIZER_UNLOCKED;
QueueHandle_t atimKuyrugu;
uint8_t irLedGucu = 0x24;

NabizOzeti ozetAl() {
  NabizOzeti o;
  portENTER_CRITICAL(&ozetKilidi);
  o = ozetPaylasilan;
  portEXIT_CRITICAL(&ozetKilidi);
  return o;
}

// --- GSR VE PROTOKOL / OLAY / EKRAN DEĞİŞKENLERİ ---
float gsrHamF = -1, gsrMvF = -1;

unsigned long seq = 0;
unsigned long sonEkranMs = 0;
bool ilkEkranCizildi = false;

uint32_t sonAtimSayaci = 0;
unsigned long sonAtimMs = 0;
bool nabizYok = false;
bool gsrAcik = false;

uint8_t grafAdimFaz = 0;
int nabizGrafX = 0;
int gsrGrafX = 0;
int gsrSonX = -1;
int oncekiNabizY = -1;
int oncekiGsrY = -1;
int sonNabizMod = -1;
int sonGosterilenBpm = -1;
int sonGsrMod = -1;
int sonGosterilenGsr = -1;

unsigned long sonEkranSn = 0xFFFFFFFFUL;
uint32_t ekranSonAtimSayaci = 0;
unsigned long kalpBitisMs = 0;
int sonKalpDurum = -1;

uint32_t takipAtimSayaci = 0;
bool oncekiDalgaYuksek = false;
bool tepeBekliyor = false;
unsigned long tepeBasMs = 0;
int tepeBasX = 0;
bool yesilIsaretBekliyor = false;
int yesilIsaretX = 0;
bool kirmiziIsaretBekliyor = false;
int kirmiziIsaretX = 0;

uint8_t atimKova[SAYAC_PENCERE_SN];
uint8_t atilanKova[SAYAC_PENCERE_SN];
unsigned long sonKovaSn = 0;
int sonGosterilenAtim60 = -1;
int sonGosterilenAtilan60 = -1;

int16_t gsrGecmis[GRAF_W];
int gsrOlcekMin = 0;
int gsrOlcekMax = 2000;
bool gsrOlcekHazir = false;
unsigned long sonGsrOlcekMs = 0;

// =========================================================================
// SENSÖR GÖREVİ (Çekirdek 0) - ekran ne kadar yavaş olursa olsun örnek kaçmaz
// =========================================================================
// =========================================================================
// KULAK KLİPSİ: kesme (interrupt) ile kenar yakala, görevde doğrula
// =========================================================================
KulakDedektoru kulak;
QueueHandle_t kenarKuyrugu;
volatile uint32_t kulakSonKesmeMs = 0;

void IRAM_ATTR kulakKesmesi() {
  uint32_t t = millis();
  if (t - kulakSonKesmeMs < 250) return;     // kontak sıçraması / çift darbe
  kulakSonKesmeMs = t;
  BaseType_t uyandir = pdFALSE;
  xQueueSendFromISR(kenarKuyrugu, &t, &uyandir);
  if (uyandir) portYIELD_FROM_ISR();
}

void kulakGorevi(void *) {
  uint32_t atimSayaci = 0;
  for (;;) {
    uint32_t t;
    while (xQueueReceive(kenarKuyrugu, &t, pdMS_TO_TICKS(10)) == pdTRUE) {
      if (kulak.kenarEkle(t)) { atimSayaci++; xQueueSend(atimKuyrugu, &t, 0); }
    }
    uint32_t simdi = millis();
    kulak.zamanKontrol(simdi);
    bool sinyal = kulak.sinyalVar(simdi);

    portENTER_CRITICAL(&ozetKilidi);
    ozetPaylasilan.ir = digitalRead(KULAK_PIN);
    ozetPaylasilan.red = 0;
    ozetPaylasilan.parmak = sinyal;
    ozetPaylasilan.yerlesti = sinyal;
    ozetPaylasilan.gecerli = kulak.gecerli;
    ozetPaylasilan.bpm = kulak.bpm;
    ozetPaylasilan.bpmHam = kulak.bpmHam;
    ozetPaylasilan.kalite = kulak.kalite;
    // ekrandaki dalga: her atımda 150 ms'lik bir tepe çiz
    ozetPaylasilan.dalga = (sinyal && simdi - kulak.sonKenarMs < 150) ? 1.0f : 0.0f;
    ozetPaylasilan.orta = 0.5f;
    ozetPaylasilan.genlik = 1.0f;
    ozetPaylasilan.perfuzyon = 0;
    ozetPaylasilan.atimSayaci = atimSayaci;
    ozetPaylasilan.ornekMs = 20.0f;
    ozetPaylasilan.led = 0;
    portEXIT_CRITICAL(&ozetKilidi);
  }
}

void sensorGorevi(void *) {
  uint32_t baslangicMs = millis();
  uint32_t sonFsMs = baslangicMs;
  uint32_t toplamOrnek = 0;
  uint32_t olcumBasMs = 0, olcumBasOrnek = 0;
  uint32_t atimSayaci = 0;
  int agcBekle = 0, agcAdim = 0;

  for (;;) {
    particleSensor.check();
    while (particleSensor.available()) {
      uint32_t ir = particleSensor.getFIFOIR();
      uint32_t red = particleSensor.getFIFORed();
      particleSensor.nextSample();
      toplamOrnek++;

      if (dedektor.ornekEkle(ir)) {
        atimSayaci++;
        uint32_t t = millis() - (uint32_t)(dedektor.sonAtimGecikmeOrnek * dedektor.ornekMs);
        xQueueSend(atimKuyrugu, &t, 0);
      }

      // Otomatik LED gücü: sadece parmak yerleşirken, her değişiklikten sonra
      // 20 örnek (0.4 sn) bekleyerek (yeni parlaklık FIFO'ya yansısın), en fazla 8 adım.
      if (!dedektor.parmakVar) agcAdim = 0;
      if (agcBekle > 0) agcBekle--;
      if (dedektor.parmakVar && !dedektor.yerlesti && agcBekle == 0 && agcAdim < 8) {
        uint8_t yeni = irLedGucu;
        if (ir > 240000 && irLedGucu > 0x08) yeni = irLedGucu * 2 / 3;
        else if (ir < 80000 && irLedGucu < 0x7F) yeni = min(0x7F, irLedGucu * 3 / 2 + 1);
        if (yeni != irLedGucu) {
          irLedGucu = yeni;
          particleSensor.setPulseAmplitudeIR(irLedGucu);
          dedektor.yerlesmeyiYenidenBaslat();
          agcBekle = 20; agcAdim++;
        }
      }

      portENTER_CRITICAL(&ozetKilidi);
      ozetPaylasilan.ir = ir;
      ozetPaylasilan.parmak = dedektor.parmakVar;
      ozetPaylasilan.yerlesti = dedektor.yerlesti;
      ozetPaylasilan.gecerli = dedektor.gecerli;
      ozetPaylasilan.bpm = dedektor.bpm;
      ozetPaylasilan.kalite = dedektor.kalite;
      ozetPaylasilan.dalga = dedektor.dalga;
      ozetPaylasilan.orta = dedektor.dalgaOrta;
      ozetPaylasilan.genlik = dedektor.genlik;
      ozetPaylasilan.perfuzyon = dedektor.perfuzyon;
      ozetPaylasilan.atimSayaci = atimSayaci;
      ozetPaylasilan.ornekMs = dedektor.ornekMs;
      ozetPaylasilan.bpmHam = dedektor.bpmHam;
      ozetPaylasilan.led = irLedGucu;
      ozetPaylasilan.red = red;
      portEXIT_CRITICAL(&ozetKilidi);
    }

    // Sensörün GERÇEK örnekleme hızını ölç. Ayar 50 Hz ama klon kartlarda farklı
    // çıkabiliyor; yanlış hız BPM'i orantılı olarak kaydırır. İlk 2 sn atlanır.
    uint32_t simdi = millis();
    if (olcumBasMs == 0 && simdi - baslangicMs > 2000) { olcumBasMs = simdi; olcumBasOrnek = toplamOrnek; }
    if (olcumBasMs && simdi - sonFsMs >= 2000) {
      sonFsMs = simdi;
      uint32_t n = toplamOrnek - olcumBasOrnek;
      if (n > 50) {
        float ms = (float)(simdi - olcumBasMs) / n;
        if (ms > 2.0f && ms < 50.0f) dedektor.ornekMs = ms;
      }
    }

    vTaskDelay(pdMS_TO_TICKS(5));
  }
}

// --- GSR: 8 örnek ortalama + yumuşatma ---
void gsrGuncelle() {
  uint32_t h = 0, m = 0;
  for (int i = 0; i < 8; i++) {
    h += analogRead(GSR_PIN);
    m += analogReadMilliVolts(GSR_PIN);
  }
  float ham = h / 8.0f, mv = m / 8.0f;
  if (gsrHamF < 0) { gsrHamF = ham; gsrMvF = mv; }
  else { gsrHamF += (ham - gsrHamF) * 0.05f; gsrMvF += (mv - gsrMvF) * 0.05f; }
}
// --- VERİ HATTI PROTOKOLÜ (v1) ---
void bilgiGonder() { Serial.printf("I,%lu,%lu,v=1,hz=%d,acc=2,gyro=250\n", seq++, millis(), OLCUM_HZ); }
void olcumGonder(int gsrMv) {
  Serial.printf("S,%lu,%lu,%d,0,0,0,0,0,0\n", seq++, millis(), gsrMv);
}
// Gerçek algılanan atımları gönder
void atimlariGonder() {
  uint32_t t;
  while (xQueueReceive(atimKuyrugu, &t, 0) == pdTRUE) {
    Serial.printf("B,%lu,%lu\n", seq++, (unsigned long)t);
  }
}
void olayGonder(const char *kod) {
  Serial.printf("E,%lu,%lu,%s\n", seq++, millis(), kod);
}
void donguyuBekle(unsigned long donguBasi) {
  while (millis() - donguBasi < 1000 / OLCUM_HZ) delay(1);
}

// --- EKRAN TASARIMI (tam genişlik 12.6 sn dalga + atım/atılan takibi + GSR) ---
void kalpCiz(int cx, int cy, uint16_t renk) {
  tft.fillCircle(cx - 3, cy - 2, 3, renk);
  tft.fillCircle(cx + 3, cy - 2, 3, renk);
  tft.fillTriangle(cx - 6, cy - 1, cx + 6, cy - 1, cx, cy + 6, renk);
}

void kirmiziXSembolCiz(int cx, int cy, int r) {
  tft.drawLine(cx - r, cy - r, cx + r, cy + r, RENK_KIRMIZI);
  tft.drawLine(cx - r + 1, cy - r, cx + r, cy + r - 1, RENK_KIRMIZI);
  tft.drawLine(cx - r, cy + r, cx + r, cy - r, RENK_KIRMIZI);
  tft.drawLine(cx - r + 1, cy + r, cx + r, cy - r + 1, RENK_KIRMIZI);
}

void yesilIsaretCiz(int x) {
  tft.fillCircle(GRAF_X + x, NABIZ_ISARET_Y, 3, RENK_YESIL);
}

void kirmiziIsaretCiz(int x) {
  kirmiziXSembolCiz(GRAF_X + x, NABIZ_ISARET_Y, 3);
}

void sayacZamanIlerlet(unsigned long simdi) {
  unsigned long simdiSn = simdi / 1000UL;
  if (simdiSn <= sonKovaSn) return;
  unsigned long fark = simdiSn - sonKovaSn;
  if (fark >= SAYAC_PENCERE_SN) {
    for (int i = 0; i < SAYAC_PENCERE_SN; i++) {
      atimKova[i] = 0;
      atilanKova[i] = 0;
    }
  } else {
    for (unsigned long s = sonKovaSn + 1; s <= simdiSn; s++) {
      int idx = (int)(s % SAYAC_PENCERE_SN);
      atimKova[idx] = 0;
      atilanKova[idx] = 0;
    }
  }
  sonKovaSn = simdiSn;
}

void sayacAtimEkle(unsigned long simdi, uint32_t adet) {
  sayacZamanIlerlet(simdi);
  int idx = (int)(sonKovaSn % SAYAC_PENCERE_SN);
  uint32_t yeni = (uint32_t)atimKova[idx] + adet;
  atimKova[idx] = (yeni > 255) ? 255 : (uint8_t)yeni;
}

void sayacAtilanEkle(unsigned long simdi, uint32_t adet) {
  sayacZamanIlerlet(simdi);
  int idx = (int)(sonKovaSn % SAYAC_PENCERE_SN);
  uint32_t yeni = (uint32_t)atilanKova[idx] + adet;
  atilanKova[idx] = (yeni > 255) ? 255 : (uint8_t)yeni;
}

int sayacToplam(const uint8_t *kova) {
  int top = 0;
  for (int i = 0; i < SAYAC_PENCERE_SN; i++) top += kova[i];
  return top;
}

// 50 Hz'de çalışır: n.atimSayaci artışlarını (yeşil) ve 200 ms içinde sayılmayan tepeleri (kırmızı) izler
void nabizOlayTakip(const NabizOzeti &n, unsigned long simdi) {
  sayacZamanIlerlet(simdi);

  uint32_t yeniAtim = 0;
  if (n.atimSayaci > takipAtimSayaci) {
    yeniAtim = n.atimSayaci - takipAtimSayaci;
    takipAtimSayaci = n.atimSayaci;
  }

  bool dalgaYuksek = false;
  if (n.parmak && n.yerlesti) {
    if (n.genlik > 0.0f) dalgaYuksek = (n.dalga > n.orta + 0.25f * n.genlik);
    else                 dalgaYuksek = (n.dalga > 0.5f);
  }
  bool yeniTepe = dalgaYuksek && !oncekiDalgaYuksek;
  oncekiDalgaYuksek = dalgaYuksek;

  if (tepeBekliyor && (yeniTepe || (simdi - tepeBasMs >= TEPE_ONAY_MS))) {
    if (yeniAtim == 0 || yeniTepe) {
      tepeBekliyor = false;
      sayacAtilanEkle(simdi, 1);
      if (kirmiziIsaretBekliyor) kirmiziIsaretCiz(kirmiziIsaretX);
      kirmiziIsaretX = constrain(tepeBasX + 1, 3, GRAF_W - 4);
      kirmiziIsaretBekliyor = true;
    }
  }

  if (yeniAtim > 0) {
    sayacAtimEkle(simdi, yeniAtim);
    int isaretBasX = yeniTepe ? nabizGrafX : (tepeBekliyor ? tepeBasX : nabizGrafX);
    tepeBekliyor = false;
    if (yesilIsaretBekliyor) yesilIsaretCiz(yesilIsaretX);
    yesilIsaretX = constrain(isaretBasX + 1, 3, GRAF_W - 4);
    yesilIsaretBekliyor = true;
  } else if (yeniTepe) {
    tepeBekliyor = true;
    tepeBasMs = simdi;
    tepeBasX = nabizGrafX;
  }
}

int gsrDegerToY(int mv) {
  int alt = gsrOlcekMin;
  int ust = (gsrOlcekMax > gsrOlcekMin) ? gsrOlcekMax : (gsrOlcekMin + GSR_MIN_ARALIK);
  return map(constrain(mv, alt, ust), alt, ust, GSR_GRAF_Y + GSR_GRAF_H - 4, GSR_GRAF_Y + 3);
}

void gsrAralikCiz(int alt, int ust) {
  char buf[20];
  if (gsrOlcekHazir) {
    snprintf(buf, sizeof(buf), "%d-%d mV", alt, ust);
  } else {
    snprintf(buf, sizeof(buf), "--");
  }
  int temizW = 92;
  int temizX = GRAF_X + GRAF_W - temizW;
  tft.fillRect(temizX, GSR_SATIR_Y + 19, temizW, 8, RENK_ARKA);
  tft.setTextSize(1);
  tft.setTextColor(RENK_METIN_SOLUK, RENK_ARKA);
  int yaziW = (int)strlen(buf) * 6;
  tft.setCursor(GRAF_X + GRAF_W - yaziW, GSR_SATIR_Y + 19);
  tft.print(buf);
}

void gsrGrafYenidenCiz() {
  int ortaY = GSR_GRAF_Y + GSR_GRAF_H / 2;
  tft.fillRect(GRAF_X, GSR_GRAF_Y, GRAF_W, GSR_GRAF_H, RENK_GRAF_ARKA);
  tft.drawFastHLine(GRAF_X, ortaY, GRAF_W, RENK_IZGARA);

  if (gsrSonX < 0) {
    oncekiGsrY = -1;
    return;
  }

  int prevY = -1;
  for (int i = 0; i < GRAF_W; i++) {
    int ileride = (i - gsrSonX + GRAF_W) % GRAF_W;
    if (ileride >= 1 && ileride <= GRAF_BOSLUK_PX) {
      prevY = -1;
      continue;
    }
    if (gsrGecmis[i] == GSR_BOS) {
      prevY = -1;
      continue;
    }
    int y = gsrDegerToY(gsrGecmis[i]);
    int currX = GRAF_X + i;
    if (i == 0 || prevY < 0) {
      tft.drawFastVLine(currX, y, 2, RENK_GSR);
    } else {
      int yTop = (y < prevY) ? y : prevY;
      int yBot = (y > prevY) ? y : prevY;
      int h = (yBot - yTop) + 2;
      if (yBot - yTop > 2) {
        tft.fillRect(currX - 1, yTop, 2, h, RENK_GSR);
      } else {
        tft.drawFastVLine(currX, yTop, h, RENK_GSR);
      }
    }
    prevY = y;
  }
  oncekiGsrY = (gsrGecmis[gsrSonX] == GSR_BOS) ? -1 : gsrDegerToY(gsrGecmis[gsrSonX]);
}

void anaArayuzuCiz() {
  tft.fillScreen(RENK_ARKA);

  // 1) Üst başlık şeridi
  tft.fillRect(0, 0, 320, UST_BAR_H, RENK_UST_BAR);
  tft.drawFastHLine(0, UST_BAR_H, 320, RENK_IZGARA);

  tft.setTextSize(2);
  tft.setTextColor(ILI9341_WHITE, RENK_UST_BAR);
  tft.setCursor(8, 5);
  tft.print("YALAN MAKINESI");

  tft.fillCircle(194, 13, 3, RENK_YESIL);
  tft.setTextSize(1);
  tft.setTextColor(RENK_YESIL, RENK_UST_BAR);
  tft.setCursor(202, 9);
  tft.print("VERI AKIYOR");
  tft.drawFastVLine(272, 7, 12, RENK_IZGARA);

  // 2) NABIZ satırı
  tft.setTextSize(2);
  tft.setTextColor(RENK_NABIZ, RENK_ARKA);
  tft.setCursor(6, NABIZ_SATIR_Y + 9);
  tft.print("NABIZ");
  kalpCiz(NABIZ_KALP_X, NABIZ_KALP_Y, RENK_KALP_SONUK);

  // Sağda son 60 sn sayaç etiketleri
  tft.fillCircle(246, NABIZ_SATIR_Y + 8, 3, RENK_YESIL);
  tft.setTextSize(1);
  tft.setTextColor(RENK_METIN_SOLUK, RENK_ARKA);
  tft.setCursor(254, NABIZ_SATIR_Y + 5);
  tft.print("ATIM");

  kirmiziXSembolCiz(246, NABIZ_SATIR_Y + 22, 2);
  tft.setTextColor(RENK_METIN_SOLUK, RENK_ARKA);
  tft.setCursor(254, NABIZ_SATIR_Y + 19);
  tft.print("ATILAN");

  // 3) NABIZ dalgası paneli (tam genişlik 316x70)
  tft.fillRect(GRAF_X, NABIZ_GRAF_Y, GRAF_W, NABIZ_GRAF_H, RENK_GRAF_ARKA);
  tft.drawFastHLine(GRAF_X, NABIZ_GRAF_Y + NABIZ_GRAF_H / 2, GRAF_W, RENK_IZGARA);
  tft.drawRect(GRAF_X - 1, NABIZ_GRAF_Y - 1, GRAF_W + 2, NABIZ_GRAF_H + 2, RENK_NABIZ_CERCEVE);

  // 4) GSR satırı
  tft.setTextSize(2);
  tft.setTextColor(RENK_GSR, RENK_ARKA);
  tft.setCursor(6, GSR_SATIR_Y + 9);
  tft.print("GSR");

  // 5) GSR grafiği paneli (tam genişlik 316x62)
  tft.fillRect(GRAF_X, GSR_GRAF_Y, GRAF_W, GSR_GRAF_H, RENK_GRAF_ARKA);
  tft.drawFastHLine(GRAF_X, GSR_GRAF_Y + GSR_GRAF_H / 2, GRAF_W, RENK_IZGARA);
  tft.drawRect(GRAF_X - 1, GSR_GRAF_Y - 1, GRAF_W + 2, GSR_GRAF_H + 2, RENK_GSR_CERCEVE);

  grafAdimFaz = 0;
  nabizGrafX = 0;
  gsrGrafX = 0;
  gsrSonX = -1;
  oncekiNabizY = -1;
  oncekiGsrY = -1;
  sonNabizMod = -1;
  sonGosterilenBpm = -1;
  sonGsrMod = -1;
  sonGosterilenGsr = -1;

  sonEkranSn = 0xFFFFFFFFUL;
  ekranSonAtimSayaci = 0;
  kalpBitisMs = 0;
  sonKalpDurum = 0;

  takipAtimSayaci = 0;
  oncekiDalgaYuksek = false;
  tepeBekliyor = false;
  tepeBasMs = 0;
  tepeBasX = 0;
  yesilIsaretBekliyor = false;
  yesilIsaretX = 0;
  kirmiziIsaretBekliyor = false;
  kirmiziIsaretX = 0;

  for (int i = 0; i < SAYAC_PENCERE_SN; i++) {
    atimKova[i] = 0;
    atilanKova[i] = 0;
  }
  sonKovaSn = millis() / 1000UL;
  sonGosterilenAtim60 = -1;
  sonGosterilenAtilan60 = -1;

  for (int i = 0; i < GRAF_W; i++) gsrGecmis[i] = GSR_BOS;
  gsrOlcekMin = 0;
  gsrOlcekMax = 2000;
  gsrOlcekHazir = false;
  sonGsrOlcekMs = 0;
  gsrAralikCiz(gsrOlcekMin, gsrOlcekMax);
}

// NABIZ dalga panelini 40 ms'de 1 px ilerlet (316 px = 12.64 sn, önündeki 3 sütunu silerek)
void nabizDalgaAdimCiz(const NabizOzeti &n) {
  int ortaY = NABIZ_GRAF_Y + NABIZ_GRAF_H / 2;
  int ortaDalgaY = (NABIZ_TEPE_Y + NABIZ_TABAN_Y) / 2;

#if SENSOR_TIPI == SENSOR_KULAK
  int nabizY = NABIZ_TABAN_Y;
#else
  int nabizY = ortaDalgaY;
#endif
  if (n.parmak && n.yerlesti) {
    if (n.genlik > 0.0f) {
      float olcek = (float)(NABIZ_TABAN_Y - NABIZ_TEPE_Y) / fmaxf(n.genlik, 1.0f);
      nabizY = ortaDalgaY - (int)lroundf((n.dalga - n.orta) * olcek);
    } else {
      nabizY = (n.dalga > 0.5f) ? NABIZ_TEPE_Y : NABIZ_TABAN_Y;
    }
    nabizY = constrain(nabizY, NABIZ_TEPE_Y, NABIZ_TABAN_Y);
  }

  for (int k = 1; k <= GRAF_BOSLUK_PX; k++) {
    int silX = GRAF_X + ((nabizGrafX + k) % GRAF_W);
    tft.drawFastVLine(silX, NABIZ_GRAF_Y, NABIZ_GRAF_H, RENK_GRAF_ARKA);
    tft.drawPixel(silX, ortaY, RENK_IZGARA);
  }

  int currX = GRAF_X + nabizGrafX;
  if (nabizGrafX == 0 || oncekiNabizY < 0) {
    tft.drawFastVLine(currX, nabizY, 2, RENK_NABIZ);
  } else {
    int yTop = (nabizY < oncekiNabizY) ? nabizY : oncekiNabizY;
    int yBot = (nabizY > oncekiNabizY) ? nabizY : oncekiNabizY;
    int h = (yBot - yTop) + 2;
    if (yBot - yTop > 2) {
      tft.fillRect(currX - 1, yTop, 2, h, RENK_NABIZ);
    } else {
      tft.drawFastVLine(currX, yTop, h, RENK_NABIZ);
    }
  }

  // Bekleyen yeşil/kırmızı işaretleri silici geride kalınca (fark >= 2) tepenin üstüne çiz
  if (yesilIsaretBekliyor) {
    int fark = (nabizGrafX - yesilIsaretX + GRAF_W) % GRAF_W;
    if (fark >= 2 && fark < 30) {
      yesilIsaretCiz(yesilIsaretX);
      yesilIsaretBekliyor = false;
    }
  }
  if (kirmiziIsaretBekliyor) {
    int fark = (nabizGrafX - kirmiziIsaretX + GRAF_W) % GRAF_W;
    if (fark >= 2 && fark < 30) {
      kirmiziIsaretCiz(kirmiziIsaretX);
      kirmiziIsaretBekliyor = false;
    }
  }

  oncekiNabizY = nabizY;
  nabizGrafX++;
  if (nabizGrafX >= GRAF_W) nabizGrafX = 0;
}

// GSR grafiğini nabız dalgasıyla aynı hızda (40 ms/px, 12.64 sn) ilerlet
void gsrGrafAdimCiz(int gsrMv) {
  int ortaY = GSR_GRAF_Y + GSR_GRAF_H / 2;
  int x = gsrGrafX;

  gsrGecmis[x] = gsrAcik ? GSR_BOS : (int16_t)constrain(gsrMv, 0, 2500);
  gsrSonX = x;

  for (int k = 1; k <= GRAF_BOSLUK_PX; k++) {
    int silX = GRAF_X + ((x + k) % GRAF_W);
    tft.drawFastVLine(silX, GSR_GRAF_Y, GSR_GRAF_H, RENK_GRAF_ARKA);
    tft.drawPixel(silX, ortaY, RENK_IZGARA);
  }

  if (!gsrAcik && gsrOlcekHazir) {
    int y = gsrDegerToY(gsrGecmis[x]);
    int currX = GRAF_X + x;
    if (x == 0 || oncekiGsrY < 0) {
      tft.drawFastVLine(currX, y, 2, RENK_GSR);
    } else {
      int yTop = (y < oncekiGsrY) ? y : oncekiGsrY;
      int yBot = (y > oncekiGsrY) ? y : oncekiGsrY;
      int h = (yBot - yTop) + 2;
      if (yBot - yTop > 2) {
        tft.fillRect(currX - 1, yTop, 2, h, RENK_GSR);
      } else {
        tft.drawFastVLine(currX, yTop, h, RENK_GSR);
      }
    }
    oncekiGsrY = y;
  } else {
    oncekiGsrY = -1;
  }

  gsrGrafX++;
  if (gsrGrafX >= GRAF_W) gsrGrafX = 0;
}

void ekranGuncelle(const NabizOzeti &n, int gsrMv) {
  unsigned long simdi = millis();

  // --- Üst şerit: çalışma süresi (mm:ss), yalnızca saniye değişince ---
  unsigned long toplamSn = simdi / 1000UL;
  if (toplamSn != sonEkranSn) {
    sonEkranSn = toplamSn;
    unsigned long dk = toplamSn / 60UL;
    unsigned long sn = toplamSn % 60UL;
    tft.setTextSize(1);
    tft.setTextColor(ILI9341_WHITE, RENK_UST_BAR);
    tft.setCursor(276, 9);
    if (dk < 100UL) tft.printf(" %02lu:%02lu", dk, sn);
    else            tft.printf("%3lu:%02lu", dk % 1000UL, sn);
  }

  // --- NABIZ satırı: kalp, BPM/NABIZ YOK ve son 60 sn sayaçları ---
  if (n.atimSayaci != ekranSonAtimSayaci) {
    ekranSonAtimSayaci = n.atimSayaci;
    kalpBitisMs = simdi + KALP_YANMA_MS;
  }
  int kalpDurum = (kalpBitisMs != 0 && (long)(kalpBitisMs - simdi) > 0) ? 1 : 0;
  if (kalpDurum != sonKalpDurum) {
    sonKalpDurum = kalpDurum;
    kalpCiz(NABIZ_KALP_X, NABIZ_KALP_Y, kalpDurum ? RENK_KIRMIZI : RENK_KALP_SONUK);
  }

  bool nabizVar = !nabizYok && n.parmak;
  int bpmSimdi = n.gecerli ? (int)lroundf(n.bpm) : 0;
  int nabizMod = !nabizVar ? 0 : (n.gecerli ? 2 : 1);

  if (nabizMod != sonNabizMod) {
    tft.fillRect(90, NABIZ_SATIR_Y + 1, 130, 32, RENK_ARKA);
    sonNabizMod = nabizMod;
    sonGosterilenBpm = -1;
    if (nabizMod == 0) {
      tft.setTextSize(2);
      tft.setTextColor(RENK_KIRMIZI, RENK_ARKA);
      tft.setCursor(90, NABIZ_SATIR_Y + 9);
      tft.print("NABIZ YOK");
    } else {
      tft.setTextSize(2);
      tft.setTextColor(RENK_NABIZ, RENK_ARKA);
      tft.setCursor(166, NABIZ_SATIR_Y + 16);
      tft.print("BPM");
      if (nabizMod == 1) {
        tft.setTextSize(4);
        tft.setTextColor(ILI9341_WHITE, RENK_ARKA);
        tft.setCursor(90, NABIZ_SATIR_Y + 1);
        tft.print(" --");
      }
    }
  }
  if (nabizMod == 2 && bpmSimdi != sonGosterilenBpm) {
    sonGosterilenBpm = bpmSimdi;
    tft.setTextSize(4);
    tft.setTextColor(ILI9341_WHITE, RENK_ARKA);
    tft.setCursor(90, NABIZ_SATIR_Y + 1);
    tft.printf("%3d", constrain(bpmSimdi, 0, 999));
  }

  sayacZamanIlerlet(simdi);
  int atim60 = constrain(sayacToplam(atimKova), 0, 999);
  if (atim60 != sonGosterilenAtim60) {
    sonGosterilenAtim60 = atim60;
    tft.setTextSize(1);
    tft.setTextColor(RENK_YESIL, RENK_ARKA);
    tft.setCursor(298, NABIZ_SATIR_Y + 5);
    tft.printf("%3d", atim60);
  }
  int atilan60 = constrain(sayacToplam(atilanKova), 0, 999);
  if (atilan60 != sonGosterilenAtilan60) {
    sonGosterilenAtilan60 = atilan60;
    tft.setTextSize(1);
    tft.setTextColor(RENK_KIRMIZI, RENK_ARKA);
    tft.setCursor(298, NABIZ_SATIR_Y + 19);
    tft.printf("%3d", atilan60);
  }

  // --- GSR satırı: mV / ELEKTROT YOK ve otomatik ölçek ---
  int gsrMod = gsrAcik ? 0 : 1;
  if (gsrMod != sonGsrMod) {
    tft.fillRect(50, GSR_SATIR_Y + 1, 152, 32, RENK_ARKA);
    sonGsrMod = gsrMod;
    sonGosterilenGsr = -1;
    if (gsrMod == 0) {
      tft.setTextSize(2);
      tft.setTextColor(RENK_KIRMIZI, RENK_ARKA);
      tft.setCursor(50, GSR_SATIR_Y + 9);
      tft.print("ELEKTROT YOK");
    } else {
      tft.setTextSize(2);
      tft.setTextColor(RENK_GSR, RENK_ARKA);
      tft.setCursor(150, GSR_SATIR_Y + 16);
      tft.print("mV");
    }
  }
  if (gsrMod == 1 && gsrMv != sonGosterilenGsr) {
    sonGosterilenGsr = gsrMv;
    tft.setTextSize(4);
    tft.setTextColor(ILI9341_WHITE, RENK_ARKA);
    tft.setCursor(50, GSR_SATIR_Y + 1);
    tft.printf("%4d", constrain(gsrMv, 0, 9999));
  }

  // Son ~12.6 sn GSR geçmişinden otomatik ölçek hesapla (en çok saniyede bir yeniden çiz)
  int mn = 30000, mx = -1;
  for (int i = 0; i < GRAF_W; i++) {
    if (gsrSonX >= 0) {
      int ileride = (i - gsrSonX + GRAF_W) % GRAF_W;
      if (ileride >= 1 && ileride <= GRAF_BOSLUK_PX) continue;
    }
    int v = gsrGecmis[i];
    if (v != GSR_BOS) {
      if (v < mn) mn = v;
      if (v > mx) mx = v;
    }
  }

  if (mx >= mn) {
    int span = mx - mn;
    int ek = (span / 5 > 10) ? (span / 5) : 10;
    int hedefSpan = span + ek;
    if (hedefSpan < GSR_MIN_ARALIK) hedefSpan = GSR_MIN_ARALIK;
    int orta = (mn + mx) / 2;
    int hMin = orta - hedefSpan / 2;
    if (hMin < 0) hMin = 0;
    hMin = (hMin / 5) * 5;
    int hMax = ((hMin + hedefSpan + 4) / 5) * 5;
    if (hMax < mx + 5) hMax = ((mx + 9) / 5) * 5;
    if (hMax - hMin < GSR_MIN_ARALIK) hMax = hMin + GSR_MIN_ARALIK;

    if (!gsrOlcekHazir) {
      gsrOlcekMin = hMin;
      gsrOlcekMax = hMax;
      gsrOlcekHazir = true;
      sonGsrOlcekMs = simdi;
      gsrAralikCiz(gsrOlcekMin, gsrOlcekMax);
      gsrGrafYenidenCiz();
    } else if (simdi - sonGsrOlcekMs >= GSR_OLCEK_ARALIK_MS) {
      int mevcutSpan = gsrOlcekMax - gsrOlcekMin;
      bool tasti = (mn < gsrOlcekMin) || (mx > gsrOlcekMax);
      bool cokGenis = (mevcutSpan > GSR_MIN_ARALIK) &&
                      (hedefSpan <= mevcutSpan - 20) &&
                      (hedefSpan * 10 <= mevcutSpan * 7);
      if ((tasti || cokGenis) && (hMin != gsrOlcekMin || hMax != gsrOlcekMax)) {
        gsrOlcekMin = hMin;
        gsrOlcekMax = hMax;
        sonGsrOlcekMs = simdi;
        gsrAralikCiz(gsrOlcekMin, gsrOlcekMax);
        gsrGrafYenidenCiz();
      }
    }
  }
}

void setup() {
  Serial.begin(115200);
  analogSetPinAttenuation(GSR_PIN, ADC_11db);

  tft.begin();
  tft.setRotation(2);

  atimKuyrugu = xQueueCreate(16, sizeof(uint32_t));

#if SENSOR_TIPI == SENSOR_KULAK
  pinMode(KULAK_PIN, INPUT_PULLDOWN);          // klips takılı değilken pin boşta kalmasın
  kenarKuyrugu = xQueueCreate(16, sizeof(uint32_t));
  attachInterrupt(digitalPinToInterrupt(KULAK_PIN), kulakKesmesi, RISING);
  xTaskCreatePinnedToCore(kulakGorevi, "kulak", 4096, NULL, 3, NULL, 0);
#else
  Wire.begin(21, 22);
  if (!particleSensor.begin(Wire, I2C_SPEED_FAST)) {
    tft.fillScreen(ILI9341_BLACK);
    tft.setTextColor(ILI9341_RED);
    tft.setTextSize(2);
    tft.setCursor(10, 100);
    tft.print("MAX30102 Baglanti Hatasi!");
    while (1) delay(100);
  }
  // v6 ile aynı, çalıştığı bilinen ayar: 100 Hz ölçüm, 2'li ortalama -> saniyede 50 örnek
  particleSensor.setup(irLedGucu, 2, 2, 100, 411, 4096);
  particleSensor.setPulseAmplitudeRed(0x0A);   // kırmızı LED kullanılmıyor, kıs
  particleSensor.clearFIFO();
  xTaskCreatePinnedToCore(sensorGorevi, "nabiz", 4096, NULL, 3, NULL, 0);
#endif

  anaArayuzuCiz();
  bilgiGonder();
  sonAtimMs = millis();
  sonEkranMs = sonAtimMs;
}

void loop() {
  unsigned long simdi = millis();
  NabizOzeti n = ozetAl();
  gsrGuncelle();

#if TESHIS
  static unsigned long sonTeshisMs = 0;
  if (simdi - sonTeshisMs >= 1000) {
    sonTeshisMs = simdi;
    Serial.printf("# IR=%lu RED=%lu LED=0x%02X hz=%.1f parmak=%d yerlesti=%d genlik=%.0f PI=%.2f%% bpm=%.1f ham=%.1f gecerli=%d kalite=%d atim=%lu gsr=%d\n",
                  (unsigned long)n.ir, (unsigned long)n.red, n.led, 1000.0f / n.ornekMs, n.parmak, n.yerlesti,
                  n.genlik, n.perfuzyon, n.bpm, n.bpmHam, n.gecerli, n.kalite, (unsigned long)n.atimSayaci, (int)gsrHamF);
  }
#endif

  // --- Sürekli veri akışı: S ve B satırları kesintisiz gönderilir ---
  int gsrMv = (int)gsrMvF;
  olcumGonder(gsrMv);
  atimlariGonder();

  // --- Olay takibi: nabız 2.5 sn'den uzun gelmezse NABIZ_YOK, geri gelince NABIZ_GELDI ---
  if (n.atimSayaci != sonAtimSayaci) {
    sonAtimSayaci = n.atimSayaci;
    sonAtimMs = simdi;
  }
  bool nabizTaze = (sonAtimSayaci > 0) && (simdi - sonAtimMs <= NABIZ_YOK_MS);
  if (n.parmak && nabizTaze) {
    if (nabizYok) {
      nabizYok = false;
      olayGonder("NABIZ_GELDI");
    }
  } else if (simdi - sonAtimMs > NABIZ_YOK_MS) {
    if (!nabizYok) {
      nabizYok = true;
      olayGonder("NABIZ_YOK");
    }
  }

  // --- Olay takibi: GSR açık devre (>1900 mV) GSR_ACIK, düzelince (<1850 mV) GSR_GELDI ---
  if (!gsrAcik && gsrMvF > GSR_ACIK_ESIK_MV) {
    gsrAcik = true;
    olayGonder("GSR_ACIK");
  } else if (gsrAcik && gsrMvF < GSR_GELDI_ESIK_MV) {
    gsrAcik = false;
    olayGonder("GSR_GELDI");
  }

  // --- Nabız tepe/atım takibi (50 Hz) ve kayan grafikler (40 ms/px, dönüşümlü) ---
  nabizOlayTakip(n, simdi);
  if (grafAdimFaz == 0) {
    nabizDalgaAdimCiz(n);
    grafAdimFaz = 1;
  } else {
    gsrGrafAdimCiz(gsrMv);
    grafAdimFaz = 0;
  }

  // --- Ekran güncellemesi: saniyede 5 kez (200 ms), parça parça ---
  if (!ilkEkranCizildi || simdi - sonEkranMs >= EKRAN_ARALIGI_MS) {
    ilkEkranCizildi = true;
    sonEkranMs = simdi;
    ekranGuncelle(n, gsrMv);
  }

  donguyuBekle(simdi);
}
