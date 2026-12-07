# Corpus DOM Bauru — cobertura, lacunas e harvest completo

## Situação atual (produção Fly)

O Ofício Claro **espelha e indexa apenas um subconjunto** do [Diário Oficial da PMB](https://www2.bauru.sp.gov.br/juridico/diariooficial.aspx). A busca local **não consulta o portal ao vivo**.

| Métrica | Valor típico |
|--------|----------------|
| PDFs indexados | ~240 edições |
| Anos com lacuna | 2022 (zero), 2023 (quase todo), 2025 (zero) |
| 2026 | só fixtures de teste, não o calendário oficial inteiro |

**Exemplo:** o termo `37135` (processo/protocolo, **não** número de edição) aparece **18 vezes** no portal da PMB, mas só nas edições já baixadas no volume `/data` — por isso o espelho local pode listar **1** ou poucas ocorrências.

### Número de edição vs protocolo

- **Edição DOM:** sequencial ~2800–4200+ (ex.: `edição 3745`, ou só `3745` com até 4 dígitos).
- **Protocolo/processo:** 5+ dígitos (ex.: `37135`) — busca por **texto** em todas as edições espelhadas; o portal oficial continua sendo a referência completa.

---

## Meta: paridade de arquivo (não de ranking)

1. **Descobrir** todas as URLs mensais (`dom_inventory.json`).
2. **Baixar** PDFs para `/data/raw`.
3. **Indexar** com `run_pipeline.py` (FTS5; extração incremental para PDFs grandes).
4. **Repetir** semanalmente para novas edições.

Ordem de prioridade sugerida para fechar lacunas:

1. `2025` e `2026` (atualidade jurídica).
2. `2022` e `2023` (buracos no espelho atual).
3. `2017`–`2021` e `2024` — completar meses faltantes já listados no inventário.
4. Anos anteriores a 2017 se o portal listar (`--from-year 2010`).

---

## Onde rodar o harvest

| Ambiente | Portal PMB | Recomendação |
|----------|------------|--------------|
| Cloud Agent (Cursor) | timeout | só código/docs |
| **Máquina Fly `gru`** | costuma alcançar | **preferido** para lotes |
| PC do operador | estável | alternativa |

A VM da cloud frequentemente **não alcança** `www2.bauru.sp.gov.br` (SSL/timeout). Use Fly ou rede local.

---

## Passo a passo — harvest completo na Fly

Pré-requisitos: `flyctl`, app `oficio-claro-bauru`, volume `oficio_data` em `/data`.

### 1. Descoberta (catálogo)

```bash
fly ssh console -a oficio-claro-bauru -C \
  "cd /app && python scripts/harvest_dom.py --discover --from-year 2017 --to-year 2026 --https-first"
```

Inventário: `/data/catalog/dom_inventory.json`.

### 2. Download em lotes (evita timeout da trial)

```bash
fly ssh console -a oficio-claro-bauru -C \
  "cd /app && bash scripts/fly_harvest_cycle.sh --max 150 --delay 0.45"
```

Repita até `only_missing` não baixar mais nada. Ajuste `--max` conforme tempo da sessão.

### 3. Índice

```bash
fly ssh console -a oficio-claro-bauru -C \
  "cd /app && python scripts/harvest_dom.py --write-merged-sources && bash scripts/reindex_fly_incremental.sh"
```

PDFs **>120 MB:** `scripts/extract_large_pdf.py` + `scripts/fly_extract_large_loop.sh`.

### 4. Verificar cobertura

```bash
curl -sS https://oficio-claro-bauru.fly.dev/api/search \
  -H 'Content-Type: application/json' \
  -d '{"query":"pregão","limit":1}' | jq -r '.scope_note'
```

A `scope_note` resume totais por ano e lacunas.

---

## Script auxiliar local / Fly

`scripts/fly_harvest_cycle.sh`:

- uma rodada: descoberta opcional → download `--only_missing` → log JSON em `/data/catalog/harvest_log/`;
- flags: `--discover`, `--from-year`, `--to-year`, `--max`, `--delay`.

`scripts/harvest_gap_years.sh`: atalho `--from-year 2022 --to-year 2025` + download.

---

## Limitações conhecidas

- **Fly trial:** sessões SSH curtas; use lotes pequenos e script incremental.
- **PDFs especiais** muito grandes: indexação em chunks, não em um único `run_pipeline`.
- **Custo:** R$ 0 de API externa; disco e tempo de CPU no volume Fly.
- **Autoridade:** em divergência, prevalece sempre o PDF no portal da PMB.

---

## Atualização contínua (cron manual)

Semanalmente (após publicação ter/qui/sáb):

```bash
Y=$(date +%Y)
fly ssh console -a oficio-claro-bauru -C \
  "cd /app && python scripts/harvest_dom.py --discover --from-year $Y --to-year $Y && \
   python scripts/harvest_dom.py --download --max 30 && \
   python scripts/harvest_dom.py --write-merged-sources && \
   bash scripts/reindex_fly_incremental.sh"
```

Registre cada execução em issue interna ou log do volume.