# ESP32 kodu

1. katman. Terleme (GSR) ve nabız sensörlerini okur, USB'den satır satır bilgisayara gönderir ve kendi ekranında canlı gösterir. Karar vermez. Genel belge: [ana README](../README.md), [satır biçimi 4. bölümde](../README.md#4-esp32-satırları-protokol-v1).

- `kart_kodu/kart_kodu.ino`: karta yüklenen kod (v8.3). Değişiklik geçmişi ve pin bağlantıları dosyanın başındadır.

Yüklemeden önce sistemi kapatın; seri portu aynı anda tek program açabilir. Arduino IDE ile ya da proje kökünden:

```
arduino-cli compile --fqbn esp32:esp32:esp32 esp32/kart_kodu
arduino-cli upload -p /dev/cu.usbserial-0001 --fqbn esp32:esp32:esp32 esp32/kart_kodu
```

GSR filtresi, 50 Hz ölçüm hızı, atım eşikleri ve satır biçimi tahmini etkiler. Bunlar değişirse eski ve yeni testler karşılaştırılamaz.
