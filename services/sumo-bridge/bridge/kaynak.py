"""
Karar kaynağı: kararların bridge'e nereden geldiği.

Neden arayüz (yayinci.py ile aynı fikir): döngü kararın nereden geldiğini bilmesin.
Canlı sistemde kararlar Kafka'daki traffic.control topic'inden gelir (kafka_io.py, KafkaKaynak).
Buradaki kaynaklar Kafka'sız denemeler ve testler içindir.

Arayüz: al(sim_t) → o ana kadar gelmiş, henüz verilmemiş kararların listesi. ASLA BEKLEMEZ (non-blocking):
simülasyon her adımda sorar, karar yoksa boş liste alır ve devam eder.
"""


class BosKaynak:
    """Karar yok: sabit zamanlı koşu ya da sadece ölçüm."""

    def al(self, sim_t):
        return []


class ZamanliKaynak:
    """Testler ve prototipler için: kararları önceden belirlenmiş sim zamanlarında verir."""

    def __init__(self, kararlar):
        self._kuyruk = sorted(kararlar, key=lambda x: x[0])  # [(sim_t, karar), ...]

    def al(self, sim_t):
        hazir = []
        while self._kuyruk and self._kuyruk[0][0] <= sim_t:
            hazir.append(self._kuyruk.pop(0)[1])
        return hazir
