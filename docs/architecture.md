# Arquitetura — Ofício Claro

## Objetivo

Permitir que uma pessoa descreva em linguagem natural um ato do Diário
Oficial do Município de Bauru e receba identificação verificável (tipo,
número, edição, página, trecho e link do PDF oficial).

A fonte da verdade é o PDF oficial da edição. O modelo de linguagem,
quando usado, apenas organiza evidências já recuperadas.

## Restrição permanente

Custo de desenvolvimento e operação: **R$ 0,00**. Processamento pesado
é local-first. GitHub Pages hospeda apenas frontend estático.

## Pipeline

```text
PDFs oficiais
  → coleta (lista explícita)
  → extração por página (PyMuPDF; OCR se necessário)
  → normalização conservadora
  → chunking (sem atravessar páginas)
  → índice SQLite/FTS5
  → retrieval lexical
  → resposta determinística (Ollama opcional)
  → validação de evidências
  → interface + PDF #page=N
```

## Dois modos

### Modo local completo

- Frontend servido pelo FastAPI
- SQLite/FTS5 local
- Ollama opcional
- PDFs abertos na origem oficial

### Modo público simplificado

- Frontend estático (GitHub Pages)
- Busca lexical no navegador (`frontend/js/static_search.js`) sobre
  `frontend/data/search_index.json`, exportado pelo pipeline
- Sem LLM hospedado
- Não apresentar como equivalente ao RAG completo

## Etapa atual

**Etapa 1:** três PDFs dos casos-ouro. Embeddings, híbrido, crawler e
expansão do corpus ficam para depois da validação dos casos positivos e
negativos.

## Contratos

Schemas em `schemas/`:

- `document.schema.json`
- `page.schema.json`
- `chunk.schema.json`
- `response.schema.json`

Lista explícita de fontes: `data/sources.json`.
