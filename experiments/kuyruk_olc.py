"""
Senaryo kalibrasyon aracı: her ışıkta kuyruğu YÖN bazında (Travis / yan yol) ölçer.

Neden yön bazında: karar servisi "travis_yogun" ile "yan_yogun" arasında seçim yapacak.
Kavşağın toplam kuyruğu bunu söyleyemez; kuyruğun hangi kolda biriktiğini bilmek lazım.

Kullanım (repo kökünden, SUMO kurulu ve SUMO_HOME/tools PYTHONPATH'te olmalı):
    python experiments/kuyruk_olc.py sumo/scenarios/normal/normal.sumocfg 1
    python experiments/kuyruk_olc.py sumo/scenarios/surge/surge.sumocfg 1 12

Beklenti: normal senaryoda eşik neredeyse hiç aşılmaz, surge'te Travis kolunda aşılır.
"""
import os
import sys
import xml.etree.ElementTree as ET

import sumolib
import traci

# Kontrol ettiğimiz ışıklar (.env.example'daki TLS_IDS ile aynı, güneyden kuzeye)
ISIKLAR = {"152658372": "McGowen", "152700529": "Webster", "152230533": "Gray"}
ANA_YOL = "Travis Street"


def ag_dosyasi(cfg):
    # Ağ yolunu sumocfg'den okuyoruz ki betik farklı bir senaryo klasöründe de çalışsın
    net = ET.parse(cfg).getroot().find("input/net-file").get("value")
    return os.path.join(os.path.dirname(cfg), net)


def main():
    cfg, seed = sys.argv[1], sys.argv[2]
    esik = int(sys.argv[3]) if len(sys.argv) > 3 else 12
    net = sumolib.net.readNet(ag_dosyasi(cfg))

    traci.start(["sumo", "-c", cfg, "--seed", seed, "--no-step-log", "--no-warnings"])
    try:
        # Her ışığın kontrol ettiği gelen şeritleri, edge'in sokak adına göre iki kola ayır
        kollar = {}
        for t in ISIKLAR:
            kollar[t] = {"travis": [], "yan": []}
            for serit in sorted(set(traci.trafficlight.getControlledLanes(t))):
                sokak = net.getEdge(traci.lane.getEdgeID(serit)).getName()
                kollar[t]["travis" if sokak == ANA_YOL else "yan"].append(serit)

        # (ışık, kol) -> [maks kuyruk, kuyruk toplamı, eşik üstü adım sayısı]
        ist = {(t, k): [0, 0, 0] for t in ISIKLAR for k in ("travis", "yan")}
        adim = 0
        while traci.simulation.getMinExpectedNumber() > 0:
            traci.simulationStep()
            adim += 1
            for t in ISIKLAR:
                for k, seritler in kollar[t].items():
                    # "halting" = hızı 0.1 m/s altında olan araç; SUMO'nun kuyruk tanımı
                    q = sum(traci.lane.getLastStepHaltingNumber(s) for s in seritler)
                    s = ist[(t, k)]
                    s[0] = max(s[0], q)
                    s[1] += q
                    s[2] += q > esik
    finally:
        traci.close()

    print(f"{cfg}  seed={seed}  esik={esik}  adim={adim}")
    for t, ad in ISIKLAR.items():
        satir = "  ".join(
            f"{k}: maks={ist[(t, k)][0]:3d} ort={ist[(t, k)][1] / adim:5.1f} >esik={100 * ist[(t, k)][2] / adim:5.1f}%"
            for k in ("travis", "yan")
        )
        print(f"  {ad:8s} {satir}")


if __name__ == "__main__":
    main()
