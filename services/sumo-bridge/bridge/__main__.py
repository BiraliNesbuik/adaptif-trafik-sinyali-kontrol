"""
Çalıştırma (services/sumo-bridge klasöründen):
    python -m bridge                 # .env'deki ayarlarla, sumocfg bitene kadar
    python -m bridge --max-sure 5    # sadece ilk 5 sim saniyesi (akışı gözle görmek için)

Ayarlar ortam değişkenlerinden okunur (bkz. repo kökündeki .env.example).
Şimdilik kayıtlar ekrana JSON satırı olarak basılır; 4. parçada Kafka'ya gidecek.
"""
import argparse
import sys

from .config import Config
from .dongu import calistir
from .yayinci import StdoutYayinci


def main():
    ap = argparse.ArgumentParser(prog="bridge")
    ap.add_argument("--max-sure", type=float, default=None, help="kaç sim saniyesi koşulsun")
    args = ap.parse_args()
    try:
        cfg = Config.from_env()
    except ValueError as e:
        sys.exit(f"Ayar hatası: {e}")
    ozet = calistir(cfg, StdoutYayinci(), max_sure=args.max_sure)
    print(f"bitti: {ozet}", file=sys.stderr)


if __name__ == "__main__":
    main()
