# Gerçek Zamanlı Büyük Veri Tabanlı Adaptif Trafik Sinyal Kontrol Sistemi

SUMO → Kafka → Spark Structured Streaming → Karar Servisi → SUMO kapalı döngüsü ile
eşik tabanlı adaptif sinyal kontrolü. Sonuçlar ClickHouse'ta saklanır, Grafana'da izlenir.

## Gereksinimler
- Docker Desktop (WSL2): tüm sistem için (docker-compose henüz eklenmedi, bkz. Durum)
- Yerel geliştirme için: SUMO 1.29+ (`SUMO_HOME` tanımlı, `SUMO_HOME/tools` PYTHONPATH'te), Python 3.10+, pytest

## Durum
Tamamlanan: SUMO ağı ve 3 senaryo, sumo-bridge (ölçüm + kararları güvenli anda uygulama), Kafka (docker-compose).
Sırada: Spark, karar servisi, ClickHouse/Grafana, deneyler.

## Docker ile çalıştırma
Repo kökünden (PowerShell):

    copy .env.example .env
    docker compose up --build

Şu an Kafka ayağa kalkar, topic'ler oluşturulur, sumo-bridge `.env`'deki senaryoyu koşturup
ölçümleri `traffic.raw`'a yazar. Bridge testleri (Kafka entegrasyonu dahil) konteynerde:

    docker compose run --rm sumo-bridge python -m pytest -q

Not (Git Bash kullanıyorsan): `-e SUMO_CONFIG=/sumo/...` gibi yolları Git Bash Windows yoluna çevirir.
Komuttan önce `MSYS_NO_PATHCONV=1` yaz ya da PowerShell kullan.

## Yerel çalıştırma (Docker'sız)
Testler:

    python -m pytest tests -q                                  # senaryo ve ışık programı regresyonları
    cd services/sumo-bridge && python -m pytest -q             # bridge

Bridge'i Kafka olmadan çalıştırıp akışı görmek (kayıtlar ekrana JSON satırı olarak basılır).
PowerShell, `services/sumo-bridge` klasöründen:

    $env:SUMO_CONFIG="../../sumo/scenarios/surge/surge.sumocfg"
    $env:TLS_IDS="152658372,152700529,152230533"
    $env:SIM_SPEED="0"
    python -m bridge --max-sure 5

## Senaryolar
| Senaryo | Ne oluyor | Test ettiği plan |
|---|---|---|
| `normal` | 20 dk orta yoğunluk | sistem gereksiz yere müdahale etmemeli |
| `surge` | 300-900 sn Travis'e +3600 araç/sa | `travis_yogun` |
| `yan_yogunluk` | 300-900 sn McGowen/Webster/Gray'den ek araç | `yan_yogun` |

Her senaryo aynı taban talebi (`normal/normal.rou.xml`) yükler, üstüne kendi ek akışını koyar.
Araç gelişleri Poisson (`exp()`), seed değişince trafik gerçekten değişir.

## Yol ağı
- Konum: Houston (Midtown), Travis Street — McGowen, Webster ve Gray kavşakları
- Kaynak: OpenStreetMap (`sumo/network/osm_bbox.osm.xml.gz`)
- Ağı yeniden üretmek için (SUMO kurulu olmalı):

      netconvert -c sumo/network/netconvert.netccfg

## Mimari
(docs/ altına eklenecek)

## Deneyler
(experiments/ altına eklenecek)

## Kullanılan veri ve kütüphaneler
- Harita: © OpenStreetMap katkıcıları (ODbL)
- SUMO, Apache Kafka, Apache Spark, ClickHouse, Grafana
