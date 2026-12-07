# Fly.io — produção R$ 0 (São Paulo)

Substitui Oracle (cadastro chato). Decisão: [`docs/infra-decisao.md`](../../docs/infra-decisao.md).

## Por que Fly

- Login com **GitHub** (minutos, sem formulário Oracle).
- Plano **Free**: ~US$ 5/mês de uso com cartão (sem cobrança enquanto ficar dentro do limite).
- Região **`gru`** (São Paulo).
- Deploy **100% GitHub Actions** após um secret.

## Login no CLI (VM / agente)

Depois de logar no site com GitHub:

1. Na VM: `export PATH="$HOME/.fly/bin:$PATH" && flyctl auth login` → abrir o link no Chrome da VM → **Authorize**.
2. Ou no [dashboard Fly](https://fly.io/dashboard/personal) → **Account** → gerar token de deploy e exportar `FLY_API_TOKEN`.

Automação após auth:

```bash
./scripts/fly_setup.sh
```

## Setup único (cartão + app)

1. [fly.io](https://fly.io) → **Sign up with GitHub** (feito).
2. Adicionar cartão no billing (libera US$ 5/mês no Free).
3. Alternativa manual:

```bash
curl -L https://fly.io/install.sh | sh
fly auth login
fly apps create oficio-claro-bauru --org personal   # se o nome existir, mude em fly.toml
fly volumes create oficio_data --region gru --size 5 -a oficio-claro-bauru
fly tokens create deploy -a oficio-claro-bauru -x 175200h
```

4. GitHub → repo **oficioClaro** → Settings → Secrets → `FLY_API_TOKEN` = token completo (`FlyV1 …`).

5. Actions → workflow **fly-deploy** → Run workflow.

## Harvest na nuvem

```bash
fly ssh console -a oficio-claro-bauru
cd /app && OFICIO_DATA_DIR=/data ./scripts/harvest_prod.sh http://127.0.0.1:8080
```

(Volume 5 GB: cabe MVP; PDFs completos 2017+ podem exigir aumento de volume depois.)

## Smoke

```bash
./scripts/smoke_api.sh https://oficio-claro-bauru.fly.dev
```

Localizador PMB (paridade):

```bash
curl -sS 'https://oficio-claro-bauru.fly.dev/api/locate?q=37135' \
  | jq '{mode,pmb_hit_count,hit_count}'
# esperado: mode "locator_pmb", pmb_hit_count 18
```

Ver [docs/busca-e-modos.md](../../docs/busca-e-modos.md).

## Oracle

Só fallback manual: [`deploy/oracle/README.md`](../oracle/README.md).