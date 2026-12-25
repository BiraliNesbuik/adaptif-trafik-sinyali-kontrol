"""
sumo-bridge: SUMO ile sistemin geri kalanı arasındaki köprü.

  SUMO ──TraCI──> [bridge] ──traffic.raw──> Kafka ──> Spark
  SUMO <──TraCI── [bridge] <──traffic.control── Kafka <── karar servisi

Bridge karar VERMEZ; sadece ölçer ve kendisine söylenen kararı uygular.
Analiz ile kontrolün ayrı tutulması isterin şartı (ister 4).

Modüller:
  config.py   : ortam değişkenlerinden ayarlar
  topoloji.py : hangi şerit hangi ışığın hangi kolunda (ana/yan), ışık programlarından çıkarılır
  olcum.py    : bir sim anında şerit başına ölçüm kaydı
  yayinci.py  : kayıtların gideceği yerin arayüzü; ekran ve test listesi uygulamaları
  kaynak.py   : kararların geldiği yerin arayüzü; boş ve zamanlı (test) uygulamaları
  kafka_io.py : aynı iki arayüzün Kafka uygulamaları (canlı sistemde bunlar çalışır)
  kontrol.py  : gelen kararı güvenli anda SUMO'ya uygular
  dongu.py    : SUMO'yu başlatıp adım adım ilerleten ana döngü
"""
