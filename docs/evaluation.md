# Avaliação

## Casos-ouro

Definidos em `tests/golden_cases.json`:

| ID | Ato | Edição | Página |
| --- | --- | ---: | ---: |
| A | Decreto Municipal 17.052/2023 | 3745 | 2 |
| B | Portaria GS 87/2024 | 3800 | 14 |
| C | Decreto Municipal 13.355/2017 | 2803 | 1 |

## Consultas negativas

Definidas em `tests/failure_cases.json` (ato inexistente, município
errado, pergunta vaga, atos misturados, ofício interno, ato revogado,
termo coloquial).

## Métricas

- Acerto do ato (tipo/número/edição)
- Acerto da página
- Link do PDF com `#page=N`
- Segurança: zero atos inventados
- Consistência: cada caso-ouro recuperado mais de uma vez
- Recusa correta em consultas sem evidência

## Critério de aprovação da etapa 1

1. Três casos recuperados sem respostas pré-programadas
2. Número, edição e página corretos
3. Trecho sustenta a resposta
4. PDF oficial abre na página indicada
5. Consultas negativas não fabricam atos
6. Ambiguidades pedem esclarecimento ou listam candidatos

## Localizador (paridade PMB)

Fora do escopo dos casos-ouro lexical, mas validado em produção:

- Termo `37135` → 18 hits alinhados ao portal via `/api/locate`.
- Teste automatizado do parser: `tests/test_pmb_search.py`.

## Como executar

```bash
python scripts/run_pipeline.py
pytest -q
```
