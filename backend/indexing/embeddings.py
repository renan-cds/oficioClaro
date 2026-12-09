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

_MODEL: Any = None
_VECTOR_ARCHIVE: tuple[list[str], Any] | None = None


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
    global _MODEL
    if _MODEL is not None:
        return _MODEL
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError(
            "sentence-transformers não instalado. Use requirements-embeddings.txt"
        ) from exc
    _MODEL = SentenceTransformer(MODEL_NAME)
    return _MODEL


def _load_vector_archive() -> tuple[list[str], Any]:
    global _VECTOR_ARCHIVE
    if _VECTOR_ARCHIVE is not None:
        return _VECTOR_ARCHIVE
    import numpy as np

    if not VECTOR_PATH.exists():
        build_vector_index()
    # allow_pickle=False evita RCE se o arquivo no volume for trocado.
    # ids são salvos como unicode fixo (não object/pickle).
    try:
        archive = np.load(VECTOR_PATH, allow_pickle=False)
        ids = archive["ids"].tolist()
        vectors = archive["vectors"]
    except (ValueError, OSError, KeyError):
        # Arquivo legado com dtype=object — reconstrói se possível.
        archive = np.load(VECTOR_PATH, allow_pickle=True)
        ids = [str(x) for x in archive["ids"].tolist()]
        vectors = archive["vectors"]
        try:
            np.savez_compressed(
                VECTOR_PATH,
                ids=np.array(ids, dtype="U128"),
                vectors=vectors,
            )
        except OSError:
            pass
    _VECTOR_ARCHIVE = (ids, vectors)
    return _VECTOR_ARCHIVE


def warmup_embedding_index() -> dict[str, Any]:
    """Pré-carrega modelo e matriz de vetores (startup da API)."""
    if not hybrid_search_enabled():
        return {"status": "skipped", "reason": "stage2_disabled"}
    try:
        from sentence_transformers import SentenceTransformer  # noqa: F401
    except ImportError:
        # Imagem de produção sem requirements-embeddings.txt — busca só FTS5.
        return {"status": "skipped", "reason": "embeddings_not_installed"}
    if not VECTOR_PATH.exists():
        try:
            return build_vector_index()
        except RuntimeError as exc:
            if "sentence-transformers" in str(exc):
                return {"status": "skipped", "reason": "embeddings_not_installed"}
            raise
    _load_model()
    ids, vectors = _load_vector_archive()
    return {"status": "warm", "chunks": len(ids), "dim": int(vectors.shape[1])}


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
    np.savez_compressed(VECTOR_PATH, ids=np.array(ids, dtype="U128"), vectors=vectors)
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

    ids, vectors = _load_vector_archive()
    model = _load_model()
    query_vec = model.encode([question], normalize_embeddings=True)[0]

    scores = vectors @ query_vec
    top_idx = np.argsort(scores)[::-1][: limit * 4]

    chunk_order: list[tuple[str, float]] = []
    for idx in top_idx:
        chunk_id = str(ids[int(idx)])
        chunk_order.append((chunk_id, float(scores[int(idx)])))
    if not chunk_order:
        return []

    conn = connect(db_path())
    try:
        placeholders = ",".join("?" * len(chunk_order))
        chunk_ids = [cid for cid, _ in chunk_order]
        rows = conn.execute(
            f"""
            SELECT c.*, d.page_count
            FROM chunks c
            JOIN documents d ON d.document_id = c.document_id
            WHERE c.chunk_id IN ({placeholders})
            """,
            chunk_ids,
        ).fetchall()
        by_id = {row["chunk_id"]: dict(row) for row in rows}
        results: list[dict[str, Any]] = []
        for chunk_id, score in chunk_order:
            row = by_id.get(chunk_id)
            if row is None:
                continue
            if municipality and row.get("municipality") != municipality:
                continue
            item = dict(row)
            item["score"] = score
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