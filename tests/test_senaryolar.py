"""
Senaryo ve ışık programı regresyon testleri.

Her test, daha önce gerçekten yaşanmış bir hatayı yakalar:
  1. normal.sumocfg'de XML yorumuna "--" yazılmıştı → dosya bozuk XML oldu, SUMO açmadı.
  2. Eray'ın ilk senaryoları tls_programs.add.xml'i yüklemiyordu → ışıklar bizim "sabit" planla değil
     netconvert'in "0" programıyla koştu; sabit/adaptif karşılaştırması yanlış plana karşı yapılmış olurdu.
  3. Araç tipinde hız sınırı yoktu → OSM ağındaki 100 km/h sınırıyla şehir içinde 100'le gidiliyordu.
  4. Offset'ler 0'dı → McGowen'dan çıkan kafile Webster'a kırmızıda varıyordu, "normal" senaryoda bile
     Travis kuyruğu adımların ~%12-17'sinde eşiği aşıyordu (normal senaryo normal değildi).
  5. Offset'ler sadece "sabit" plana göreydi: travis_yogun McGowen/Gray'de Travis yeşilini 10 sn öne
     çekiyordu, adaptif plan devredeyken yeşil dalga bozuluyordu.

Yardımcı fonksiyonlar senaryo kökünü parametre alır: aynı kontroller eski dosyalara karşı da koşturulup
hatayı gerçekten yakaladıkları gösterilebilsin.
"""
import itertools
import xml.etree.ElementTree as ET

import pytest
import sumolib
import traci

from conftest import SUMO

TLS = {"152658372": "McGowen", "152700529": "Webster", "152230533": "Gray"}
SENARYOLAR = sorted((SUMO / "scenarios").glob("*/*.sumocfg"))
_sayac = itertools.count()


def _baslat(cfg, seed=1):
    etiket = f"senaryo{next(_sayac)}"
    traci.start(["sumo", "-c", str(cfg), "--seed", str(seed), "--no-step-log", "--no-warnings"], label=etiket)
    return traci.getConnection(etiket)


def aktif_programlar(cfg):
    c = _baslat(cfg)
    try:
        c.simulationStep()
        return {t: c.trafficlight.getProgram(t) for t in TLS}
    finally:
        c.close()


def arac_tipi_maks_hiz(cfg):
    c = _baslat(cfg)
    try:
        return c.vehicletype.getMaxSpeed("car")
    finally:
        c.close()


def travis_esik_ustu_oran(cfg, seed=1, esik=12):
    """Her ışığın Travis kolunda, duran araç sayısının eşiği aştığı adımların oranı (0-1)."""
    net_yolu = cfg.parent / ET.parse(cfg).getroot().find("input/net-file").get("value")
    net = sumolib.net.readNet(str(net_yolu))
    c = _baslat(cfg, seed)
    try:
        seritler = {
            t: [l for l in set(c.trafficlight.getControlledLanes(t)) if net.getLane(l).getEdge().getName() == "Travis Street"]
            for t in TLS
        }
        ustu = dict.fromkeys(TLS, 0)
        adim = 0
        while c.simulation.getTime() < 1200:
            c.simulationStep()
            adim += 1
            for t, ls in seritler.items():
                ustu[t] += sum(c.lane.getLastStepHaltingNumber(l) for l in ls) > esik
        return {TLS[t]: ustu[t] / adim for t in TLS}
    finally:
        c.close()


def travis_yesili_baslangiclari(tls_dosyasi, net_dosyasi=SUMO / "network" / "travis.net.xml.gz"):
    """{ışık: {program: Travis yeşilinin döngüdeki başlangıç saniyesi}}.
    Travis bağlantıları ağdan (sumolib) bulunur; o bağlantıların yeşil olduğu faz Travis fazıdır."""
    net = sumolib.net.readNet(str(net_dosyasi))
    sonuc = {}
    for tl in ET.parse(tls_dosyasi).getroot().findall("tlLogic"):
        tls = tl.get("id")
        travis_linkleri = [
            idx for gelen, _c, idx in net.getTLS(tls).getConnections() if gelen.getEdge().getName() == "Travis Street"
        ]
        t = 0
        for faz in tl.findall("phase"):
            if all(faz.get("state")[i] in "Gg" for i in travis_linkleri):
                sonuc.setdefault(tls, {})[tl.get("programID")] = t
                break
            t += int(faz.get("duration"))
    return sonuc


def test_travis_yesili_her_planda_ayni_anda_baslar():
    bas = travis_yesili_baslangiclari(SUMO / "network" / "tls_programs.add.xml")
    for tls, programlar in bas.items():
        assert len(set(programlar.values())) == 1, f"{TLS[tls]}: {programlar}"


@pytest.mark.parametrize("cfg", SENARYOLAR, ids=lambda p: p.parent.name)
def test_sumocfg_gecerli_xml(cfg):
    ET.parse(cfg)  # "--" içeren yorum burada ParseError verir


@pytest.mark.parametrize("cfg", SENARYOLAR, ids=lambda p: p.parent.name)
def test_isiklar_bizim_sabit_planla_baslar(cfg):
    assert aktif_programlar(cfg) == dict.fromkeys(TLS, "sabit")


def test_uc_senaryo_var():
    assert {p.parent.name for p in SENARYOLAR} == {"normal", "surge", "yan_yogunluk"}


def test_arac_hizi_sehir_ici_sinirli():
    assert arac_tipi_maks_hiz(SUMO / "scenarios" / "normal" / "normal.sumocfg") <= 15.0  # 54 km/h


def test_normal_senaryoda_yesil_dalga_calisir():
    oran = travis_esik_ustu_oran(SUMO / "scenarios" / "normal" / "normal.sumocfg")
    # offset'ler doğruyken ölçülen: McGowen ~%0.2, Webster/Gray %0. Bozukken Webster/Gray ~%14.
    assert all(v <= 0.01 for v in oran.values()), oran
