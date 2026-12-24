import os
import json
import time
import uuid


from confluent_kafka import Consumer, Producer, TopicPartition
from pathlib import Path
from koridor import ayarla

hazir = Path("/tmp/karar-hazir")
hazir.unlink(missing_ok=True)
akis = ayarla(os.environ)

bootstrap = os.environ["KAFKA_BOOTSTRAP"]
topic_metrics = os.environ["TOPIC_METRICS"]
topic_control = os.environ["TOPIC_CONTROL"]

# Kafka'dan veri okumak icin
consumer = Consumer({
    "bootstrap.servers": bootstrap,
    "group.id": f"decision-live-{uuid.uuid4().hex}",
    "auto.offset.reset": "latest",
    "enable.auto.commit": False
})

# Kafka'ya karar gondermek icin
producer = Producer({
    "bootstrap.servers": bootstrap,
    "enable.idempotence": True
})

# Yalnizca yeni mesajlari okumaya hazirlan
metadata = consumer.list_topics(topic_metrics, timeout=30)
partitionlar = []

for p in metadata.topics[topic_metrics].partitions:
    tp = TopicPartition(topic_metrics, p)
    _, son_offset = consumer.get_watermark_offsets(tp, timeout=10)
    partitionlar.append(
        TopicPartition(topic_metrics, p, son_offset)
    )

consumer.assign(partitionlar)

hazir.write_text(akis.strateji)
print("Karar servisi canli veri okumaya hazir.", akis.strateji, flush=True)

try:
    while True:
        mesaj = consumer.poll(1.0)
        if mesaj is None:
            continue
        if mesaj.error():
            raise RuntimeError(str(mesaj.error()))
        kararlar = akis.al(json.loads(mesaj.value()))
        if not kararlar:
            continue
        hatalar = []

        def teslim(hata, mesaj):
            if hata is not None:
                hatalar.append(str(hata))

        for karar in kararlar:
            karar["karar_wall_t"] = time.time()
            producer.produce(topic_control, key=karar["tls"],
                             value=json.dumps(karar), on_delivery=teslim)
        if producer.flush(10) or hatalar:
            raise RuntimeError(f"Karar gonderilemedi: {hatalar}")
        print("Gonderilen kararlar:", kararlar, flush=True)
except KeyboardInterrupt:
    print("Karar servisi durduruldu.")
finally:
    hazir.unlink(missing_ok=True)
    consumer.close()
    producer.flush(10)
