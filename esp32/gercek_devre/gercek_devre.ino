// YALAN MAKİNESİ - GERÇEK DEVRE KODU
// Temel: Elektrikçilerin v6 kodu (../elektrikci_v6/). Nabız algılama algoritması,
// ekran tasarımı ve karttaki "NORMAL / YUKSEK / YALAN" göstergesi aynen korunmuştur.
// Donanım: ESP32 + ILI9341 ekran + MAX30102 (nabız, I2C 21/22) + Grove GSR (pin 34)
//
// Seri porta veri hattı protokolü (v1) yazılır: veri_hatti/README.md, 4. bölüm.
//
// v6'ya göre değişenler (bilgisayara giden veri):
//  1. Ölçüm (S) satırları her durumda, saniyede 50 kez gönderilir. v6'da parmak
//     4 saniye çekilince bekleme ekranına dönülüyor ve GSR dahil hiçbir şey gitmiyordu.
//  2. Atım (B) satırları GERÇEK kalp atımlarıdır: MAX30102 sinyalinde atım yakalandığı
//     an gönderilir. v6'da ortalama BPM'den düzenli aralıklı sahte atımlar üretiliyordu.
//  3. Sahte nefes/ivme verisi kaldırıldı. Devrede MPU6050 yok; ivme ve dönüş alanları
//     0 gönderilir ve açılışta bir kez E,MPU_YOK yazılır.
//  4. GSR, ESP32'nin kendi ADC kalibrasyonuyla mV olarak okunur (analogReadMilliVolts)
//     ve 4 okumanın ortalaması alınır.
//  5. Parmak 2 saniye nabız sensöründe değilse bir kez E,NABIZ_YOK yazılır.
//  6. MAX30102 bulunamazsa kart donmaz (v6'da while(1) vardı): ekranda hata görünür,
//     E,MAX_YOK yazılır ve GSR gönderilmeye devam eder.
//  7. I (bilgi) satırı yalnızca açılışta gönderilir. Kalibrasyonu yeniden başlatmak
//     bilgisayar tarafında "ESP32 yeniden başladı" sanılmaz.
//  8. Döngüyü bloklayan delay(300) kaldırıldı; ekran yazıları en sık 200 ms'de bir
//     yenilenir, böylece ekran çizimi ölçüm hızını düşürmez.
//  9. Bilgisayardan gelen satırlar okunur (veri_hatti/README.md, 4. bölüm):
//       G,<0-100>  görüntü işlemenin canlı skoru (saniyede bir; -1 = yüz yok / kapalı)
//       R,<0-100>  oturum bitince bilgisayarın birleşik tepki skoru (-1 = sil)
//     Ekrandaki STRES göstergesi GSR/nabız tepkisine görüntü skorunu %20 ağırlıkla katar
//     (bilgisayardaki analizle aynı oran). Görüntü gelmiyorsa gösterge v6'daki gibi çalışır.
//     Sonuç gelince dalga alanının sağ üstünde "SONUC xx" yazar.

#include <SPI.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>
#include "MAX30105.h"   // SparkFun MAX3010x kütüphanesi

// --- EKRAN PİNLERİ (Mavi Şerit) ---
#define TFT_CS    5
#define TFT_DC    14
#define TFT_RST   4

// --- SENSÖR VE BUTON PİNLERİ ---
#define GSR_PIN   34
#define BOOT_BTN  0

// --- VERİ HATTI PROTOKOLÜ (v1) AYARLARI ---
#define OLCUM_HZ          50
#define NABIZ_YOK_MS      2000   // Bu süre atım gelmezse E,NABIZ_YOK
#define PARMAK_ESIGI      40000  // MAX30102 IR değeri bunun altındaysa parmak yok
#define GSR_ORNEK_SAYISI  4

#define EKRAN_ARALIGI_MS 200
#define DALGA_ARALIGI_MS 80

Adafruit_ILI9341 tft = Adafruit_ILI9341(TFT_CS, TFT_DC, TFT_RST);
MAX30105 particleSensor;
bool maxVar = false;

