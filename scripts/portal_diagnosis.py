#!/usr/bin/env python3
"""Gera portal_diagnosis.json e docs/portal_diagnosis.md."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.ingestion.portal_diagnosis import build_report, write_report


def main() -> None:
    report = build_report()
    json_path, md_path = write_report(report)
    print(json.dumps({"json": str(json_path), "md": str(md_path), "probes": len(report["probes"])}, indent=2))


if __name__ == "__main__":
    main()