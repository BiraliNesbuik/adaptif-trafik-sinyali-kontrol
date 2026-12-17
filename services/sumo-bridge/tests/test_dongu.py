"""Ana döngü: SUMO'yu başlatır, her adımda ölçer, yayıncıya verir, SIM_SPEED'e göre bekler."""
from bridge.config import Config
from bridge.dongu import calistir
from bridge.yayinci import ListeYayinci
from conftest import AG, NORMAL, SENARYO, TLS_IDS


def _cfg(**ek):
    env = {"SUMO_CONFIG": str(NORMAL), "TLS_IDS": ",".join(TLS_IDS), "SEED": "1", "SIM_SPEED": "0", **ek}
    return Config.from_env(env)


class SahteSaat:
    """Gerçek saat yerine: zaman sadece sleep() ile ilerler, uykular kaydedilir.
    Böylece hız ayarı SUMO'nun açılış süresinden ve makinenin hızından bağımsız test edilir."""

    def __init__(self):
        self.t = 0.0
        self.uykular = []

    def monotonic(self):
        return self.t

    def time(self):
        return 1_700_000_000.0 + self.t

    def sleep(self, s):
        self.uykular.append(s)
        self.t += s


def test_her_saniye_her_serit_yayinlanir():
    y = ListeYayinci()
    ozet = calistir(_cfg(), y, max_sure=30)
    seritler = {k["serit"] for k in y.kayitlar}
    assert ozet["adim"] == 30
    assert len(y.kayitlar) == 30 * len(seritler)
    zamanlar = sorted({k["sim_t"] for k in y.kayitlar})
    assert zamanlar == [float(t) for t in range(1, 31)]
    assert all(k["seed"] == 1 and k["senaryo"] == "normal" for k in y.kayitlar)


def test_sim_speed_her_adimi_dogru_sure_bekletir():
    # SIM_SPEED=4 → her sim saniyesi 0.25 gerçek saniye. Adımlar sahte saatte 0 sn sürdüğü için
    # her adımın sonunda tam 0.25 sn uyunmalı; toplam = 20 / 4 = 5 sn.
    saat = SahteSaat()
    calistir(_cfg(SIM_SPEED="4"), ListeYayinci(), max_sure=20, saat=saat)
    assert len(saat.uykular) == 20
    assert sum(saat.uykular) == 5.0


def test_sim_speed_sifirsa_hic_uyumaz():
    saat = SahteSaat()
    calistir(_cfg(SIM_SPEED="0"), ListeYayinci(), max_sure=20, saat=saat)
    assert saat.uykular == []


def test_kayitlar_gercek_saati_tasir():
    saat = SahteSaat()
    y = ListeYayinci()
    calistir(_cfg(SIM_SPEED="2"), y, max_sure=3, saat=saat)
    # adım 1 hemen (uyumadan önce) ölçülür; sonra her adım 0.5 sn sonra
    assert sorted({k["wall_t"] for k in y.kayitlar}) == [1_700_000_000.0, 1_700_000_000.5, 1_700_000_001.0]


def test_ag_bosalana_kadar_devam_eder():
    """sumocfg'deki bitiş (1200) yeni araç gelişinin bittiği an; yoldaki araçlar hâlâ yolculukta.
    1200'de kesersek en çok gecikenler (tıkalı sabit planda daha çok) sonuçlardan düşer."""
    ozet = calistir(_cfg(), ListeYayinci())
    assert ozet["adim"] > 1200
    assert ozet["kalan_arac"] == 0


def test_bosalma_limiti_asilirsa_durur_ve_soyler():
    ozet = calistir(_cfg(DRAIN_LIMIT_SECONDS="10"), ListeYayinci())
    assert ozet["adim"] == 1210
    assert ozet["kalan_arac"] > 0  # sessizce kaybolmasın: kaç araç bitiremedi, özet söylüyor


def test_bitis_zamani_olmayan_config_de_calisir(tmp_path):
    """Başka bir ağ, <end> yazılmamış sumocfg: SUMO getEndTime() = -1 döndürür.
    Döngü 0 adımda bitip sessizce 'bitti' dememeli; trafik bitene kadar koşmalı."""
    cfg = tmp_path / "sonsuz.sumocfg"
    cfg.write_text(
        f"""<configuration><input>
<net-file value="{AG}"/>
<route-files value="{SENARYO / 'normal' / 'normal.rou.xml'}"/>
<additional-files value="{AG.parent / 'tls_programs.add.xml'}"/>
</input></configuration>""",
        encoding="utf-8",
    )
    ozet = calistir(_cfg(SUMO_CONFIG=str(cfg)), ListeYayinci())
    assert ozet["adim"] > 1200
    assert ozet["kalan_arac"] == 0
