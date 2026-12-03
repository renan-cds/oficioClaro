# Decisão de infraestrutura (IA) — R$ 0, Brasil

**Status:** decidido. Não há menu de opções para o produto Ofício Claro.

## Stack oficial (única)

| Camada | Serviço | Custo | Região |
|--------|---------|-------|--------|
| **Produção** (API + PDF + SQLite + Nginx) | [Oracle Cloud Always Free](https://www.oracle.com/br/cloud/free/) — **VM Ampere A1** | **R$ 0** (sem limite de tempo no Always Free) | **sa-saopaulo-1** (São Paulo) — *home region* da conta |
| **Demo estática** (sem API) | GitHub Pages (workflow `pages.yml`) | **R$ 0** | CDN global |
| **IA local (Ollama)** | Na mesma VM Oracle (2 OCPU / 12 GB cabe busca; LLM só se RAM sobrar) | **R$ 0** | — |
| **DNS (quando houver domínio)** | Cloudflare Free | **R$ 0** | proxy opcional na frente do IP Oracle |

### Shape da VM (padrão fixo)

- **Forma:** `VM.Standard.A1.Flex`
- **OCPUs:** 2
- **RAM:** 12 GB
- **Boot volume:** 100 GB (dentro dos 200 GB Always Free)
- **SO:** Ubuntu 22.04 aarch64
- **SOftware:** `deploy/oracle/cloud-init.yaml` + `scripts/production_bootstrap.sh`

Isso cobre ~1 400 PDFs (2017+) + índice SQLite + API FastAPI com margem.

## O que foi descartado (automaticamente)

| Opção | Motivo da rejeição |
|-------|---------------------|
| Fly.io `gru` | ~US$ 5/mês, volume máx. 5 GB no Free, markup 1,61× em GRU — insuficiente para PDFs |
| Railway Free | Sem região BR; 0,5 GB RAM; serviços dormem — inviável para busca + embeddings |
| GCP e2-micro em São Paulo | Always Free **só** em regiões EUA — SP é pago |
| VPS pagas BR (Hostinger, etc.) | Fora do requisito “de graça” |
| Só GitHub Pages | Sem `/api` nem PDF espelhado — fica só como **demo** |

## Fluxo operacional (100% script, após conta Oracle)

1. Criar conta Oracle com **home region = Brazil East (São Paulo)** — único passo que exige cadastro humano/antifraude do provedor.
2. Criar instância com cloud-init em `deploy/oracle/cloud-init.yaml`.
3. SSH → `sudo /opt/oficioClaro/scripts/production_bootstrap.sh` (se cloud-init não terminou).
4. Na VM: `./scripts/harvest_prod.sh` (portal PMB alcança a rede Oracle BR).
5. Opcional: domínio no Cloudflare apontando A → IP público da VM.

Detalhe: [deploy/oracle/README.md](../deploy/oracle/README.md) · genérico Ubuntu: [deploy-vps.md](deploy-vps.md)

## Fallback acadêmico

Se a Oracle recusar capacidade (“out of host capacity”) por dias: repetir criação da A1 em **sa-vinhedo-1** (Vinhedo, SP) como *mesma* decisão (ainda BR, Still Always Free), sem mudar arquitetura.

## Critério de sucesso

- Latência de busca `fast` &lt; 1 s na VM
- `scripts/smoke_api.sh https://IP_OU_DOMINIO` verde
- Custo recorrente **R$ 0** (monitorar uso só se ativar pay-as-you-go por engano)