"""
Kontrol tarafı: karar servisinden gelen plan değişikliklerini SUMO'ya GÜVENLİ anda uygulamak.

Neden "güvenli an": test_setprogram.py gösterdi ki SUMO setProgram'da döngü içindeki konumu korur
ve yeni programın o konumdaki fazına atlar. Eski ve yeni program o konumda farklı fazdaysa ışık
SARI YANMADAN yeşilden kırmızıya geçer. Bu yüzden karar, iki program aynı fazdayken uygulanır.

En önemli test: test_hicbir_zaman_sari_atlanmaz. Sık ve rastgele zamanlı kararlar altında her adımda
her bağlantıya bakar: yeşilden (G/g) doğrudan kırmızıya (r) geçiş OLMAMALI.
"""
from types import SimpleNamespace as NS

import pytest

from bridge.config import Config
from bridge.dongu import calistir
from bridge.kaynak import ZamanliKaynak
from bridge.kontrol import Kontrolcu, dongu_konumu, faz_at, guvenli_mi
from bridge.topoloji import kollari_cikar
from bridge.yayinci import ListeYayinci
from conftest import NORMAL, SURGE, TLS_IDS

MCGOWEN, WEBSTER = TLS_IDS[0], TLS_IDS[1]
META = {"run_id": "test", "senaryo": "normal", "seed": 1, "mod": "adaptive"}


def _logic(conn, tls, pid):
    return [p for p in conn.trafficlight.getAllProgramLogics(tls) if p.programID == pid][0]


def _ilerle(conn, t):
    while conn.simulation.getTime() < t:
        conn.simulationStep()


def _kontrolcu(conn, mod="adaptive"):
    return Kontrolcu(conn, TLS_IDS, ("sabit", "travis_yogun", "yan_yogun"), mod, {**META, "mod": mod})


def _karar(tls, program, kid="k1", kaynak=1000.0, karar=1001.0):
    return {"tip": "karar", "tls": tls, "program": program, "karar_id": kid, "kaynak_wall_t": kaynak, "karar_wall_t": karar}


# --- döngü konumu ve güvenli an -------------------------------------------------------------------

def test_dongu_konumu(conn):
    _ilerle(conn, 50)
    assert dongu_konumu(conn, MCGOWEN, _logic(conn, MCGOWEN, "sabit")) == 19  # offset 31
    _ilerle(conn, 437)
    assert dongu_konumu(conn, WEBSTER, _logic(conn, WEBSTER, "sabit")) == (437 - 50) % 90


def test_faz_at(conn):
    sabit, travis = _logic(conn, MCGOWEN, "sabit"), _logic(conn, MCGOWEN, "travis_yogun")
    # sabit: Travis 0-55, sarı 55-59 | travis_yogun: Travis 0-65
    assert faz_at(sabit, 54) == 0 and faz_at(sabit, 56) == 1
    assert faz_at(travis, 56) == 0 and faz_at(travis, 66) == 1


def test_guvenli_mi(conn):
    sabit, travis = _logic(conn, MCGOWEN, "sabit"), _logic(conn, MCGOWEN, "travis_yogun")
    _ilerle(conn, 50)  # c=19: ikisinde de Travis yeşili
    assert guvenli_mi(conn, MCGOWEN, sabit, travis)
    _ilerle(conn, 93)  # c=62: sabit'te yan yol yeşili, travis_yogun'da Travis yeşili
    assert not guvenli_mi(conn, MCGOWEN, sabit, travis)


def test_faz_sinirinda_guvenli_sayilmaz(conn):
    """Ölçülen SUMO davranışı: faz sınırındaki konumu ÖNCEKİ fazın sonu sayar (aralık (başlangıç, bitiş]).
    McGowen t=10 → c=69: travis_yogun'da yan yol yeşilinin başlangıcı. Burada setProgram yapılırsa
    SUMO önce 1 adımlık Travis sarısına (yan yol kırmızı!) geçer, sonra yan yol yeşiline döner.
    Yani yan yol 1 sn kırmızı yanıp tekrar yeşil olur. Sınır anı güvenli sayılmamalı."""
    sabit, travis = _logic(conn, MCGOWEN, "sabit"), _logic(conn, MCGOWEN, "travis_yogun")
    _ilerle(conn, 10)
    assert dongu_konumu(conn, MCGOWEN, sabit) == 69
    assert not guvenli_mi(conn, MCGOWEN, sabit, travis)
    _ilerle(conn, 11)  # c=70: artık iki programda da yan yol yeşilinin içinde
    assert guvenli_mi(conn, MCGOWEN, sabit, travis)


