# Plano de execução — busca, indexação e corpus

Objetivo: executar **tudo** o que ainda falta em [melhorias-indexacao-busca.md](melhorias-indexacao-busca.md), em fases com dependências claras, critérios de pronto e onde rodar (código vs Fly).

**Restrições fixas:** R$ 0 na Fly 2 GB; PMB = proximidade, não gabarito; Ollama fora do caminho crítico; embeddings só no fim e **fora** da imagem da app.

---

## Visão das fases

```
F0 Baseline ──► F1 Corpus+FTS ──► F2 Latência ──► F3 Índice rico
                      │                              │
                      └──────────────┬───────────────┘
                                     ▼
                              F4 Produto (ficha)
                                     ▼
                              F5 Embeddings (opcional)
```

| Fase | Itens | Tipo | Depende de |
|------|-------|------|------------|
| **F0** | Medir baseline + checklist live | Ops + script | — |
| **F1** | I2 harvest gaps + I1 reindex + I7 dedupe | Ops Fly (+ leve código) | F0 |
| **F2** | B5 paralelo local∥PMB | Código | F0 (pode paralelizar com F1) |
| **F3** | I5 identifiers + I4 nomes FTS + I6 tipo de ato | Código + reindex | F1 (ideal) |
| **F4** | B8 timeline pessoa + B9 ortografia leve | Código + UI | F3 (name_mentions estável) |
| **F5** | I8/B10 embeddings híbridos | Código + worker separado | F1 fechado; RAM ≠ Fly 2 GB |

Itens **já feitos** (não reabrir): I3 name_mentions, B1 NEAR, B2 rescore, B3 budget, B4 stems, B6 cache, B7 filtro ano, UI cards híbridos, proximidade PMB.

---

## F0 — Baseline e instrumentação

**Por quê:** saber se F1–F5 melhoraram de verdade.

### Trabalho

1. Rodar na Fly (após wake):
   - `python scripts/certify_live_search.py https://oficio-claro-bauru.fly.dev`
   - `python scripts/proximity_pmb_check.py https://oficio-claro-bauru.fly.dev`
2. Snapshot de corpus (SSH Fly):
   - contagem `raw` / `extracted` / `documents` FTS / `name_mentions` / `identifiers`
   - anos com zero edições
3. Guardar números em `docs/baseline_busca_YYYYMMDD.json` (ou log `/data/catalog/`).

### Critério de pronto

- [ ] Certify + proximity documentados (pass/fail por caso).
- [ ] Tabela ano → nº de PDFs no volume.

### Quem / onde

Agente + `fly ssh` (rede PMB só na Fly).

---

## F1 — Corpus completo + FTS alinhado (maior impacto)

**Itens:** I2, I1, I7.

### F1.a — Harvest gaps (I2)

Ordem de download (já em [corpus_e_harvest.md](corpus_e_harvest.md)):

1. 2025 + resto de 2026  
2. 2022 + 2023  
3. Completar 2017–2021 e 2024  

Comandos (Fly):

```bash
# Descoberta
fly ssh console -a oficio-claro-bauru -C \
  "cd /app && python scripts/harvest_dom.py --discover --from-year 2017 --to-year 2026 --https-first"

# Lotes até estabilizar
fly ssh console -a oficio-claro-bauru -C \
  "cd /app && bash scripts/fly_harvest_cycle.sh --max 150 --delay 0.45"

# Atalho anos buraco
fly ssh console -a oficio-claro-bauru -C \
  "cd /app && bash scripts/harvest_gap_years.sh"
```

PDFs >120 MB: `scripts/fly_extract_large_loop.sh`.

### F1.b — Reindex extracted → FTS (I1)

```bash
fly ssh console -a oficio-claro-bauru -C \
  "cd /app && bash scripts/reindex_missing_cron.sh"
# ou loop: scripts/fly_reindex_until_done.sh
```

Garantir cron/daemon já previsto (`reindex_missing_cron.sh`, `vm_fly_reindex_daemon.sh`) ativo ou documentado no deploy.

### F1.c — Deduplicar catálogo (I7)

- Código: no harvest/inventário, marcar specials duplicados / URLs equivalentes.
- Ops: limpar entradas mortas do `dom_inventory.json` se existirem.

### Critério de pronto F1

- [ ] Anos 2022 e 2025 com **>0** edições no espelho (meta: calendário oficial do inventário).
- [ ] `COUNT(documents)` FTS ≈ `COUNT(extracted JSON)` (± PDFs quebrados).
- [ ] Live: Renan / Corpassi / 37135 sem regressão; ideally Renan ≥ hits atuais.
- [ ] `scope_note` / export meta atualizados com cobertura real.

### Riscos

- Timeout SSH / rate-limit PMB → lotes pequenos (`--max`, `--delay`).
- Disco do volume Fly → monitorar `df` antes de lotes grandes.
- Auto-stop mata job longo → `fly machine start` + loops curtos ou daemon no volume.

---

## F2 — Latência: paralelo local ∥ PMB (B5)

**Pode começar em paralelo a F1** (só código; merge independente).

### Trabalho

1. Em `retrieve` / rota `/api/search`: disparar espelho/FTS e portal PMB **ao mesmo tempo** (thread ou asyncio + executor).
2. Merge por `document_id` / URL canônica de PDF.
3. Respeitar `OFICIO_RETRIEVE_BUDGET_S` e early-stop já existentes (espelho com hit jurídico não espera PMB eternamente).
4. Testes: timeout de um lado não zera o outro; dedupe estável.

### Critério de pronto F2

