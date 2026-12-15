# Gerçek Zamanlı Büyük Veri Tabanlı Adaptif Trafik Sinyal Kontrol Sistemi

SUMO → Kafka → Spark Structured Streaming → Karar Servisi → SUMO kapalı döngüsü ile
eşik tabanlı adaptif sinyal kontrolü. Sonuçlar ClickHouse'ta saklanır, Grafana'da izlenir.

## Gereksinimler
- Docker Desktop (WSL2)

## Çalıştırma
    cp .env.example .env
    docker compose up --build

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
