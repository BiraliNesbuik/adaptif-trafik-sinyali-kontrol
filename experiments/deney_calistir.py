"""Tek bir SUMO deneyi çalıştırır. Örnek: python experiments/deney_calistir.py 1"""
import argparse
import ast
import re
from canli_olcum import kafka, denetle
import xml.etree.ElementTree as ET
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
        "docker", "compose", "run", "--rm", "--no-deps", "-T",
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
    if not test_modu:
        kafka("basla", deney["run_id"])
    print("SUMO çalışıyor. Bitiş özeti simülasyon sonunda yazılacak.", flush=True)
    islem = subprocess.run(komut, cwd=DIZIN.parent, stderr=subprocess.STDOUT,
                           stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    print(islem.stdout)
    islem.check_returncode()
    if not test_modu:
        son = re.findall(r"bitti:\s*(\{[^\n]+\})", islem.stdout)
        if not son:
            raise SystemExit("SUMO bitiş kaydı alınamadı.")
        ozet = ast.literal_eval(son[-1])
        if ozet["run_id"] != deney["run_id"] or ozet["kalan_arac"]:
            raise SystemExit("Koşu doğrulanamadı veya ağ boşalmadı.")
        deney["adim"] = int(ozet["adim"])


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
    cfg = DIZIN.parent / deney["sumo_config"].lstrip("/")
    sure = int(float(ET.parse(cfg).find("time/end").get("value")))
    if not test_modu and deney["adim"] < sure:
        raise SystemExit("Ölçüm süresi tamamlanmadı.")
    return analiz_et(yol, olcum_suresi=30 if test_modu else sure, kaydet=False)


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
    print("30 sn test, CSV kaydı kapalı" if args.test else "Senaryo süresi + ağın boşalması, CSV kaydı açık")
    # Compose servislerinin hazır olduğundan emin ol. Eski koşulara dokunma.
    for servis, dosya in (("spark-processor", "spark"), ("decision-service", "karar")):
        kontrol = subprocess.run(
            ["docker", "compose", "exec", "-T", servis, "cat", f"/tmp/{dosya}-hazir"],
            cwd=DIZIN.parent, text=True, stdout=subprocess.PIPE, check=True)
    strateji = kontrol.stdout.strip()
    if strateji not in ("local", "corridor"):
        raise SystemExit("Karar stratejisi okunamadı. Servisleri yeniden derleyin.")
    # TripInfo dosya adını ve Grafana'da görünen run_id alanını uyumlu tut.
    onek = "fix" if deney["mod"] == "fixed" else strateji
    deney["run_id"] = onek + "-" + deney["run_id"]
    deney_calistir(deney, test_modu=args.test)
    sonuc = deney_analiz_et(deney, test_modu=args.test)
    if sonuc is None:
        raise SystemExit("Analiz sonuç döndürmedi. TripInfo dosyasını kontrol edin.")
    if not args.test:
        if sonuc["tamamlanmayan"]:
            raise SystemExit("Eksik araç var. Sonuç kaydedilmedi.")
        from tripinfo_analiz import csv_kaydet
        denetle(deney, sonuc)
        csv_kaydet(sonuc)
    print("Deney ve analiz tamamlandı.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as hata:
        raise SystemExit(f"Deney hatası: {hata}") from None
