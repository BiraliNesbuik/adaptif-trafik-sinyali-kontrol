"""Ana döngü: SUMO'yu başlatır, her adımda ölçer, yayıncıya verir, SIM_SPEED'e göre bekler."""
import time

from bridge.config import Config
from bridge.dongu import calistir
from bridge.yayinci import ListeYayinci
from conftest import NORMAL, TLS_IDS


def _cfg(**ek):
    env = {"SUMO_CONFIG": str(NORMAL), "TLS_IDS": ",".join(TLS_IDS), "SEED": "1", "SIM_SPEED": "0", **ek}
    return Config.from_env(env)


def test_her_saniye_her_serit_yayinlanir():
    y = ListeYayinci()
    ozet = calistir(_cfg(), y, max_sure=30)
    seritler = {k["serit"] for k in y.kayitlar}
    assert ozet["adim"] == 30
    assert len(y.kayitlar) == 30 * len(seritler)
    zamanlar = sorted({k["sim_t"] for k in y.kayitlar})
    assert zamanlar == [float(t) for t in range(1, 31)]
    assert all(k["seed"] == 1 and k["senaryo"] == "normal" for k in y.kayitlar)


def test_sim_speed_gercek_zamani_yavaslatir():
    # SIM_SPEED=20 → 20 sim saniyesi en az ~1 gerçek saniye sürmeli
    y = ListeYayinci()
    t0 = time.monotonic()
    calistir(_cfg(SIM_SPEED="20"), y, max_sure=20)
    assert time.monotonic() - t0 >= 0.95


def test_sim_speed_sifir_beklemez():
    y = ListeYayinci()
    t0 = time.monotonic()
    calistir(_cfg(SIM_SPEED="0"), y, max_sure=20)
    assert time.monotonic() - t0 < 0.95


def test_senaryo_sonunda_temiz_biter():
    # max_sure verilmezse sumocfg'deki bitiş zamanında (1200) durur, hata fırlatmaz
    y = ListeYayinci()
    ozet = calistir(_cfg(), y)
    assert ozet["adim"] == 1200
