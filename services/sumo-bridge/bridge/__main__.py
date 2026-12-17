"""
Çalıştırma (services/sumo-bridge klasöründen):
    python -m bridge                 # .env'deki ayarlarla, ağ boşalana kadar
    python -m bridge --max-sure 5    # sadece ilk 5 sim saniyesi (akışı gözle görmek için)

Ayarlar ortam değişkenlerinden okunur (bkz. repo kökündeki .env.example).
BRIDGE_OUTPUT=stdout (varsayılan): kayıtlar ekrana JSON satırı olarak basılır, karar alınmaz.
BRIDGE_OUTPUT=kafka            : kayıtlar Kafka'ya gider, kararlar Kafka'dan okunur (docker-compose'da böyle).
"""
import argparse
import sys

from .config import Config
from .dongu import calistir
from .kafka_io import KafkaKaynak, KafkaYayinci, consumer_kur, producer_kur
from .kaynak import BosKaynak
from .yayinci import StdoutYayinci


def baglantilari_kur(cfg):
    """(yayıncı, karar kaynağı) çifti. Döngü hangisini aldığını bilmez."""
    if cfg.cikti == "kafka":
        yayinci = KafkaYayinci(producer_kur(cfg), {"raw": cfg.topic_raw, "applied": cfg.topic_applied})
        kaynak = KafkaKaynak(consumer_kur(cfg), cfg.run_id)
        kaynak.hazirla(cfg.topic_control)  # karar kanalı hazır olmadan simülasyon başlamasın
        return yayinci, kaynak
    return StdoutYayinci(), BosKaynak()


def main():
    ap = argparse.ArgumentParser(prog="bridge")
    ap.add_argument("--max-sure", type=float, default=None, help="kaç sim saniyesi koşulsun")
    args = ap.parse_args()
    try:
        cfg = Config.from_env()
    except ValueError as e:
        sys.exit(f"Ayar hatası: {e}")
    yayinci, kaynak = baglantilari_kur(cfg)
    print(f"başladı: run_id={cfg.run_id} senaryo={cfg.senaryo} seed={cfg.seed} mod={cfg.control_mode} çıktı={cfg.cikti}", file=sys.stderr)
    try:
        ozet = calistir(cfg, yayinci, kaynak=kaynak, max_sure=args.max_sure)
    finally:
        if hasattr(kaynak, "kapat"):
            kaynak.kapat()
    print(f"bitti: {ozet}", file=sys.stderr)


if __name__ == "__main__":
    main()
