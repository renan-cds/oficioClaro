#!/usr/bin/env python3
"""Atualiza tabela identifiers a partir de data/extracted (sem reindex FTS completo)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.indexing.database import refresh_identifiers_index  # noqa: E402


def main() -> None:
    result = refresh_identifiers_index()
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()