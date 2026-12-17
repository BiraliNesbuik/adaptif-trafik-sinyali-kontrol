"""
Ortak test hazırlığı: gerçek SUMO'yu gerçek ağ ve senaryolarla başlatır.

Neden sahte (mock) TraCI değil: bridge'in asıl riski SUMO'nun nasıl davrandığı
(hangi şerit hangi fazda yeşil, setProgram ne yapıyor). Bunu ancak gerçek SUMO söyler.
SUMO kurulu değilse testler açık bir mesajla atlanır.
"""
import itertools
import os
import shutil
from pathlib import Path

import pytest

# Repo içinden çalışırken sumo/ klasörü üç üst dizinde; Docker konteynerinde /sumo'ya bağlanır (SUMO_DIR=/sumo)
SUMO_DIR = Path(os.environ.get("SUMO_DIR") or Path(__file__).resolve().parents[3] / "sumo")
SENARYO = SUMO_DIR / "scenarios"
NORMAL = SENARYO / "normal" / "normal.sumocfg"
SURGE = SENARYO / "surge" / "surge.sumocfg"
AG = SUMO_DIR / "network" / "travis.net.xml.gz"

TLS_IDS = ["152658372", "152700529", "152230533"]  # McGowen, Webster, Gray

traci = pytest.importorskip("traci", reason="traci yok: SUMO_HOME/tools PYTHONPATH'te olmalı")
if shutil.which("sumo") is None:
    pytest.skip("sumo programı PATH'te değil", allow_module_level=True)

_sayac = itertools.count()


def sumo_baslat(cfg, seed=1):
    """Her teste ayrı etiketli bağlantı: testler birbirinin SUMO'suna karışmasın."""
    etiket = f"test{next(_sayac)}"
    traci.start(["sumo", "-c", str(cfg), "--seed", str(seed), "--no-step-log", "--no-warnings"], label=etiket)
    return traci.getConnection(etiket)


@pytest.fixture
def conn():
    c = sumo_baslat(NORMAL)
    yield c
    c.close()


@pytest.fixture(scope="session")
def ag():
    import sumolib

    return sumolib.net.readNet(str(AG))
