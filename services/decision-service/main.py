import os
import json
import time
import uuid


from confluent_kafka import Consumer, Producer, TopicPartition
from karar import KararMekanizmasi

mekanizma = KararMekanizmasi(
    sabit_plan=os.environ["BASE_PROGRAM"],
    ana_plan=os.environ["MAIN_PROGRAM"],
    yan_plan=os.environ["SIDE_PROGRAM"],
    yuksek_esik=float(os.environ["HIGH_ENTER_OCC"]),
    dusuk_esik=float(os.environ["HIGH_EXIT_OCC"]),
    ardisik_pencere=int(os.environ["CONSECUTIVE_WINDOWS"]),
    min_kontrol_suresi=int(os.environ["MIN_CONTROL_INTERVAL"]),
    kayma=int(os.environ["SLIDE_SECONDS"])
)

bootstrap = os.environ["KAFKA_BOOTSTRAP"]
topic_metrics = os.environ["TOPIC_METRICS"]
topic_control = os.environ["TOPIC_CONTROL"]

pencere_suresi = int(os.environ["WINDOW_SECONDS"])
kayma = int(os.environ["SLIDE_SECONDS"])
tls_ids = set(os.environ["TLS_IDS"].split(","))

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

bekleyen = {}
sonraki_pencereler = {}

print("Karar servisi canli veri okumaya hazir.", flush=True)

try:
    while True:

        mesaj = consumer.poll(1.0)

        if mesaj is None or mesaj.error():
            continue

        veri = json.loads(mesaj.value())

        run_id = veri["run_id"]
        tls = veri["tls"]
        bitis = int(veri["bitis"])
        kol = veri["kol"]

        if tls not in tls_ids or kol not in ("ana", "yan"):
            continue

        grup_id = (run_id, tls)

        sonraki_pencereler.setdefault(grup_id, pencere_suresi)

        if bitis < sonraki_pencereler[grup_id]:
            continue

        grup = bekleyen.setdefault(grup_id, {})
        grup.setdefault(bitis, {})[kol] = veri

        while True:

            sonraki = sonraki_pencereler[grup_id]
            pencere = grup.get(sonraki, {})

            if "ana" not in pencere or "yan" not in pencere:

                # Eksik pencerenin tum akisi durdurmasini engelle
                if grup and max(grup) >= sonraki + 6 * kayma:
                    print(f"Eksik pencere atlandi: {tls}, {sonraki}")
                    grup.pop(sonraki, None)
                    sonraki_pencereler[grup_id] += kayma
                    continue

                break

            ana = pencere["ana"]["ort_doluluk"]
            yan = pencere["yan"]["ort_doluluk"]

            hedef = mekanizma.degerlendir(
                run_id, tls, sonraki, ana, yan
            )

            print(
                f"Kavsak: {tls} | "
                f"Zaman: {sonraki} | "
                f"Ana: %{ana * 100:.2f} | "
                f"Yan: %{yan * 100:.2f} | "
                f"Karar: {hedef or 'Degisiklik yok'}",
                flush=True
            )

            if hedef is not None:

                karar = {
                    "karar_id": f"{run_id}:{tls}:{sonraki}:{hedef}",
                    "run_id": run_id,
                    "tls": tls,
                    "program": hedef,
                    "pencere_bitis": sonraki,
                    "kaynak_wall_t": max(
                        pencere["ana"]["son_olcum_wall_t"],
                        pencere["yan"]["son_olcum_wall_t"]
                    ),
                    "karar_wall_t": time.time()
                }

                hatalar = []

                def teslim(hata, mesaj):
                    if hata is not None:
                        hatalar.append(str(hata))

                producer.produce(
                    topic_control,
                    key=tls,
                    value=json.dumps(karar),
                    on_delivery=teslim
                )

                if producer.flush(10) or hatalar:
                    raise RuntimeError(f"Karar gonderilemedi: {hatalar}")

                print(f"KARAR GONDERILDI: {karar}", flush=True)

            del grup[sonraki]
            sonraki_pencereler[grup_id] += kayma

except KeyboardInterrupt:
    print("Karar servisi durduruldu.")

finally:
    consumer.close()
    producer.flush(10)