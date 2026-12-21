"""Tek bir SUMO deneyi çalıştırır. Örnek: python experiments/deney_calistir.py 1"""
import argparse
import subprocess
import uuid
from itertools import product
from pathlib import Path

SENARYOLAR = ["normal", "surge", "yan_yogunluk"]
MODLAR = ["fixed", "adaptive"]
SEEDLER = [101, 102, 103]
DIZIN = Path(__file__).resolve().parent


def deney_listesi_olustur():
    deneyler = []
    for senaryo, seed, mod in product(SENARYOLAR, SEEDLER, MODLAR):
        deneyler.append({
            "run_id": uuid.uuid4().hex[:12],
            "senaryo": senaryo,
            "mod": mod,
            "seed": seed,
            "sumo_config": f"/sumo/scenarios/{senaryo}/{senaryo}.sumocfg",
        })
    return deneyler


def deney_calistir(deney, test_modu=False):
    print("Run ID:", deney["run_id"], flush=True)
    komut = [
        "docker", "compose", "run", "--rm", "--no-deps",
        "-e", "SIM_SPEED=1",
        "-e", "BRIDGE_OUTPUT=kafka",
        "-e", f"SEED={deney['seed']}",
        "-e", f"CONTROL_MODE={deney['mod']}",
        "-e", f"RUN_ID={deney['run_id']}",
        "-e", f"SUMO_CONFIG={deney['sumo_config']}",
        "sumo-bridge", "python", "-m", "bridge",
    ]
    # Tam deneyde araçların ağı boşaltması için üst sınırı bridge yönetir.
    if test_modu:
        komut.extend(["--max-sure", "30"])
    subprocess.run(komut, cwd=DIZIN.parent, check=True)


def deney_analiz_et(deney, test_modu=False):
    from tripinfo_analiz import analiz_et

    dosya_adi = (
        f"{deney['senaryo']}_{deney['mod']}_"
        f"{deney['seed']}_{deney['run_id']}.tripinfo.xml"
    )
    yol = DIZIN / "results" / dosya_adi
    if not yol.is_file():
        raise FileNotFoundError(f"TripInfo dosyası bulunamadı: {yol}")
    print("\n--- OTOMATİK ANALİZ ---")
    return analiz_et(yol, olcum_suresi=30 if test_modu else 1200, kaydet=not test_modu)


def main():
    deneyler = deney_listesi_olustur()
    parser = argparse.ArgumentParser(description="Listeden tek bir deney seçin.")
    parser.add_argument("numara", type=int, nargs="?", help="1-18 arasında deney numarası")
    parser.add_argument("--liste", action="store_true", help="Deneyleri göster ve çık")
    parser.add_argument("--test", action="store_true", help="30 saniye çalıştır, CSV'ye ekleme")
    args = parser.parse_args()
    if args.liste or args.numara is None:
        for no, d in enumerate(deneyler, 1):
            print(f"{no:2} | {d['senaryo']:14} | {d['mod']:8} | Seed {d['seed']}")
        print("Örnek kullanım: python experiments/deney_calistir.py 1")
        return
    if not 1 <= args.numara <= len(deneyler):
        parser.error(f"Deney numarası 1 ile {len(deneyler)} arasında olmalı.")

    # Listede ilk elemanın indeksi 0, kullanıcıya gösterilen numarası 1.
    deney = deneyler[args.numara - 1]
    print(f"Deney {args.numara} | {deney['senaryo']} | {deney['mod']} | Seed {deney['seed']}")
    print("30 sn test, CSV kaydı kapalı" if args.test else "1200 sn ölçüm + ağın boşalması, CSV kaydı açık")
    deney_calistir(deney, test_modu=args.test)
    sonuc = deney_analiz_et(deney, test_modu=args.test)
    if sonuc is None:
        raise SystemExit("Analiz sonuç döndürmedi. TripInfo dosyasını kontrol edin.")
    print("Deney ve analiz tamamlandı.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as hata:
        raise SystemExit(f"Deney hatası: {hata}") from None
