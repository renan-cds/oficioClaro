# Diagnóstico — arquivos no portal PMB

A **busca por palavra** do formulário oficial (ex. protocolo `37135`) é replicada em **`/api/locate`** — ver [busca-e-modos.md](busca-e-modos.md) e `backend/ingestion/pmb_search.py`.

Gerado em: 2026-12-03T22:19:07.922578+00:00

## Escopos delimitáveis

| ID | Área | Uso Ofício Claro |
| --- | --- | --- |
| `do_diario_oficial` | juridico | primary |
| `juridico_contratos` | juridico | out_of_scope_default |
| `seplan_legislacoes` | seplan | supplement |
| `financas_legislacoes` | financas | supplement |
| `sist_juridico_arquivos2` | juridico | supplement |
| `arquivos_static` | infra | discovery_only |
| `scripts_web_assets` | infra | ignore |

## Exemplos de delimitação

```json
{
  "tudo_do": [
    "do_diario_oficial"
  ],
  "tudo_juridico_portal": [
    "do_diario_oficial",
    "juridico_contratos",
    "seplan_legislacoes",
    "sist_juridico_arquivos2"
  ],
  "tudo_legislacao_pdf": [
    "seplan_legislacoes",
    "financas_legislacoes",
    "sist_juridico_arquivos2"
  ]
}
```

## Sondagem direta (VM)

- `https://www.bauru.sp.gov.br/juridico/diariooficial.aspx` — HTTP None — _ssl.c:984: The handshake operation timed out
- `https://www2.bauru.sp.gov.br/arquivos/` — HTTP None — _ssl.c:984: The handshake operation timed out
- `https://www2.bauru.sp.gov.br/diariooficial/` — HTTP None — _ssl.c:984: The handshake operation timed out
- `https://www2.bauru.sp.gov.br/financas/legislacoes.aspx` — HTTP None — _ssl.c:984: The handshake operation timed out
- `https://www2.bauru.sp.gov.br/juridico/contratos.aspx` — HTTP None — _ssl.c:984: The handshake operation timed out
- `https://www2.bauru.sp.gov.br/juridico/diariooficial.aspx` — HTTP None — _ssl.c:984: The handshake operation timed out
- `https://www2.bauru.sp.gov.br/seplan/legislacoes.aspx` — HTTP None — _ssl.c:984: The handshake operation timed out

Configuração versionada: `data/catalog/portal_seeds.json`.
