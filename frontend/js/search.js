/**
 * Cliente de busca do Ofício Claro.
 * Em modo local, fala com a API FastAPI.
 */
(function () {
  async function searchActs(query, options) {
    const opts = options || {};
    const apiUrl = opts.apiUrl || `${window.location.origin}/api/search`;
    const limit = opts.limit || 8;

    const response = await fetch(apiUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, limit, use_llm: false }),
    });

    if (!response.ok) {
      const detail = await response.text();
      throw new Error(detail || `Falha na busca (${response.status})`);
    }

    return response.json();
  }

  window.OficioClaroSearch = { searchActs };
})();
