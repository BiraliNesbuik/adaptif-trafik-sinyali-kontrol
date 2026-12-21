import sys
import xml.etree.ElementTree as ET
from statistics import mean


def analiz_et(dosya_yolu):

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

    print("\n--- PERFORMANS METRIKLERI ---")

    print("Ortalama bekleme:", round(mean(beklemeler), 2), "sn")
    print("Ortalama seyahat:", round(mean(seyahatler), 2), "sn")
    print("Ortalama durus:", round(mean(duruslar), 2))
    print("Toplam durus:", sum(duruslar))
    print("Ortalama zaman kaybi:", round(mean(zaman_kayiplari), 2), "sn")

    if toplam_sure > 0:
        ortalama_hiz = sum(mesafeler) / toplam_sure * 3.6
        print("Ortalama hiz:", round(ortalama_hiz, 2), "km/h")


if __name__ == "__main__":
    analiz_et(sys.argv[1])