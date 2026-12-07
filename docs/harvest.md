# Coleta em massa — Diário Oficial (domínio prefeitura)

## Escopo

Plano completo de cobertura, lacunas por ano e rotina Fly: **[corpus_e_harvest.md](corpus_e_harvest.md)**.

- **Domínio:** `www2.bauru.sp.gov.br` (listagens em `/juridico/diariooficial.aspx`).
- **PDFs:** `arquivos/sist_diariooficial/{ano}/{mes}/do_{AAAAMMDD}_{edicao}.pdf` e `do_*_especial_*.pdf`.
- **Custo:** R$ 0 — respeite pausas (`--delay`); não paralelizar agressivamente.

## Passo a passo

### 1. Descoberta (só metadados)

Na rede que alcança o portal:

```bash
python scripts/harvest_dom.py --discover --from-year 2010 --to-year 2026
```

Inventário: `data/catalog/dom_inventory.json` (não versionado).

Listagens salvas manualmente ou via captura:

```bash
python scripts/ingest_listing_markdown.py data/catalog/html/2024-01.md --year 2024 --month 1
```

### 2. Download em lote

```bash
python scripts/harvest_dom.py --download --max 500 --delay 0.4
```

### 3. Índice unificado

```bash
python scripts/harvest_dom.py --write-merged-sources
python scripts/run_pipeline.py --sources data/sources_merged.json --skip-download
```

Casos-ouro continuam em `data/sources.json`; o merge não remove goldens.

## Escopos no portal

Antes de ampliar além do DO, rode `python scripts/portal_diagnosis.py` e leia [portal_diagnosis.md](portal_diagnosis.md) e `data/catalog/portal_seeds.json` (ex.: `tudo_do`, `tudo_juridico_portal`).

## Limitação desta cloud

`curl`/VM podem sofrer **timeout SSL** no portal; o harvest precisa rodar **no seu PC** ou em ambiente com acesso estável. A descoberta via listagem mensal já está implementada — basta executar lá.

## Tamanho esperado

Cerca de **3 edições/semana** (ter/qui/sáb) ⇒ **~150 PDFs/ano**. Escopo mínimo do produto: **`--from-year 2017`** (~1 400 PDFs). Expanda para 2003 só se precisar histórico completo.