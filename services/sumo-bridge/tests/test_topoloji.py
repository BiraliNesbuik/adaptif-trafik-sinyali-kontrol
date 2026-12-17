"""
Topoloji: hangi şerit hangi ışığın hangi koluna (ana/yan) ait?

Kod sokak adını bilmez; kolu ışık programlarından çıkarır:
  - MAIN_PROGRAM'da süresi BASE_PROGRAM'a göre UZAYAN yeşil faz = ana yol fazı
  - o fazda yeşil yanan şeritler "ana", diğer fazlarda yeşil yananlar "yan"
Testler bunun bizim ağda gerçekten Travis'i bulduğunu sokak adıyla (sumolib) doğrular.
"""
import pytest

from bridge.topoloji import kollari_cikar
from conftest import TLS_IDS


def test_ana_faz_indeksleri(conn):
    k = kollari_cikar(conn, TLS_IDS, "sabit", "travis_yogun")
    # tls_programs.add.xml: McGowen ve Gray'de Travis yeşili faz 2, Webster'da faz 0
    assert {t: k[t].ana_faz for t in TLS_IDS} == {"152658372": 2, "152700529": 0, "152230533": 2}


def test_ana_kol_tam_olarak_travis_seritleri(conn, ag):
    k = kollari_cikar(conn, TLS_IDS, "sabit", "travis_yogun")
    for tls in TLS_IDS:
        for serit, kol in k[tls].seritler.items():
            sokak = ag.getLane(serit).getEdge().getName()
            assert (kol == "ana") == (sokak == "Travis Street"), f"{tls} {serit} ({sokak}) -> {kol}"


def test_her_kontrollu_serit_eslenir(conn):
    k = kollari_cikar(conn, TLS_IDS, "sabit", "travis_yogun")
    for tls in TLS_IDS:
        kontrollu = set(conn.trafficlight.getControlledLanes(tls))
        assert set(k[tls].seritler) == kontrollu
        assert set(k[tls].seritler.values()) == {"ana", "yan"}  # iki kol da var


def test_olmayan_program_acik_hata_verir(conn):
    with pytest.raises(ValueError, match="olmayan_plan"):
        kollari_cikar(conn, TLS_IDS, "sabit", "olmayan_plan")


def test_ana_faz_bulunamazsa_acik_hata_verir(conn):
    # sabit ile sabit karşılaştırılırsa hiçbir faz uzamaz → ana yol belirlenemez
    with pytest.raises(ValueError, match="ana yol fazı"):
        kollari_cikar(conn, TLS_IDS, "sabit", "sabit")
