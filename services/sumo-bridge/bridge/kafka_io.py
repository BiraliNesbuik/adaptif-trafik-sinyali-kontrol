"""
Kafka bağlantısı: yayinci.py ve kaynak.py'deki arayüzlerin Kafka uygulamaları.

  KafkaYayinci : ölçüm kayıtları → TOPIC_RAW,  kontrol kayıtları (uygulanan kararlar) → TOPIC_APPLIED
  KafkaKaynak  : TOPIC_CONTROL'den bu koşunun kararlarını okur (beklemeden)

Kafka kütüphanesi (confluent-kafka) sadece producer_kur/consumer_kur içinde import edilir:
Kafka'sız denemelerde (BRIDGE_OUTPUT=stdout) ve birim testlerinde kurulu olması gerekmez.
Sınıflar producer/consumer'ı dışarıdan alır; testler sahtesini verir.

Anahtar (key) = ışık id'si. Kafka bir topic'i partition'lara böler ve sırayı SADECE partition içinde
garanti eder. Aynı ışığın kayıtları aynı anahtarla hep aynı partition'a gider → bir ışığın kayıtları
yazıldığı sırayla okunur. Farklı ışıklar paralel partition'larda akabilir.
"""
import json
import sys
import time
from collections import Counter


class KafkaYayinci:
    def __init__(self, producer, topicler):
        self.producer = producer
        self.topicler = topicler  # {"raw": ..., "applied": ...}
        self.hatalar = 0

    def _teslim(self, hata, mesaj):
        # Producer arka planda gönderir; sonuç bu geri çağırmayla gelir (poll() çağrılınca)
        if hata is not None:
            self.hatalar += 1
            print(f"Kafka teslim hatası: {hata}", file=sys.stderr)

    def gonder(self, kayit):
        tip = kayit.get("tip")
        if tip == "serit":
            topic = self.topicler["raw"]
        elif tip == "kontrol":
            topic = self.topicler["applied"]
        else:
            raise ValueError(f"bilinmeyen kayıt tipi: {tip!r}")
        deger = json.dumps(kayit, ensure_ascii=False).encode("utf-8")
        anahtar = str(kayit.get("tls", "")).encode("utf-8")
        try:
            self.producer.produce(topic, value=deger, key=anahtar, on_delivery=self._teslim)
        except BufferError:
            # yerel gönderim kuyruğu dolu: biraz boşalmasını bekle, bir kez daha dene
            self.producer.poll(1.0)
            self.producer.produce(topic, value=deger, key=anahtar, on_delivery=self._teslim)
        self.producer.poll(0)  # bekleyen teslim geri çağırmalarını işle, BEKLEMEDEN

    def kapat(self):
        # Kuyrukta kalan mesajlar gönderilmeden çıkarsak son saniyelerin verisi kaybolur
        kalan = self.producer.flush(30)
        if kalan:
            print(f"UYARI: {kalan} mesaj Kafka'ya gönderilemedi", file=sys.stderr)


class KafkaKaynak:
    """TOPIC_CONTROL'den karar okur. Topic başından okunur (earliest) ve önceki koşuların kararları
    run_id ile ayıklanır.

    Kullanmadan önce hazirla() çağrılmalı: abone olur ve partition ataması gelene kadar BEKLER.
    Neden: sıfırdan açılmış Kafka'da ilk consumer grubunun ataması saniyeler sürer (Kafka offset'leri
    tuttuğu iç topic'i o an oluşturur). Simülasyon beklemeden başlarsa o sürede gelen kararlar
    uygulanamaz. Bu, entegrasyon testi soğuk Kafka'da koşunca ortaya çıktı.
    """

    def __init__(self, consumer, run_id):
        self.consumer = consumer
        self.run_id = run_id
        self.atlanan = Counter()
        self._tampon = []  # hazirla() sırasında gelen mesajlar
        self._atandi = False

    def hazirla(self, topic, zaman_asimi=60.0, saat=time):
        def atandi(_consumer, _partitionlar):
            self._atandi = True

        self.consumer.subscribe([topic], on_assign=atandi)
        bitis = saat.monotonic() + zaman_asimi
        while not self._atandi:
            if saat.monotonic() > bitis:
                raise RuntimeError(
                    f"{topic} için {zaman_asimi} sn içinde partition ataması gelmedi. Kafka ayakta mı, topic var mı?"
                )
            # atama consume() çağrıları sırasında tamamlanır; arada gelen mesajları kaybetmemek için sakla
            self._tampon.extend(self.consumer.consume(num_messages=100, timeout=0.2))

    def al(self, sim_t):
        kararlar = []
        mesajlar, self._tampon = self._tampon, []
        mesajlar += self.consumer.consume(num_messages=100, timeout=0)  # timeout=0: ASLA bekleme
        for m in mesajlar:
            if m.error():
                self.atlanan["kafka_hatasi"] += 1
                continue
            try:
                karar = json.loads(m.value())
            except (TypeError, ValueError):
                self.atlanan["bozuk"] += 1
                continue
            if karar.get("run_id") != self.run_id:
                self.atlanan["baska_kosu"] += 1
                continue
            kararlar.append(karar)
        return kararlar

    def kapat(self):
        self.consumer.close()


def producer_kur(cfg):
    from confluent_kafka import Producer

    return Producer(
        {
            "bootstrap.servers": cfg.kafka_bootstrap,
            "client.id": f"sumo-bridge-{cfg.run_id}",
            # mesajları 5 ms biriktirip toplu gönder: saniyede 20 küçük mesaj için ağ yükünü azaltır,
            # gecikmeye etkisi ihmal edilebilir
            "linger.ms": 5,
        }
    )


def consumer_kur(cfg):
    from confluent_kafka import Consumer

    # Abonelik burada değil KafkaKaynak.hazirla()'da: atamanın gelmesini orada bekliyoruz
    return Consumer(
        {
            "bootstrap.servers": cfg.kafka_bootstrap,
            "group.id": f"sumo-bridge-{cfg.run_id}",  # her koşu kendi grubu: diğer koşularla offset paylaşmaz
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,  # her koşu baştan okur ve run_id'ye göre ayıklar; offset saklamaya gerek yok
        }
    )
