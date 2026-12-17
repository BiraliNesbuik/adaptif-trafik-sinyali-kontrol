"""
Ölçüm: bir sim anında, eşlenen her şerit için tek kayıt üretir.

Neden şerit bazında, kol bazında değil: ister bridge'den ham "araç ve kavşak verisi" bekliyor.
Şeritleri kola ve zamanı pencereye toplamak Spark'ın işi. Bridge özetlerse Spark'a iş kalmaz.

Alanlar (hepsi SUMO'nun "son adım" değerleri):
  arac    : şeritteki araç sayısı
  duran   : hızı 0.1 m/s altındaki araç sayısı (SUMO'nun kuyruk tanımı)
  doluluk : şerit uzunluğunun araçlarla dolu oranı, 0-1 (karar metriği)
  hiz     : ortalama hız m/s; şerit BOŞSA None (aşağıya bakın)
  bekleme : şeritteki araçların bekleme süreleri toplamı (sn)
  sim_t   : SUMO saati → Spark pencereleri bununla (trafik hakkındaki her şey sim zamanıyla)
  wall_t  : gerçek saat (epoch sn) → uçtan uca gecikme bununla (sistem hakkındaki her şey gerçek saatle)
"""


def olc(conn, kavsaklar, sim_t, wall_t, meta):
    kayitlar = []
    lane = conn.lane
    for tls, kav in kavsaklar.items():
        for serit, kol in kav.seritler.items():
            arac = lane.getLastStepVehicleNumber(serit)
            kayitlar.append(
                {
                    "tip": "serit",
                    "sim_t": float(sim_t),
                    "wall_t": float(wall_t),
                    "tls": tls,
                    "kol": kol,
                    "serit": serit,
                    "arac": arac,
                    "duran": lane.getLastStepHaltingNumber(serit),
                    "doluluk": round(lane.getLastStepOccupancy(serit), 4),
                    # SUMO boş şeritte ortalama hız olarak HIZ SINIRINI döndürür (bizim ağda 100 km/h).
                    # Bunu yollarsak Spark'ın ortalama hızı şişer; boş şeritte hız "yok" demek doğru olan.
                    "hiz": round(lane.getLastStepMeanSpeed(serit), 3) if arac > 0 else None,
                    "bekleme": round(lane.getWaitingTime(serit), 2),
                    **meta,
                }
            )
    return kayitlar
