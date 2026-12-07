# Ofício Claro

Busca de atos do **Diário Oficial do Município de Bauru**, com citação ao PDF oficial.

> Ofício certo na hora da demanda — protocolos como no portal PMB; perguntas no espelho indexado.

Projeto acadêmico (UNESP · Sistemas de Informação).  
**Custo operacional: R$ 0,00.**

**Produção:** https://oficio-claro-bauru.fly.dev/

## Como funciona (resumo)

1. **Protocolo / processo** (5+ dígitos, ex. `37135`) → **`/api/locate`**: mesma listagem do [portal oficial](https://www2.bauru.sp.gov.br/juridico/diariooficial.aspx), links PDF PMB (**R$ 0**, sem API paga). A UI faz isso automaticamente.
2. **Pergunta em texto** (ex. `pregão`, `decreto 17.052`) → **`/api/search`**: FTS5 (e opcionalmente híbrido/Ollama) só sobre o **espelho** baixado e indexado na Fly (~centenas de edições; corpus parcial).

Detalhes, variáveis de ambiente e integração: **[docs/busca-e-modos.md](docs/busca-e-modos.md)**.

## Estado atual (dez/2025)

| Área | Situação |
|------|----------|
| **Localizador PMB** | Produção — ex. `37135` → 18 resultados alinhados ao site |
| **Índice na Fly** | Parcial — `scope_note` lista ~258 edições e lacunas por ano |
| **Etapa 1** | Pipeline, casos-ouro, identifiers, validação determinística |
| **Etapa 2** | Embeddings/híbrido **após** `acceptance: true` nos PDFs oficiais |
| **Harvest** | Contínuo no volume `/data` — ver [docs/corpus_e_harvest.md](docs/corpus_e_harvest.md) |
| **GitHub Pages** | Demo estática — sem PMB ao vivo nem API |

Casos-ouro (aceite da etapa 1 com PDFs **oficiais**, não fixtures):

1. Decreto Municipal 17.052/2023 (edição 3745, p. 2)
2. Portaria GS 87/2024 (edição 3800, p. 14)
3. Decreto Municipal 13.355/2017 (edição 2803, p. 1)

## Estrutura

```text
frontend/          Interface (API ou modo estático)
backend/           Ingestão, índice, retrieval, API (search + locate)
data/              Fontes versionadas + artefatos locais (gitignored)
schemas/           Contratos JSON
tests/             Casos-ouro, PMB parser, pytest
docs/              Arquitetura, busca, harvest, implantação
scripts/           Pipeline, harvest, deploy
```

## Setup (local)

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Python 3.11+ recomendado.

## Pipeline da etapa 1

```bash
python scripts/run_pipeline.py
```

Gera `data/processed/quality_report.json`, índice `data/index/oficio_claro.db` e, no CI, fixtures com seis PDFs de teste.

Portal inacessível: importe PDFs e pule download:

```bash
python scripts/import_official_pdfs.py /caminho/do_*.pdf ...
python scripts/run_pipeline.py --skip-download
```

Fixtures **só para CI/dev**:

```bash
python scripts/run_pipeline.py --use-fixtures --skip-discovery
```

## API e interface

```bash
uvicorn backend.api.main:app --reload --app-dir .
```

| Endpoint | Uso |
|----------|-----|
| `GET /` | Interface |
| `GET /api/health` | Status + Ollama |
| `POST /api/search` | Perguntas em texto (`query`, `fast`, `use_llm`) |
| `GET/POST /api/locate` | Protocolo (`q`) — consulta PMB se `OFICIO_PMB_SEARCH=1` |
| `GET /api/pdf/{document_id}` | PDF espelhado em `data/raw` |

Ollama é opcional (`use_llm: true`). Na Fly o padrão é resposta **determinística** validada contra o índice.

## Modo IA (local)

```bash
chmod +x scripts/ia_up.sh
./scripts/ia_up.sh
```

Variáveis: `OFICIO_CLARO_AUTO_LLM`, `OFICIO_PMB_SEARCH`, `OFICIO_CLARO_FAST_SEARCH` — ver [docs/busca-e-modos.md](docs/busca-e-modos.md).

## Testes

```bash
python scripts/run_pipeline.py --use-fixtures --skip-discovery
pytest -q
./scripts/smoke_api.sh http://127.0.0.1:8000
```

## Princípios

- Fonte da verdade = PDF oficial (`#page=N` quando há página no espelho)
- Sem evidência → recusar ou pedir esclarecimento
- Sem APIs pagas como dependência
- PDFs e índices grandes ficam fora do Git

## Implantação

- **Fly (produção):** [deploy/fly/README.md](deploy/fly/README.md), [docs/hospedagem.md](docs/hospedagem.md)
- **Pages (demo):** [docs/implantacao.md](docs/implantacao.md)
- **Harvest:** [docs/harvest.md](docs/harvest.md), [docs/corpus_e_harvest.md](docs/corpus_e_harvest.md)

```bash
chmod +x scripts/deploy_all.sh
./scripts/deploy_all.sh
```

## Documentação

- **[Busca, APIs e modos](docs/busca-e-modos.md)** — leia primeiro
- [Arquitetura](docs/architecture.md)
- [Corpus e harvest](docs/corpus_e_harvest.md)
- [Decisões (ADR)](docs/decisions.md)
- [Infra R$ 0 BR](docs/infra-decisao.md)
- [Avaliação](docs/evaluation.md)
- [Plano completo (visão longo prazo)](docs/plano_completo_oficio_claro.md)