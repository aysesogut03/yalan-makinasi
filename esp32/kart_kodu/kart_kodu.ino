// YALAN MAKİNESİ (POLİGRAF) - v7.5 (v7.4 + Grove kulak klipsi nabız sensörü desteği)
//
// KULLANIM (canlı takip ekranında):
//   BOOT butonuna KISA bas  -> soruyu sorduğun an bas. Sorudan önceki 5 sn ile
//                              sonraki 12 sn karşılaştırılır, sonuç ekranda çıkar.
//   BOOT butonunu 2 sn BASILI tut -> yeniden kalibrasyon.
// Donanım: ESP32 Shield + ILI9341 + MAX30102 + GSR
//
// v6'ya göre değişenler (nabız sapmalarının sebepleri ve çözümleri):
//  1) Sensör artık ayrı bir FreeRTOS görevinde (çekirdek 0) her 5 ms'de okunuyor.
//     MAX30105 kütüphanesinin iç tamponu sadece 4 örnek tutar; ekran çizimi
//     döngüyü 80 ms'den fazla bekletince örnekler sessizce kayboluyordu.
//  2) Atım zamanı millis() ile değil ÖRNEK SAYACI ile ölçülüyor (50 Hz = 20 ms).
//     Eskiden ekran çizerken biriken örnekler aynı millis() değerini alıyor,
//     atım aralıkları 20-80 ms titriyordu (75 BPM'de ±5 BPM sapma).
//  3) Pencere 0.6 sn'den 2 sn'ye çıktı. 0.6 sn bir kalp atışından kısaydı;
//     atımlar arasındaki düz kısımda eşik çöküyor, gürültü atım sayılıyordu.
//  4) Türev yerine bant geçiren filtre + tepe arama + parabolik interpolasyon.
//  5) Atım aralığı doğrulaması: medyandan %30'dan fazla sapan aralık reddedilir
//     (kaçırılan atım / sahte atım), ardışık 4 ret olursa geçmiş sıfırlanır.
//  6) BPM başlangıçta 75'e sabitlenmiyor; yeterli atım yoksa "--" gösterilir.
//  7) Kalibrasyon 15 sn (ilk 5 sn ısınma) ve sadece kaliteli ölçümlerin ortalaması.
//  8) Parmak yerleşirken otomatik LED gücü (sensör doygunluğa girmesin).
//  9) GSR ortalamalı + filtreli okunuyor, karar 1 sn sürmeden değişmiyor.
// 10) Seri porttaki "B" satırları artık GERÇEK algılanan atımlar.
//
// NOT: "S" satırındaki ivme/jiroskop ve ekrandaki nefes dalgası hâlâ SİMÜLE
//      (sabit 16 nefes/dk sinüs). Gerçek sensör eklenince değiştirilmeli.

#include <SPI.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>
#include "MAX30105.h"

// --- EKRAN PİNLERİ (Mavi Şerit) ---
#define TFT_CS    5
#define TFT_DC    14
#define TFT_RST   4

// --- SENSÖR VE BUTON PİNLERİ ---
#define GSR_PIN   34

// --- NABIZ SENSÖRÜ SEÇİMİ ---
#define SENSOR_MAX30102 1
#define SENSOR_KULAK    2          // Grove Ear-clip (her atımda dijital HIGH darbe)
#define SENSOR_TIPI     SENSOR_KULAK
#define KULAK_PIN       27         // klips alıcısının SIG (sarı) kablosu
#define BOOT_BTN  0

// --- VERİ HATTI PROTOKOLÜ (v1) AYARLARI ---
#define OLCUM_HZ   50
#define IVME_1G    16384.0
#define GYRO_1DPS  131.0
#define TABAN_EGIM 8.0
#define NEFES_EGIM 1.5

#define EKRAN_ARALIGI_MS 200
#define DALGA_ARALIGI_MS 40
#define KALIBRASYON_MS   15000
#define ISINMA_MS        5000

// 1 = seri porta saniyede bir '#' ile başlayan teşhis satırı yazar (sorun bulunca 0 yapın)
#define TESHIS 1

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

