# Arquitetura — Ofício Claro

## Objetivo

Permitir que uma pessoa encontre atos do Diário Oficial do Município de Bauru:

- por **protocolo/processo** (paridade com o portal PMB);
- por **linguagem natural** sobre o corpus espelhado e indexado.

A fonte da verdade é o **PDF oficial**. O modelo de linguagem, quando usado, só reorganiza evidências já recuperadas.

## Restrição permanente

Custo: **R$ 0,00**. Processamento pesado é local-first. GitHub Pages hospeda apenas frontend estático.

## Fluxo de dados (visão geral)

```text
                    ┌─────────────────────────────────────┐
                    │  Portal PMB (diariooficial.aspx)   │
                    └──────────────┬──────────────────────┘
                                   │ POST busca (locate)
                                   ▼
PDFs oficiais ──► harvest ──► /data/raw ──► extração ──► chunks + identifiers
                                                          │
                                                          ▼
                                                    SQLite / FTS5
                                                          │
     Interface ──► /api/locate (protocolo) ────────────────┤
     Interface ──► /api/search (texto) ───────────────────► retrieval
                                                          │
                                                          ▼
                                              resposta determinística (+ Ollama opcional)
                                                          │
                                                          ▼
                                              validação + PDF #page=N
```

## Pipeline de ingestão

```text
PDFs oficiais
  → coleta (harvest_dom / lista explícita / import)
  → extração por página (PyMuPDF; OCR se necessário)
  → normalização conservadora
  → chunking (sem atravessar páginas)
  → índice SQLite/FTS5 + tabela identifiers
  → retrieval lexical (e híbrido na etapa 2)
```

## Duas APIs de consulta

Documentação operacional: **[busca-e-modos.md](busca-e-modos.md)**.

| API | Módulos principais |
|-----|-------------------|
| `/api/locate` | `pmb_search.py`, `locate.py` |
| `/api/search` | `query_parse.py`, `hybrid_search.py`, `ai_orchestrator.py`, `deterministic.py` |

## Três modos de deploy

### Produção Fly (`gru`)

- FastAPI + volume `/data`
- `OFICIO_PMB_SEARCH=1` — localizador com portal ao vivo
- FTS no espelho; Ollama desligado por padrão

### Modo local completo

- Frontend servido pelo FastAPI
- SQLite/FTS5 local
- Ollama opcional (`use_llm: true`)
- Harvest e locate PMB se a rede alcançar a prefeitura

### Modo público simplificado (GitHub Pages)

- Frontend estático
- Busca lexical no navegador (`frontend/js/static_search.js`) sobre `frontend/data/search_index.json`
- Sem LLM, sem PMB ao vivo, sem paridade de protocolo

## Etapas de desenvolvimento

| Etapa | Conteúdo |
|-------|----------|
| **1** | FTS5, identifiers, casos-ouro, validação, locate local |
| **1 + PMB** | Paridade portal em `/api/locate` (sem custo de API) |
| **2** | Embeddings e híbrido após `quality_report.acceptance == true` |
| **Corpus** | Harvest incremental — meta paridade de **arquivo** para o RAG |

## Contratos

Schemas em `schemas/`:

- `document.schema.json`
- `page.schema.json`
- `chunk.schema.json`
- `response.schema.json`

Listas de fontes: `data/sources.json`, merge `data/sources_merged.json`.