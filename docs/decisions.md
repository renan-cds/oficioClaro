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

## ADR-010 — Tipo de publicação DO

- **Decisão:** parser de nome de arquivo restrito a `publication_type: DO`, com padrões `do_YYYYMMDD_N.pdf` e `do_YYYYMMDD_especial_N.pdf`.
- **Motivo:** evitar tratar sufixo `especial` como edição ordinária.

## ADR-011 — Corpus parcial com escopo declarado

- **Decisão:** se apenas parte das seis URLs baixar, a API responde com `scope_note` listando `document_id` indexados; aceite bloqueado.
- **Motivo:** demonstração útil sem fingir corpus completo.

## ADR-012 — Ranking por folga de score

- **Decisão:** descartar hits abaixo de 15% do melhor score; `found` só com folga ≥3× sobre o segundo grupo.
- **Motivo:** reduzir ambiguidade da consulta FTS5 em modo OR.

## ADR-013 — Ollama opcional; off na Fly free

- **Decisão:** na Fly (`shared-cpu-1x` / **2 GB** + `auto_stop_machines`) `OFICIO_CLARO_AUTO_LLM=0`. Busca e atos vêm do motor determinístico + PMB/espelho. Ollama **não** fica “sempre online” nesse plano R$ 0.
- **Por quê off:** carregar mesmo `tinyllama` compete com FastAPI + PyMuPDF e estoura memória; máquina parada zera o processo; manter `min_machines_running=1` + RAM maior sai do free tier.
- **Quando ligar:** PC/VPS com **≥16 GB** (`scripts/ia_up.sh`), ou Ollama em **outra máquina** via `OFICIO_CLARO_OLLAMA_URL` + `OFICIO_CLARO_AUTO_LLM=1` e `OFICIO_CLARO_LLM_MODE=polish` (padrão recomendado) ou `full`.
- **Papel do LLM:** só reescrever texto (`polish`) ou JSON estruturado (`full`) **depois** das evidências — nunca “achar” documento no lugar do FTS/PMB.
- **Health:** `/api/health` expõe `ollama` + `ollama_detail.reason`.

## ADR-014 — Embeddings condicionais

- **Decisão:** vetores e híbrido só após `quality_report.acceptance == true` (ou `OFICIO_CLARO_STAGE2=1`).
- **Motivo:** validar lexical e citações antes de custo de memória.

## ADR-015 — Paridade PMB no localizador (R$ 0)

- **Decisão:** `GET/POST /api/locate` replica o POST do formulário oficial (`pmb_search.py`); UI envia protocolos (5+ dígitos) para essa rota; `OFICIO_PMB_SEARCH=1` por padrão na Fly.
- **Alternativas:** depender só do espelho harvestado; API paga de busca; proxy pago.
- **Motivo:** paridade imediata com o portal (ex. 18 ocorrências de `37135`) sem custo; harvest continua ampliando o RAG em `/api/search`.
- **Detalhes:** [busca-e-modos.md](busca-e-modos.md).
