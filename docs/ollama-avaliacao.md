# Ollama na Fly — por que está off e o que se ganha ao ligar

## Resposta curta

| Pergunta | Resposta |
|----------|----------|
| Por que está off? | VM free **2 GB** + **auto-stop**. Ollama não cabe de forma estável junto com API + PDF. |
| Dá para deixar sempre ligado? | **Não no plano R$ 0 atual.** Exige mais RAM e máquina sempre acordada (pago) **ou** Ollama em **outro host**. |
| O que o Ollama melhora na busca? | **Quase nada na localização do ato.** Só reescreve o texto da resposta. Quem acha o PDF é FTS/PMB/`match_policy`. |

## Medição (ambiente atual)

| Recurso | Valor |
|---------|-------|
| Fly `oficio-claro-bauru` | `shared-cpu-1x` / **2048 MB** / `gru` |
| `auto_stop_machines` | `stop` · `min_machines_running = 0` |
| Memória livre típica (app idle) | ~1,7 GB disponíveis no total de ~2 GB |
| Modelo padrão | `tinyllama` (~0,6 GB em disco; **≥1 GB** carregado) |
| Pico sob busca + enrich PDF | PyMuPDF + JSON + FTS — facilmente **centenas de MB** extras |

Conclusão operacional: ligar Ollama **dentro** do mesmo processo/VM free compete com a busca e corre risco de **OOM** (já vimos isso com embeddings/torch). Com auto-stop, “sempre online” é contraditório: a máquina dorme e mata o daemon.

## Ganhos se ligar (cenários)

| Cenário | Custo | Ganho real | Risco |
|---------|-------|------------|-------|
| **A. Off (atual)** | R$ 0 | Busca estável; respostas determinísticas | Texto menos “conversacional” |
| **B. Mesma VM 2 GB + AUTO_LLM=1** | R$ 0 (instável) | Frase um pouco mais fluida se não crashar | OOM, timeout, cold-start de modelo |
| **C. VM ≥4–16 GB always-on + polish** | pago | Texto polido; **mesmos atos** | Custo mensal; latência +1–5 s |
| **D. Ollama remoto (`OFICIO_CLARO_OLLAMA_URL`) + polish** | R$ 0 na Fly se o host for seu PC/VPS | Texto polido sem inflar a Fly | Depende da rede até o host |

**Ganho em recall/precision de documentos:** ≈ **0%** nos três casos B–D, porque o retrieve roda **antes** e o LLM é proibido de inventar atos.

**Ganho em UX de texto:** moderado (2–4 frases mais naturais) só com C ou D e `LLM_MODE=polish`.

## Como ligar de verdade (recomendado = D)

No host com Ollama (PC/VPS ≥16 GB):

```bash
ollama serve
ollama pull tinyllama   # ou qwen2.5:0.5b / phi3:mini se couber
```

Na Fly (secrets / env):

```text
OFICIO_CLARO_AUTO_LLM=1
OFICIO_CLARO_LLM_MODE=polish
OFICIO_CLARO_OLLAMA_URL=http://SEU_HOST:11434
OFICIO_CLARO_OLLAMA_MODEL=tinyllama
```

Health deve mostrar `ollama: true` e `ollama_detail.mode: polish`.

**Não** use `LLM_MODE=full` em produção até o lexical estar estável: structured JSON do modelo pequeno erra formato com frequência; o polish é o caminho seguro.

## Decisão de produto

1. Manter **busca determinística** como fonte da verdade (R$ 0, auditável).
2. Tratar Ollama como **camada de redação opcional**, não como motor de busca.
3. Priorizar **indexação/cobertura FTS** — é onde está o ganho de achar mais DOs (ex.: Renan em 6 edições).

Ver também: [ADR-013](decisions.md), [melhorias-indexacao-busca.md](melhorias-indexacao-busca.md).
