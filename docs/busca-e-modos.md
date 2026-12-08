# Busca, APIs e modos de operação

Referência única para como a aplicação se comporta em **produção** e em **dev**. Custo operacional: **R$ 0**.

Plano de engenharia e diagnóstico: [diagnostico_e_plano_busca_universal.md](diagnostico_e_plano_busca_universal.md).

**Pipeline unificado:** `classify()` → `retrieve()` → validação por `provenance` (`pmb` | `local`). Políticas em `backend/retrieval/match_policy.py` e `query_router.py`.

| Rota | Uso |
|------|-----|
| `POST /api/query` | Unificada (protocolo → locate; texto → search) |
| `POST /api/search/stream` | SSE com etapas reais (`stage` → `result`) |
| Enrich PDF | Se HTML do PMB não tem o sobrenome, lê JSON/PDF em `/data` (`OFICIO_PMB_ENRICH=1`) |

## URL de produção

- **API + interface:** https://oficio-claro-bauru.fly.dev/
- **Demo estática (sem API):** https://renan-cds.github.io/oficioClaro/

## Duas rotas, dois propósitos

| Entrada do usuário | Rota HTTP | Fonte dos resultados |
|-------------------|-----------|----------------------|
| **5 ou mais dígitos** (protocolo/processo, ex. `37135`) | `GET/POST /api/locate` | **Portal PMB ao vivo** (mesmo POST do site) + metadado do espelho local |
| **Texto / pergunta** (ex. `pregão`, `renan costa dos santos`) | `POST /api/search` | **Espelho FTS** primeiro; se a frase não aparece no top local, consulta o **portal PMB** (`mode: search_pmb`) |

A interface (`frontend/js/search.js`) envia protocolos para `/api/locate` automaticamente (**não** deve forçar `apiUrl` para `/api/search` — isso quebrava `37135`). Integrações externas devem fazer o mesmo para **paridade com o portal**.

### Localizador (`/api/locate`)

- Implementação: `backend/ingestion/pmb_search.py` + `backend/retrieval/locate.py`.
- Variável: `OFICIO_PMB_SEARCH=1` (padrão). Use `0` onde a rede **não** alcança `www2.bauru.sp.gov.br` (ex. algumas VMs de cloud fora do BR).
- Campos úteis na resposta: `mode` (`locator_pmb` ou `locator`), `pmb_hit_count`, `local_hit_count`, `hit_count`, `acts[].source_url` (PDF oficial PMB).
- Exemplo:

```bash
curl -sS 'https://oficio-claro-bauru.fly.dev/api/locate?q=37135' | jq '{mode,pmb_hit_count,local_hit_count,hit_count}'
```

Esperado em produção (Fly `gru`): `pmb_hit_count: 18` para `37135`.

### Busca lexical / RAG (`/api/search`)

- Orquestração: `backend/generation/ai_orchestrator.py`.
- Padrão Fly: `fast: true` (só FTS5), `OFICIO_CLARO_AUTO_LLM=0` (sem Ollama na nuvem — VM 2GB + auto-stop; ver ADR-013).
- Ollama opcional em máquina maior: `OFICIO_CLARO_AUTO_LLM=1`, `OFICIO_CLARO_LLM_MODE=polish|full`, opcionalmente `OFICIO_CLARO_OLLAMA_URL=http://host:11434`.
- Se a pergunta for interpretada como **protocolo** (5+ dígitos) nesta rota, o backend usa apenas o **espelho local** (`locate_as_evidences`), não o portal — prefira `/api/locate`.
- Filtros opcionais: `edition`, `year`, `municipality`.
- `scope_note` na resposta declara quantas edições estão no índice e lacunas por ano.

```bash
curl -sS https://oficio-claro-bauru.fly.dev/api/search \
  -H 'Content-Type: application/json' \
  -d '{"query":"pregão","limit":3,"fast":true,"use_llm":false}' | jq '.scope_note'
```

## Edição DOM vs protocolo

| Tipo | Exemplo | Onde buscar |
|------|---------|-------------|
| **Edição** do diário | `3745`, `edição 3800` | `/api/search` (FTS + filtros); até 4 dígitos isolados não viram protocolo |
| **Protocolo / processo** | `37135` | `/api/locate` (paridade PMB) |

Regras: `backend/retrieval/query_parse.py`.

## Espelho local (harvest)

O RAG e o complemento `local_hit_count` dependem de PDFs em `/data` (Fly) ou `data/` (local):

- Descoberta/download: `scripts/harvest_dom.py`, `scripts/fly_harvest_cycle.sh`
- Plano de cobertura: [corpus_e_harvest.md](corpus_e_harvest.md)

Estado típico na Fly: **~250–400 edições** indexadas, **buracos** em alguns anos (2022, 2023, 2025). Protocolos já têm paridade via portal; perguntas abertas melhoram conforme o harvest avança.

## Modo público estático (GitHub Pages)

- Busca no navegador: `frontend/js/static_search.js` sobre `frontend/data/search_index.json`.
- Sem `/api/locate` nem consulta ao PMB — só o JSON exportado no build.
- `?static=1` na interface servida pela API força o mesmo comportamento.

## Etapas do projeto (dev)

| Etapa | Status | Descrição |
|-------|--------|-----------|
| **1** | Em produção | FTS5, identifiers, validação, casos-ouro, interface |
| **1b** | Disponível | `run_eval.py`, testes pytest |
| **Localizador PMB** | Em produção | Paridade R$ 0 sem API paga (PR mergeado na `main`) |
| **2** | Condicional | Embeddings + híbrido após `quality_report.acceptance == true` ou `OFICIO_CLARO_STAGE2=1` |
| **Harvest completo** | Em andamento | Fechar lacunas no volume Fly |

## Onde cada ambiente alcança a PMB

| Ambiente | Harvest DOM | Busca PMB (`/api/locate`) |
|----------|-------------|---------------------------|
| Fly **`gru`** | Sim (preferido) | Sim |
| PC do operador (rede BR) | Sim | Sim (se API local com `OFICIO_PMB_SEARCH=1`) |
| Cloud Agent (Cursor US/EU) | Geralmente **não** | **Não** — usar Fly ou PC |

Ver também: [autonomous_vm.md](autonomous_vm.md), [harvest.md](harvest.md).

## Health

```bash
curl -sS https://oficio-claro-bauru.fly.dev/api/health
```

`ollama: false` na Fly é esperado. O campo `ollama_detail.reason` explica o modo (`off` / URL / unreachable).

Avaliação de ganhos e como ligar Ollama remoto: [ollama-avaliacao.md](ollama-avaliacao.md).  
Backlog de indexação/busca: [melhorias-indexacao-busca.md](melhorias-indexacao-busca.md).