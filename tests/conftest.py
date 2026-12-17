"""
Repo kökündeki testler: SUMO senaryo ve ağ dosyalarının regresyon testleri.
Çalıştırma (repo kökünden):  python -m pytest tests -q
Servis testleri kendi klasörlerinde (ör. services/sumo-bridge/tests).
"""
import shutil
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SUMO = REPO / "sumo"

pytest.importorskip("traci", reason="traci yok: SUMO_HOME/tools PYTHONPATH'te olmalı")
pytest.importorskip("sumolib", reason="sumolib yok: SUMO_HOME/tools PYTHONPATH'te olmalı")
if shutil.which("sumo") is None:
    pytest.skip("sumo programı PATH'te değil", allow_module_level=True)
