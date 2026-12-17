"""Ölçüm: her sim saniyesinde, eşlenen her şerit için bir kayıt."""
import json

from bridge.olcum import olc
from bridge.topoloji import kollari_cikar
from conftest import TLS_IDS

META = {"run_id": "test", "senaryo": "normal", "seed": 1, "mod": "fixed"}
ALANLAR = {"tip", "sim_t", "wall_t", "tls", "kol", "serit", "arac", "duran", "doluluk", "hiz", "bekleme", *META}


def _kayitlar(conn, t):
    kav = kollari_cikar(conn, TLS_IDS, "sabit", "travis_yogun")
    while conn.simulation.getTime() < t:
        conn.simulationStep()
    return kav, olc(conn, kav, conn.simulation.getTime(), 1700000000.0, META)


def test_serit_basina_bir_kayit_ve_semasi(conn):
    kav, kay = _kayitlar(conn, 120)
    assert len(kay) == sum(len(k.seritler) for k in kav.values())
    for k in kay:
        assert set(k) == ALANLAR
        assert k["tip"] == "serit"
        assert k["sim_t"] == 120.0
        assert 0.0 <= k["doluluk"] <= 1.0  # oran, yüzde değil
        json.dumps(k)  # Kafka'ya gidecek: JSON'a çevrilebilmeli


def test_bos_seritte_hiz_yok(conn):
    """SUMO boş şeritte ortalama hızı 0 değil HIZ SINIRI (100 km/h) döndürür.
    Bunu gönderirsek Spark'ın ortalaması şişer; boş şeritte hiz=None göndeririz."""
    kav, kay = _kayitlar(conn, 1)  # 1. saniyede ağ neredeyse boş
    bos = [k for k in kay if k["arac"] == 0]
    assert bos, "1. saniyede boş şerit bekleniyordu"
    assert all(k["hiz"] is None for k in bos)
    assert all(k["hiz"] is not None for k in kay if k["arac"] > 0)


def test_trafik_varken_kuyruk_gorulur(conn):
    # 400 sn boyunca en az bir anda bir yerde duran araç olmalı (kırmızı ışık)
    kav = kollari_cikar(conn, TLS_IDS, "sabit", "travis_yogun")
    toplam_duran = 0
    while conn.simulation.getTime() < 400:
        conn.simulationStep()
        toplam_duran += sum(k["duran"] for k in olc(conn, kav, conn.simulation.getTime(), 0.0, META))
    assert toplam_duran > 0