- [ ] p50 de busca nome com PMB ligado **menor** que baseline F0 (mesmo corpus).
- [ ] Sem duplicata de card pelo mesmo PDF.
- [ ] CI verde + certify live OK.

### Escopo técnico

Arquivos típicos: `backend/retrieval/retrieve.py`, `backend/api/routes/search.py`, testes de retrieve.

---

## F3 — Índice rico (I5, I4, I6)

**Ideal após F1** (reindex aplica colunas novas no corpus cheio).

### F3.a — Identifiers (I5)

- Estender `backend/processing/identifiers.py`: protocolo, matrícula, padrões DOM já vistos.
- Rebuild: `IDENTIFIERS_ONLY=1` / `refresh_identifiers_index`.
- Locate local sobe `local_hit_count` para protocolos já harvestados.

### F3.b — Nomes no FTS (I4)

- Coluna ou campo auxiliar com nome normalizado (sem stopwords dos/da/de).
- Queries de pessoa usam esse campo no NEAR/AND.
- Reusar tokens de `name_mentions` no ingest.

### F3.c — Tipo de ato por página (I6)

- Classificador leve no extract/chunk: exoneração, nomeação, portaria, decreto, ata…
- Persistir `act_kind` (ou similar) no chunk / act.
- Ranking e (opcional) facet na UI.

### Critério de pronto F3

- [ ] Protocolo conhecido no espelho aparece em locate **local** sem PMB (teste com `OFICIO_PMB_SEARCH=0` em staging ou flag).
- [ ] Query “exoneração &lt;nome&gt;” favorece chunks `act_kind=exoneracao`.
- [ ] Reindex incremental preenche identifiers + act_kind + name field em docs novos.

---

## F4 — Produto em cima do índice (B8, B9)

### F4.a — Timeline por pessoa (B8)

- API: `GET /api/person/{slug}` ou `/api/search?mode=timeline` usando `name_mentions`.
- UI: lista cronológica (reusa card B mobile / A desktop).
- Entrada: clique no nome no trecho ou busca “tudo sobre X”.

### F4.b — Ortografia leve (B9)

- Normalização + distância pequena em tokens de nome (ex.: Renan/Renán) **só** contra `name_mentions`, não dicionário aberto.
- Nunca “corrigir” protocolo numérico.

### Critério de pronto F4

- [ ] Timeline Renan lista ≥ edições do name_mentions, ordenadas por data.
- [ ] Typo leve ainda encontra o mesmo conjunto (caso de teste fixo).

---

## F5 — Embeddings híbridos (I8 / B10) — opcional

**Só se** F1 fechado e perguntas vagas (“merenda escolar”, “licitação limpeza”) ainda falharem.

### Trabalho

1. Rodar `scripts/build_embeddings_batch.py` em **máquina com RAM** (não na app Fly 2 GB).
2. Store em volume ou object storage; serviço de query separado ou processo sob demanda.
3. Híbrido: FTS/name primeiro; vetor só se status `not_found` / pergunta sem nome/protocolo.
4. Guardrail: nunca substituir `match_policy` de nomes próprios.

### Critério de pronto F5

- [ ] 3–5 queries vagas de ouro passam sem regressão nos casos de nome/protocolo.
- [ ] App Fly continua sem torch/ollama na imagem.

---

## Ordem de PRs / execução sugerida

| # | Entrega | Branch sugerida | Merge quando |
|---|---------|-----------------|--------------|
| 1 | Docs deste plano | `cursor/plano-execucao-busca-1b21` | Já |
| 2 | F2 B5 paralelo | `cursor/retrieve-parallel-1b21` | CI + certify |
| 3 | F1 ops (sem código ou script I7 mínimo) | ops na Fly + PR se houver I7 | Corpus/FTS critérios |
| 4 | F3.a I5 identifiers | `cursor/identifiers-rich-1b21` | CI + locate local |
| 5 | F3.b+c I4/I6 | `cursor/act-kind-names-fts-1b21` | CI + reindex Fly |
| 6 | F4 B8(+B9) | `cursor/person-timeline-1b21` | CI + UI smoke |
| 7 | F5 embeddings | `cursor/hybrid-embeddings-1b21` | Só se F1+gap vaga |

**F0** roda no início de cada fase relevante (não precisa PR).

---

## Checklist global de aceitação

- [ ] `37135` → paridade locate com portal (proximidade).
- [ ] `exoneração renan costa dos santos` → inclui `do_20260228_4099.pdf`.
- [ ] `exoneração ana beatriz corpassi` → inclui `do_20260709_4151.pdf`.
- [ ] Nome Renan → múltiplos hits (espelho), sem prosa “portal retornou”.
- [ ] `proximity_pmb_check.py` OK (não exige overlap 100% em nome).
- [ ] Fly: auto-stop + R$ 0 preservados; sem Ollama/embeddings na mesma VM.

---

## F5 — status do run autônomo (2026-12-08)

**SKIP:** embeddings não implementados — corpus Fly RAW≈428 / EXT≈415; gate de pergunta vaga não revalidado ao vivo neste run; script `build_embeddings_batch.py` permanece fora da imagem 2 GB conforme ADR.

---

## O que não entra neste plano

- Ligar Ollama na Fly free.
- Tratar listagem PMB como gabarito.
- Reescrever o front além do necessário para timeline/facets.
- Estimativas em dias/semanas — progresso = critérios acima + PRs mergeados.

---

## Próxima ação imediata

1. Merge deste doc.  
2. Em paralelo: **começar F2 (B5)** no código **e** **F1 harvest** na Fly.  
3. Re-baseline (F0) depois do primeiro lote de harvest.
