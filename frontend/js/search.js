/**
 * Cliente de busca do Ofício Claro.
 * Em modo local, fala com a API FastAPI.
 */
(function () {
  function preferStaticMode() {
    const params = new URLSearchParams(window.location.search);
    if (params.get("static") === "1") {
      return true;
    }
    const host = window.location.hostname || "";
    return host.endsWith("github.io");
  }

  async function searchActs(query, options) {
    const opts = options || {};
    const limit = opts.limit || 8;

    if (preferStaticMode() && window.OficioClaroStaticSearch) {
      return window.OficioClaroStaticSearch.searchStatic(query, { limit });
    }

    const apiUrl = opts.apiUrl || `${window.location.origin}/api/search`;

    try {
      const response = await fetch(apiUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query, limit, use_llm: true }),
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

  window.OficioClaroSearch = { searchActs, preferStaticMode };
})();
