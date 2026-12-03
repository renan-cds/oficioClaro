<<<<<<< HEAD
# Pesquisa: infra grátis (Brasil)

**Decisão vigente:** [`infra-decisao.md`](infra-decisao.md) — **Fly.io gru** + GitHub Pages.

| Provedor | Cadastro | BR | Produção Ofício Claro |
|----------|----------|-----|------------------------|
| **Fly.io Free** | GitHub + cartão | **gru** | **Escolhido** |
| Oracle Always Free | Longo / frustrante | SP | Fallback |
| GitHub Pages | Já tem repo | — | Demo estática |
| Railway Free | Fácil, sem cartão | Não | RAM/disco insuficiente |

Automação: `fly-deploy` + `OFICIO_DATA_DIR=/data` no volume.
=======
# Pesquisa: infra grátis com foco Brasil (referência)

**Decisão vigente:** só [`infra-decisao.md`](infra-decisao.md) — Oracle SP + GitHub Pages.

## Comparativo (mar/2026)

| Provedor | Grátis? | Datacenter BR? | RAM típica | Disco | Serve Ofício Claro? |
|----------|---------|----------------|------------|-------|---------------------|
| **Oracle Always Free A1** | Sim, permanente | **São Paulo, Vinhedo** | até 12 GB | 200 GB block | **Sim (escolhido)** |
| GitHub Pages | Sim | Não (CDN) | — | estático | Só demo front |
| Fly.io Free | ~US$ 5/mês c/ cartão | **gru** existe | pouca | 5 GB/vol | Não (PDFs + markup) |
| Railway Free | US$ 5 crédito/mês | **Não** (US-East mais próximo) | 0,5 GB | 0,5 GB vol | Não (RAM + sleep) |
| GCP e2-micro Always Free | Sim | **SP pago** (free só EUA) | 1 GB | 30 GB | Não em BR grátis |
| AWS Free Tier sa-east-1 | 12 meses / limitado | São Paulo | micro | 30 GB | Expira; não padrão |
| Render / Koyeb free | Tier limitado | geralmente EUA/EU | &lt;512 MB | pequeno | Não |
| Cloudflare | DNS/CDN grátis | edge SP | — | R2 pago | Complemento DNS |

## Por que Oracle vence para este projeto

1. **Único tier $0 com VM ARM 12 GB em São Paulo** para API + embeddings cache + SQLite + centenas de GB de PDF.
2. Harvest do portal PMB a partir da VM brasileira (menos timeout que cloud US/EU).
3. Scripts já prontos: Nginx + systemd + `harvest_prod.sh`.

## Automação disponível no repo

| Artefato | Função |
|----------|--------|
| `deploy/oracle/cloud-init.yaml` | Provisiona VM no primeiro boot |
| `scripts/production_bootstrap.sh` | venv, pipeline fixtures, nginx, systemd |
| `scripts/harvest_prod.sh` | DOM 2017+ + índice + smoke |
| `.github/workflows/pages.yml` | Demo estática automática no push `main` |

## Único passo não automatizável

Criação da conta Oracle (verificação antifraude / cartão opcional conforme política OCI). Depois disso, agente ou script segue o runbook sem decisões adicionais.
>>>>>>> origin/main
