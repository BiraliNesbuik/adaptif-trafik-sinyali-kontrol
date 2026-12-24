"""Spark'ın okuma yeri (checkpoint) Kafka ile aynı ömre sahip olmalı.

Checkpoint "Kafka'da kaçıncı mesajda kaldım" bilgisidir. Kafka'nın verisi kendi konteynerinde durur,
`docker compose down` ile silinir ve sayaç sıfırlanır. Checkpoint bilgisayardaki bir klasörde kalırsa
Spark artık olmayan mesajı arar, çöker ve bridge hiç başlamaz.
"""

import re
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent


def test_checkpoint_bilgisayarda_saklanmiyor():
    kod = (KOK / "services" / "spark-processor" / "main.py").read_text(encoding="utf-8")
    checkpoint = re.search(r'"checkpointLocation",\s*"([^"]+)"', kod).group(1)

    compose = (KOK / "docker-compose.yml").read_text(encoding="utf-8")
    spark = re.search(r"^  spark-processor:\n(.*?)(?=^  \S)", compose, re.M | re.S).group(1)
    baglananlar = re.findall(r"^      - \./\S*?:(/[^:\s]+)", spark, re.M)

    assert baglananlar  # kalıp compose dosyasını gerçekten okuyabiliyor
    for klasor in baglananlar:
        assert not checkpoint.startswith(klasor + "/"), f"checkpoint bilgisayara yazılıyor: {klasor}"
