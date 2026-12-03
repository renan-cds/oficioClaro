"""Embeddings locais — habilitados só após aceite da etapa 1."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from backend.indexing.database import connect, db_path
from backend.paths import INDEX_DIR, PROCESSED_DIR

MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"
VECTOR_PATH = INDEX_DIR / "chunk_vectors.npz"
META_PATH = INDEX_DIR / "chunk_vectors.meta.json"


def _quality_acceptance() -> bool:
    report_path = PROCESSED_DIR / "quality_report.json"
    if not report_path.exists():
        return False
    report = json.loads(report_path.read_text(encoding="utf-8"))
    return bool(report.get("acceptance"))


def hybrid_search_enabled() -> bool:
    if os.getenv("OFICIO_CLARO_STAGE2", "auto") == "0":
        return False
    if os.getenv("OFICIO_CLARO_STAGE2") == "1":
        return True
    return _quality_acceptance()


def _load_model():
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError(
            "sentence-transformers não instalado. Use requirements-embeddings.txt"
        ) from exc
    return SentenceTransformer(MODEL_NAME)


def build_vector_index(*, force: bool = False) -> dict[str, Any]:
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    if VECTOR_PATH.exists() and META_PATH.exists() and not force:
        meta = json.loads(META_PATH.read_text(encoding="utf-8"))
        return {"status": "skipped", **meta}

    model = _load_model()
    conn = connect(db_path())
    try:
        rows = conn.execute(
            "SELECT chunk_id, text FROM chunks ORDER BY chunk_id"
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        return {"status": "empty", "chunks": 0}

    texts = [row["text"] for row in rows]
    ids = [row["chunk_id"] for row in rows]
    import numpy as np

    vectors = model.encode(texts, show_progress_bar=False, normalize_embeddings=True)
    np.savez_compressed(VECTOR_PATH, ids=np.array(ids, dtype=object), vectors=vectors)
    meta = {"model": MODEL_NAME, "chunks": len(ids), "path": str(VECTOR_PATH)}
    META_PATH.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return {"status": "ok", **meta}


def search_vector_embeddings(
    question: str,
    *,
    limit: int = 10,
    municipality: str | None = "Bauru",
    **_filters: Any,
) -> list[dict[str, Any]]:
    if not hybrid_search_enabled():
        raise RuntimeError("Busca vetorial desabilitada.")

    if not VECTOR_PATH.exists():
        build_vector_index()

    import numpy as np

    archive = np.load(VECTOR_PATH, allow_pickle=True)
    ids = archive["ids"].tolist()
    vectors = archive["vectors"]
    model = _load_model()
    query_vec = model.encode([question], normalize_embeddings=True)[0]

    scores = vectors @ query_vec
    top_idx = np.argsort(scores)[::-1][: limit * 3]

    conn = connect(db_path())
    try:
        results: list[dict[str, Any]] = []
        for idx in top_idx:
            chunk_id = ids[int(idx)]
            row = conn.execute(
                """
                SELECT c.*, d.page_count
                FROM chunks c
                JOIN documents d ON d.document_id = c.document_id
                WHERE c.chunk_id = ?
                """,
                (chunk_id,),
            ).fetchone()
            if row is None:
                continue
            if municipality and row["municipality"] != municipality:
                continue
            item = dict(row)
            item["score"] = float(scores[int(idx)])
            item["pdf_url"] = f"{item['source_url']}#page={item['page_number']}"
            results.append(item)
            if len(results) >= limit:
                break
        return results
    finally:
        conn.close()


def embed_texts(texts: list[str], model_name: str | None = None) -> Any:
    model = _load_model() if model_name is None else _load_model()
    return model.encode(texts, normalize_embeddings=True)