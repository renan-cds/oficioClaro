# Melhorias possíveis — indexação e busca

Prioridade alinhada a R$ 0, paridade PMB e casos reais (protocolo, nome, ato+nome).

## Estado recente (pós #38)

| Camada | Situação |
|--------|----------|
| Extracted JSON | ~415 eds |
| FTS `documents` | ~240+ (reindex `--only-missing` em andamento; meta ≈ extracted) |
| Raw PDF | ~421 |
| Portal PMB | Janela ~50 hits; ótimo para protocolo; fraco para histórico |
| Embeddings | Script batch; **fora** da imagem (OOM) |
| Ollama | Off na Fly — ver [ollama-avaliacao.md](ollama-avaliacao.md) |

## Indexação (maior impacto primeiro)

| # | Melhoria | Efeito | Esforço |
|---|----------|--------|---------|
| I1 | **Terminar reindex** `extracted → FTS` (`--only-missing` + cron Fly) | Nome/ato passam a achar no FTS sem varrer 200 JSON | **Script** `reindex_missing_cron.sh` |
| I2 | **Harvest gaps** 2020–2025 + volume | Cobertura real; `scope_note` honesto | Médio (ops/rede PMB) |
| I3 | **Índice invertido de pessoas** no ingest (`name_mentions`) | Mirror deixa de escanear o corpus inteiro; latência ↓ | **Feito** |
| I4 | **Coluna FTS de nomes normalizados** (sem stopword dos/da) | NEAR/frase mais limpa | Parcial (NEAR + stems) |
| I5 | **Identifiers ricos** (protocolo, CPF mascarado, matrícula) na tabela `identifiers` | Locate local aproxima o portal | Médio |
| I6 | **Tipo de ato por página** (exoneração, nomeação, portaria…) no chunk | Facet + ranking | Médio |
| I7 | **Deduplicar edições** / specials no catálogo | Menos lixo no harvest | Baixo |
| I8 | Embeddings batch **só depois** de I1–I2 | Pergunta vaga (“merenda escolar”) | Alto / RAM |

## Busca / ranking

| # | Melhoria | Efeito | Esforço |
|---|----------|--------|---------|
| B1 | FTS `NEAR(…, 20)` + OR (já em #38) | Nomes menos “OR solto” | Feito |
| B2 | Rescore `score_hit` (ato perto do nome) (já em #38) | Exoneração sobe vs listagem | Feito |
| B3 | **Orçamento de tempo** (`OFICIO_RETRIEVE_BUDGET_S`, default 22s) | Sem timeout de 90s | **Feito** |
| B4 | **Sinônimos de ato** (`exoner*` no FTS) | Menos falso negativo jurídico | **Feito** |
| B5 | **Paralelo** local+PMB com merge por `document_id` | Latência ↓ | Médio |
| B6 | Cache LRU de queries quentes (TTL 5 min) | UX; R$ 0 | **Feito** |
| B7 | Facets UI: ano | Usuário refina hits | **Feito** (filtro ano) |
| B8 | Timeline por pessoa (“todas as menções”) | Produto “ficha” | Médio |
| B9 | Correção ortográfica leve de nomes | Recall | Médio |
| B10 | Embeddings híbridos | Só pergunta aberta | Alto |

## O que **não** resolve busca

- Ligar Ollama / “afinar o modelo” na VM 2 GB
- Confiar só na janela HTML do portal para histórico
- Substituir `match_policy` por similaridade vetorial em nomes próprios

## Ordem sugerida (próximos passos)

**Plano de execução completo (fases F0–F5, PRs, critérios):**  
→ [plano-execucao-busca-index.md](plano-execucao-busca-index.md)

Resumo: F1 corpus+FTS → F2 paralelo B5 → F3 identifiers/act_kind → F4 timeline → F5 embeddings (opcional).

Critérios de pronto: ver casos de ouro em [evaluation.md](evaluation.md) + certificação live (`37135`, Renan, exo→4099, Corpassi→4151) e [proximidade-pmb.md](proximidade-pmb.md).
