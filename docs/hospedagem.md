# Hospedagem — onde publicar (foco Brasil)

## Situação hoje

| Peça | Onde fica | Limitação |
|------|-----------|-----------|
| Interface (HTML/CSS/JS) | **GitHub Pages** (`renan-cds.github.io/oficioClaro`) | CDN global (não é datacenter BR); **sem API, sem PDF espelhado** |
| Busca completa + download | **FastAPI** na VM / seu PC (`uvicorn` porta 8000) | Precisa máquina ligada |
| PDFs oficiais | Link direto `www2.bauru.sp.gov.br` | Timeout/bloqueio fora da rede local; por isso falha o “Baixar PDF” no modo só-estático |
| Cópia local | `data/raw/*.pdf` | Servida pela API em `GET /api/pdf/{document_id}` quando existe espelhamento |

## Arquitetura (decidida — R$ 0)

Ver **[infra-decisao.md](infra-decisao.md)** (sem escolha manual).

<<<<<<< HEAD
- **Produção:** **Fly.io** região **gru** — `fly.toml`, `deploy/fly/`
- **Demo:** GitHub Pages (este repositório, branch `main`)
- **Referência de mercado:** [infra-opcoes-gratis-br.md](infra-opcoes-gratis-br.md)

Oracle só como fallback (`deploy/oracle/`).
=======
- **Produção:** Oracle Always Free, São Paulo — API + PDF + Nginx (`deploy/oracle/`)
- **Demo:** GitHub Pages (este repositório, branch `main`)
- **Referência de mercado:** [infra-opcoes-gratis-br.md](infra-opcoes-gratis-br.md)

VPS pagas ou Fly/Railway só entram se a conta Oracle falhar de forma permanente (exceção documentada no runbook Oracle).
>>>>>>> origin/main

## Download de PDF (comportamento correto)

1. Com API: links usam `/api/pdf/{document_id}` quando o arquivo está em `data/raw/`.  
2. `?download=1` força nome de arquivo no download.  
3. Sem espelhamento: API informa URL oficial do portal (pode falhar fora da rede PMB).

```bash
python scripts/harvest_dom.py --download --max 500
python scripts/run_pipeline.py --skip-download
```

Deploy passo a passo: [deploy-vps.md](deploy-vps.md) e pasta `deploy/`.

## Próximo passo operacional (agente)

<<<<<<< HEAD
1. Fly.io (GitHub) + secret `FLY_API_TOKEN` → workflow **fly-deploy**  
2. `harvest_prod.sh` via `fly ssh console`  
3. Pages no `main` automático  
4. Domínio opcional apontando para `*.fly.dev`
=======
1. Conta Oracle + VM com `deploy/oracle/cloud-init.yaml`  
2. `harvest_prod.sh` na VM  
3. Domínio no Cloudflare quando existir (opcional)  
4. Pages já deployam sozinhos no `main`
>>>>>>> origin/main
