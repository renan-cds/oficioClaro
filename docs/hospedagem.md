# Hospedagem — onde publicar (foco Brasil)

## Situação hoje

| Peça | Onde fica | Limitação |
|------|-----------|-----------|
| Interface (HTML/CSS/JS) | **GitHub Pages** (`renan-cds.github.io/oficioClaro`) | CDN global (não é datacenter BR); **sem API, sem PDF espelhado** |
| Busca completa + download | **Fly.io gru** — https://oficio-claro-bauru.fly.dev | Volume `oficio_data` para PDFs/índice |
| PDFs oficiais | Link direto `www2.bauru.sp.gov.br` | Timeout fora da rede local; espelhar com harvest |
| Cópia local | `data/raw/*.pdf` | `GET /api/pdf/{document_id}` quando espelhado |

## Arquitetura (decidida — R$ 0)

Ver **[infra-decisao.md](infra-decisao.md)**.

- **Produção:** **Fly.io** região **gru** — `fly.toml`, `deploy/fly/`
- **Demo:** GitHub Pages (branch `main`, workflow `pages`)
- **CI deploy:** workflow `fly-deploy` em todo `push` na `main` (exige secret `FLY_API_TOKEN`)

Oracle só como fallback (`deploy/oracle/`).

## Deploy automático (GitHub → Fly)

1. No seu PC (com `flyctl auth login` e `gh auth login` como dono do repo):
   ```bash
   chmod +x scripts/setup_github_fly_secret.sh
   ./scripts/setup_github_fly_secret.sh
   ```
2. Teste manual: GitHub → **Actions** → **fly-deploy** → **Run workflow** (branch `main`).
3. Cada merge/push em `main` dispara deploy após o secret existir.

Sem o secret, o job falha no passo do `flyctl deploy`.

## Download de PDF (comportamento correto)

1. Com API: links usam `/api/pdf/{document_id}` quando o arquivo está em `data/raw/`.  
2. `?download=1` força nome de arquivo no download.  
3. Sem espelhamento: API informa URL oficial do portal (pode falhar fora da rede PMB).

```bash
python scripts/harvest_dom.py --download --max 500
python scripts/run_pipeline.py --skip-download
```

Deploy passo a passo: [deploy-vps.md](deploy-vps.md) e pasta `deploy/`.

## Próximo passo operacional

1. Secret `FLY_API_TOKEN` + workflow **fly-deploy**  
2. `harvest_prod.sh` via `fly ssh console -a oficio-claro-bauru`  
3. Corrigir **pages** (falhou por falta de environment `github-pages`)  
4. Domínio opcional apontando para `*.fly.dev`