"""ClickHouse'un Kafka ayarları tek yerden, .env'den gelmeli.

schema.sql'e sabit adres/topic yazılırsa: .env'de ad değişince diğer servisler yeni topic'e geçer,
ClickHouse eskisini dinler ve hata vermeden Grafana boş kalır. Bu testler o duruma geri dönüşü yakalar.
"""

import re
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
SEMA = (KOK / "clickhouse" / "schema.sql").read_text(encoding="utf-8")
COMPOSE = (KOK / "docker-compose.yml").read_text(encoding="utf-8")
ORNEK_ENV = dict(re.findall(r"^([A-Z_]+)=(.*)$", (KOK / ".env.example").read_text(encoding="utf-8"), re.M))
YER_TUTUCULAR = set(re.findall(r"@([A-Z_]+)@", SEMA)) - {"AD"}  # @AD@ yalnız açıklama satırında geçer


def test_semada_sabit_kafka_ayari_yok():
    ayarlar = re.findall(r"(kafka_broker_list|kafka_topic_list)\s*=\s*'([^']*)'", SEMA)
    assert len(ayarlar) == 4  # iki dinleyici (kafka_metrics, kafka_applied) x (adres, topic)
    for ad, deger in ayarlar:
        assert re.fullmatch(r"@[A-Z_]+@", deger), f"{ad} sabit yazılmış: {deger}"


def test_yer_tutucular_dolduruluyor():
    assert YER_TUTUCULAR == {"KAFKA_BOOTSTRAP", "TOPIC_METRICS", "TOPIC_APPLIED"}
    for ad in YER_TUTUCULAR:
        assert ORNEK_ENV.get(ad), f"{ad} .env.example'da yok"
        assert f"s|@{ad}@|" in COMPOSE, f"clickhouse-init {ad} değerini yerine koymuyor"