# --- Kontrolcu ------------------------------------------------------------------------------------

def test_guvensiz_anda_gelen_karar_bekletilir_sonra_uygulanir(conn):
    k = _kontrolcu(conn)
    _ilerle(conn, 93)
    k.karar_al(_karar(MCGOWEN, "travis_yogun"))
    assert k.adim(93.0, 2000.0) == []  # güvensiz: uygulanmadı
    assert conn.trafficlight.getProgram(MCGOWEN) == "sabit"
    kayitlar = []
    while not kayitlar:
        conn.simulationStep()
        kayitlar = k.adim(conn.simulation.getTime(), 2000.0)
    (kay,) = kayitlar
    assert kay["durum"] == "uygulandi"
    assert conn.trafficlight.getProgram(MCGOWEN) == "travis_yogun"
    # c=62'de geldi. travis_yogun'da yan yol yeşili (69, 86]; c=69 sınır (SUMO için sarının sonu),
    # ilk güvenli an c=70 → 8 sn bekleme
    assert kay["guvenli_bekleme_sim"] == 8.0


def test_guvenli_anda_hemen_uygulanir_ve_gecikme_olculur(conn):
    k = _kontrolcu(conn)
    _ilerle(conn, 50)
    k.karar_al(_karar(MCGOWEN, "travis_yogun", kaynak=1000.0, karar=1001.5))
    (kay,) = k.adim(50.0, 1003.0)
    assert kay["durum"] == "uygulandi"
    assert kay["onceki_program"] == "sabit" and kay["program"] == "travis_yogun"
    assert kay["guvenli_bekleme_sim"] == 0.0
    assert kay["gecikme_sn"] == pytest.approx(3.0)  # uygulama (1003) - ölçümün üretildiği an (1000)
    assert kay["karar_gecikme_sn"] == pytest.approx(1.5)  # karar (1001.5) - ölçüm (1000): Kafka+Spark+karar


def test_yeni_karar_bekleyeni_iptal_eder(conn):
    k = _kontrolcu(conn)
    _ilerle(conn, 93)
    k.karar_al(_karar(MCGOWEN, "travis_yogun", kid="eski"))
    k.karar_al(_karar(MCGOWEN, "yan_yogun", kid="yeni"))
    kayitlar = k.adim(93.0, 0.0)
    assert [(x["karar_id"], x["durum"]) for x in kayitlar if x["durum"] == "iptal"] == [("eski", "iptal")]
    while conn.trafficlight.getProgram(MCGOWEN) == "sabit":
        conn.simulationStep()
        k.adim(conn.simulation.getTime(), 0.0)
    assert conn.trafficlight.getProgram(MCGOWEN) == "yan_yogun"


def test_zaten_aktif_program_icin_islem_yapilmaz(conn):
    k = _kontrolcu(conn)
    k.karar_al(_karar(MCGOWEN, "sabit"))
    (kay,) = k.adim(1.0, 0.0)
    assert kay["durum"] == "zaten_aktif"


def test_bilinmeyen_program_ve_isik_reddedilir_cokmez(conn):
    k = _kontrolcu(conn)
    k.karar_al(_karar(MCGOWEN, "olmayan"))
    k.karar_al(_karar("999", "travis_yogun", kid="k2"))
    durumlar = sorted(x["durum"] for x in k.adim(1.0, 0.0))
    assert durumlar == ["gecersiz", "gecersiz"]
    assert conn.trafficlight.getProgram(MCGOWEN) == "sabit"


def test_sabit_modda_kararlar_uygulanmaz_ama_kaydedilir(conn):
    """Sabit zamanlı deneyde de karar servisi çalışır (sistem yükü iki modda aynı olsun),
    ama bridge kararı SUMO'ya uygulamaz; sadece 'ne yapardı' diye kaydeder."""
    k = _kontrolcu(conn, mod="fixed")
    _ilerle(conn, 50)
    k.karar_al(_karar(MCGOWEN, "travis_yogun"))
    (kay,) = k.adim(50.0, 0.0)
    assert kay["durum"] == "yok_sayildi"
    assert conn.trafficlight.getProgram(MCGOWEN) == "sabit"


# --- güvenlik değişmezi: uçtan uca --------------------------------------------------------------

def _toggle_kararlari(bitis=900, aralik=37):
    """Her ışığa 37 sn'de bir (döngüyle hizalı olmasın diye asal) dönüşümlü plan kararı."""
    planlar = ["travis_yogun", "yan_yogun", "sabit"]
    kararlar = []
    for i, t in enumerate(range(10, bitis, aralik)):
        for j, tls in enumerate(TLS_IDS):
            kararlar.append((float(t + j), _karar(tls, planlar[(i + j) % 3], kid=f"{t}-{tls}")))
    return kararlar


