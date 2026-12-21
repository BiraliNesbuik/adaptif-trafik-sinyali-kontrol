"""
Ana döngü: SUMO'yu başlatır, her sim saniyesinde ölçer ve yayıncıya verir.

  her adım:  simulationStep() → olc() → yayınla
             → kaynak.al(): yeni kararlar → Kontrolcu: güvenli anda setProgram → kontrol kaydını yayınla
             → (SIM_SPEED'e göre) bekle
  Ölçüm ve kontrol kayıtları aynı yayıncıdan çıkar, "tip" alanıyla ayrılır ("serit" / "kontrol").

Ne zaman durur:
  sumocfg'deki <end> (bizde 1200) yeni araç GELİŞİNİN bittiği andır; o anda yolda hâlâ araç vardır.
  Orada kesersek en çok gecikenler hiç bitiremez ve sonuçlardan düşer. Tıkalı olan sabit plan olduğu için
  bu, karşılaştırmayı sabit plan lehine çarpıtır (surge, seed 1: 1200'de kesince ort. bekleme 27.5 sn,
  ağ boşalana kadar koşunca 41.6 sn). Bu yüzden <end>'den sonra ağ boşalana kadar devam ederiz.
  Sonsuza kadar sürmesin diye üst sınır: DRAIN_LIMIT_SECONDS. Aşılırsa özette kaç aracın bitiremediği yazar.
  <end> hiç yazılmamışsa (SUMO -1 döndürür) doğrudan ağ boşalana kadar koşarız.

Hız ayarı (SIM_SPEED): Spark mikro-batch'leri birkaç saniye sürer. Simülasyon sınırsız hızda koşarsa
karar geldiğinde trafik çoktan değişmiş olur. Bu yüzden simülasyonu gerçek zamana (veya katına) bağlıyoruz.
Bekleme, döngünün BAŞINA göre hesaplanır, her adıma ayrı ayrı değil. Böylece adımlardaki küçük gecikmeler
birikip kaymaz (drift olmaz): 100. adım her zaman başlangıçtan 100/SIM_SPEED sn sonra biter.
"""
import os
import sys
import time

import traci

from .kaynak import BosKaynak
from .kontrol import Kontrolcu
from .olcum import olc
from .topoloji import kollari_cikar


def sumo_baslat(cfg, etiket="bridge"):

    komut = [
        cfg.sumo_binary,
        "-c", cfg.sumo_config,
        "--seed", str(cfg.seed),
        "--no-step-log",
        "--no-warnings"
    ]

    sonuc_klasoru = os.getenv("RESULTS_DIR")

    if sonuc_klasoru:
        os.makedirs(sonuc_klasoru, exist_ok=True)

        dosya_adi = (
            f"{cfg.senaryo}_{cfg.control_mode}_"
            f"{cfg.seed}_{cfg.run_id}.tripinfo.xml"
        )

        dosya_yolu = os.path.join(sonuc_klasoru, dosya_adi)

        komut.extend([
            "--tripinfo-output", dosya_yolu,
            "--tripinfo-output.write-unfinished", "true"
        ])

    traci.start(komut, label=etiket)

    return traci.getConnection(etiket)


def _son_zaman(conn, cfg, max_sure):
    """Döngünün kesin olarak duracağı sim zamanı (None = sınır yok, sadece ağ boşalınca)."""
    gelis_sonu = conn.simulation.getEndTime()  # <end> yoksa -1
    son = gelis_sonu + cfg.drain_limit if gelis_sonu > 0 else None
    if max_sure is not None:
        son = max_sure if son is None else min(son, max_sure)
    return gelis_sonu, son


def calistir(cfg, yayinci, kaynak=None, max_sure=None, saat=time):
    kaynak = kaynak or BosKaynak()
    etiket = f"bridge-{cfg.run_id}"
    conn = sumo_baslat(cfg, etiket)
    adim = 0
    try:
        kavsaklar = kollari_cikar(
            conn, cfg.tls_ids, cfg.base_program, cfg.main_program, side_program=cfg.side_program
        )
        for kav in kavsaklar.values():
            if kav.karisik:
                print(f"UYARI {kav.tls}: iki kola birden ait şeritler: {sorted(kav.karisik)}", file=sys.stderr)
        meta = {"run_id": cfg.run_id, "senaryo": cfg.senaryo, "seed": cfg.seed, "mod": cfg.control_mode}
        kontrolcu = Kontrolcu(
            conn, cfg.tls_ids, (cfg.base_program, cfg.main_program, cfg.side_program), cfg.control_mode, meta
        )
        gelis_sonu, son = _son_zaman(conn, cfg, max_sure)
        baslangic = saat.monotonic()

        while True:
            t = conn.simulation.getTime()
            if son is not None and t >= son:
                break
            # geliş süresi bittiyse (ya da hiç tanımlı değilse) yolda/bekleyen araç kalmayınca dur
            if (gelis_sonu <= 0 or t >= gelis_sonu) and conn.simulation.getMinExpectedNumber() == 0:
                break
            conn.simulationStep()
            adim += 1
            sim_t = conn.simulation.getTime()
            wall_t = saat.time()
            for kayit in olc(conn, kavsaklar, sim_t, wall_t, meta):
                yayinci.gonder(kayit)
            for karar in kaynak.al(sim_t):
                kontrolcu.karar_al(karar)
            for kayit in kontrolcu.adim(sim_t, wall_t):
                yayinci.gonder(kayit)

            if cfg.sim_speed > 0:
                hedef = baslangic + adim / cfg.sim_speed
                kalan = hedef - saat.monotonic()
                if kalan > 0:
                    saat.sleep(kalan)

        kalan_arac = conn.simulation.getMinExpectedNumber()
        if kalan_arac and max_sure is None:
            print(f"UYARI: boşalma sınırına ({cfg.drain_limit} sn) ulaşıldı, {kalan_arac} araç bitiremedi", file=sys.stderr)
    finally:
        conn.close()
        yayinci.kapat()
    return {"adim": adim, "run_id": cfg.run_id, "kalan_arac": kalan_arac}
