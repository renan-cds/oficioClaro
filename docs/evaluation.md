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

## Certificação viva (anti-overfitting)

Fixtures e um único gabarito não provam que a busca generaliza. A certificação
viva bate na API de produção e exige:

| Tipo | Exemplo | O que prova |
| --- | --- | --- |
| Gabarito positivo (API) | Corpassi → `do_20260709_4151.pdf` | URL oficial no top-N |
| Caso retido (PDF direto) | Renan em `do_20260228_4099.pdf` p.3 | Política/OCR sem o ajuste “à medida” |
| Janela do portal | Renan via `/api/search` | Não devolver falso positivo se a edição saiu do top-50 |
| Paridade | `37135` ≥ 18 hits | Portal vivo |
| Homônimo negativo | Frenhe ≠ Corpassi/4151 | Não troca pessoa |
| Tokens espalhados | rejeita DO 4205 (Renan Eric ≠ Renan Costa) | Nome contíguo |
| Escopo | ofício interno → `out_of_scope_internal` | Recusa semântica |

O portal PMB só devolve ~50 hits recentes: edições antigas precisam de harvest
local ou `direct_pdf` na certificação. Um único gabarito recente não basta.

```bash
python scripts/certify_live_search.py https://oficio-claro-bauru.fly.dev
# ou
./scripts/pmb_golden_check.sh https://oficio-claro-bauru.fly.dev
```

Casos: `tests/live_certification_cases.json`.

## Como executar

```bash
python scripts/run_pipeline.py
pytest -q
python scripts/certify_live_search.py
```
