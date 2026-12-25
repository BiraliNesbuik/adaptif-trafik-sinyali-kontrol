"""
Karakterizasyon testi: SUMO'nun setProgram davranışını kayıt altına alır.
Bu, bizim kodumuzu değil SUMO'yu test eder; o yüzden bridge paketini import etmez.

Ölçülen davranış (SUMO 1.29):
  setProgram çağrılınca SUMO DÖNGÜ İÇİNDEKİ KONUMU korur ve yeni programın takvimine geçer:
  "döngünün c. saniyesinde yeni programda hangi faz varsa" oraya.
  - Eski ve yeni program c anında AYNI fazdaysa: faz korunur, sadece bitişi yeni takvime göre değişir. Güvenli.
  - FARKLI fazdaysa: SUMO doğrudan o faza atlar, SARI YANMADAN. Örn. McGowen'da yan yol yeşilken
    (c=62) travis_yogun'a geçilirse yan yol bir anda kırmızı olur. Güvensiz.
Sonuç: kontrol tarafı kararı ancak "güvenli anda" (iki program aynı fazdayken) uygulamalı (bridge/kontrol.py).
SUMO sürümü değişip bu davranış değişirse bu testler kırılır ve tasarımı gözden geçirmemiz gerekir.
"""
from conftest import TLS_IDS

MCGOWEN, WEBSTER = TLS_IDS[0], TLS_IDS[1]


def _sureler(conn, tls, program):
    logic = [p for p in conn.trafficlight.getAllProgramLogics(tls) if p.programID == program][0]
    return [p.duration for p in logic.phases]


def _ilerle(conn, t):
    while conn.simulation.getTime() < t:
        conn.simulationStep()


def _dongu_basi(conn, tls, program):
    """Şu anki döngünün başladığı sim zamanı: mevcut fazın bitişinden geriye, faz sürelerini çıkararak."""
    s = _sureler(conn, tls, program)
    faz = conn.trafficlight.getPhase(tls)
    return conn.trafficlight.getNextSwitch(tls) - sum(s[: faz + 1])


def test_ayni_fazdayken_faz_korunur_bitis_yeni_takvime_gore(conn):
    # McGowen (offset 31), t=50: döngünün 19. sn'si. sabit'te faz 0 (Travis, 0-55), travis_yogun'da da faz 0 (0-65).
    _ilerle(conn, 50)
    bas = _dongu_basi(conn, MCGOWEN, "sabit")
    assert bas == 31
    conn.trafficlight.setProgram(MCGOWEN, "travis_yogun")
    assert conn.trafficlight.getPhase(MCGOWEN) == 0
    yeni = _sureler(conn, MCGOWEN, "travis_yogun")
    assert conn.trafficlight.getNextSwitch(MCGOWEN) == bas + sum(yeni[:1])  # 31 + 65 = 96 (sabit'te 86 olacaktı)


def test_ayni_fazdayken_faz_uzayabilir(conn):
    # Webster, t=437: döngü 410'da başladı (offset 50). Her iki programda faz 0, travis_yogun'da 65 sn.
    _ilerle(conn, 437)
    bas = _dongu_basi(conn, WEBSTER, "sabit")
    conn.trafficlight.setProgram(WEBSTER, "travis_yogun")
    assert conn.trafficlight.getPhase(WEBSTER) == 0
    assert conn.trafficlight.getNextSwitch(WEBSTER) == bas + 65  # sabit'te 465 olacaktı, 475'e uzadı


def test_farkli_fazdayken_sari_atlanir(conn):
    """TEHLİKELİ DAVRANIŞ: McGowen t=93 → döngünün 62. sn'si. sabit'te yan yol yeşili (faz 2, 59-86),
    travis_yogun takviminde c=62 → faz 0 (Travis yeşili, 0-65). SUMO sarı göstermeden atlar."""
    _ilerle(conn, 93)
    assert conn.trafficlight.getPhase(MCGOWEN) == 2
    once = conn.trafficlight.getRedYellowGreenState(MCGOWEN)
    conn.trafficlight.setProgram(MCGOWEN, "travis_yogun")
    sonra = conn.trafficlight.getRedYellowGreenState(MCGOWEN)
    assert conn.trafficlight.getPhase(MCGOWEN) == 0
    # yeşil yanan bağlantılardan en az biri sarıya uğramadan kırmızı oldu
    assert any(a in "Gg" and b == "r" for a, b in zip(once, sonra)), (once, sonra)


def test_plan_degisse_de_dongu_hizasi_kaymaz(conn):
    """Döngü 90 sn'de bir aynı anda başlamaya devam eder → yeşil dalga offset'leri korunur."""
    _ilerle(conn, 437)
    conn.trafficlight.setProgram(WEBSTER, "travis_yogun")
    faz0_baslangiclari = []
    onceki = conn.trafficlight.getPhase(WEBSTER)
    while conn.simulation.getTime() < 700:
        conn.simulationStep()
        faz = conn.trafficlight.getPhase(WEBSTER)
        if faz == 0 and onceki != 0:
            faz0_baslangiclari.append(conn.simulation.getTime() - 1)  # adım sonunda okunduğu için
        onceki = faz
    assert faz0_baslangiclari and all((t - 50) % 90 == 0 for t in faz0_baslangiclari), faz0_baslangiclari
