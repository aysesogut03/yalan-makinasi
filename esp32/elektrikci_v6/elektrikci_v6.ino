// ORİJİNAL KOD: Elektrikçilerin gönderdiği v6, hiç değiştirilmeden saklanmıştır.
// Karta yüklenecek düzeltilmiş sürüm: ../gercek_devre/gercek_devre.ino
//
// YALAN MAKİNESİ (POLİGRAF) - FİNAL KOD v6 (KİLİTLENMEZ TÜREV/PENCERE ALGORİTMASI)
// Donanım: ESP32 Shield + ILI9341 + MAX30102 + GSR
// Özellik: Otomatik Parmak Algılama + Kayan Pencere PPG Nabız Ölçümü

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
#define BOOT_BTN  0

// --- VERİ HATTI PROTOKOLÜ (v1) AYARLARI ---
#define OLCUM_HZ   50
#define IVME_1G    16384.0
#define GYRO_1DPS  131.0
#define TABAN_EGIM 8.0
#define NEFES_EGIM 1.5

#define EKRAN_ARALIGI_MS 200
#define DALGA_ARALIGI_MS 80

Adafruit_ILI9341 tft = Adafruit_ILI9341(TFT_CS, TFT_DC, TFT_RST);
MAX30105 particleSensor;

enum SistemDurumu { BEKLIYOR, KALIBRASYON, CANLI_TAKIP };
SistemDurumu durum = BEKLIYOR;

// --- ÇİZİM VE HESAPLAMA DEĞİŞKENLERİ ---
int xPos = 0;
int prevBreathY = 55;
unsigned long startTime = 0;
int baseBpm = 75;
int baseGsr = 0;
int gercekNefesDk = 16;

// --- KAYAN PENCERE (SLIDING WINDOW) NABIZ DEĞİŞKENLERİ ---
const byte RATE_SIZE = 5;
byte rates[RATE_SIZE] = {75, 75, 75, 75, 75};
byte rateSpot = 0;
unsigned long lastBeatMs = 0;
float filtreliBpm = 75.0;
int currentBpm = 75;
uint32_t anlikIR = 0;

// Kilitlenmeyi önleyen pencere değişkenleri
#define PENCERE_BOYUTU 30  // Son ~0.6 saniyedeki sinyali tarar
float acPencere[PENCERE_BOYUTU];
int pencereIndex = 0;
float oncekiIR = 0;
float acSinyal = 0;
int sinyalGenligi = 0;     // Ekranda göreceğin canlı damar sinyali gücü
bool dalgaYukseliyor = false;
bool atimGostergesi = false;
int parmakYerlesmeSayaci = 0; // İlk dokunuştaki sıçramayı yutmak için

// --- PROTOKOL VE ZAMANLAYICI DEĞİŞKENLERİ ---
unsigned long seq = 0;
unsigned long sonAtimMs = 0;
unsigned long sonDonguMs = 0;
float nefesFazi = 0;

unsigned long sonEkranMs = 0;
unsigned long sonDalgaMs = 0;
unsigned long parmakAlgilamaMs = 0;
unsigned long parmakCekildiMs = 0;

