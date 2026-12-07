# CI e deploy na Fly

## Deploy automático

- Workflow: `.github/workflows/fly-deploy.yml`
- Dispara em: **push na `main`** e **workflow_dispatch**
- Secret obrigatório: **`FLY_API_TOKEN`** (token deploy da Fly)

Configuração única no seu PC:

```bash
./scripts/setup_github_fly_secret.sh
gh workflow run fly-deploy.yml --repo renan-cds/oficioClaro --ref main
```

## Pushes do Cloud Agent (Cursor)

Commits feitos pelo agente (`cursoragent@cursor.com`) **podem não disparar** GitHub Actions neste repositório. Depois de mudanças do agente:

1. Confira em **Actions** se rodou `test` / `fly-deploy`.
2. Se não rodou, use **Run workflow** em `fly-deploy` (branch `main`), ou faça um push/merge pela sua conta (`gh`/`git` local).

## GitHub Pages (demo estática)

O workflow `pages` exige **uma vez** no repositório:

**Settings → Pages → Build and deployment → Source: GitHub Actions**

(O token do CI não consegue criar o site automaticamente neste repo.)

## Harvest na Fly (índice real)

```bash
flyctl ssh console -a oficio-claro-bauru -C 'bash -lc "/app/scripts/harvest_prod_fly.sh"'
```

Log no volume: `/data/harvest_prod.log`

## Produção manual (fallback)

```bash
flyctl deploy --remote-only --ha=false -a oficio-claro-bauru
```

## Smoke pós-deploy

```bash
./scripts/smoke_api.sh https://oficio-claro-bauru.fly.dev
curl -sS 'https://oficio-claro-bauru.fly.dev/api/locate?q=37135' | jq '.pmb_hit_count'
```

Documentação de busca: [busca-e-modos.md](busca-e-modos.md).