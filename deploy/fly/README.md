# Fly.io — produção R$ 0 (São Paulo)

Substitui Oracle (cadastro chato). Decisão: [`docs/infra-decisao.md`](../../docs/infra-decisao.md).

## Por que Fly

- Login com **GitHub** (minutos, sem formulário Oracle).
- Plano **Free**: ~US$ 5/mês de uso com cartão (sem cobrança enquanto ficar dentro do limite).
- Região **`gru`** (São Paulo).
- Deploy **100% GitHub Actions** após um secret.

## Setup único (agente ou você — sem escolher provedor)

1. [fly.io](https://fly.io) → **Sign up with GitHub**.
2. Adicionar cartão (libera US$ 5/mês no Free — padrão IA aceito).
3. Na sua máquina ou Codespace (uma vez):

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

## Oracle

Só fallback manual: [`deploy/oracle/README.md`](../oracle/README.md).