"""
Gerçek Kafka ile uçtan uca: bridge → traffic.raw, traffic.control → bridge → SUMO → traffic.applied.

Sadece KAFKA_TEST_BOOTSTRAP tanımlıysa koşar (Kafka ayakta olmalı). docker-compose ile:
    docker compose run --rm sumo-bridge python -m pytest -q
"""
import json
import os
import time
import uuid

import pytest

from bridge.__main__ import baglantilari_kur
from bridge.config import Config
from bridge.dongu import calistir
from bridge.kafka_io import producer_kur
from conftest import NORMAL, TLS_IDS

BOOTSTRAP = os.environ.get("KAFKA_TEST_BOOTSTRAP")
pytestmark = pytest.mark.skipif(not BOOTSTRAP, reason="KAFKA_TEST_BOOTSTRAP yok: Kafka entegrasyon testi atlandı")


def _oku(topic, run_id, beklenen, sure=30):
    """topic'i baştan okuyup bu koşunun mesajlarını toplar (beklenen sayıya ulaşınca ya da süre dolunca durur)."""
    from confluent_kafka import Consumer

    c = Consumer({"bootstrap.servers": BOOTSTRAP, "group.id": f"test-{uuid.uuid4().hex}", "auto.offset.reset": "earliest"})
    c.subscribe([topic])
    toplanan, bitis = [], time.monotonic() + sure
    try:
        while len(toplanan) < beklenen and time.monotonic() < bitis:
            for m in c.consume(num_messages=500, timeout=1.0):
                if m.error():
                    continue
                k = json.loads(m.value())
                if k.get("run_id") == run_id:
                    toplanan.append(k)
    finally:
        c.close()
    return toplanan


def test_olcumler_kafkaya_kararlar_kafkadan():
    run_id = f"test-{uuid.uuid4().hex[:8]}"
    cfg = Config.from_env(
        {
            "SUMO_CONFIG": str(NORMAL),
            "TLS_IDS": ",".join(TLS_IDS),
            "SIM_SPEED": "0",
            "RUN_ID": run_id,
            "BRIDGE_OUTPUT": "kafka",
            "KAFKA_BOOTSTRAP": BOOTSTRAP,
        }
    )
    # Karar servisi yerine: koşu başlamadan önce traffic.control'e bu koşu için bir karar yaz.
    # Kaynak topic'i baştan okuduğu için kararı ilk adımlarda görmeli.
    p = producer_kur(cfg)
    kaynak_t = time.time()
    karar = {"tip": "karar", "run_id": run_id, "tls": TLS_IDS[0], "program": "travis_yogun",
             "karar_id": "entegrasyon", "kaynak_wall_t": kaynak_t, "karar_wall_t": kaynak_t}
    p.produce(cfg.topic_control, json.dumps(karar).encode(), key=TLS_IDS[0].encode())
    # Başka bir koşunun kararı: bu koşu tarafından UYGULANMAMALI
    p.produce(cfg.topic_control, json.dumps({**karar, "run_id": "baska", "tls": TLS_IDS[1]}).encode())
    p.flush(10)

    # python -m bridge'in kullandığı kurulumun aynısı (hazirla() dahil)
    yayinci, kaynak = baglantilari_kur(cfg)
    try:
        calistir(cfg, yayinci, kaynak=kaynak, max_sure=120)
    finally:
        kaynak.kapat()

    ham = _oku(cfg.topic_raw, run_id, beklenen=120 * 20)
    assert len(ham) == 120 * 20  # 120 sn × 20 şerit, kayıp yok

    uygulanan = _oku(cfg.topic_applied, run_id, beklenen=1)
    assert [(k["tls"], k["program"], k["durum"]) for k in uygulanan] == [(TLS_IDS[0], "travis_yogun", "uygulandi")]
    assert uygulanan[0]["gecikme_sn"] > 0
    assert kaynak.atlanan["baska_kosu"] >= 1