enum SistemDurumu { BEKLIYOR, KALIBRASYON, CANLI_TAKIP };
SistemDurumu durum = BEKLIYOR;

// --- ÇİZİM VE HESAPLAMA DEĞİŞKENLERİ ---
int xPos = 0;
int prevDalgaY = 52;
unsigned long startTime = 0;
int baseBpm = 75;
int baseGsr = 0;

// --- KAYAN PENCERE (SLIDING WINDOW) NABIZ DEĞİŞKENLERİ (v6 ile aynı) ---
const byte RATE_SIZE = 5;
byte rates[RATE_SIZE] = {75, 75, 75, 75, 75};
byte rateSpot = 0;
unsigned long lastBeatMs = 0;
float filtreliBpm = 75.0;
int currentBpm = 75;
uint32_t anlikIR = 0;

#define PENCERE_BOYUTU 30  // Son ~0.6 saniyedeki sinyali tarar
float acPencere[PENCERE_BOYUTU];
int pencereIndex = 0;
float oncekiIR = 0;
float acSinyal = 0;
int sinyalGenligi = 0;
bool dalgaYukseliyor = false;
bool atimGostergesi = false;
int parmakYerlesmeSayaci = 0;

// --- PROTOKOL VE ZAMANLAYICI DEĞİŞKENLERİ ---
unsigned long seq = 0;
unsigned long sonGonderilenAtimMs = 0;  // NABIZ_YOK kontrolü için
bool nabizYokBildirildi = false;

unsigned long sonEkranMs = 0;
unsigned long sonDalgaMs = 0;
unsigned long parmakAlgilamaMs = 0;
unsigned long parmakCekildiMs = 0;
bool oncekiButon = HIGH;

// --- BİLGİSAYARDAN GELENLER (G, R) ---
#define GORUNTU_ESKIME_MS 3000   // Bu süre G gelmezse görüntü yok sayılır
int goruntuSkor = -1;            // 0-100, -1: yok
unsigned long goruntuMs = 0;
int sonucSkor = -1;              // 0-100, -1: yok
char gelenSatir[40];
byte gelenUzunluk = 0;

// =========================================================================
// VERİ HATTI PROTOKOLÜ (v1)
// =========================================================================
void bilgiGonder() {
  Serial.printf("I,%lu,%lu,v=1,hz=%d,acc=2,gyro=250\n", seq++, millis(), OLCUM_HZ);
}

void olcumGonder(int gsrMv) {
  // MPU6050 yok: ivme (ax, ay, az) ve dönüş (gx, gy, gz) alanları 0
  Serial.printf("S,%lu,%lu,%d,0,0,0,0,0,0\n", seq++, millis(), gsrMv);
}

void atimGonder(unsigned long atimMs) {
  Serial.printf("B,%lu,%lu\n", seq++, atimMs);
  sonGonderilenAtimMs = atimMs;
  nabizYokBildirildi = false;
}

void hataGonder(const char *kod) {
  Serial.printf("E,%lu,%lu,%s\n", seq++, millis(), kod);
}

// Bilgisayardan gelen satırları bekletmeden okur
void komutlariOku() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c != '\n') {
      if (gelenUzunluk < sizeof(gelenSatir) - 1) gelenSatir[gelenUzunluk++] = c;
      continue;
    }
    gelenSatir[gelenUzunluk] = '\0';
    gelenUzunluk = 0;
    if (gelenSatir[1] != ',') continue;
    int deger = atoi(gelenSatir + 2);
    if (deger < -1 || deger > 100) continue;
    if (gelenSatir[0] == 'G') {
      goruntuSkor = deger;
      goruntuMs = millis();
    } else if (gelenSatir[0] == 'R') {
      sonucSkor = deger;
    }
    // D (metin satırı) bu ekranda kullanılmıyor
  }
}

bool goruntuVar() {
  return goruntuSkor >= 0 && millis() - goruntuMs < GORUNTU_ESKIME_MS;
}

