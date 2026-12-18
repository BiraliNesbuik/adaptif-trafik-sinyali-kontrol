import os
import json
import time
import uuid

from confluent_kafka import Consumer
from karar import KararMekanizmasi

# Karar mekanizmasini .env ayarlariyla olustur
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

consumer = Consumer({
    "bootstrap.servers": os.environ["KAFKA_BOOTSTRAP"],
    "group.id": f"decision-test-{uuid.uuid4().hex}",
    "auto.offset.reset": "earliest",
    "enable.auto.commit": False
})

consumer.subscribe([os.environ["TOPIC_METRICS"]])

test_run_id = os.environ["KARAR_TEST_RUN_ID"]
pencere_suresi = int(os.environ["WINDOW_SECONDS"])
kayma = int(os.environ["SLIDE_SECONDS"])

bekleyen = {}
sonraki_pencereler = {}

adet = 0
son_zaman = time.monotonic() + 120

try:
    while adet < 12 and time.monotonic() < son_zaman:

        mesaj = consumer.poll(1.0)

        if mesaj is None or mesaj.error():
            continue

        veri = json.loads(mesaj.value())

        # Sadece test ettigimiz simulasyonu kullan
        if veri["run_id"] != test_run_id:
            continue

        tls = veri["tls"]
        bitis = veri["bitis"]
        kol = veri["kol"]

        # Her kavsak icin siradaki pencereyi takip et
        sonraki = sonraki_pencereler.setdefault(
            tls, pencere_suresi
        )

        # Islenmis pencereleri tekrar kullanma
        if bitis < sonraki:
            continue

        anahtar = (tls, bitis)

        bekleyen.setdefault(anahtar, {})[kol] = veri

        # Ana ve yan yol verileri gelince karar uret
        while adet < 12:
            sonraki = sonraki_pencereler[tls]
            anahtar = (tls, sonraki)

            pencere = bekleyen.get(anahtar, {})

            if "ana" not in pencere or "yan" not in pencere:
                break

            ana = pencere["ana"]["ort_doluluk"]
            yan = pencere["yan"]["ort_doluluk"]

            karar = mekanizma.degerlendir(
                test_run_id, tls, sonraki, ana, yan
            )

            print(
                f"Kavsak: {tls} | "
                f"Bitis: {sonraki} | "
                f"Ana: %{ana * 100:.2f} | "
                f"Yan: %{yan * 100:.2f} | "
                f"Karar: {karar or 'Degisiklik yok'}",
                flush=True
            )

            del bekleyen[anahtar]

            sonraki_pencereler[tls] += kayma

            adet += 1

finally:
    consumer.close()

print(f"Toplam {adet} pencere degerlendirildi.")

if adet != 12:
    raise RuntimeError("Beklenen pencere sayisina ulasilamadi.")