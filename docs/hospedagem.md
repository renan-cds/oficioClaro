# Hospedagem — onde publicar (foco Brasil)

## Situação hoje

| Peça | Onde fica | Limitação |
|------|-----------|-----------|
| Interface (HTML/CSS/JS) | **GitHub Pages** (`renan-cds.github.io/oficioClaro`) | CDN global; **sem API**, sem PMB ao vivo, sem PDF espelhado |
| API + protocolos (paridade PMB) | **Fly.io gru** — https://oficio-claro-bauru.fly.dev | `/api/locate` consulta o portal quando `OFICIO_PMB_SEARCH=1` |
| Busca textual (FTS/RAG) | Mesma app Fly | Só edições no volume `/data` — ver `scope_note` |
| PDFs oficiais | Link direto `www2.bauru.sp.gov.br` | Localizador já devolve URL PMB; espelho opcional para `/api/pdf` |
| Cópia local | `data/raw/*.pdf` no volume | `GET /api/pdf/{document_id}` quando espelhado |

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

## Busca e PDF

- **Protocolo (5+ dígitos):** cards apontam para PDF no domínio PMB via `/api/locate` (ver [busca-e-modos.md](busca-e-modos.md)).
- **Texto:** `/api/search` sobre o índice espelhado.

### Download de PDF espelhado

1. Com arquivo em `data/raw`: `/api/pdf/{document_id}`.  
2. `?download=1` força nome de arquivo no download.  
3. Resultados do localizador PMB já trazem `source_url` oficial; espelho é opcional para cache/offline.

```bash
python scripts/harvest_dom.py --download --max 500
python scripts/run_pipeline.py --skip-download
```

Deploy passo a passo: [deploy-vps.md](deploy-vps.md) e pasta `deploy/`.

## Próximo passo operacional

1. Secret `FLY_API_TOKEN` + workflow **fly-deploy** (já em uso)  
2. Harvest incremental no volume — [corpus_e_harvest.md](corpus_e_harvest.md)  
3. GitHub Pages: Settings → **Source: GitHub Actions** (se ainda não ativado)  
4. Domínio opcional apontando para `*.fly.dev`