void donguyuBekle(unsigned long donguBasi) {
  while (millis() - donguBasi < 1000 / OLCUM_HZ) delay(1);
}

// =========================================================================
// KİLİTLENMEYEN KAYAN PENCERE NABIZ ALGORİTMASI (v6 ile aynı; tek fark:
// kabul edilen her atım o an bilgisayara B satırı olarak gönderilir)
// =========================================================================
void nabizFiltresiniGuncelle() {
  if (!maxVar) return;
  particleSensor.check();

  while (particleSensor.available()) {
    anlikIR = particleSensor.getFIFOIR();
    particleSensor.nextSample();

    if (anlikIR < PARMAK_ESIGI) {
      oncekiIR = 0;
      acSinyal = 0;
      sinyalGenligi = 0;
      parmakYerlesmeSayaci = 0;
      dalgaYukseliyor = false;
      continue;
    }

    if (parmakYerlesmeSayaci < 15) {
      parmakYerlesmeSayaci++;
      oncekiIR = anlikIR;
      for (int i = 0; i < PENCERE_BOYUTU; i++) acPencere[i] = 0;
      continue;
    }

    float degisim = (float)anlikIR - oncekiIR;
    oncekiIR = anlikIR;
    degisim = constrain(degisim, -1500.0f, 1500.0f);
    acSinyal = (acSinyal * 0.70f) + (degisim * 0.30f);

    acPencere[pencereIndex] = acSinyal;
    pencereIndex = (pencereIndex + 1) % PENCERE_BOYUTU;

    float minDeger = acPencere[0];
    float maxDeger = acPencere[0];
    for (int i = 1; i < PENCERE_BOYUTU; i++) {
      if (acPencere[i] < minDeger) minDeger = acPencere[i];
      if (acPencere[i] > maxDeger) maxDeger = acPencere[i];
    }

    sinyalGenligi = (int)(maxDeger - minDeger);
    float ortaMarj = (maxDeger + minDeger) / 2.0f;
    float ustEsik = ortaMarj + (sinyalGenligi * 0.20f);
    float altEsik = ortaMarj - (sinyalGenligi * 0.20f);

    if (!dalgaYukseliyor && acSinyal > ustEsik && sinyalGenligi >= 6) {
      dalgaYukseliyor = true;

      unsigned long simdi = millis();
      unsigned long delta = simdi - lastBeatMs;

      // 450 ms (133 BPM) ile 1500 ms (40 BPM) arası gerçek kalp atışıdır
      if (delta > 450 && delta < 1500) {
        lastBeatMs = simdi;
        atimGostergesi = !atimGostergesi;
        atimGonder(simdi);  // GERÇEK atım: yakalandığı an gönderilir

        float anlikBpm = 60000.0f / (float)delta;
        rates[rateSpot++] = (byte)constrain(anlikBpm, 50, 130);
        rateSpot %= RATE_SIZE;

        byte siralanmis[RATE_SIZE];
        for (byte i = 0; i < RATE_SIZE; i++) siralanmis[i] = rates[i];
        for (byte i = 0; i < RATE_SIZE - 1; i++) {
          for (byte j = i + 1; j < RATE_SIZE; j++) {
            if (siralanmis[i] > siralanmis[j]) {
              byte temp = siralanmis[i];
              siralanmis[i] = siralanmis[j];
              siralanmis[j] = temp;
            }
          }
        }
        byte medyanBpm = siralanmis[RATE_SIZE / 2];
        filtreliBpm = (filtreliBpm * 0.55f) + ((float)medyanBpm * 0.45f);
        currentBpm = round(filtreliBpm);
      }
      else if (delta >= 1500) {
        lastBeatMs = simdi;
      }
    }

    if (dalgaYukseliyor && acSinyal < altEsik) {
      dalgaYukseliyor = false;
    }
  }
}

