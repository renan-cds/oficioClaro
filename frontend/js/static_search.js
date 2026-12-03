/**
 * Busca lexical no índice JSON exportado (modo GitHub Pages / sem API).
 */
(function () {
  const INDEX_URL = "data/search_index.json";
  const META_URL = "data/export_meta.json";

  let indexCache = null;
  let metaCache = null;

  function stripDiacritics(value) {
    return String(value || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "");
  }

  function tokenize(text) {
    return stripDiacritics(text)
      .toLowerCase()
      .split(/[^a-z0-9]+/)
      .filter((t) => t.length > 2);
  }

  async function loadIndex() {
    if (indexCache) {
      return indexCache;
    }
    const response = await fetch(INDEX_URL);
    if (!response.ok) {
      throw new Error(`Índice estático ausente (${response.status})`);
    }
    indexCache = await response.json();
    return indexCache;
  }

  async function loadMeta() {
    if (metaCache) {
      return metaCache;
    }
    try {
      const response = await fetch(META_URL);
      metaCache = response.ok ? await response.json() : {};
    } catch {
      metaCache = {};
    }
    return metaCache;
  }

  function rankChunks(query, chunks, limit) {
    const qTokens = tokenize(query);
    if (!qTokens.length) {
      return [];
    }
    const scored = chunks
      .map((chunk) => {
        const blob = stripDiacritics(
          `${chunk.excerpt || ""} ${chunk.act_type || ""} ${chunk.act_number || ""}`
        ).toLowerCase();
        let score = 0;
        for (const token of qTokens) {
          if (blob.includes(token)) {
            score += 1;
          }
        }
        return { chunk, score };
      })
      .filter((row) => row.score > 0)
      .sort((a, b) => b.score - a.score);

    const top = scored.slice(0, limit);
    if (!top.length) {
      return [];
    }
    const best = top[0].score;
    const gap = 0.15;
    return top.filter((row, idx) => {
      if (idx === 0) {
        return true;
      }
      return row.score >= best * (1 - gap);
    });
  }

  function actFromChunk(chunk) {
    const base = chunk.source_url || "";
    const page = chunk.page_number || 1;
    const pdfUrl = base.includes("#") ? base : `${base}#page=${page}`;
    return {
      act_type: chunk.act_type,
      act_number: chunk.act_number,
      title: null,
      act_date: null,
      publication_date: null,
      edition: chunk.edition,
      edition_label: chunk.edition_label,
      page_number: page,
      page_count: null,
      excerpt: chunk.excerpt,
      document_id: chunk.document_id,
      source_url: pdfUrl,
      chunk_ids: [chunk.chunk_id],
    };
  }

  async function searchStatic(query, options) {
    const limit = (options && options.limit) || 8;
    const index = await loadIndex();
    const meta = await loadMeta();
    const ranked = rankChunks(query, index.chunks || [], limit);

    const scope =
      meta.scope_note ||
      "DOM Bauru — demonstração estática (índice exportado; sem LLM no navegador).";

    if (!ranked.length) {
      return {
        status: "not_found",
        answer:
          "Não localizei trechos no índice publicado. Refine a consulta ou use o modo local completo com API.",
        acts: [],
        confidence: "none",
        refusal_reason: "no_evidence",
        scope_note: scope,
        mode: "static",
      };
    }

    const acts = ranked.map((row) => actFromChunk(row.chunk));
    const status = acts.length > 1 ? "ambiguous" : "found";
    const lead = acts[0];
    const label = [lead.act_type, lead.act_number].filter(Boolean).join(" ") || "Ato";

    return {
      status,
      answer:
        status === "found"
          ? `${label} — candidato no índice estático (página ${lead.page_number}). Confira o PDF oficial.`
          : "Vários trechos candidatos no índice estático. Escolha o ato e abra o PDF na página indicada.",
      acts,
      confidence: status === "found" ? "low" : "none",
      refusal_reason: null,
      scope_note: scope,
      mode: "static",
    };
  }

  window.OficioClaroStaticSearch = { searchStatic, loadMeta };
})();