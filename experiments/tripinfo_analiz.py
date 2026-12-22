import sys
import csv
import xml.etree.ElementTree as ET

from pathlib import Path
from statistics import mean

def csv_kaydet(sonuc):

    csv_yolu = Path(__file__).parent / "sonuclar.csv"

    dosya_var = csv_yolu.exists() and csv_yolu.stat().st_size > 0

    # Aynı simülasyonun tekrar kaydedilmesini engelle
    if dosya_var:
        with csv_yolu.open(
            "r", newline="", encoding="utf-8-sig"
        ) as dosya:

            okuyucu = csv.DictReader(dosya, delimiter=";")

            for satir in okuyucu:
                if satir["run_id"] == sonuc["run_id"]:
                    print("Bu simulasyon zaten kaydedilmis.")
                    return

    # Türkçe Excel için ondalık ayırıcı
    kayit = {
        k: str(v).replace(".", ",") if isinstance(v, float) else v
        for k, v in sonuc.items()
    }

    with csv_yolu.open(
        "a", newline="", encoding="utf-8-sig"
    ) as dosya:

        yazici = csv.DictWriter(
            dosya,
            fieldnames=kayit.keys(),
            delimiter=";"
        )

        if not dosya_var:
            yazici.writeheader()

        yazici.writerow(kayit)

    print("Sonuclar CSV dosyasina kaydedildi.")


def analiz_et(dosya_yolu, olcum_suresi=1200, kaydet=True):

    dosya = Path(dosya_yolu)

    isim = dosya.name.removesuffix(".tripinfo.xml")

    senaryo, mod, seed, run_id = isim.rsplit("_", 3)

    root = ET.parse(dosya_yolu).getroot()

    araclar = root.findall("tripinfo")

    tamamlananlar = []
    tamamlanmayanlar = []

    for arac in araclar:

        varis = float(arac.get("arrival"))
        kaldirildi = arac.get("vaporized", "") not in ("", "false", "0")

        if varis >= 0 and not kaldirildi:
            tamamlananlar.append(arac)
        else:
            tamamlanmayanlar.append(arac)

    print("\n--- SIMULASYON SONUCLARI ---")

    print("Toplam arac kaydi:", len(araclar))
    print("Tamamlayan arac:", len(tamamlananlar))
    print("Tamamlamayan arac:", len(tamamlanmayanlar))

    if not tamamlananlar:
        print("Tamamlanan yolculuk bulunamadi.")
        return

    beklemeler = []
    seyahatler = []
    duruslar = []
    zaman_kayiplari = []
    mesafeler = []

    for arac in tamamlananlar:

        beklemeler.append(float(arac.get("waitingTime")))
        seyahatler.append(float(arac.get("duration")))
        duruslar.append(int(arac.get("waitingCount")))
        zaman_kayiplari.append(float(arac.get("timeLoss")))
        mesafeler.append(float(arac.get("routeLength")))

    toplam_sure = sum(seyahatler)

    # Ölçüm süresi içerisinde tamamlanan yolculuklar
    zamaninda_tamamlayan = 0

    for arac in tamamlananlar:
        varis = float(arac.get("arrival"))

        if varis <= olcum_suresi:
            zamaninda_tamamlayan += 1

    throughput = (
        zamaninda_tamamlayan / olcum_suresi
    ) * 3600

    print("\n--- PERFORMANS METRIKLERI ---")

    print("Ortalama bekleme:", round(mean(beklemeler), 2), "sn")
    print("Ortalama seyahat:", round(mean(seyahatler), 2), "sn")
    print("Ortalama durus:", round(mean(duruslar), 2))
    print("Toplam durus:", sum(duruslar))
    print("Ortalama zaman kaybi:", round(mean(zaman_kayiplari), 2), "sn")
    print("Olcum suresinde tamamlayan:", zamaninda_tamamlayan)
    print("Throughput:", round(throughput, 2), "arac/saat")

    if toplam_sure <= 0:
        print("Gecerli yolculuk suresi bulunamadi.")
        return

    ortalama_hiz = sum(mesafeler) / toplam_sure * 3.6

    print("Ortalama hiz:", round(ortalama_hiz, 2), "km/h")

    sonuc = {
        "run_id": run_id,
        "senaryo": senaryo,
        "mod": mod,
        "seed": seed,
        "olcum_suresi": olcum_suresi,
        "toplam_arac": len(araclar),
        "tamamlanan": len(tamamlananlar),
        "tamamlanmayan": len(tamamlanmayanlar),
        "olcum_suresinde_tamamlayan": zamaninda_tamamlayan,
        "ort_bekleme": round(mean(beklemeler), 2),
        "ort_seyahat": round(mean(seyahatler), 2),
        "ort_durus": round(mean(duruslar), 2),
        "toplam_durus": sum(duruslar),
        "ort_zaman_kaybi": round(mean(zaman_kayiplari), 2),
        "ort_hiz": round(ortalama_hiz, 2),
        "throughput": round(throughput, 2)
    }

    if kaydet and tamamlanmayanlar:
        raise SystemExit("Eksik yolculuk var. CSV kaydı atlandı.")
    if kaydet:
        csv_kaydet(sonuc)

    return sonuc


if __name__ == "__main__":
    analiz_et(sys.argv[1])