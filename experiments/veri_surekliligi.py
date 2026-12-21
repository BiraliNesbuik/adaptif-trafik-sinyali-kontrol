"""Proje kökünden çalıştırılır. Yalnızca Python standart kütüphanesini kullanır."""
import argparse
import gzip
import json
from collections import Counter
from pathlib import Path
import xml.etree.ElementTree as ET


def seritleri_bul(ag, kavsaklar):
    # Aynı giriş şeridinden birkaç yöne dönülebilir. Küme her şeridi bir kez alır.
    with (gzip.open if ag.suffix == ".gz" else open)(ag, "rb") as dosya:
        kok = ET.parse(dosya).getroot()
    seritler = {
        (c.get("tl"), c.get("from") + "_" + c.get("fromLane"))
        for c in kok.findall("connection") if c.get("tl") in kavsaklar
    }
    eksik = set(kavsaklar) - {tls for tls, _ in seritler}
    if eksik:
        raise ValueError(f"Ağda bağlantısı bulunamayan kavşaklar: {sorted(eksik)}")
    return seritler


def kontrol(dosya, run_id, sure, seritler):
    # Bridge her simülasyon saniyesinde her şerit için bir kayıt üretir.
    beklenen = {(t, tls, serit) for t in range(1, sure + 1)
                for tls, serit in seritler}
    sayac = Counter()
    bozuk = diger = 0
    # Windows PowerShell dosyanın başına UTF-8 BOM koyabilir.
    with dosya.open(encoding="utf-8-sig") as kaynak:
        for satir in kaynak:
            try:
                veri = json.loads(satir)
                if veri["run_id"] != run_id:
                    diger += 1
                    continue
                t = veri["sim_t"]
                tls, serit = veri["tls"], veri["serit"]
                if (veri["tip"] != "serit" or type(t) not in (int, float)
                        or int(t) != t or not isinstance(tls, str)
                        or not isinstance(serit, str)):
                    raise ValueError
                sayac[int(t), tls, serit] += 1
            except (KeyError, TypeError, ValueError, OverflowError):
                bozuk += 1

    eksik = beklenen - sayac.keys()
    tekrar = {k: n - 1 for k, n in sayac.items() if n > 1}
    fazladan = sayac.keys() - beklenen
    bulunan = len(beklenen) - len(eksik)
    print(f"Run ID: {run_id} | Şerit: {len(seritler)} | Süre: {sure} sn")
    print("Beklenen ölçüm:", len(beklenen))
    print("Eşleşen benzersiz ölçüm:", bulunan)
    print("Eksik ölçüm:", len(eksik))
    print("Tekrar eden ek satır:", sum(tekrar.values()))
    print("Beklenmeyen farklı anahtar:", len(fazladan))
    print("Bozuk satır:", bozuk)
    print("Diğer simülasyonlardan atlanan satır:", diger)
    print(f"Kapsama: %{100 * bulunan / len(beklenen):.2f}")
    for ad, anahtarlar in [("Eksik", eksik), ("Tekrar", tekrar), ("Beklenmeyen", fazladan)]:
        for t, tls, serit in sorted(anahtarlar)[:5]:
            print(f"{ad} | saniye={t} kavşak={tls} şerit={serit}")
    return not (eksik or tekrar or fazladan or bozuk)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Kafka şerit ölçümlerinin sürekliliğini denetler.")
    parser.add_argument("run_id")
    parser.add_argument("sure", type=int, help="Kontrol edilen koşunun toplam adım sayısı (1 sn/adım)")
    parser.add_argument("--dosya", type=Path, default=Path("experiments/results/ham_veri.jsonl"))
    parser.add_argument("--ag", type=Path, default=Path("sumo/network/travis.net.xml.gz"))
    parser.add_argument("--tls", nargs="+", default=["152658372", "152700529", "152230533"])
    args = parser.parse_args()
    if args.sure < 1:
        parser.error("Süre pozitif olmalı.")
    try:
        seritler = seritleri_bul(args.ag, args.tls)
        basarili = kontrol(args.dosya, args.run_id, args.sure, seritler)
    except (OSError, ValueError, ET.ParseError) as hata:
        parser.error(str(hata))
    print("Kontrol başarılı." if basarili else "Kontrol başarısız.")
    raise SystemExit(0 if basarili else 1)