void nabizYokKontrol() {
  if (!maxVar || nabizYokBildirildi) return;
  // millis() burada yeniden okunur: atım, döngü başındaki zamandan SONRA gönderilmiş
  // olabilir; eski zamanla çıkarma yapmak (unsigned) çok büyük bir sayı verir.
  if (millis() - sonGonderilenAtimMs > NABIZ_YOK_MS) {
    hataGonder("NABIZ_YOK");
    nabizYokBildirildi = true;
  }
}

int gsrMvOku() {
  long toplam = 0;
  for (int i = 0; i < GSR_ORNEK_SAYISI; i++) toplam += analogReadMilliVolts(GSR_PIN);
  return toplam / GSR_ORNEK_SAYISI;
}

// =========================================================================
// EKRAN TASARIMLARI (v6 ile aynı)
// =========================================================================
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
  tft.print("Baslatmak Icin Parmagi");
  tft.setCursor(45, 175);
  tft.print("Nabiz Sensorune Koyun");
}

void kalibrasyonEkraniniCiz() {
  tft.fillScreen(ILI9341_BLACK);
  tft.setTextColor(ILI9341_YELLOW);
  tft.setTextSize(3);
  tft.setCursor(35, 80);
  tft.print("KALIBRASYON");
  tft.setTextColor(ILI9341_WHITE);
  tft.setTextSize(2);
  tft.setCursor(30, 125);
  tft.print("Parmaginizi sabit tutun");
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
}

void kalibrasyonaBasla(unsigned long simdi) {
  durum = KALIBRASYON;
  startTime = simdi;
  parmakAlgilamaMs = 0;
  kalibrasyonEkraniniCiz();
}

// =========================================================================
// DURUMLAR: hiçbiri döngüyü bloklamaz; ölçüm her döngüde loop() içinde gönderilir
// =========================================================================
void beklemeDurumu(unsigned long simdi, bool butonaBasildi) {
  bool baslatTetiklendi = butonaBasildi;

  if (anlikIR > 45000) {
    if (parmakAlgilamaMs == 0) parmakAlgilamaMs = simdi;
    if (simdi - sonEkranMs >= EKRAN_ARALIGI_MS) {
      sonEkranMs = simdi;
      int kalanYuzde = constrain(map(simdi - parmakAlgilamaMs, 0, 1000, 0, 100), 0, 100);
      tft.setTextColor(ILI9341_YELLOW, ILI9341_BLACK);
      tft.setTextSize(2);
      tft.setCursor(55, 210);
      tft.printf("Algilaniyor: %%%d   ", kalanYuzde);
    }
    if (simdi - parmakAlgilamaMs >= 1000) baslatTetiklendi = true;
  } else if (parmakAlgilamaMs != 0) {
    parmakAlgilamaMs = 0;
    tft.fillRect(40, 205, 240, 25, ILI9341_BLACK);
  }

  if (baslatTetiklendi) kalibrasyonaBasla(simdi);
}

void kalibrasyonDurumu(unsigned long simdi, int gsrYuzde) {
  if (simdi - startTime < 5000) {
    if (anlikIR > PARMAK_ESIGI) baseBpm = currentBpm;
    else baseBpm = 75;
    baseGsr = gsrYuzde;
    if (simdi - sonEkranMs >= EKRAN_ARALIGI_MS) {
      sonEkranMs = simdi;
      tft.setTextColor(ILI9341_CYAN, ILI9341_BLACK);
      tft.setTextSize(2);
      tft.setCursor(45, 175);
      tft.printf("BPM:%d%c  Sinyal:%d   ", currentBpm, atimGostergesi ? '*' : ' ', sinyalGenligi);
    }
  } else {
    durum = CANLI_TAKIP;
    parmakCekildiMs = 0;
    anaArayuzuCiz();
  }
}

