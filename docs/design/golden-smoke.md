# Verificação rápida — 3 casos-ouro

Com API local (`uvicorn` ou VPS):

```bash
./scripts/smoke_api.sh https://SEU_DOMINIO
```

Consultas manuais (modo `fast`, sem LLM):

| Caso | Pergunta sugerida | Esperado |
|------|-------------------|----------|
| A | Conselho Municipal de Saúde 17.052 | `dom_20230914_3745` p.2 |
| B | portaria arboviroses 87 | `dom_20240203_3800` p.14 |
| C | Negociação Permanente 13.355 | `dom_20170314_2803` p.1 |

```bash
curl -s -X POST "$BASE/api/search" -H 'Content-Type: application/json' \
  -d '{"query":"...","fast":true,"use_llm":false}' | jq '.acts[0].document_id,.status'
```

Screenshots: salve em `docs/design/` após validar no mobile (`/mobile`).