enum SistemDurumu { BEKLIYOR, KALIBRASYON, CANLI_TAKIP };
SistemDurumu durum = BEKLIYOR;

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

// --- ÇİZİM VE HESAPLAMA DEĞİŞKENLERİ ---
int xPos = 0;
int prevBreathY = 55;
unsigned long startTime = 0;
int baseBpm = 75;
int baseGsr = 0;
bool kalibrasyonZayif = false;
int gercekNefesDk = 16;

float bpmToplam = 0, bpmKareToplam = 0; int bpmAdet = 0;
uint32_t sonKalAtim = 0;
float bpmDogalSapma = 0;          // kişinin dinlenirken nefesle oluşan doğal oynaması (std)
float esikYuksek = 82, esikYalan = 90;
long gsrToplam = 0;  int gsrAdet = 0;

float gsrHamF = -1, gsrMvF = -1;
int gosterilenSeviye = 0, adaySeviye = 0, adaySayac = 0;

// --- SORU-TEPKİ MODU ---
#define SORU_ONCE_MS     5000    // sorudan önceki bu süre "sakin hâl" sayılır
#define SORU_SURE_MS     12000   // sorudan sonra tepki bu süre boyunca izlenir
#define SONUC_GOSTER_MS  8000    // sonuç ekranda bu kadar kalır
#define NABIZ_TEPKI_MIN  6.0f    // en az bu kadar BPM artışı = nabız tepkisi
#define GSR_TEPKI_MIN    5       // en az bu kadar GSR (yüzde puan) artışı = GSR tepkisi

const int ATIM_GECMIS = 64;
float atimBpm[ATIM_GECMIS];
unsigned long atimMs[ATIM_GECMIS];
int atimIdx = 0, atimDolu = 0;
uint32_t sonGorulenAtim = 0;
const int GSR_GECMIS = 15;       // 200 ms'de bir -> son 3 sn
int gsrGecmis[GSR_GECMIS];
int gsrIdx = 0, gsrDolu = 0;

enum SoruDurumu { SORU_YOK, SORU_AKTIF, SORU_SONUC };
SoruDurumu soru = SORU_YOK;
unsigned long soruMs = 0, sonucMs = 0;
float soruOnceBpm = 0, soruOnceGsr = 0, soruMaxArtis = 0;
int soruMaxGsrArtis = 0, soruNo = 0, sonucSeviye = 0;
bool soruSinyalVar = false;

bool butonBasili = false, uzunBasmaIslendi = false;
unsigned long butonBasMs = 0;

void soruSifirla(uint32_t atimSayaci) {
  soru = SORU_YOK; atimIdx = atimDolu = 0; gsrIdx = gsrDolu = 0;
  sonGorulenAtim = atimSayaci;
}

// Son k atımın anlık BPM ortalaması (tek atımlık titremeyi azaltmak için k=3)
float sonAtimlarOrt(int k) {
  if (atimDolu == 0) return 0;
  if (k > atimDolu) k = atimDolu;
  float t = 0;
  for (int i = 1; i <= k; i++) t += atimBpm[(atimIdx - i + ATIM_GECMIS) % ATIM_GECMIS];
  return t / k;
}

// Sorudan önceki SORU_ONCE_MS içindeki atımların ortalaması
float sorudanOnceBpm(unsigned long simdi) {
  float t = 0; int n = 0;
  for (int i = 1; i <= atimDolu; i++) {
    int j = (atimIdx - i + ATIM_GECMIS) % ATIM_GECMIS;
    if (simdi - atimMs[j] > SORU_ONCE_MS) break;
    t += atimBpm[j]; n++;
  }
  if (n < 3) return sonAtimlarOrt(5);
  return t / n;
}

float sonGsrOrt() {
  if (gsrDolu == 0) return 0;
  long t = 0;
  for (int i = 0; i < gsrDolu; i++) t += gsrGecmis[i];
  return (float)t / gsrDolu;
}

