# Ofício Claro

Busca de atos do **Diário Oficial do Município de Bauru** a partir de
perguntas em linguagem natural, com citação obrigatória ao PDF oficial.

> Ofício certo na hora da demanda, sem depender do site oficial e do improviso.

Projeto acadêmico (UNESP · Sistemas de Informação).  
**Custo operacional: R$ 0,00.**

## Estado atual

Pipeline da **etapa 1** com **seis PDFs explícitos** (três casos-ouro +
três edições de novembro/2026, inclusive edição especial `especial_33`):

Casos-ouro (único aceite):

1. Decreto Municipal 17.052/2023 (edição 3745, página 2)
2. Portaria GS 87/2024 (edição 3800, página 14)
3. Decreto Municipal 13.355/2017 (edição 2803, página 1)

Embeddings e busca híbrida só ligam quando `data/processed/quality_report.json`
marca `acceptance: true` nos **PDFs oficiais** (fixtures não contam).

## Estrutura

```text
frontend/          Interface local / futura publicação estática
backend/           Ingestão, processamento, índice, retrieval, API
data/              Fontes versionadas + artefatos locais (gitignored)
schemas/           Contratos JSON
tests/             Casos-ouro, falhas e testes automatizados
docs/              Arquitetura, decisões e avaliação
scripts/           Pipeline reproduzível
```

## Setup (local)

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Python 3.11+ recomendado.

## Pipeline da etapa 1

Um comando baixa os três PDFs oficiais, extrai texto por página, gera
chunks e constrói o índice SQLite/FTS5:

```bash
python scripts/run_pipeline.py
```

Gera também `data/processed/quality_report.json` (aceite automático nos
casos-ouro) e `docs/discovery.md` (um GET na listagem do portal, sem baixar
histórico). Use `--skip-discovery` no CI.

Se o portal oficial estiver inacessível, importe os PDFs que você já baixou:

```bash
python scripts/import_official_pdfs.py /caminho/do_*.pdf ...
python scripts/run_pipeline.py --skip-download
```

Fixtures **só para CI/dev**:

```bash
python scripts/run_pipeline.py --use-fixtures --skip-discovery
```

Artefatos locais (não versionados):

- `data/raw/` — PDFs originais
- `data/extracted/` — JSON por edição
- `data/processed/chunks.json`
- `data/index/oficio_claro.db`

## Modo IA (um comando)

Tenta baixar PDFs oficiais; se falhar, usa fixtures; sobe API com **Ollama** quando instalado:

```bash
chmod +x scripts/ia_up.sh
./scripts/ia_up.sh
```

Variáveis: `OFICIO_CLARO_AUTO_LLM=0` na API (busca rápida; use `use_llm: true` no POST para reescrever com Ollama), `OFICIO_CLARO_FAST_SEARCH=0` + `fast: false` no POST para híbrido vetorial, `OFICIO_CLARO_OLLAMA_MODEL=tinyllama`.

## API e interface

```bash
uvicorn backend.api.main:app --reload --app-dir .
```

- Interface: http://127.0.0.1:8000/
- Health: http://127.0.0.1:8000/api/health
- Busca: `POST /api/search` com `{"query": "..."}`

Ollama é opcional (`use_llm: true`). O padrão é resposta determinística
validada contra o índice — sem inventar número, edição ou página.

## Testes

```bash
python scripts/run_pipeline.py
pytest -q
```

## Princípios

- Fonte da verdade = PDF oficial (`#page=N`)
- Sem evidência → recusar ou pedir esclarecimento
- Sem APIs pagas, créditos promocionais ou free tiers frágeis como dependência
- PDFs e índices grandes ficam fora do Git

## Implantação completa

```bash
chmod +x scripts/deploy_all.sh
./scripts/deploy_all.sh
```

Gera índice estático em `frontend/data/` (GitHub Pages), roda `run_eval.py` e
opcionalmente etapa 2 com `OFICIO_CLARO_STAGE2=1`. Ver [implantacao.md](docs/implantacao.md).

## 100% autônomo na VM (sem seu PC)

O agente pode indexar o portal via **WebFetch** (texto) + PDFs que você anexar. Ver [docs/autonomous_vm.md](docs/autonomous_vm.md).

```bash
./scripts/autonomous_vm.sh   # ou ./scripts/ia_up.sh
```

## Coleta em massa (corpus histórico)

Veja [docs/harvest.md](docs/harvest.md). Resumo:

```bash
python scripts/harvest_dom.py --discover --from-year 2015 --to-year 2026
python scripts/harvest_dom.py --download --max 300
python scripts/harvest_dom.py --write-merged-sources
python scripts/run_pipeline.py --sources data/sources_merged.json
```

## Documentação

- [Arquitetura](docs/architecture.md)
- [Decisões](docs/decisions.md)
- [Avaliação](docs/evaluation.md)
- [Implantação](docs/implantacao.md)
