"""Caminhos canônicos do projeto (local-first, custo R$ 0,00)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
EXTRACTED_DIR = DATA_DIR / "extracted"
PROCESSED_DIR = DATA_DIR / "processed"
INDEX_DIR = DATA_DIR / "index"
SOURCES_PATH = DATA_DIR / "sources.json"
SCHEMAS_DIR = ROOT / "schemas"
TESTS_DIR = ROOT / "tests"

for _path in (RAW_DIR, EXTRACTED_DIR, PROCESSED_DIR, INDEX_DIR):
    _path.mkdir(parents=True, exist_ok=True)
