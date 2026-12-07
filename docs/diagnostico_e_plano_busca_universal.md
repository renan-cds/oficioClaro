# Diagnóstico — exemplos reportados e plano de correção universal

Documento de engenharia (dez/2025). Complementa [busca-e-modos.md](busca-e-modos.md).

## 1. Exemplos e o que o usuário viu

| Consulta | Sintoma | Causa raiz (resumo) | Mitigação já feita |
|----------|---------|---------------------|-------------------|
| `37135` | Nada na tela | UI fixava `apiUrl` em `/api/search`; protocolo só existe no espelho parcial | Roteamento para `/api/locate` |
| `renan costa dos santos` | Só “Renan’s…” / FTS irrelevante | Busca só no SQLite; palavras soltas; sem PMB | Fallback PMB + frase completa |
| `exoneração ana beatriz corpassi` | DO sem a pessoa; depois homônimo (Frenhe) | FTS por “exoneração”; ranking fraco; validação por `document_id` | Filtro por tokens distintivos + validação portal |
| (UX) | Tela “travada” no passo 2 | Animação fake terminava em 300 ms; PMB leva 10–20 s | Pulso + hints + aviso tardio |
| `exoneração … corpassi` (pós-filtro) | “Nenhum resultado” | Portal pode listar, mas **trecho HTML** não contém sobrenome no body parseado | Ver fase 2 abaixo |

## 2. Problemas estruturais (não são bugs pontuais)

### 2.1 Dois produtos na mesma UI

- **Fly:** `/api/locate` (PMB) + `/api/search` (espelho + PMB opcional).
- **GitHub Pages:** só JSON estático — **sem PMB**, sem paridade.
- O usuário não distingue os modos sem ler aviso.

### 2.2 Três camadas de busca sem contrato único

```text
UI (search.js) → /api/locate | /api/search
                    ↓              ↓
              build_locate     hybrid FTS → should_query_pmb → rank/filter
                    ↓              ↓
              resposta         validate_response (SQLite-only histórico)
```

Regras de relevância estão em `pmb_augment.py`, `ranking.py`, `deterministic.py` — **sem política única**.

### 2.3 Validação pensada para etapa 1 (SQLite)

- Atos locais exigem `document_id`, `page_number`, `chunk_ids`.
- Atos PMB são **link + trecho**; página muitas vezes desconhecida até abrir PDF.
- Correções foram ad-hoc (`pmb_hit`, `validate_portal_act`).

### 2.4 Parser HTML do portal (gargalo de paridade)

- `RESULT_ITEM_RE` + trecho entre `<br>` — corpo pode ser **curto** ou não incluir termo que o site destacou.
- Sem `page_number` no hit → impossível `#page=N` confiável.
- Contagem `Retornados N` vs `len(hits)` pode divergir — não há alerta.

### 2.5 Relevância lexical ingênua

- FTS5 trata OR implícito → “exoneração” domina.
- Filtros por token corrigem um caso; **não generalizam** (outro sobrenome, matrícula, cargo).

### 2.6 Espelho local competindo com autoridade do portal

- Quando PMB falha no filtro, antes voltava FTS (falsos positivos).
- Política correta: **portal é autoridade para listagem**; espelho é acelerador offline/RAG.

## 3. Princípios da correção universal

1. **Uma política de consulta** — classificar entrada e escolher estratégia (não espalhar `if` na UI).
2. **Duas fontes explícitas** — `source: pmb_portal | local_index`; nunca misturar sem rótulo.
3. **Evidência mínima** — card só se o trecho parseado (ou página PDF) contém critério de match.
4. **Paridade verificável** — fixtures HTML reais + testes de regressão (contagem e termos).
5. **UX honesta** — progresso atrelado ao trabalho real (PMB lento é esperado).

## 4. Plano de ação por fases

### Fase A — Orquestrador único (backend)

| # | Entrega | Detalhe |
|---|---------|---------|
| A1 | `backend/retrieval/query_router.py` | `classify(query) → PROTOCOL \| PHRASE \| ACT_NUMBER \| LEXICAL` |
| A2 | `retrieve(query, limit)` | Sempre: tentar PMB se `OFICIO_PMB_SEARCH`; local só se política disser ou como `local_hint` |
| A3 | Unificar `/api/search` e rota interna de protocolo | Protocolo pode ser `retrieve` com strategy PROTOCOL (mesmo código que locate) |
| A4 | Resposta com `sources_used: ["pmb_portal"]` e `match_policy: "distinctive_tokens"` | UI e logs claros |

**Critério de aceite:** mesma função `retrieve()` usada por search, locate e `ai_orchestrator`.

### Fase B — Fidelidade PMB

| # | Entrega | Detalhe |
|---|---------|---------|
| B1 | Fixtures em `tests/fixtures/pmb/` | HTML salvo: `37135`, nome completo, exoneração com sobrenome |
| B2 | Testes: `Retornados N` == `len(hits)` ou `pytest.mark.xfail` documentado | |
| B3 | Parser v2 | Suportar variações de markup; opcional: segundo regex de fallback |
| B4 | `enrich_hit_from_pdf` (opcional, R$ 0) | Se trecho sem termo distintivo mas PDF no espelho → 1 página PyMuPDF só na Fly |
| B5 | Página no link | Extrair número de página do contexto HTML se existir; senão omitir `#page` |

