#!/usr/bin/env python3
"""Constrói índice vetorial em lotes (etapa 2) — evita OOM na Fly 2GB."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from backend.indexing.database import connect, db_path
from backend.indexing.embeddings import META_PATH, MODEL_NAME, VECTOR_PATH
from backend.paths import INDEX_DIR


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    os.environ.setdefault("OFICIO_CLARO_STAGE2", "1")
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        print(json.dumps({"status": "error", "reason": "sentence-transformers ausente"}))
        raise SystemExit(2)

    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    if VECTOR_PATH.exists() and META_PATH.exists() and not args.force:
        meta = json.loads(META_PATH.read_text(encoding="utf-8"))
        print(json.dumps({"status": "skipped", **meta}, ensure_ascii=False))
        return

    conn = connect(db_path())
    try:
        rows = conn.execute(
            "SELECT chunk_id, text FROM chunks ORDER BY chunk_id"
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        print(json.dumps({"status": "empty"}))
        return

    model = SentenceTransformer(MODEL_NAME)
    ids: list[str] = []
    vectors: list[np.ndarray] = []
    batch_ids: list[str] = []
    batch_texts: list[str] = []

    def flush() -> None:
        nonlocal batch_ids, batch_texts
        if not batch_texts:
            return
        encoded = model.encode(
            batch_texts, show_progress_bar=False, normalize_embeddings=True
        )
        ids.extend(batch_ids)
        vectors.append(np.asarray(encoded, dtype=np.float32))
        batch_ids, batch_texts = [], []

    for row in rows:
        batch_ids.append(row["chunk_id"])
        batch_texts.append(row["text"] or "")
        if len(batch_texts) >= args.batch_size:
            flush()
    flush()

    matrix = np.vstack(vectors) if vectors else np.zeros((0, 384), dtype=np.float32)
    np.savez_compressed(VECTOR_PATH, ids=np.array(ids, dtype=object), vectors=matrix)
    meta = {
        "status": "ok",
        "model": MODEL_NAME,
        "chunks": len(ids),
        "dim": int(matrix.shape[1]) if matrix.size else 0,
    }
    META_PATH.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    main()
