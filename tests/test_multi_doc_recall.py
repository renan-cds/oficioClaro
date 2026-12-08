"""Recall de várias citações do mesmo nome (espelho + merge)."""

from __future__ import annotations

import json
from pathlib import Path

from backend.retrieval.local_mirror_scan import scan_extracted_for_query
from backend.retrieval.retrieve import (
    _merge_evidences_by_doc,
    _unique_doc_count,
)


def test_merge_evidences_dedupes_by_document_id():
    a = [{"document_id": "dom_a", "text": "1"}, {"document_id": "dom_b", "text": "2"}]
    b = [{"document_id": "dom_a", "text": "dup"}, {"document_id": "dom_c", "text": "3"}]
    merged = _merge_evidences_by_doc(a, b, limit=10)
    assert [m["document_id"] for m in merged] == ["dom_a", "dom_b", "dom_c"]
    assert merged[0]["text"] == "1"


def test_unique_doc_count_ignores_duplicates():
    items = [
        {"document_id": "dom_a"},
        {"document_id": "dom_a"},
        {"source_url": "https://x/do_1.pdf#page=2"},
        {"source_url": "https://x/do_1.pdf#page=9"},
    ]
    assert _unique_doc_count(items) == 2


def test_mirror_scan_returns_multiple_renan_docs(tmp_path, monkeypatch):
    extracted = tmp_path / "extracted"
    extracted.mkdir()
    docs = {
        "dom_20260228_4099": (
            3,
            "Observação: Nomeação em virtude do(a) EXONERAÇÃO de RENAN COSTA DOS SANTOS, cargo efetivo",
        ),
        "dom_20231111_3768": (
            33,
            "o(a) Sr.(a) RENAN COSTA DOS SANTOS, portador(a) do RG",
        ),
        "dom_20231007_3755": (
            42,
            "9209296 RENAN COSTA DOS SANTOS 484.099.328-90 candidato",
        ),
        "dom_other_noise": (
            1,
            "Renan Eric da Silva e Victor da Costa e Wanderson dos Santos",
        ),
    }
    for doc_id, (page, text) in docs.items():
        payload = {
            "document_id": doc_id,
            "edition_label": doc_id,
            "source_url": f"https://example/{doc_id}.pdf",
            "pages": [{"page_number": page, "text": text}],
        }
        (extracted / f"{doc_id}.json").write_text(
            json.dumps(payload), encoding="utf-8"
        )

    monkeypatch.setenv("OFICIO_LOCAL_MIRROR_SCAN", "1")
    import backend.retrieval.local_mirror_scan as mirror_mod

    monkeypatch.setattr(mirror_mod, "EXTRACTED_DIR", Path(extracted))

    hits = scan_extracted_for_query("renan costa dos santos", limit=10)
    ids = {h["document_id"] for h in hits}
    assert "dom_20260228_4099" in ids
    assert "dom_20231111_3768" in ids
    assert "dom_20231007_3755" in ids
    assert "dom_other_noise" not in ids
    assert len(hits) >= 3

    exo = scan_extracted_for_query(
        "exoneração renan costa dos santos", limit=10
    )
    exo_ids = {h["document_id"] for h in exo}
    assert exo_ids == {"dom_20260228_4099"}
    assert len(exo) == 1
