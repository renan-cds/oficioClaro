#!/usr/bin/env python3
"""Copia saídas do WebFetch (agent-tools) para data/catalog/fetched_text/."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FETCHED = ROOT / "data" / "catalog" / "fetched_text"
AGENT_TOOLS = Path("/home/ubuntu/.cursor/projects/workspace/agent-tools")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pairs", nargs="*", help="doc_id:source_path")
    args = parser.parse_args()
    FETCHED.mkdir(parents=True, exist_ok=True)
    copied = []
    for pair in args.pairs:
        doc_id, src = pair.split(":", 1)
        src_path = Path(src)
        dest = FETCHED / f"{doc_id}.txt"
        shutil.copy2(src_path, dest)
        copied.append({"document_id": doc_id, "dest": str(dest)})
    print(json.dumps({"copied": copied}, indent=2))


if __name__ == "__main__":
    main()