**Critério:** fixture “Corpassi” contém sobrenome no excerpt ou enriched step.

### Fase C — Motor de match (relevância universal)

| # | Entrega | Detalhe |
|---|---------|---------|
| C1 | `backend/retrieval/match_policy.py` | Classes de token: `GENERIC_LEGAL`, `STOP`, `DISTINCTIVE`; regra: todos DISTINCTIVE no **mesmo** trecho |
| C2 | `score_hit(query, text) -> float` | Uma função para PMB, FTS post-filter e futuro híbrido |
| C3 | Modo estrito vs relaxado | `OFICIO_MATCH_STRICT=1` (prod); dev pode relaxar |
| C4 | Consultas com 1–2 palavras | Só local FTS; não chamar PMB (performance) |

### Fase D — API e validação

| # | Entrega | Detalhe |
|---|---------|---------|
| D1 | Schema `Act` com `provenance: pmb \| local` | `schemas/response.schema.json` |
| D2 | `validate_act` por proveniência | Sem duplicar lógica em orchestrator/locate |
| D3 | `refusal_reason` padronizados | `pmb_no_distinctive_match`, `pmb_unavailable`, `local_only_pages` |

### Fase E — Frontend

| # | Entrega | Detalhe |
|---|---------|---------|
| E1 | `search.js` só conhece `/api/query` (futuro) ou mantém locate/search mas **sem** override de URL | |
| E2 | Progresso: `GET /api/search` → migrar para job id + poll **ou** SSE com etapas reais | Elimina animação “teatro” |
| E3 | Banner fixo em Pages: link para Fly | |
| E4 | Card mostra `match_snippet` + badge “Portal PMB” / “Espelho local” | |

### Fase F — Qualidade contínua

| # | Entrega | Detalhe |
|---|---------|---------|
| F1 | `scripts/pmb_golden_check.sh` na Fly | Lista de consultas + contagem mínima |
| F2 | Casos em `tests/golden_cases.json` para busca textual PMB | |
| F3 | Métrica em log: `pmb_raw`, `pmb_after_filter`, `duration_ms` | |

## 5. Ordem recomendada de implementação

1. **B1 + B2 + C1** — fixtures e política de match (base universal).
2. **A1 + A2** — router (para de acumular patches).
3. **D1 + D2** — validação por proveniência.
4. **E2 + E4** — UX alinhada à realidade.
5. **B4** — só se B2 mostrar lacuna sistemática no HTML.

## 6. O que *não* fazer

- Novos `if` só em `ai_orchestrator` por consulta do usuário.
- Mostrar FTS quando PMB foi consultado e rejeitou por homônimo.
- Prometer paridade no GitHub Pages sem proxy/API.

## 7. Definição de “pronto” (universal)

Para qualquer consulta com 3+ termos distintivos:

1. Se o portal PMB retorna trecho com todos os distintivos → cards só com esses hits, ordem por score.
2. Se o portal retorna lista sem trecho válido → `not_found` explicativo, **sem** FTS substituto.
3. Protocolo numérico longo → mesma listagem que o site (`pmb_hit_count` = contagem do portal quando parse OK).
4. UI indica fonte e tempo de espera; usuário em Pages é direcionado à Fly.

---

*PRs relacionados aos exemplos: #19–#24 (locate, docs, UI, ranking, filtro estrito).*

## 8. Implementação entregue

Branch `cursor/busca-universal-1b21`:

| Fase | Artefatos |
|------|-----------|
| A | `query_router.py`, `retrieve.py`; locate + `ai_orchestrator` usam `retrieve()` |
| B | `tests/fixtures/pmb/*`, parser v2 (fallback + `#page`), `test_pmb_fixtures.py` |
| C | `match_policy.py`; `pmb_augment` como wrapper |
| D | `provenance` / `source_badge`; schema; campos em `SearchResponse` |
| E | Badge Portal PMB / Espelho local na UI |
| F | `scripts/pmb_golden_check.sh` |

```bash
./scripts/pmb_golden_check.sh https://oficio-claro-bauru.fly.dev
```

## 9. Pendências fechadas (enrich + UX)

| Item | Status |
|------|--------|
| **B4** `enrich_hit_from_pdf` | `backend/retrieval/pmb_enrich.py` — JSON/`data/raw` quando HTML não tem distintivos |
| **E1** `/api/query` | Router unificado protocolo→locate / texto→search |
| **E2** progresso real | `POST /api/search/stream` (SSE) + UI `onStage` |
| **E3** banner Pages | `#pages-fly-banner` → Fly |
| **F2** golden PMB | `tests/golden_cases_pmb.json` + `test_golden_cases_pmb.py` |
| **F3** métricas | `stages`, `enriched_count`, log `retrieve phrase …` |

Variáveis: `OFICIO_PMB_ENRICH=1` (padrão), `OFICIO_MATCH_STRICT=1`.