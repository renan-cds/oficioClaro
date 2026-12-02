# Decisões técnicas

Registro das decisões da etapa 1. Alternativas consideradas e motivo.

## ADR-001 — Python 3.11+

- **Decisão:** Python 3.11 ou superior.
- **Alternativas:** Node.js; Java.
- **Motivo:** ecossistema maduro para PDF (PyMuPDF), SQLite e NLP local.

## ADR-002 — requirements.txt

- **Decisão:** `requirements.txt` pinado.
- **Alternativas:** Poetry, PDM, uv lock exclusivo.
- **Motivo:** menor atrito para três integrantes em ambientes distintos.
  Pode migrar depois sem mudar o pipeline.

## ADR-003 — SQLite FTS5 primeiro

- **Decisão:** busca lexical com SQLite FTS5 na etapa 1.
- **Alternativas:** BM25 puro em memória; Whoosh; Elasticsearch.
- **Motivo:** zero servidor, suficiente para três PDFs, facilita filtros
  por município/edição/data. BM25 puro fica como extensão.

## ADR-004 — Embeddings adiados

- **Decisão:** Sentence Transformers / FAISS somente na etapa 2.
- **Motivo:** validar recuperação lexical e citações antes de adicionar
  custo de memória e complexidade.

## ADR-005 — PDFs fora do Git

- **Decisão:** PDFs e índices ficam em `data/` e são ignorados pelo Git.
- **Motivo:** tamanho, reprodução via download oficial e respeito aos
  termos do portal. `data/sources.json` versiona apenas metadados/URLs.

## ADR-006 — Resposta determinística como padrão

- **Decisão:** a API responde por template estruturado a partir dos
  chunks; Ollama é opcional (`use_llm=true`).
- **Motivo:** demonstração reproduzível sem depender de hardware para
  LLM; reduz alucinação; atende ao modo público simplificado.

## ADR-007 — Sem LangChain / ADK no MVP

- **Decisão:** pipeline direto em módulos Python.
- **Motivo:** controle fino de ingestão, citação e validação; menos
  magia na depuração dos três casos-ouro.

## ADR-008 — Página 1-based

- **Decisão:** `page_number` sempre inicia em 1 (visualizador PDF).
- **Motivo:** o link `#page=N` e a citação ao usuário devem coincidir
  com o PDF oficial.

## ADR-009 — Crawler amplo adiado

- **Decisão:** lista explícita das três URLs na etapa 1.
- **Motivo:** validar extração/recuperação antes de coleta incremental.