void canliTakipDurumu(unsigned long simdi, int gsrYuzde, bool butonaBasildi) {
  if (butonaBasildi) {
    kalibrasyonaBasla(simdi);
    return;
  }

  // Canlı PPG dalga çizimi (parmak yoksa düz çizgi)
  if (simdi - sonDalgaMs >= DALGA_ARALIGI_MS) {
    sonDalgaMs = simdi;
    tft.drawLine(xPos + 1, 0, xPos + 1, 104, ILI9341_BLACK);
    tft.drawLine(xPos + 2, 0, xPos + 2, 104, ILI9341_BLACK);
    tft.drawLine(xPos + 3, 0, xPos + 3, 104, ILI9341_BLACK);

    int canliY = 52;
    if (anlikIR > PARMAK_ESIGI && sinyalGenligi > 0) {
      float olcek = 35.0f / max(20, sinyalGenligi);
      canliY = constrain(52 - (int)(acSinyal * olcek), 10, 95);
    }
    if (xPos == 0) tft.drawPixel(xPos, canliY, ILI9341_GREEN);
    else tft.drawLine(xPos - 1, prevDalgaY, xPos, canliY, ILI9341_GREEN);
    prevDalgaY = canliY;
    xPos += 2;
    if (xPos >= 319) xPos = 0;
  }

  if (anlikIR < PARMAK_ESIGI) {
    if (parmakCekildiMs == 0) {
      parmakCekildiMs = simdi;
      tft.setTextColor(ILI9341_RED, ILI9341_BLACK);
      tft.setTextSize(2);
      tft.setCursor(45, 40);
      tft.print("PARMAK TAKILI DEGIL");
    }
    if (simdi - parmakCekildiMs > 4000) {
      // Yalnızca ekran bekleme moduna döner; ölçüm gönderimi sürer
      durum = BEKLIYOR;
      baslatEkraniniCiz();
      return;
    }
  } else if (parmakCekildiMs != 0) {
    parmakCekildiMs = 0;
    tft.fillRect(45, 40, 235, 20, ILI9341_BLACK);
  }

  if (simdi - sonEkranMs < EKRAN_ARALIGI_MS) return;
  sonEkranMs = simdi;

  // Karttaki anlık gösterge. v6'nın eşikleri puana çevrilir: nabız normalin %10 üstü ya da
  // GSR +10 → 50 puan (YUKSEK), nabız %20 üstü ya da GSR +25 → 100 puan (YALAN).
  // Asıl analiz bilgisayarda, soru soru yapılır.
  float bpmPuan = (currentBpm / (float)max(baseBpm, 1) - 1.0f) / 0.20f * 100.0f;
  int gsrFark = gsrYuzde - baseGsr;
  float gsrPuan = gsrFark <= 10 ? gsrFark * 5.0f : 50.0f + (gsrFark - 10) * 50.0f / 15.0f;
  float kartPuan = constrain(max(bpmPuan, gsrPuan), 0.0f, 100.0f);

  // Görüntü varsa %20 ağırlıkla katılır; eşikler de aynı oranda (100 → 80, 50 → 40) ölçeklenir,
  // böylece görüntü sakinken GSR/nabız tek başına yine YALAN'a ulaşabilir.
  bool gv = goruntuVar();
  float puan = gv ? 0.8f * kartPuan + 0.2f * goruntuSkor : kartPuan;
  float yalanEsigi = gv ? 80.0f : 100.0f;
  float yuksekEsigi = gv ? 40.0f : 50.0f;

  uint16_t stresColor = ILI9341_GREEN;
  const char *durumText = "NORMAL   ";
  int stresBarLength = constrain((int)(puan / yalanEsigi * 296), 0, 296);

  if (puan >= yalanEsigi) {
    stresColor = ILI9341_RED;
    durumText = "YALAN !!!";
    stresBarLength = 296;
  } else if (puan >= yuksekEsigi) {
    stresColor = ILI9341_YELLOW;
    durumText = "YUKSEK   ";
  }

  tft.setTextSize(2);
  tft.setTextColor(stresColor, ILI9341_BLACK);
  tft.setCursor(95, 165);
  tft.print(durumText);

  // Görüntü skoru (bilgisayardan): "GOZ:35" ya da "GOZ:--"
  tft.setTextColor(ILI9341_MAGENTA, ILI9341_BLACK);
  tft.setCursor(215, 165);
  if (gv) tft.printf("GOZ:%-3d", goruntuSkor);
  else tft.print("GOZ:-- ");

  // Oturum sonucu (bilgisayarın birleşik tepki skoru); dalga alanına her seferinde yeniden yazılır
  if (sonucSkor >= 0) {
    tft.setTextColor(sonucSkor >= 60 ? ILI9341_RED : ILI9341_WHITE, ILI9341_BLACK);
    tft.setCursor(190, 4);
    tft.printf("SONUC %3d", sonucSkor);
  }

  int bpmBarLength = constrain(map(currentBpm, 55, 135, 0, 296), 0, 296);
  tft.fillRect(12, 137, bpmBarLength, 16, ILI9341_CYAN);
  tft.fillRect(12 + bpmBarLength, 137, 296 - bpmBarLength, 16, ILI9341_BLACK);
  tft.fillRect(12, 187, stresBarLength, 16, stresColor);
  tft.fillRect(12 + stresBarLength, 187, 296 - stresBarLength, 16, ILI9341_BLACK);

  tft.setTextColor(ILI9341_WHITE, ILI9341_BLACK);
  tft.setCursor(10, 215);
  tft.printf("BPM:%d%c(%d) GSR:%%%d AC:%d   ", currentBpm, atimGostergesi ? '*' : ' ', baseBpm, gsrYuzde, sinyalGenligi);
}