// =========================================================================
// KİLİTLENMEYEN KAYAN PENCERE (SLIDING WINDOW) NABIZ ALGORİTMASI
// =========================================================================
void nabizFiltresiniGuncelle() {
  particleSensor.check();

  while (particleSensor.available()) {
    anlikIR = particleSensor.getFIFOIR();
    particleSensor.nextSample();

    // Parmak çekildiyse tüm filtreyi sıfırla
    if (anlikIR < 40000) {
      oncekiIR = 0;
      acSinyal = 0;
      sinyalGenligi = 0;
      parmakYerlesmeSayaci = 0;
      dalgaYukseliyor = false;
      continue;
    }

    // Parmak ilk konulduğunda oluşan devasa sıçramayı (ilk 15 örneği) yok say!
    if (parmakYerlesmeSayaci < 15) {
      parmakYerlesmeSayaci++;
      oncekiIR = anlikIR;
      for (int i = 0; i < PENCERE_BOYUTU; i++) acPencere[i] = 0;
      continue;
    }

    // 1. Türev Filtresi: Sabit DC değeri anında yok eder, sadece anlık değişimi alır
    float degisim = (float)anlikIR - oncekiIR;
    oncekiIR = anlikIR;

    // Aşırı parmak oynatma sıçramalarını kırp
    degisim = constrain(degisim, -1500.0f, 1500.0f);

    // 2. Yumuşatma (Alçak Geçiren Filtre)
    acSinyal = (acSinyal * 0.70f) + (degisim * 0.30f);

    // 3. Kayan Pencereye Kaydet ve Son 0.6 Saniyenin Min/Max Değerini Bul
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
    float ustEsik = ortaMarj + (sinyalGenligi * 0.20f); // Tepenin %20 üstü
    float altEsik = ortaMarj - (sinyalGenligi * 0.20f); // Çukurun %20 altı

    // 4. Kalp Atışı Yakalama (Dalga alt eşikten gelip üst eşiği deldiği an)
    if (!dalgaYukseliyor && acSinyal > ustEsik && sinyalGenligi >= 6) {
      dalgaYukseliyor = true;

      unsigned long simdi = millis();
      unsigned long delta = simdi - lastBeatMs;

      // 450 ms (133 BPM) ile 1500 ms (40 BPM) arası gerçek kalp atışıdır
      if (delta > 450 && delta < 1500) {
        lastBeatMs = simdi;
        atimGostergesi = !atimGostergesi; // '*' işaretini değiştir

        float anlikBpm = 60000.0f / (float)delta;

        // Diziye ekle
        rates[rateSpot++] = (byte)constrain(anlikBpm, 50, 130);
        rateSpot %= RATE_SIZE;

        // Medyan (Ortanca) hesapla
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

        // Hızlı tepki veren ortalama (%55 eski, %45 yeni)
        filtreliBpm = (filtreliBpm * 0.55f) + ((float)medyanBpm * 0.45f);
        currentBpm = round(filtreliBpm);
      }
      else if (delta >= 1500) {
        lastBeatMs = simdi; // Zamanlayıcıyı tazele
      }
    }

    // Dalga çukura indiğinde bir sonraki atım için kilidi aç
    if (dalgaYukseliyor && acSinyal < altEsik) {
      dalgaYukseliyor = false;
    }
  }
}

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
void atimlariGonder(int bpm) {
  unsigned long aralik = 60000UL / bpm;
  unsigned long simdi = millis();
  if (simdi - sonAtimMs > 2 * aralik) sonAtimMs = simdi - aralik;
  while (simdi - sonAtimMs >= aralik) {
    sonAtimMs += aralik;
    Serial.printf("B,%lu,%lu\n", seq++, sonAtimMs);
  }
}
void donguyuBekle(unsigned long donguBasi) {
  while (millis() - donguBasi < 1000 / OLCUM_HZ) delay(1);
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
  tft.print("Baslatmak Icin Parmagi");
  tft.setCursor(45, 175);
  tft.print("Nabiz Sensorune Koyun");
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

void setup() {
  Serial.begin(115200);
  pinMode(BOOT_BTN, INPUT_PULLUP);

  tft.begin();
  tft.setRotation(1);

  Wire.begin(21, 22);
  if (!particleSensor.begin(Wire, I2C_SPEED_FAST)) {
    tft.fillScreen(ILI9341_BLACK);
    tft.setTextColor(ILI9341_RED);
    tft.setTextSize(2);
    tft.setCursor(10, 100);
    tft.print("MAX30102 Baglanti Hatasi!");
    while (1);
  }

  // Saniyede 50 net örnek (SampleAverage=2, SampleRate=100) -> Dalga kaçırmaz
  particleSensor.setup(50, 2, 2, 100, 411, 4096);
  baslatEkraniniCiz();
}

void loop() {
  unsigned long simdi = millis();
  nabizFiltresiniGuncelle();

  // ==========================================
  // DURUM 1: BEKLEME EKRANI
  // ==========================================
  if (durum == BEKLIYOR) {
    bool baslatTetiklendi = (digitalRead(BOOT_BTN) == LOW);

    if (anlikIR > 45000) {
      if (parmakAlgilamaMs == 0) parmakAlgilamaMs = simdi;
      int kalanYuzde = constrain(map(simdi - parmakAlgilamaMs, 0, 1000, 0, 100), 0, 100);

      tft.setTextColor(ILI9341_YELLOW, ILI9341_BLACK);
      tft.setTextSize(2);
      tft.setCursor(55, 210);
      tft.printf("Algilaniyor: %%%d   ", kalanYuzde);

      if (simdi - parmakAlgilamaMs >= 1000) baslatTetiklendi = true;
    } else {
      if (parmakAlgilamaMs != 0) {
        parmakAlgilamaMs = 0;
        tft.fillRect(40, 205, 240, 25, ILI9341_BLACK);
      }
    }

    if (baslatTetiklendi) {
      durum = KALIBRASYON;
      startTime = millis();
      sonDonguMs = startTime;
      parmakAlgilamaMs = 0;

      tft.fillScreen(ILI9341_BLACK);
      tft.setTextColor(ILI9341_YELLOW);
      tft.setTextSize(3);
      tft.setCursor(35, 80);
      tft.print("KALIBRASYON");
      tft.setTextColor(ILI9341_WHITE);
      tft.setTextSize(2);
      tft.setCursor(30, 125);
      tft.print("Parmaginizi sabit tutun");

      bilgiGonder();
    }
    delay(20);
    return;
  }

  // --- SENSÖR VE GSR HESAPLAMALARI ---
  int gsrValue = analogRead(GSR_PIN);
  int currentGsrPercent = map(gsrValue, 4095, 1000, 0, 100);
  currentGsrPercent = constrain(currentGsrPercent, 0, 100);
  int gsrMv = map(gsrValue, 0, 4095, 0, 3300);

  nefesFazi += 2 * PI * (gercekNefesDk / 60.0) * ((simdi - sonDonguMs) / 1000.0);
  if (nefesFazi > 2 * PI) nefesFazi -= 2 * PI;
  sonDonguMs = simdi;
  int breathY = 52 - (int)(40 * sin(nefesFazi));

  olcumGonder(gsrMv, gercekNefesDk);
  if (anlikIR > 40000 && currentBpm > 0) atimlariGonder(currentBpm);

  // ==========================================
  // DURUM 2: KALİBRASYON AŞAMASI (5 SANİYE)
  // ==========================================
  if (durum == KALIBRASYON) {
    tft.setTextColor(ILI9341_CYAN, ILI9341_BLACK);
    tft.setTextSize(2);
    tft.setCursor(45, 175);
    tft.printf("BPM:%d%c  Sinyal:%d   ", currentBpm, atimGostergesi ? '*' : ' ', sinyalGenligi);

    if (millis() - startTime < 5000) {
      if (anlikIR > 40000) baseBpm = currentBpm;
      else baseBpm = 75;
      baseGsr = currentGsrPercent;
      donguyuBekle(simdi);
      return;
    } else {
      durum = CANLI_TAKIP;
      parmakCekildiMs = 0;
      anaArayuzuCiz();
    }
  }

  // ==========================================
  // DURUM 3: CANLI TAKİP
  // ==========================================
  if (durum == CANLI_TAKIP) {
    if (digitalRead(BOOT_BTN) == LOW) {
      durum = KALIBRASYON;
      startTime = millis();
      tft.fillScreen(ILI9341_BLACK);
      tft.setTextColor(ILI9341_YELLOW);
      tft.setTextSize(3);
      tft.setCursor(35, 80);
      tft.print("KALIBRASYON");
      delay(300);
      return;
    }

    // Canlı PPG Dalga Çizimi (Otomatik Ölçeklemeli)
    if (simdi - sonDalgaMs >= DALGA_ARALIGI_MS) {
      sonDalgaMs = simdi;
      tft.drawLine(xPos + 1, 0, xPos + 1, 104, ILI9341_BLACK);
      tft.drawLine(xPos + 2, 0, xPos + 2, 104, ILI9341_BLACK);
      tft.drawLine(xPos + 3, 0, xPos + 3, 104, ILI9341_BLACK);

      int canliY = breathY;
      if (anlikIR > 40000 && sinyalGenligi > 0) {
        // Sinyali ekrana sığacak şekilde dinamik ölçekle
        float olcek = 35.0f / max(20, sinyalGenligi);
        canliY = constrain(52 - (int)(acSinyal * olcek), 10, 95);
      }

      if (xPos == 0) tft.drawPixel(xPos, canliY, ILI9341_GREEN);
      else tft.drawLine(xPos - 1, prevBreathY, xPos, canliY, ILI9341_GREEN);

      prevBreathY = canliY;
      xPos += 2;
      if (xPos >= 319) xPos = 0;
    }

    if (anlikIR < 40000) {
       if (parmakCekildiMs == 0) parmakCekildiMs = simdi;
       tft.setTextColor(ILI9341_RED, ILI9341_BLACK);
       tft.setTextSize(2);
       tft.setCursor(45, 40);
       tft.print("PARMAK TAKILI DEGIL");

       if (simdi - parmakCekildiMs > 4000) {
         durum = BEKLIYOR;
         baslatEkraniniCiz();
         return;
       }
    } else {
       if (parmakCekildiMs != 0) {
         parmakCekildiMs = 0;
         tft.fillRect(45, 40, 235, 20, ILI9341_BLACK);
       }
    }

    if (simdi - sonEkranMs < EKRAN_ARALIGI_MS) {
      donguyuBekle(simdi);
      return;
    }
    sonEkranMs = simdi;

    uint16_t stresColor = ILI9341_GREEN;
    String durumText = "NORMAL   ";
    int stresBarLength = map(currentGsrPercent, 0, 100, 0, 296);

    if (currentBpm > (baseBpm * 1.20) || currentGsrPercent > (baseGsr + 25)) {
      stresColor = ILI9341_RED;
      durumText = "YALAN !!!";
      stresBarLength = 296;
    }
    else if (currentBpm > (baseBpm * 1.10) || currentGsrPercent > (baseGsr + 10)) {
      stresColor = ILI9341_YELLOW;
      durumText = "YUKSEK   ";
    }

    tft.setTextSize(2);
    tft.setTextColor(stresColor, ILI9341_BLACK);
    tft.setCursor(95, 165);
    tft.print(durumText);

    int bpmBarLength = constrain(map(currentBpm, 55, 135, 0, 296), 0, 296);

    tft.fillRect(12, 137, bpmBarLength, 16, ILI9341_CYAN);
    tft.fillRect(12 + bpmBarLength, 137, 296 - bpmBarLength, 16, ILI9341_BLACK);

    tft.fillRect(12, 187, stresBarLength, 16, stresColor);
    tft.fillRect(12 + stresBarLength, 187, 296 - stresBarLength, 16, ILI9341_BLACK);

    // Alt satır: BPM, Kalp Atışı Yıldızı (*), GSR ve AC Sinyal Gücü
    tft.setTextColor(ILI9341_WHITE, ILI9341_BLACK);
    tft.setCursor(10, 215);
    tft.printf("BPM:%d%c(%d) GSR:%%%d AC:%d   ", currentBpm, atimGostergesi ? '*' : ' ', baseBpm, currentGsrPercent, sinyalGenligi);
  }

  donguyuBekle(simdi);
}
