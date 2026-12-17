"""
Kafka yayıncısı ve kaynağı: gerçek Kafka olmadan, sahte producer/consumer ile.

Neden sahte: buradaki mantık (hangi kayıt hangi topic'e, anahtar ne, bozuk mesajda ne olur,
başka koşunun kararı gelirse ne olur) Kafka'nın kendisinden bağımsız. Gerçek Kafka ile uçtan uca
akış ayrıca test_kafka_entegrasyon.py'de (Kafka ayaktaysa) test edilir.
"""
import json
from types import SimpleNamespace as NS

import pytest

from bridge.config import Config
from bridge.kafka_io import KafkaKaynak, KafkaYayinci
from bridge.__main__ import baglantilari_kur
from bridge.kaynak import BosKaynak
from bridge.yayinci import StdoutYayinci

TOPICLER = {"raw": "traffic.raw", "applied": "traffic.applied"}


class SahteProducer:
    def __init__(self, ilk_n_dolu=0):
        self.mesajlar, self.flush_cagrildi, self.poll_sayisi = [], False, 0
        self._dolu = ilk_n_dolu  # ilk n produce() çağrısında kuyruk dolu (BufferError)

    def produce(self, topic, value, key=None, on_delivery=None):
        if self._dolu:
            self._dolu -= 1
            raise BufferError("yerel kuyruk dolu")
        self.mesajlar.append((topic, key, value))

    def poll(self, t=0):
        self.poll_sayisi += 1
        return 0

    def flush(self, t=None):
        self.flush_cagrildi = True
        return 0


class SahteMesaj:
    def __init__(self, deger, hata=None):
        self._d, self._h = deger, hata

    def value(self):
        return self._d

    def error(self):
        return self._h


class SahteConsumer:
    """atama_gecikmesi: subscribe'dan sonra kaçıncı consume() çağrısında partition ataması gelir
    (None = hiç gelmez). Gerçek Kafka'da atama, consume/poll çağrıları sırasında arka planda tamamlanır."""

    def __init__(self, partiler, atama_gecikmesi=0):
        self.partiler = list(partiler)
        self.timeoutlar = []
        self.kapandi = False
        self.atama_gecikmesi = atama_gecikmesi
        self._on_assign = None
        self.abone = None

    def subscribe(self, topicler, on_assign=None):
        self.abone, self._on_assign = topicler, on_assign

    def consume(self, num_messages=1, timeout=-1):
        self.timeoutlar.append(timeout)
        if self._on_assign and self.atama_gecikmesi is not None:
            if self.atama_gecikmesi == 0:
                self._on_assign(self, ["p0"])
                self._on_assign = None
            else:
                self.atama_gecikmesi -= 1
                return []
        return self.partiler.pop(0) if self.partiler else []

    def close(self):
        self.kapandi = True


def _karar(run_id="r1", tls="152658372", program="travis_yogun"):
    return json.dumps({"tip": "karar", "run_id": run_id, "tls": tls, "program": program, "karar_id": "k"}).encode()


# --- yayıncı ---------------------------------------------------------------------------------------

def test_kayit_tipine_gore_topic_ve_isik_anahtari():
    p = SahteProducer()
    y = KafkaYayinci(p, TOPICLER)
    y.gonder({"tip": "serit", "tls": "152658372", "doluluk": 0.3})
    y.gonder({"tip": "kontrol", "tls": "152700529", "durum": "uygulandi"})
    (t1, k1, v1), (t2, k2, v2) = p.mesajlar
    assert (t1, t2) == ("traffic.raw", "traffic.applied")
    # anahtar = ışık: aynı ışığın kayıtları hep aynı partition'a gider, Kafka sırayı korur
    assert (k1, k2) == (b"152658372", b"152700529")
    assert json.loads(v1)["doluluk"] == 0.3


def test_kapatinca_bekleyen_mesajlar_gonderilir():
    p = SahteProducer()
    y = KafkaYayinci(p, TOPICLER)
    y.gonder({"tip": "serit", "tls": "1"})
    y.kapat()
    assert p.flush_cagrildi


def test_yerel_kuyruk_doluysa_bosaltip_tekrar_dener():
    """Producer mesajları önce yerel bir kuyruğa koyar, arka planda gönderir. Kuyruk dolarsa produce()
    BufferError fırlatır. Mesajı kaybetmek yerine kuyruğun boşalmasını bekleyip tekrar deneriz."""
    p = SahteProducer(ilk_n_dolu=1)
    y = KafkaYayinci(p, TOPICLER)
    y.gonder({"tip": "serit", "tls": "1"})
    assert len(p.mesajlar) == 1
    assert p.poll_sayisi >= 1


