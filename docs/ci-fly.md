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

## Produção manual (fallback)

```bash
flyctl deploy --remote-only --ha=false -a oficio-claro-bauru
```