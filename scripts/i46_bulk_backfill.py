#!/usr/bin/env python3
"""Backfill I4/I6: reindex extracted JSONs from stamp offset in ONE process."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, "/app")
os.environ.setdefault("OFICIO_DATA_DIR", "/data")

from backend.indexing.incremental import index_extracted_document  # noqa: E402


def main() -> None:
    stamp = Path("/data/catalog/i46_backfill_offset.txt")
    log = Path("/data/catalog/i46_backfill.log")
    stamp.parent.mkdir(parents=True, exist_ok=True)
    paths = sorted(Path("/data/extracted").glob("dom_*.json"))
    offset = int(stamp.read_text().strip()) if stamp.is_file() else 0
    with log.open("a", encoding="utf-8") as f:
        f.write(f"BULK_START offset={offset} total={len(paths)} t={time.time()}\n")
        f.flush()
    print(f"BULK_START offset={offset} total={len(paths)}", flush=True)
    ok = err = 0
    t0 = time.time()
    for i, path in enumerate(paths[offset:], start=offset):
        try:
            index_extracted_document(path.stem)
            ok += 1
        except Exception as exc:  # noqa: BLE001
            err += 1
            with log.open("a", encoding="utf-8") as f:
                f.write(f"ERR {path.stem} {exc}\n")
                f.flush()
            print(f"ERR {path.stem} {exc}", flush=True)
        stamp.write_text(str(i + 1), encoding="utf-8")
        if (i + 1) % 10 == 0 or i == offset:
            msg = (
                f"progress {i + 1}/{len(paths)} ok={ok} err={err} "
                f"elapsed={int(time.time() - t0)}s"
            )
            with log.open("a", encoding="utf-8") as f:
                f.write(msg + "\n")
                f.flush()
            print(msg, flush=True)
    done = f"DONE ok={ok} err={err}"
    with log.open("a", encoding="utf-8") as f:
        f.write(done + "\n")
        f.flush()
    print(done, flush=True)


if __name__ == "__main__":
    main()
