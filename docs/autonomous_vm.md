# Modo autônomo na VM (sem rodar no seu PC)

## Por que não é o mesmo que “baixar no Chrome”

Da **VM do Cloud Agent (Cursor)**, `curl`, `httpx` e Playwright costumam receber **timeout** ao falar com `www2.bauru.sp.gov.br`. Não é bug do Ofício Claro — é rota de rede do datacenter.

**Exceção:** a app em produção na **Fly `gru`** alcança a PMB. Lá funcionam harvest, `/api/locate` e `scripts/probe_pmb_search.py`.

O **WebFetch do Cursor** traz **texto** de PDFs (não o binário) — útil só na VM do agente para ingestão alternativa.

## O que o agente faz sozinho (cloud US/EU)

1. **PDFs que você anexou** → `import_official_pdfs.py` (casos-ouro oficiais, `acceptance: true`).
2. **Catálogo** → listagens em `data/catalog/html/*.md` + `dom_inventory.json`.
3. **Corpus extra** → WebFetch → `data/catalog/fetched_text/*.txt` → `web_text_ingest.py`.
4. **Código e deploy** → merge na `main`, `fly-deploy`, smoke na URL Fly.

**Não dependa** do agente cloud para testar `37135` no PMB — use:

```bash
curl -sS 'https://oficio-claro-bauru.fly.dev/api/locate?q=37135' | jq '.pmb_hit_count'
```

## O que roda na Fly ou no seu PC

| Tarefa | Cloud Agent | Fly `gru` | PC BR |
|--------|-------------|-----------|-------|
| `harvest_dom.py` | ❌ | ✅ | ✅ |
| Paridade PMB (`/api/locate`) | ❌ | ✅ | ✅ (API local) |
| Aceite com PDF binário | anexos | `fly ssh` | rede doméstica |

```bash
# Na Fly (SSH)
cd /app && python scripts/harvest_dom.py --download --max 50
```

## Modo IA local na VM do agente

```bash
./scripts/autonomous_vm.sh
# ou
./scripts/ia_up.sh
```

`OFICIO_PMB_SEARCH=0` se a VM não alcançar a PMB; protocolos ficarão só no espelho local.

## Coleta “imensidão” sem seu PC

Na VM do agente, em lotes:

- WebFetch por URL do inventário;
- `data/catalog/fetched_text/dom_....txt`;
- reindexar (`ingest_all_fetched` → `process_extracted` → `build_index`).

Links continuam na **URL oficial**; o índice usa texto capturado.

## Referência

[busca-e-modos.md](busca-e-modos.md) · [corpus_e_harvest.md](corpus_e_harvest.md)