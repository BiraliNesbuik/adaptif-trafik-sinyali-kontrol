"""
Ana döngü: SUMO'yu başlatır, her sim saniyesinde ölçer ve yayıncıya verir.

  her adım:  simulationStep() → olc() → yayinci.gonder() → (SIM_SPEED'e göre) bekle
  3. parçada buraya: kontrol kanalını dinle → güvenli anda setProgram

Hız ayarı (SIM_SPEED): Spark mikro-batch'leri birkaç saniye sürer. Simülasyon sınırsız hızda koşarsa
karar geldiğinde trafik çoktan değişmiş olur. Bu yüzden simülasyonu gerçek zamana (veya katına) bağlıyoruz.
Bekleme, döngünün BAŞINA göre hesaplanır, her adıma ayrı ayrı değil. Böylece adımlardaki küçük gecikmeler
birikip kaymaz (drift olmaz): 100. adım her zaman başlangıçtan 100/SIM_SPEED sn sonra biter.
"""
import time

import traci

from .olcum import olc
from .topoloji import kollari_cikar


def sumo_baslat(cfg, etiket="bridge"):
    traci.start(
        [cfg.sumo_binary, "-c", cfg.sumo_config, "--seed", str(cfg.seed), "--no-step-log", "--no-warnings"],
        label=etiket,
    )
    return traci.getConnection(etiket)


def calistir(cfg, yayinci, max_sure=None, saat=time):
    etiket = f"bridge-{cfg.run_id}"
    conn = sumo_baslat(cfg, etiket)
    adim = 0
    try:
        kavsaklar = kollari_cikar(conn, cfg.tls_ids, cfg.base_program, cfg.main_program)
        meta = {"run_id": cfg.run_id, "senaryo": cfg.senaryo, "seed": cfg.seed, "mod": cfg.control_mode}
        # sumocfg'deki bitiş zamanı; bunu aşarsak SUMO bağlantıyı kendisi kapatır ve hata alırız
        bitis = conn.simulation.getEndTime()
        if max_sure is not None:
            bitis = min(bitis, max_sure) if bitis > 0 else max_sure
        baslangic = saat.monotonic()

        while conn.simulation.getTime() < bitis:
            conn.simulationStep()
            adim += 1
            sim_t = conn.simulation.getTime()
            for kayit in olc(conn, kavsaklar, sim_t, saat.time(), meta):
                yayinci.gonder(kayit)

            if cfg.sim_speed > 0:
                hedef = baslangic + adim / cfg.sim_speed
                kalan = hedef - saat.monotonic()
                if kalan > 0:
                    saat.sleep(kalan)
    finally:
        conn.close()
        yayinci.kapat()
    return {"adim": adim, "run_id": cfg.run_id}
