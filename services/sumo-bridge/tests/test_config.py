"""Config: ayarlar ortam değişkenlerinden gelir, kodda gömülü değer yok (ister 4)."""
import pytest

from bridge.config import Config

TAM = {
    "SUMO_CONFIG": "/sumo/scenarios/surge/surge.sumocfg",
    "SEED": "7",
    "SIM_SPEED": "2.0",
    "TLS_IDS": "152658372, 152700529,152230533",
    "BASE_PROGRAM": "sabit",
    "MAIN_PROGRAM": "travis_yogun",
    "SIDE_PROGRAM": "yan_yogun",
    "CONTROL_MODE": "adaptive",
}


def test_tam_ayarlar_okunur():
    c = Config.from_env(TAM)
    assert c.seed == 7
    assert c.sim_speed == 2.0
    # boşluklu yazılsa da temizlenir, SIRA KORUNUR (koridor kuralı sıraya güvenir)
    assert c.tls_ids == ["152658372", "152700529", "152230533"]
    assert c.senaryo == "surge"  # dosya adından türetilir, kayıtlarda hangi senaryo olduğu görünsün
    assert c.run_id  # verilmezse üretilir


def test_eksik_zorunlu_ayar_adini_soyler():
    eksik = {k: v for k, v in TAM.items() if k != "SUMO_CONFIG"}
    with pytest.raises(ValueError, match="SUMO_CONFIG"):
        Config.from_env(eksik)


def test_bozuk_sayi_adini_soyler():
    with pytest.raises(ValueError, match="SIM_SPEED"):
        Config.from_env({**TAM, "SIM_SPEED": "hizli"})


def test_gecersiz_mod_reddedilir():
    with pytest.raises(ValueError, match="CONTROL_MODE"):
        Config.from_env({**TAM, "CONTROL_MODE": "otomatik"})


def test_negatif_sim_speed_reddedilir():
    # -1 yazım hatası sessizce "sınırsız hız" olmamalı; o zaman kararlar trafiğin gerisinde kalır
    with pytest.raises(ValueError, match="SIM_SPEED"):
        Config.from_env({**TAM, "SIM_SPEED": "-1"})


def test_negatif_bosalma_limiti_reddedilir():
    with pytest.raises(ValueError, match="DRAIN_LIMIT_SECONDS"):
        Config.from_env({**TAM, "DRAIN_LIMIT_SECONDS": "-5"})


def test_varsayilanlar():
    asgari = {"SUMO_CONFIG": "x/normal.sumocfg", "TLS_IDS": "1,2"}
    c = Config.from_env(asgari)
    assert c.sim_speed == 1.0
    assert c.base_program == "sabit"
    assert c.control_mode == "adaptive"
    assert c.sumo_binary == "sumo"
    assert c.drain_limit == 1800.0
