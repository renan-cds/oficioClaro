# Implantação

Guia operacional das etapas 0–3 (custo R$ 0).

## Checklist

| Etapa | Entregável | Comando / artefato |
| --- | --- | --- |
| 0 | Interface + fluxo | `frontend/` (protocolo → `/api/locate`) |
| 1 | Índice lexical + aceite | `python scripts/run_pipeline.py` → `quality_report.json` |
| 1c | Localizador PMB | `backend/ingestion/pmb_search.py` — [busca-e-modos.md](busca-e-modos.md) |
| 1b | Avaliação automática | `python scripts/run_eval.py` → `eval_report.json` |
| 2 | Embeddings + híbrido | após `acceptance: true` ou `OFICIO_CLARO_STAGE2=1` |
| 3 | Discovery | `docs/discovery.md` (pipeline sem `--skip-discovery`) |
| Público | GitHub Pages | `.github/workflows/pages.yml` + `frontend/data/` |

## Um comando (local)

```bash
chmod +x scripts/deploy_all.sh
./scripts/deploy_all.sh
```

- Tenta PDFs oficiais; cai em fixtures se o portal falhar.
- Roda avaliação (`run_eval.py`).
- Exporta `frontend/data/search_index.json` para modo estático.
- Etapa 2: `OFICIO_CLARO_STAGE2=1 ./scripts/deploy_all.sh` (com `requirements-embeddings.txt`).

## Modo completo (API + Ollama)

```bash
./scripts/ia_up.sh
```

Ver [infra-decisao.md](infra-decisao.md) (stack R$ 0 BR), [hospedagem.md](hospedagem.md), [deploy-vps.md](deploy-vps.md) e [frontend-review.md](frontend-review.md).

## Modo público (GitHub Pages)

1. Ative **GitHub Pages** (Source: GitHub Actions) no repositório.
2. Faça merge na `main` ou dispare o workflow **pages** manualmente.
3. O site usa busca no navegador (`js/static_search.js`) quando não há API.

Para forçar estático localmente: `http://127.0.0.1:8000/?static=1` (com índice exportado).

## Aceite oficial da etapa 1

`acceptance: true` só com PDFs **oficiais** (não fixtures).

**Download pelo portal** (rede que alcança `www2.bauru.sp.gov.br`):

```bash
python scripts/run_pipeline.py
python scripts/run_eval.py
```

**PDFs já obtidos manualmente** (3 casos-ouro):

```bash
python scripts/import_official_pdfs.py caminho/do_20170314*.pdf caminho/do_20230914*.pdf caminho/do_20240203*.pdf
python scripts/run_pipeline.py --skip-download --skip-discovery
python scripts/run_eval.py
```

Quando `acceptance` for verdadeiro, o pipeline liga embeddings e pode
reexportar sem `--demo`.

## API em produção

| Rota | Função |
|------|--------|
| `POST /api/search` | Perguntas — espelho FTS |
| `GET/POST /api/locate` | Protocolos — paridade PMB (`OFICIO_PMB_SEARCH=1` na Fly) |

Smoke: `./scripts/smoke_api.sh https://oficio-claro-bauru.fly.dev`

## Limitações conhecidas

- Cloud Agents podem falhar no SSL do portal Bauru; harvest e testes PMB na **Fly gru** ou no PC.
- Pages não hospeda FastAPI, SQLite, locate PMB nem Ollama — apenas UI + índice JSON.
- LLM permanece opcional e local.