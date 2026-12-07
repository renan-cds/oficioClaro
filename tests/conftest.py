"""Configuração de testes: import do pacote + sem rede PMB por padrão."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _disable_pmb_network_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Testes unitários não devem POST no portal (timeout / flaky)."""
    if os.getenv("OFICIO_PMB_SEARCH_FORCE") == "1":
        return
    monkeypatch.setenv("OFICIO_PMB_SEARCH", "0")