def sari_atlama_say(sumocfg, kaynak, uygulayici=None, bitis=900):
    """SUMO'yu koşturur, her adımda her ışığın her bağlantısını önceki adımla karşılaştırır.
    Yeşilden doğrudan kırmızıya geçiş sayısını döndürür. uygulayici verilmezse bridge'in Kontrolcu'su kullanılır."""
    from conftest import sumo_baslat

    c = sumo_baslat(sumocfg)
    try:
        k = uygulayici(c) if uygulayici else _kontrolcu(c)
        onceki = {t: c.trafficlight.getRedYellowGreenState(t) for t in TLS_IDS}
        atlama = 0
        while c.simulation.getTime() < bitis:
            c.simulationStep()
            t = c.simulation.getTime()
            for karar in kaynak.al(t):
                k.karar_al(karar)
            k.adim(t, 0.0)
            for tls in TLS_IDS:
                simdi = c.trafficlight.getRedYellowGreenState(tls)
                atlama += sum(a in "Gg" and b == "r" for a, b in zip(onceki[tls], simdi))
                onceki[tls] = simdi
        return atlama
    finally:
        c.close()


def test_hicbir_zaman_sari_atlanmaz():
    assert sari_atlama_say(NORMAL, ZamanliKaynak(_toggle_kararlari())) == 0


def test_kararlar_gercekten_uygulaniyor():
    """Güvenlik testi 'hiç uygulamayarak' da geçebilirdi; kararların çoğunun uygulandığını da doğrula."""
    y = ListeYayinci()
    cfg = Config.from_env({"SUMO_CONFIG": str(NORMAL), "TLS_IDS": ",".join(TLS_IDS), "SIM_SPEED": "0"})
    calistir(cfg, y, kaynak=ZamanliKaynak(_toggle_kararlari()), max_sure=900)
    kontrol = [x for x in y.kayitlar if x["tip"] == "kontrol"]
    uygulandi = [x for x in kontrol if x["durum"] == "uygulandi"]
    assert len(uygulandi) >= 0.6 * len(_toggle_kararlari())
    # En uzun güvensiz pencere: yan_yogun → travis_yogun. İkisi döngünün (40, 69] aralığında farklı fazda
    # (yan_yogun'da sarı/yan yol, travis_yogun'da Travis yeşili) → en fazla ~29 sn bekleme.
    # sabit ↔ diğerleri için pencere ~14 sn.
    assert max(x["guvenli_bekleme_sim"] for x in uygulandi) <= 30


# --- topoloji: güvenli an mantığının ön koşulu --------------------------------------------------

def test_farkli_isik_dizili_programlar_acilista_reddedilir():
    """Güvenli an = 'iki program aynı faz NUMARASINDA'. Bu ancak programların faz dizisi (state'ler)
    aynıysa 'aynı ışıklar yanıyor' demektir. Farklıysa açılışta reddedilmeli."""
    faz = lambda d, s: NS(duration=d, state=s)
    base = NS(programID="sabit", phases=[faz(55, "Gr"), faz(4, "yr"), faz(27, "rG"), faz(4, "ry")])
    main = NS(programID="travis_yogun", phases=[faz(65, "Gr"), faz(4, "yr"), faz(17, "rG"), faz(4, "ry")])
    bozuk = NS(programID="yan_yogun", phases=[faz(40, "rG"), faz(4, "ry"), faz(42, "Gr"), faz(4, "yr")])  # sıra ters
    linkler = [[("A_0", "x", "")], [("B_0", "y", "")]]
    conn = NS(trafficlight=NS(getAllProgramLogics=lambda t: [base, main, bozuk], getControlledLinks=lambda t: linkler))
    with pytest.raises(ValueError, match="aynı ışık dizisi"):
        kollari_cikar(conn, ["X"], "sabit", "travis_yogun", side_program="yan_yogun")


def test_surge_kapali_dongu_kayitlari_ve_kontrol_ayni_akista():
    """Ölçüm ve kontrol kayıtları aynı yayıncıdan çıkar; tip alanıyla ayrılır."""
    y = ListeYayinci()
    cfg = Config.from_env({"SUMO_CONFIG": str(SURGE), "TLS_IDS": ",".join(TLS_IDS), "SIM_SPEED": "0"})
    calistir(cfg, y, kaynak=ZamanliKaynak([(400.0, _karar(MCGOWEN, "travis_yogun"))]), max_sure=500)
    tipler = {x["tip"] for x in y.kayitlar}
    assert tipler == {"serit", "kontrol"}
