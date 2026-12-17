"""
sumo-bridge: SUMO ile sistemin geri kalanı arasındaki köprü.

  SUMO ──TraCI──> [bridge] ──traffic.raw──> Kafka ──> Spark
  SUMO <──TraCI── [bridge] <──traffic.control── Kafka <── karar servisi   (3. parça)

Bridge karar VERMEZ; sadece ölçer ve kendisine söylenen kararı uygular.
Analiz ile kontrolün ayrı tutulması isterin şartı (ister 4).

Modüller:
  config.py   : ortam değişkenlerinden ayarlar
  topoloji.py : hangi şerit hangi ışığın hangi kolunda (ana/yan), ışık programlarından çıkarılır
  olcum.py    : bir sim anında şerit başına ölçüm kaydı
  yayinci.py  : kayıtların gideceği yer (şimdilik ekran / test listesi; 4. parçada Kafka)
  dongu.py    : SUMO'yu başlatıp adım adım ilerleten ana döngü
"""
