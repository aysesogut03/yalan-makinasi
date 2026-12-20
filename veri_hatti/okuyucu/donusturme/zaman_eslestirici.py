# OKUYUCU: Veri hattının asıl işi. ESP32'den gelen satırları, diğer katmanların
#   anlayacağı kayıtlara çevirir ve onlara teslim eder.
#
# BU DOSYA (okuyucu/donusturme/zaman_eslestirici.py): ESP32'nin saatini bilgisayarın
#   saatine çevirir.
#
# AYRINTI: ESP32 yalnızca "açıldığımdan beri şu kadar ms geçti" der. Zaman
#   t = esp_ms / 1000 + fark ile hesaplanır. İlk satırda fark = geliş anı - ESP zamanı.
#   ESP32'nin saati bilgisayara göre yavaşça kayar (ölçülen: dakikada ~2,4 ms, 5 saatte
#   ~700 ms); bu yüzden fark çalışırken düzeltilir:
#   - Satır hiçbir zaman ölçüldüğü andan önce gelemez, yalnızca gecikebilir. Bu yüzden son
#     PENCERE_SN içindeki en küçük "geliş - ESP" farkı gerçek farka en yakın olandır; tek bir
#     geç satır en küçüğü değiştirmez, saati oynatamaz.
#   - Kullanılan fark bu hedefe ESP'nin her saniyesinde en çok AZAMI_DUZELTME kadar yaklaşır:
#     zaman sıçramaz ve geri gitmez (ardışık iki satırın arası en çok %0,1 değişir).

from collections import deque

ZAMAN_BASAMAK = 3
PENCERE_SN = 30.0          # hedef fark: son 30 sn'deki (ESP zamanıyla) en küçük fark
AZAMI_DUZELTME = 0.001     # ESP'nin her saniyesinde fark en çok 1 ms değişir (kayma ~0,04 ms/sn)


class ZamanEslestirici:
    def __init__(self) -> None:
        self.sifirla()

    def bilgisayar_zamani(self, esp_ms: int, t_gelis: float) -> float:
        esp_sn = esp_ms / 1000
        gozlem = t_gelis - esp_sn
        if self._fark is None:
            self._fark, self._son_esp = gozlem, esp_sn
        # Kayan pencerede en küçük fark (azalan sırada tutulan kuyruk)
        while self._pencere and self._pencere[-1][1] >= gozlem:
            self._pencere.pop()
        self._pencere.append((esp_sn, gozlem))
        while self._pencere[0][0] < esp_sn - PENCERE_SN:
            self._pencere.popleft()
        # Yalnızca ESP zamanı ilerlerken düzeltilir (geç ya da sırasız satır farkı oynatmaz)
        gecen = esp_sn - self._son_esp
        if gecen > 0:
            adim = AZAMI_DUZELTME * gecen
            self._fark += max(-adim, min(adim, self._pencere[0][1] - self._fark))
            self._son_esp = esp_sn
        return round(esp_sn + self._fark, ZAMAN_BASAMAK)

    def sifirla(self) -> None:
        self._fark: float | None = None
        self._son_esp = 0.0
        self._pencere: deque[tuple[float, float]] = deque()
