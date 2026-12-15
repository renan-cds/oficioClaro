"""Download controlado dos PDFs oficiais (lista explícita)."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from backend.ingestion.metadata import SourceDocument, load_sources
from backend.paths import RAW_DIR

PDF_MAGIC = b"%PDF"
DEFAULT_TIMEOUT = httpx.Timeout(120.0, connect=30.0)
FAILURES_PATH = RAW_DIR / "failures.json"


class DownloadError(Exception):
    """Falha ao baixar ou validar um PDF oficial."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_pdf(data: bytes) -> bool:
    return data.startswith(PDF_MAGIC)


def _manifest_path(raw_dir: Path) -> Path:
    return raw_dir / "manifest.json"


def load_manifest(raw_dir: Path | None = None) -> dict[str, Any]:
    path = _manifest_path(raw_dir or RAW_DIR)
    if not path.exists():
        return {"documents": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_manifest(manifest: dict[str, Any], raw_dir: Path | None = None) -> None:
    path = _manifest_path(raw_dir or RAW_DIR)
    path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def load_failures(raw_dir: Path | None = None) -> list[dict[str, Any]]:
    path = (raw_dir or RAW_DIR) / "failures.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def log_failure(entry: dict[str, Any], raw_dir: Path | None = None) -> None:
    target_dir = raw_dir or RAW_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / "failures.json"
    failures = load_failures(target_dir)
    failures.append({**entry, "logged_at": datetime.now(timezone.utc).isoformat()})
    path.write_text(json.dumps(failures, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _request_pdf(http: httpx.Client, url: str) -> httpx.Response:
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            response = http.get(url)
            return response
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt == 0:
                continue
            raise
    raise RuntimeError("unreachable") from last_error


def download_pdf(
    source: SourceDocument,
    *,
    raw_dir: Path | None = None,
    client: httpx.Client | None = None,
    force: bool = False,
) -> dict[str, Any]:
    target_dir = raw_dir or RAW_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / source.filename
    manifest = load_manifest(target_dir)
    existing = manifest.get("documents", {}).get(source.document_id)

    if (
        not force
        and existing
        and existing.get("status") in {"downloaded", "skipped"}
        and target_path.exists()
        and existing.get("sha256") == sha256_file(target_path)
    ):
        return {
            **existing,
            "document_id": source.document_id,
            "status": "skipped",
            "reason": "hash_already_registered",
            "path": str(target_path),
        }

    owns_client = client is None
    if client is None:
        from backend.ingestion.pmb_proxy import build_pmb_client

        http = build_pmb_client(timeout=DEFAULT_TIMEOUT, follow_redirects=True)
    else:
        http = client
    try:
        response = _request_pdf(http, source.source_url)
        if response.status_code != 200:
            raise DownloadError(
                f"{source.document_id}: HTTP {response.status_code} em {source.source_url}"
            )

        content_type = response.headers.get("content-type", "").lower()
        data = response.content
        if not is_pdf(data):
            raise DownloadError(
                f"{source.document_id}: resposta não é PDF "
                f"(content-type={content_type!r}, magic={data[:8]!r})"
            )

        digest = sha256_bytes(data)
        target_path.write_bytes(data)
        record = {
            "document_id": source.document_id,
            "role": source.role,
            "publication_type": source.publication_type,
            "edition": source.edition,
            "edition_label": source.edition_label,
            "publication_date": source.publication_date,
            "source_url": source.source_url,
            "sha256": digest,
            "bytes": len(data),
            "local_path": str(target_path),
            "collected_at": datetime.now(timezone.utc).isoformat(),
            "status": "downloaded",
        }
        manifest.setdefault("documents", {})[source.document_id] = record
        save_manifest(manifest, target_dir)
        return record
    except Exception as exc:
        failure = {
            "document_id": source.document_id,
            "role": source.role,
            "status": "failed",
            "source_url": source.source_url,
            "error": str(exc),
            "failed_at": datetime.now(timezone.utc).isoformat(),
        }
        log_failure(failure, target_dir)
        manifest.setdefault("documents", {})[source.document_id] = failure
        save_manifest(manifest, target_dir)
        raise
    finally:
        if owns_client:
            http.close()


def download_all(
    *,
    raw_dir: Path | None = None,
    force: bool = False,
    sources_path: Path | None = None,
) -> dict[str, Any]:
    """Baixa todos os PDFs da lista; não interrompe no primeiro erro."""
    results: list[dict[str, Any]] = []
    golden_failed = False
    any_failed = False
    sources = load_sources(sources_path)
    with httpx.Client(timeout=DEFAULT_TIMEOUT, follow_redirects=True) as client:
        for source in sources:
            try:
                results.append(
                    download_pdf(
                        source,
                        raw_dir=raw_dir,
                        client=client,
                        force=force,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                any_failed = True
                if source.is_golden:
                    golden_failed = True
                results.append(
                    {
                        "document_id": source.document_id,
                        "role": source.role,
                        "status": "failed",
                        "source_url": source.source_url,
                        "error": str(exc),
                        "failed_at": datetime.now(timezone.utc).isoformat(),
                    }
                )
    return {
        "results": results,
        "golden_failed": golden_failed,
        "any_failed": any_failed,
    }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Baixa os PDFs oficiais da etapa 1.")
    parser.add_argument("--force", action="store_true", help="Força redownload.")
    args = parser.parse_args()
    payload = download_all(force=args.force)
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()