void soruBaslat(unsigned long simdi) {
  soruNo++;
  soru = SORU_AKTIF;
  soruMs = simdi;
  soruOnceBpm = sorudanOnceBpm(simdi);
  soruOnceGsr = sonGsrOrt();
  soruMaxArtis = -99; soruMaxGsrArtis = -99;
  soruSinyalVar = false;
  Serial.printf("# SORU %d BASLADI: once_bpm=%.1f once_gsr=%.0f\n", soruNo, soruOnceBpm, soruOnceGsr);
}

void soruBitir(unsigned long simdi) {
  float nabizEsik = max(NABIZ_TEPKI_MIN, 1.5f * bpmDogalSapma);
  bool nabizTepki = soruSinyalVar && soruMaxArtis >= nabizEsik;
  bool gsrTepki = soruMaxGsrArtis >= GSR_TEPKI_MIN;
  sonucSeviye = (nabizTepki ? 1 : 0) + (gsrTepki ? 1 : 0);
  soru = SORU_SONUC;
  sonucMs = simdi;
  Serial.printf("# SORU %d SONUC: once_bpm=%.1f max_artis=%+.1f (esik %.1f) once_gsr=%.0f max_gsr_artis=%+d nabiz_tepki=%d gsr_tepki=%d -> %s\n",
                soruNo, soruOnceBpm, soruMaxArtis, nabizEsik, soruOnceGsr, soruMaxGsrArtis,
                nabizTepki, gsrTepki, sonucSeviye == 2 ? "GUCLU TEPKI" : sonucSeviye == 1 ? "TEPKI" : "TEPKI YOK");
}

// --- PROTOKOL VE ZAMANLAYICI DEĞİŞKENLERİ ---
unsigned long seq = 0;
unsigned long sonDonguMs = 0;
float nefesFazi = 0;
unsigned long sonEkranMs = 0;
unsigned long sonDalgaMs = 0;
unsigned long parmakAlgilamaMs = 0;
unsigned long parmakCekildiMs = 0;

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
int gsrYuzde() { return constrain(map((long)gsrHamF, 4095, 1000, 0, 100), 0, 100); }

// --- VERİ HATTI PROTOKOLÜ (v1) ---
void bilgiGonder() { Serial.printf("I,%lu,%lu,v=1,hz=%d,acc=2,gyro=250\n", seq++, millis(), OLCUM_HZ); }
void olcumGonder(int gsrMv, int nefesDk) {
  float egim = radians(TABAN_EGIM + NEFES_EGIM * sin(nefesFazi));
  float egimHizi = NEFES_EGIM * 2 * PI * (nefesDk / 60.0) * cos(nefesFazi);
  int ax = round(sin(egim) * IVME_1G);
  int az = round(cos(egim) * IVME_1G);
  int gy = round(egimHizi * GYRO_1DPS);
  Serial.printf("S,%lu,%lu,%d,%d,0,%d,0,%d,0\n", seq++, millis(), gsrMv, ax, az, gy);
}
// Gerçek algılanan atımları gönder (eskiden BPM'den hesaplanan sahte atımlardı)
void atimlariGonder(bool gonder) {
  uint32_t t;
  while (xQueueReceive(atimKuyrugu, &t, 0) == pdTRUE) {
    if (gonder) Serial.printf("B,%lu,%lu\n", seq++, (unsigned long)t);
  }
}
void donguyuBekle(unsigned long donguBasi) {
  while (millis() - donguBasi < 1000 / OLCUM_HZ) delay(1);
}

const char *kaliteYazisi(const NabizOzeti &n) {
  if (!n.parmak) return "YOK  ";
  if (!n.yerlesti) return "BEKLE";
  if (!n.gecerli || n.kalite < 40) return "ZAYIF";
  if (n.kalite < 75) return "ORTA ";
  return "IYI  ";
}

