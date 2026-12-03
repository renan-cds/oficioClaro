# Hospedagem — onde publicar (foco Brasil)

## Situação hoje

| Peça | Onde fica | Limitação |
|------|-----------|-----------|
| Interface (HTML/CSS/JS) | **GitHub Pages** (`renan-cds.github.io/oficioClaro`) | CDN global (não é datacenter BR); **sem API, sem PDF espelhado** |
| Busca completa + download | **FastAPI** na VM / seu PC (`uvicorn` porta 8000) | Precisa máquina ligada |
| PDFs oficiais | Link direto `www2.bauru.sp.gov.br` | Timeout/bloqueio fora da rede local; por isso falha o “Baixar PDF” no modo só-estático |
| Cópia local | `data/raw/*.pdf` | Servida pela API em `GET /api/pdf/{document_id}` quando existe espelhamento |

## Arquitetura recomendada para produção (Brasil)

**Opção A — VPS no Brasil (mais simples, R$ 30–80/mês)**  
Um servidor em São Paulo (Locaweb, Hostinger BR, Contabo, etc.):

- Nginx: `/` → arquivos `frontend/`
- Nginx: `/api` → `uvicorn` (busca + ` /api/pdf/...`)
- Disco: `data/raw/` + SQLite (`data/index/`)
- Ollama opcional na mesma VM (RAM ≥ 16 GB se usar IA local)

**Opção B — híbrido com edge BR**  
- **R2/Backblaze** ou **S3 sa-east-1**: PDFs após harvest  
- **Fly.io / Railway região `gru` (São Paulo)** ou **AWS sa-east-1**: API FastAPI  
- **Cloudflare** (opcional): DNS + cache estático na frente do front  
- GitHub Pages só como demo; produção aponta DNS para a VM/container BR  

**Opção C — acadêmico / baixo custo**  
- Pages para demo estática  
- API em máquina da UNESP/rede Bauru durante avaliação  
- PDFs via harvest local + `import_official_pdfs.py`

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

1. Definir domínio (ex. `oficioclaro.unesp.br` ou subdomínio da prefeitura/parceria).  
2. Escolher **Opção A ou B** e documentar credenciais fora do git.  
3. CI: build índice + deploy do front; rsync de `data/raw` e índice para a VPS (não commitar PDFs massivos no Git).