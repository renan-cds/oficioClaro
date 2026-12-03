# Modo autônomo na VM (sem rodar no seu PC)

## Por que não é o mesmo que “baixar no Chrome”

Da **VM do agente**, `curl`, `httpx` e Playwright recebem **timeout** ao falar com `www2.bauru.sp.gov.br`. Não é bug do Ofício Claro — é rota de rede do datacenter.

O **único canal estável daqui** é o **WebFetch do Cursor**: ele traz o **texto** do PDF (não o binário).

## O que o agente faz sozinho

1. **PDFs que você anexou** → `import_official_pdfs.py` (casos-ouro oficiais, `acceptance: true`).
2. **Catálogo** → listagens em `data/catalog/html/*.md` + `dom_inventory.json`.
3. **Corpus extra** → o agente chama WebFetch, grava em `data/catalog/fetched_text/*.txt`, e o pipeline ingere com `web_text_ingest.py`.
4. **IA** → `OFICIO_CLARO_AUTO_LLM=1` + Ollama na VM.

Um comando:

```bash
./scripts/autonomous_vm.sh
# ou
./scripts/ia_up.sh
```

## Coleta “imensidão” sem seu PC

O agente (este cloud) pode, em lotes:

- WebFetch em cada URL do inventário;
- copiar para `data/catalog/fetched_text/dom_....txt`;
- reindexar (`ingest_all_fetched` → `process_extracted` → `build_index`).

Binário PDF e link `#page=N` continuam apontando para a **URL oficial**; o índice usa o texto capturado.

## Quando ainda precisa do seu PC

Só se você quiser **milhares de PDFs binários locais** ou **harvest_dom.py** via rede doméstica. Para RAG + IA na VM, **não é obrigatório**.