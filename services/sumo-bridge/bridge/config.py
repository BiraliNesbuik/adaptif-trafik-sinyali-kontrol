"""
Ayarlar: hepsi ortam değişkenlerinden (.env) gelir, kodda gömülü değer yoktur (ister 4).

Neden ayrı bir sınıf: ayar okuma tek yerde olursa, eksik/bozuk ayar servis açılırken
ADIYLA birlikte hata verir. Aksi halde 20 dakikalık simülasyonun ortasında anlamsız bir hata alırız.
"""
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path

MODLAR = ("adaptive", "fixed")
CIKTILAR = ("stdout", "kafka")


def _zorunlu(env, ad):
    deger = env.get(ad, "").strip()
    if not deger:
        raise ValueError(f"{ad} ayarı eksik (.env dosyasına bakın)")
    return deger


def _sayi(env, ad, varsayilan, tip, negatif_olamaz=False):
    ham = env.get(ad, "").strip() or str(varsayilan)
    try:
        deger = tip(ham)
    except ValueError:
        raise ValueError(f"{ad} sayı olmalı, gelen değer: {ham!r}") from None
    if negatif_olamaz and deger < 0:
        # Örn. SIM_SPEED=-1 sessizce "sınırsız hız" gibi davranırdı; yazım hatası açılışta yakalansın
        raise ValueError(f"{ad} negatif olamaz, gelen değer: {ham!r}")
    return deger


@dataclass(frozen=True)
class Config:
    sumo_config: str
    tls_ids: list  # SIRA ÖNEMLİ: ana akış yönü, koridor kuralı bu sırayı kullanır
    seed: int = 42
    sim_speed: float = 1.0  # 0 = bekleme yok (testler ve hızlı deneme)
    # Yeni araç gelişi bittikten (sumocfg <end>) sonra yoldaki araçların bitirmesi için en fazla kaç sim sn
    drain_limit: float = 1800.0
    base_program: str = "sabit"
    main_program: str = "travis_yogun"
    side_program: str = "yan_yogun"
    control_mode: str = "adaptive"
    sumo_binary: str = "sumo"
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    # Kayıtlar nereye: "stdout" (Kafka'sız deneme, varsayılan) | "kafka"
    cikti: str = "stdout"
    kafka_bootstrap: str = ""
    topic_raw: str = "traffic.raw"
    topic_control: str = "traffic.control"
    topic_applied: str = "traffic.applied"

    @property
    def senaryo(self):
        # .../surge/surge.sumocfg → "surge": her kayıtta hangi senaryodan geldiği görünsün
        return Path(self.sumo_config).stem

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        tls = [t.strip() for t in _zorunlu(env, "TLS_IDS").split(",") if t.strip()]
        mod = env.get("CONTROL_MODE", "adaptive").strip() or "adaptive"
        if mod not in MODLAR:
            raise ValueError(f"CONTROL_MODE {MODLAR} değerlerinden biri olmalı, gelen: {mod!r}")
        cikti = env.get("BRIDGE_OUTPUT", "").strip() or "stdout"
        if cikti not in CIKTILAR:
            raise ValueError(f"BRIDGE_OUTPUT {CIKTILAR} değerlerinden biri olmalı, gelen: {cikti!r}")
        bootstrap = env.get("KAFKA_BOOTSTRAP", "").strip()
        if cikti == "kafka" and not bootstrap:
            raise ValueError("BRIDGE_OUTPUT=kafka için KAFKA_BOOTSTRAP ayarı gerekli (ör. kafka:9092)")
        ek = {}
        if env.get("RUN_ID", "").strip():
            ek["run_id"] = env["RUN_ID"].strip()
        return cls(
            sumo_config=_zorunlu(env, "SUMO_CONFIG"),
            tls_ids=tls,
            seed=_sayi(env, "SEED", 42, int),
            sim_speed=_sayi(env, "SIM_SPEED", 1.0, float, negatif_olamaz=True),
            drain_limit=_sayi(env, "DRAIN_LIMIT_SECONDS", 1800.0, float, negatif_olamaz=True),
            base_program=env.get("BASE_PROGRAM", "").strip() or "sabit",
            main_program=env.get("MAIN_PROGRAM", "").strip() or "travis_yogun",
            side_program=env.get("SIDE_PROGRAM", "").strip() or "yan_yogun",
            control_mode=mod,
            sumo_binary=env.get("SUMO_BINARY", "").strip() or "sumo",
            cikti=cikti,
            kafka_bootstrap=bootstrap,
            topic_raw=env.get("TOPIC_RAW", "").strip() or "traffic.raw",
            topic_control=env.get("TOPIC_CONTROL", "").strip() or "traffic.control",
            topic_applied=env.get("TOPIC_APPLIED", "").strip() or "traffic.applied",
            **ek,
        )