// --- EKRAN TASARIMLARI ---
void baslatEkraniniCiz() {
  tft.fillScreen(ILI9341_BLACK);
  tft.fillRoundRect(35, 35, 250, 85, 12, ILI9341_BLUE);
  tft.drawRoundRect(35, 35, 250, 85, 12, ILI9341_WHITE);
  tft.setTextColor(ILI9341_WHITE);
  tft.setTextSize(3);
  tft.setCursor(65, 65);
  tft.print("SISTEM HAZIR");
  tft.setTextColor(ILI9341_GREEN);
  tft.setTextSize(2);
  tft.setCursor(25, 145);
#if SENSOR_TIPI == SENSOR_KULAK
  tft.print(" Kulak Klipsini Takin,");
#else
  tft.print("Baslatmak Icin Parmagi");
#endif
  tft.setCursor(45, 175);
#if SENSOR_TIPI == SENSOR_KULAK
  tft.print("Nabiz Gelince Baslar");
#else
  tft.print("Nabiz Sensorune Koyun");
#endif
}

void anaArayuzuCiz() {
  tft.fillScreen(ILI9341_BLACK);
  tft.setTextColor(ILI9341_WHITE);
  tft.setTextSize(2);
  tft.drawLine(0, 105, 320, 105, ILI9341_WHITE);
  tft.setCursor(10, 115); tft.print("NABIZ:");
  tft.drawRect(10, 135, 300, 20, ILI9341_WHITE);
  tft.setCursor(10, 165); tft.print("STRES:");
  tft.drawRect(10, 185, 300, 20, ILI9341_WHITE);
  xPos = 0;
}

void kalibrasyonuBaslat(bool ilkKez) {
  durum = KALIBRASYON;
  startTime = millis();
  sonDonguMs = startTime;
  parmakAlgilamaMs = 0;
  bpmToplam = 0; bpmKareToplam = 0; bpmAdet = 0;
  sonKalAtim = ozetAl().atimSayaci;
  gsrToplam = 0; gsrAdet = 0;
  gosterilenSeviye = adaySeviye = adaySayac = 0;

  tft.fillScreen(ILI9341_BLACK);
  tft.setTextColor(ILI9341_YELLOW);
  tft.setTextSize(3);
  tft.setCursor(60, 60);
  tft.print("KALIBRASYON");
  tft.setTextColor(ILI9341_WHITE);
  tft.setTextSize(2);
  tft.setCursor(25, 105);
#if SENSOR_TIPI == SENSOR_KULAK
  tft.print("Basinizi sabit tutun");
#else
  tft.print("Parmaginizi sabit tutun");
#endif
  tft.setCursor(40, 130);
  tft.print("Bastirmayin, konusmayin");

  if (ilkKez) bilgiGonder();
}

