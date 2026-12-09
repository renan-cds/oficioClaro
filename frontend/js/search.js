/**
 * Cliente de busca do Ofício Claro.
 * Preferência: /api/query (router) + stream SSE para progresso real.
 */
(function () {
  const STAGE_LABELS = {
    guard: "Verificando o contexto da pergunta",
    classify: "Entendendo sua pergunta",
    local_index: "Consultando o índice",
    local_done: "Índice consultado",
    pmb_portal: "Ampliando a busca",
    pmb_filter: "Filtrando trechos encontrados",
    pmb_enrich: "Lendo PDF para localizar o trecho",
    pmb_enrich_done: "Leitura do PDF concluída",
    pmb_done: "Busca ampliada concluída",
    pmb_unavailable: "Fonte adicional indisponível",
    pmb_empty: "Sem resultados adicionais",
    skip_pmb: "Busca no índice local",
    done: "Organizando os resultados",
  };

  function preferStaticMode() {
    const params = new URLSearchParams(window.location.search);
    if (params.get("static") === "1") {
      return true;
    }
    const host = window.location.hostname || "";
    return host.endsWith("github.io");
  }

  function stageLabel(name) {
    return STAGE_LABELS[name] || name;
  }

  async function searchViaStream(origin, body, onStage) {
    const response = await fetch(`${origin}/api/search/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(body),
    });
    if (!response.ok || !response.body) {
      throw new Error(`Falha no stream (${response.status})`);
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let payload = null;
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop() || "";
      for (const chunk of parts) {
        const line = chunk
          .split("\n")
          .map((l) => l.trim())
          .find((l) => l.startsWith("data:"));
        if (!line) continue;
        let data;
        try {
          data = JSON.parse(line.replace(/^data:\s*/, ""));
        } catch {
          continue;
        }
        if (data.event === "stage" && typeof onStage === "function") {
          onStage(data.stage, data.detail || {});
        }
        if (data.event === "result") {
          payload = data.payload;
        }
        if (data.event === "error") {
          throw new Error(data.message || "erro no stream");
        }
      }
    }
    if (!payload) {
      throw new Error("Stream sem resultado final");
    }
    return payload;
  }

  async function searchActs(query, options) {
    const opts = options || {};
    const limit = opts.limit || 8;
    const useLlm = opts.use_llm === true;
    const fast = opts.fast !== false;

    if (preferStaticMode() && window.OficioClaroStaticSearch) {
      return window.OficioClaroStaticSearch.searchStatic(query, { limit });
    }

    const trimmed = String(query || "").trim();
    const useLocator =
      opts.locator === true || /^\d{5,}$/.test(trimmed);
    const origin =
      opts.apiOrigin ||
      opts.apiUrl?.replace(/\/api\/(search|locate|query)\/?$/, "") ||
      window.location.origin;

    const searchBody = {
      query: trimmed,
      limit: Math.max(limit, useLocator ? 20 : limit),
      use_llm: useLlm,
      fast,
    };
    if (opts.year) {
      searchBody.year = String(opts.year);
    }

    try {
      // Protocolo: locate direto (paridade). Texto: stream com etapas reais.
      if (useLocator) {
        const response = await fetch(`${origin}/api/query`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(searchBody),
        });
        if (!response.ok) {
          throw new Error(`Falha na busca (${response.status})`);
        }
        return response.json();
      }

      if (opts.onStage || opts.stream !== false) {
        try {
          return await searchViaStream(origin, searchBody, opts.onStage);
        } catch (streamErr) {
          console.warn("stream fallback", streamErr);
        }
      }

      const response = await fetch(`${origin}/api/search`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(searchBody),
      });
      if (!response.ok) {
        throw new Error(`Falha na busca (${response.status})`);
      }
      return response.json();
    } catch (error) {
      if (window.OficioClaroStaticSearch) {
        return window.OficioClaroStaticSearch.searchStatic(query, { limit });
      }
      throw error;
    }
  }

  window.OficioClaroSearch = {
    searchActs,
    preferStaticMode,
    stageLabel,
  };
})();