// =========================================================================
void setup() {
  Serial.begin(115200);
  pinMode(BOOT_BTN, INPUT_PULLUP);
  analogReadResolution(12);
  analogSetPinAttenuation(GSR_PIN, ADC_11db);  // 0-3.3 V aralığı

  tft.begin();
  tft.setRotation(1);

  bilgiGonder();
  hataGonder("MPU_YOK");  // Devrede solunum (MPU6050) sensörü yok

  Wire.begin(21, 22);
  maxVar = particleSensor.begin(Wire, I2C_SPEED_FAST);
  if (maxVar) {
    // Saniyede 50 net örnek (SampleAverage=2, SampleRate=100)
    particleSensor.setup(50, 2, 2, 100, 411, 4096);
    baslatEkraniniCiz();
  } else {
    hataGonder("MAX_YOK");
    tft.fillScreen(ILI9341_BLACK);
    tft.setTextColor(ILI9341_RED);
    tft.setTextSize(2);
    tft.setCursor(10, 100);
    tft.print("MAX30102 Baglanti Hatasi!");
    tft.setCursor(10, 130);
    tft.print("GSR olcumu suruyor");
  }
  sonGonderilenAtimMs = millis();
}

void loop() {
  unsigned long simdi = millis();

  nabizFiltresiniGuncelle();  // Gerçek atımları (B) yakaladığı an gönderir
  komutlariOku();             // Bilgisayardan G (görüntü) ve R (sonuç)

  int gsrHam = analogRead(GSR_PIN);
  int gsrYuzde = constrain(map(gsrHam, 4095, 1000, 0, 100), 0, 100);  // Yalnızca karttaki gösterge için
  olcumGonder(gsrMvOku());   // Her durumda, saniyede 50 kez
  nabizYokKontrol();

  // BOOT düğmesi: basıldığı an bir kez algılanır (basılı tutmak tekrar tetiklemez)
  bool buton = digitalRead(BOOT_BTN);
  bool butonaBasildi = (oncekiButon == HIGH && buton == LOW);
  oncekiButon = buton;

  if (maxVar) {
    switch (durum) {
      case BEKLIYOR:    beklemeDurumu(simdi, butonaBasildi); break;
      case KALIBRASYON: kalibrasyonDurumu(simdi, gsrYuzde); break;
      case CANLI_TAKIP: canliTakipDurumu(simdi, gsrYuzde, butonaBasildi); break;
    }
  }

  donguyuBekle(simdi);
}
