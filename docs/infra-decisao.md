# Decisão de infraestrutura (IA) — R$ 0, Brasil

**Atualizado:** Oracle descartado (cadastro penoso). **Stack Fly em `gru`.**

## Stack oficial

| Camada | Serviço | Custo | Região |
|--------|---------|-------|--------|
| **Produção** API + PDF + SQLite + front | **Fly.io** app `oficio-claro-bauru` | **~R$ 0** (Free plan ~US$ 5/mês de crédito com cartão) | **`gru` (São Paulo)** |
| Volume persistente | Fly volume `oficio_data` 5 GB | incluso no uso Free até estourar crédito | gru |
| **Demo estática** | GitHub Pages (`pages.yml`) | R$ 0 | CDN |
| DNS custom (futuro) | CNAME → `*.fly.dev` ou Cloudflare | R$ 0 | — |

Arquivos: `fly.toml`, `Dockerfile`, [deploy/fly/README.md](../deploy/fly/README.md), workflow `.github/workflows/fly-deploy.yml`.

## Oracle → apenas fallback

Não use por padrão. Só se Fly recusar conta: [deploy/oracle/README.md](../deploy/oracle/README.md).

## Descartado (IA)

| Opção | Motivo |
|-------|--------|
| Oracle Always Free | UX de cadastro ruim (pedido explícito) |
| Railway Free | Sem BR; 0,5 GB volume |
| GCP e2-micro BR | Grátis só nos EUA |
| Só Pages | Sem API/PDF espelhado |

## Fluxo (sem decisões)

1. Conta Fly via **GitHub** + cartão (crédito Free).
2. `fly volumes create` + secret `FLY_API_TOKEN` no repo.
3. GitHub Actions → **fly-deploy** (push em `main` ou dispatch manual).
4. `fly ssh console` → `bash /app/scripts/harvest_prod_fly.sh` (rede BR na Fly alcança PMB).

## Limite conhecido

Volume **5 GB** no Free: MVP e PDFs prioritários; corpus completo 2017+ pode precisar aumentar volume (pago) ou rodar harvest incremental.

## Sucesso

- `scripts/smoke_api.sh https://oficio-claro-bauru.fly.dev` verde após deploy.
- `/api/locate?q=37135` com `pmb_hit_count: 18` (portal acessível na `gru`).
- `scope_note` em `/api/search` reflete o harvest no volume.

Ver [busca-e-modos.md](busca-e-modos.md).