void setup() {
  Serial.begin(115200);
  pinMode(BOOT_BTN, INPUT_PULLUP);
  analogSetPinAttenuation(GSR_PIN, ADC_11db);

  tft.begin();
  tft.setRotation(1);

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

  baslatEkraniniCiz();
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

  // ==========================================
  // DURUM 1: BEKLEME EKRANI
  // ==========================================
  if (durum == BEKLIYOR) {
    atimlariGonder(false);
    bool baslatTetiklendi = (digitalRead(BOOT_BTN) == LOW);

    if (n.parmak) {
      if (parmakAlgilamaMs == 0) parmakAlgilamaMs = simdi;
      int yuzde = constrain(map(simdi - parmakAlgilamaMs, 0, 1000, 0, 100), 0, 100);
      tft.setTextColor(ILI9341_YELLOW, ILI9341_BLACK);
      tft.setTextSize(2);
      tft.setCursor(55, 210);
      tft.printf("Algilaniyor: %%%d   ", yuzde);
      if (simdi - parmakAlgilamaMs >= 1000) baslatTetiklendi = true;
    } else if (parmakAlgilamaMs != 0) {
      parmakAlgilamaMs = 0;
      tft.fillRect(40, 205, 240, 25, ILI9341_BLACK);
    }

    if (baslatTetiklendi) kalibrasyonuBaslat(true);
    delay(20);
    return;
  }

  // --- ORTAK: GSR, simüle nefes, seri port ---
  int gsrPct = gsrYuzde();
  int gsrMv = (int)gsrMvF;

  nefesFazi += 2 * PI * (gercekNefesDk / 60.0) * ((simdi - sonDonguMs) / 1000.0);
  if (nefesFazi > 2 * PI) nefesFazi -= 2 * PI;
  sonDonguMs = simdi;
  int breathY = 52 - (int)(40 * sin(nefesFazi));

  olcumGonder(gsrMv, gercekNefesDk);
  atimlariGonder(true);

  bool ekranZamani = (simdi - sonEkranMs >= EKRAN_ARALIGI_MS);
  if (ekranZamani) sonEkranMs = simdi;

  // ==========================================
  // DURUM 2: KALİBRASYON (15 sn, ilk 5 sn ısınma)
  // ==========================================
  if (durum == KALIBRASYON) {
    unsigned long gecen = simdi - startTime;

    // Her yeni atımın anlık BPM'ini kaydet (ortalama ve doğal sapma için)
    if (n.atimSayaci != sonKalAtim) {
      sonKalAtim = n.atimSayaci;
      if (gecen >= ISINMA_MS && n.gecerli && n.kalite >= 60) {
        bpmToplam += n.bpm; bpmKareToplam += n.bpm * n.bpm; bpmAdet++;
      }
    }

    if (ekranZamani) {
      if (gecen >= ISINMA_MS) { gsrToplam += gsrPct; gsrAdet++; }
      int kalan = (KALIBRASYON_MS - min(gecen, (unsigned long)KALIBRASYON_MS) + 999) / 1000;
      tft.setTextSize(2);
      tft.setTextColor(ILI9341_CYAN, ILI9341_BLACK);
      tft.setCursor(40, 170);
      if (n.gecerli) tft.printf("BPM:%-3d Sinyal:%s ", (int)lroundf(n.bpm), kaliteYazisi(n));
      else           tft.printf("BPM:--  Sinyal:%s ", kaliteYazisi(n));
      tft.setTextColor(ILI9341_WHITE, ILI9341_BLACK);
      tft.setCursor(110, 205);
      tft.printf("Kalan: %2d sn ", kalan);
    }

    if (gecen >= KALIBRASYON_MS) {
      if (bpmAdet >= 8) {
        float ort = bpmToplam / bpmAdet;
        float var = bpmKareToplam / bpmAdet - ort * ort;
        baseBpm = (int)lroundf(ort);
        bpmDogalSapma = var > 0 ? sqrtf(var) : 0;
        kalibrasyonZayif = false;
      } else {
        baseBpm = n.gecerli ? (int)lroundf(n.bpm) : 75;
        bpmDogalSapma = 4;
        kalibrasyonZayif = true;
      }
      // Eşik = taban + doğal oynamanın üstü. Nefesle gelen normal dalgalanma alarm vermez.
      esikYuksek = baseBpm + max(baseBpm * 0.10f, 2.0f * bpmDogalSapma);
      esikYalan  = baseBpm + max(baseBpm * 0.20f, 3.0f * bpmDogalSapma);
      Serial.printf("# KALIBRASYON: taban=%d dogal_sapma=%.1f atim=%d esik_yuksek=%.0f esik_yalan=%.0f gsr_taban=%d\n",
                    baseBpm, bpmDogalSapma, bpmAdet, esikYuksek, esikYalan, gsrAdet > 0 ? (int)(gsrToplam / gsrAdet) : gsrPct);
      baseGsr = gsrAdet > 0 ? (int)(gsrToplam / gsrAdet) : gsrPct;
      durum = CANLI_TAKIP;
      parmakCekildiMs = 0;
      anaArayuzuCiz();
      soruSifirla(n.atimSayaci);
    }
    donguyuBekle(simdi);
    return;
  }

  // ==========================================
  // DURUM 3: CANLI TAKİP
  // ==========================================
  // BOOT: kısa bas = soru başlat, 2 sn basılı tut = yeniden kalibrasyon
  bool basili = (digitalRead(BOOT_BTN) == LOW);
  if (basili && !butonBasili) { butonBasili = true; butonBasMs = simdi; uzunBasmaIslendi = false; }
  if (basili && !uzunBasmaIslendi && simdi - butonBasMs >= 2000) {
    uzunBasmaIslendi = true;
    kalibrasyonuBaslat(false);
    return;
  }
  if (!basili && butonBasili) {
    butonBasili = false;
    if (!uzunBasmaIslendi && simdi - butonBasMs > 30) soruBaslat(simdi);
  }

  // Her yeni (geçerli) atımı geçmişe kaydet
  if (n.atimSayaci != sonGorulenAtim) {
    sonGorulenAtim = n.atimSayaci;
    if (n.gecerli) {
      atimBpm[atimIdx] = n.bpm;
      atimMs[atimIdx] = simdi;
      atimIdx = (atimIdx + 1) % ATIM_GECMIS;
      if (atimDolu < ATIM_GECMIS) atimDolu++;
      if (soru == SORU_AKTIF && atimDolu >= 3) {
        soruSinyalVar = true;
        float artis = sonAtimlarOrt(3) - soruOnceBpm;
        if (artis > soruMaxArtis) soruMaxArtis = artis;
      }
    }
  }

  // Canlı PPG dalgası (otomatik ölçekli). Parmak yoksa simüle nefes dalgası.
  if (simdi - sonDalgaMs >= DALGA_ARALIGI_MS) {
    sonDalgaMs = simdi;
    tft.drawFastVLine(xPos + 1, 0, 105, ILI9341_BLACK);
    tft.drawFastVLine(xPos + 2, 0, 105, ILI9341_BLACK);
    tft.drawFastVLine(xPos + 3, 0, 105, ILI9341_BLACK);

    int canliY = breathY;
    if (n.parmak && n.yerlesti && n.genlik > 0) {
      float olcek = 70.0f / max(n.genlik, 1.0f);
      canliY = constrain(52 - (int)((n.dalga - n.orta) * olcek), 8, 98);
    }
    if (xPos == 0) tft.drawPixel(xPos, canliY, ILI9341_GREEN);
    else tft.drawLine(xPos - 1, prevBreathY, xPos, canliY, ILI9341_GREEN);
    prevBreathY = canliY;
    if (++xPos >= 316) xPos = 0;
  }

  if (!n.parmak) {
    if (parmakCekildiMs == 0) parmakCekildiMs = simdi;
    tft.setTextColor(ILI9341_RED, ILI9341_BLACK);
    tft.setTextSize(2);
    tft.setCursor(45, 40);
#if SENSOR_TIPI == SENSOR_KULAK
    tft.print("NABIZ SINYALI YOK  ");
#else
    tft.print("PARMAK TAKILI DEGIL");
#endif
    if (simdi - parmakCekildiMs > 4000) {
      durum = BEKLIYOR;
      baslatEkraniniCiz();
      return;
    }
  } else if (parmakCekildiMs != 0) {
    parmakCekildiMs = 0;
    tft.fillRect(45, 40, 235, 20, ILI9341_BLACK);
  }

  if (!ekranZamani) { donguyuBekle(simdi); return; }

  // --- Karar: 1 sn boyunca aynı seviyede kalmadan ekran değişmez ---
  int bpmSimdi = n.gecerli ? (int)lroundf(n.bpm) : 0;
  int hedef = 0;
  if ((n.gecerli && bpmSimdi > esikYalan) || gsrPct > baseGsr + 25) hedef = 2;
  else if ((n.gecerli && bpmSimdi > esikYuksek) || gsrPct > baseGsr + 10) hedef = 1;
  // Yükselme ANINDA gösterilir; düşüş için 1 sn beklenir ki uyarı gözden kaçmasın.
  if (hedef >= gosterilenSeviye) { gosterilenSeviye = hedef; adaySayac = 0; }
  else if (++adaySayac >= 5) { gosterilenSeviye = hedef; adaySayac = 0; }

  // GSR geçmişi (sorudan önceki sakin hâl için)
  gsrGecmis[gsrIdx] = gsrPct;
  gsrIdx = (gsrIdx + 1) % GSR_GECMIS;
  if (gsrDolu < GSR_GECMIS) gsrDolu++;

  // Soru takibi
  if (soru == SORU_AKTIF) {
    int g = gsrPct - (int)lroundf(soruOnceGsr);
    if (g > soruMaxGsrArtis) soruMaxGsrArtis = g;
    if (simdi - soruMs >= SORU_SURE_MS) soruBitir(simdi);
  } else if (soru == SORU_SONUC && simdi - sonucMs >= SONUC_GOSTER_MS) {
    soru = SORU_YOK;
  }

  uint16_t stresColor = ILI9341_GREEN;
  char durumText[20];
  snprintf(durumText, sizeof(durumText), "%-17s", "NORMAL");
  int stresBarLength = map(gsrPct, 0, 100, 0, 296);

  if (soru == SORU_AKTIF) {
    int kalan = (int)((SORU_SURE_MS - (simdi - soruMs) + 999) / 1000);
    float simdiArtis = (atimDolu >= 3) ? sonAtimlarOrt(3) - soruOnceBpm : 0;
    char t[20];
    snprintf(t, sizeof(t), "SORU%d %2ds %+d", soruNo, kalan, (int)lroundf(simdiArtis));
    snprintf(durumText, sizeof(durumText), "%-17s", t);
    stresColor = ILI9341_CYAN;
  } else if (soru == SORU_SONUC) {
    char t[20];
    int artis = soruSinyalVar ? (int)lroundf(soruMaxArtis) : 0;
    if (!soruSinyalVar && sonucSeviye == 0) snprintf(t, sizeof(t), "NABIZ OKUNAMADI");
    else if (sonucSeviye == 2) { snprintf(t, sizeof(t), "YALAN? %+d", artis); stresColor = ILI9341_RED; stresBarLength = 296; }
    else if (sonucSeviye == 1) { snprintf(t, sizeof(t), "TEPKI %+d", artis);  stresColor = ILI9341_YELLOW; }
    else                         snprintf(t, sizeof(t), "TEPKI YOK %+d", artis);
    snprintf(durumText, sizeof(durumText), "%-17s", t);
  } else if (gosterilenSeviye == 2) {
    stresColor = ILI9341_RED; snprintf(durumText, sizeof(durumText), "%-17s", "YALAN !!!"); stresBarLength = 296;
  } else if (gosterilenSeviye == 1) {
    stresColor = ILI9341_YELLOW; snprintf(durumText, sizeof(durumText), "%-17s", "YUKSEK");
  }

  tft.setTextSize(2);
  tft.setTextColor(stresColor, ILI9341_BLACK);
  tft.setCursor(95, 165);
  tft.print(durumText);

  tft.setTextColor(ILI9341_WHITE, ILI9341_BLACK);
  tft.setCursor(100, 115);
  tft.printf("Sinyal:%s", kaliteYazisi(n));

  int bpmBarLength = n.gecerli ? constrain(map(bpmSimdi, 55, 135, 0, 296), 0, 296) : 0;
  tft.fillRect(12, 137, bpmBarLength, 16, ILI9341_CYAN);
  tft.fillRect(12 + bpmBarLength, 137, 296 - bpmBarLength, 16, ILI9341_BLACK);
  tft.fillRect(12, 187, stresBarLength, 16, stresColor);
  tft.fillRect(12 + stresBarLength, 187, 296 - stresBarLength, 16, ILI9341_BLACK);

  // Alt satır: BPM, atım işareti, taban BPM, GSR, sinyal kalitesi
  char satir[32];
  char yildiz = (n.atimSayaci & 1) ? '*' : ' ';
  if (n.gecerli) snprintf(satir, sizeof(satir), "BPM:%d%c(%d%s) %+d GSR:%d",
                          bpmSimdi, yildiz, baseBpm, kalibrasyonZayif ? "?" : "", bpmSimdi - baseBpm, gsrPct);
  else           snprintf(satir, sizeof(satir), "BPM:-- (%d%s) GSR:%d",
                          baseBpm, kalibrasyonZayif ? "?" : "", gsrPct);
  tft.setCursor(10, 215);
  tft.printf("%-25s", satir);

  donguyuBekle(simdi);
}
