"""
Topoloji: hangi şerit hangi ışığın hangi koluna (ana/yan) ait?

Kod sokak adını bilmez; kolu ışık programlarından çıkarır:
  - MAIN_PROGRAM'da süresi BASE_PROGRAM'a göre UZAYAN yeşil faz = ana yol fazı
  - o fazda yeşil yanan şeritler "ana", diğer fazlarda yeşil yananlar "yan"
Testler bunun bizim ağda gerçekten Travis'i bulduğunu sokak adıyla (sumolib) doğrular.
"""
from types import SimpleNamespace as NS

import pytest

from bridge.topoloji import kollari_cikar
from conftest import TLS_IDS


def test_ana_faz_indeksleri(conn):
    k = kollari_cikar(conn, TLS_IDS, "sabit", "travis_yogun")
    # tls_programs.add.xml: üç ışıkta da döngü Travis yeşiliyle (faz 0) başlar
    assert {t: k[t].ana_faz for t in TLS_IDS} == dict.fromkeys(TLS_IDS, 0)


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
        assert k[tls].karisik == set()  # bizim ağda iki kola birden ait şerit yok


def test_olmayan_program_acik_hata_verir(conn):
    with pytest.raises(ValueError, match="olmayan_plan"):
        kollari_cikar(conn, TLS_IDS, "sabit", "olmayan_plan")


def test_ana_faz_bulunamazsa_acik_hata_verir(conn):
    # sabit ile sabit karşılaştırılırsa hiçbir faz uzamaz → ana yol belirlenemez
    with pytest.raises(ValueError, match="ana yol fazı"):
        kollari_cikar(conn, TLS_IDS, "sabit", "sabit")


def test_yan_program_basta_dogrulanir(conn):
    """SIDE_PROGRAM'daki yazım hatası koşunun ortasında ilk yan yol kararında değil, açılışta patlamalı."""
    with pytest.raises(ValueError, match="yan_yogn"):
        kollari_cikar(conn, TLS_IDS, "sabit", "travis_yogun", side_program="yan_yogn")
    kollari_cikar(conn, TLS_IDS, "sabit", "travis_yogun", side_program="yan_yogun")  # doğrusu geçer


# --- Başka ağlar: iki kola birden ait şerit (ör. ortak düz/sola dönüş şeridi) ---------------------

def _sahte_conn():
    """Tek ışık, 5 bağlantı:
      L_0: bağlantı 0 yan fazda, bağlantı 1 ana fazda yeşil  → 1-1 berabere
      M_0: bağlantı 2 yan fazda, bağlantı 3-4 ana fazda yeşil → çoğunluk ana
    """
    faz = lambda d, s: NS(duration=d, state=s)
    base = NS(programID="sabit", phases=[faz(27, "GrGrr"), faz(4, "yryrr"), faz(55, "rGrGG"), faz(4, "ryryy")])
    main = NS(programID="travis_yogun", phases=[faz(17, "GrGrr"), faz(4, "yryrr"), faz(65, "rGrGG"), faz(4, "ryryy")])
    linkler = [[("L_0", "a", "")], [("L_0", "b", "")], [("M_0", "c", "")], [("M_0", "d", "")], [("M_0", "e", "")]]
    tl = NS(getAllProgramLogics=lambda t: [base, main], getControlledLinks=lambda t: linkler)
    return NS(trafficlight=tl)


def test_berabere_karisik_serit_hicbir_kola_yazilmaz():
    """Eskiden berabere kalan şerit sessizce 'ana' sayılıyordu: yan yolun yoğunluğu ana yolun
    kararını tetikleyebilirdi. Artık ikisine de yazılmaz ve karisik listesinde görünür."""
    kav = kollari_cikar(_sahte_conn(), ["X"], "sabit", "travis_yogun")["X"]
    assert "L_0" not in kav.seritler
    assert "L_0" in kav.karisik


def test_cogunluklu_karisik_serit_cogunluga_yazilir_ama_isaretlenir():
    kav = kollari_cikar(_sahte_conn(), ["X"], "sabit", "travis_yogun")["X"]
    assert kav.seritler["M_0"] == "ana"
    assert "M_0" in kav.karisik