def test_bilinmeyen_tip_reddedilir():
    with pytest.raises(ValueError, match="tip"):
        KafkaYayinci(SahteProducer(), TOPICLER).gonder({"tip": "garip", "tls": "1"})


# --- kaynak ----------------------------------------------------------------------------------------

def test_kaynak_beklemez():
    """Simülasyon her adımda sorar; karar yoksa BEKLEMEDEN boş liste dönmeli (timeout=0)."""
    c = SahteConsumer([])
    assert KafkaKaynak(c, "r1").al(1.0) == []
    assert c.timeoutlar == [0]


def test_sadece_bu_kosunun_kararlari_alinir():
    """Kaynak topic'i baştan okur (earliest): abonelik gecikirse karar kaçmasın diye.
    Bu yüzden önceki koşuların kararları da gelir; run_id ile ayıklanır."""
    c = SahteConsumer([[SahteMesaj(_karar("eski")), SahteMesaj(_karar("r1")), SahteMesaj(_karar("r1", tls="152700529"))]])
    k = KafkaKaynak(c, "r1")
    kararlar = k.al(1.0)
    assert [x["tls"] for x in kararlar] == ["152658372", "152700529"]
    assert k.atlanan["baska_kosu"] == 1


def test_bozuk_mesaj_ve_kafka_hatasi_dongu_cokertmez():
    c = SahteConsumer([[SahteMesaj(b"{bozuk json"), SahteMesaj(None, hata="partition EOF"), SahteMesaj(_karar("r1"))]])
    k = KafkaKaynak(c, "r1")
    assert len(k.al(1.0)) == 1
    assert k.atlanan["bozuk"] == 1 and k.atlanan["kafka_hatasi"] == 1


def test_hazirla_atama_gelene_kadar_bekler_ve_mesaj_kaybetmez():
    """Sıfırdan açılmış Kafka'da ilk consumer grubunun ataması saniyeler sürer (Kafka iç topic'ini
    o an oluşturur). Bridge simülasyona atama gelmeden başlarsa ilk kararları kaçırır
    (entegrasyon testi soğuk Kafka'da tam olarak böyle kırıldı). hazirla() atamayı bekler;
    beklerken gelen mesajları da tamponlar, al() ilk çağrıda onları verir."""
    c = SahteConsumer([[SahteMesaj(_karar("r1"))]], atama_gecikmesi=3)
    k = KafkaKaynak(c, "r1")
    k.hazirla("traffic.control", zaman_asimi=5)
    assert c.abone == ["traffic.control"]
    assert [x["tls"] for x in k.al(1.0)] == ["152658372"]


def test_hazirla_atama_hic_gelmezse_acik_hata_verir():
    c = SahteConsumer([], atama_gecikmesi=None)
    with pytest.raises(RuntimeError, match="atama"):
        KafkaKaynak(c, "r1").hazirla("traffic.control", zaman_asimi=0.3)


# --- çıktı seçimi (__main__) -----------------------------------------------------------------------

ENV = {"SUMO_CONFIG": "x/normal.sumocfg", "TLS_IDS": "1,2", "RUN_ID": "r1"}


def test_varsayilan_cikti_ekran_ve_karar_yok():
    y, k = baglantilari_kur(Config.from_env(ENV))
    assert isinstance(y, StdoutYayinci) and isinstance(k, BosKaynak)


def test_kafka_ciktisi_secilince_kafka_nesneleri_kurulur(monkeypatch):
    kurulan = {}
    monkeypatch.setattr("bridge.__main__.producer_kur", lambda cfg: kurulan.setdefault("p", SahteProducer()))
    monkeypatch.setattr("bridge.__main__.consumer_kur", lambda cfg: kurulan.setdefault("c", SahteConsumer([])))
    cfg = Config.from_env({**ENV, "BRIDGE_OUTPUT": "kafka", "KAFKA_BOOTSTRAP": "kafka:9092"})
    y, k = baglantilari_kur(cfg)
    assert isinstance(y, KafkaYayinci) and isinstance(k, KafkaKaynak)
    assert y.topicler == {"raw": "traffic.raw", "applied": "traffic.applied"}  # .env yoksa varsayılan adlar


def test_kafka_ciktisi_bootstrap_olmadan_reddedilir():
    with pytest.raises(ValueError, match="KAFKA_BOOTSTRAP"):
        Config.from_env({**ENV, "BRIDGE_OUTPUT": "kafka"})


def test_gecersiz_cikti_reddedilir():
    with pytest.raises(ValueError, match="BRIDGE_OUTPUT"):
        Config.from_env({**ENV, "BRIDGE_OUTPUT": "dosya"})
