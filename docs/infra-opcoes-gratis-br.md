# Pesquisa: infra grátis (Brasil)

**Decisão vigente:** [`infra-decisao.md`](infra-decisao.md) — **Fly.io `gru`** + GitHub Pages.

| Provedor | Cadastro | BR | Produção Ofício Claro |
|----------|----------|-----|------------------------|
| **Fly.io Free** | GitHub + cartão | **gru** | **Escolhido** — API, volume `/data`, `/api/locate` (PMB), harvest |
| Oracle Always Free | Longo / frustrante | SP | Fallback manual (`deploy/oracle/`) |
| GitHub Pages | Já tem repo | — | Demo estática (sem PMB ao vivo) |
| Railway Free | Fácil, sem cartão | Não | RAM/disco insuficiente |

Automação: workflow `fly-deploy`, `OFICIO_DATA_DIR=/data` no volume.

## Comparativo ampliado (referência)

| Provedor | Grátis? | Datacenter BR? | Nota para este projeto |
|----------|---------|----------------|-------------------------|
| **Fly Free** | ~US$ 5 crédito/mês | **gru** | Em uso; volume 5 GB limita corpus |
| Oracle A1 Free | Sim | SP/Vinhedo | Mais disco/RAM; cadastro difícil |
| GitHub Pages | Sim | CDN global | Só front + JSON |
| Railway / Render free | Crédito limitado | geralmente EUA | Pouca RAM |

## PMB (harvest e localizador)

Rede brasileira na Fly alcança `www2.bauru.sp.gov.br` — harvest e paridade de protocolo na API. Cloud Agents fora do BR em geral **não**. Ver [busca-e-modos.md](busca-e-modos.md).

## Automação no repo

| Artefato | Função |
|----------|--------|
| `.github/workflows/fly-deploy.yml` | Deploy produção |
| `.github/workflows/pages.yml` | Demo estática |
| `scripts/harvest_prod_fly.sh` | Harvest no volume Fly |
| `deploy/oracle/` | Fallback VPS Oracle |