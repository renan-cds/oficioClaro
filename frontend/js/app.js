(() => {
  const form = document.getElementById("search-form");
  const queryInput = document.getElementById("query");
  const submitBtn = document.getElementById("submit-btn");
  const statusEl = document.getElementById("status");
  const resultsEl = document.getElementById("results");
  const modePill = document.getElementById("mode-pill");

  const apiBase = window.OFICIO_CLARO_API || `${window.location.origin}/api/search`;

  function setStatus(message, kind = "loading") {
    statusEl.hidden = !message;
    statusEl.dataset.kind = kind;
    statusEl.textContent = message || "";
  }

  function escapeHtml(value) {
    return String(value)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function renderAct(act) {
    const title = [act.act_type, act.act_number].filter(Boolean).join(" ") || "Ato localizado";
    const pdfUrl =
      act.source_url ||
      window.OficioClaroPdf.buildPdfUrl(act.source_url, act.page_number);

    return `
      <article class="result">
        <h2>${escapeHtml(title)}</h2>
        <p>${escapeHtml(act.title || "")}</p>
        <div class="meta">
          <span>Edição ${escapeHtml(act.edition)}</span>
          <span>Página ${escapeHtml(act.page_number)}${
            act.page_count ? ` de ${escapeHtml(act.page_count)}` : ""
          }</span>
          ${
            act.publication_date
              ? `<span>Publicação ${escapeHtml(act.publication_date)}</span>`
              : ""
          }
        </div>
        <blockquote>${escapeHtml(act.excerpt || "")}</blockquote>
        <p>
          <a href="${escapeHtml(pdfUrl)}" target="_blank" rel="noopener noreferrer">
            Abrir PDF oficial na página ${escapeHtml(act.page_number)}
          </a>
        </p>
      </article>
    `;
  }

  function renderResponse(payload) {
    const blocks = [
      `<article class="result">
        <h2>Resultado</h2>
        <p>${escapeHtml(payload.answer || "")}</p>
        <div class="meta">
          <span>status: ${escapeHtml(payload.status)}</span>
          <span>confiança: ${escapeHtml(payload.confidence)}</span>
          <span>modo: ${escapeHtml(payload.mode || "deterministic")}</span>
        </div>
      </article>`,
    ];

    for (const act of payload.acts || []) {
      blocks.push(renderAct(act));
    }

    if (payload.clarification_prompt) {
      blocks.push(
        `<article class="result"><p>${escapeHtml(
          payload.clarification_prompt
        )}</p></article>`
      );
    }

    resultsEl.innerHTML = blocks.join("");
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const query = queryInput.value.trim();
    if (!query) return;

    submitBtn.disabled = true;
    resultsEl.innerHTML = "";
    setStatus("Pesquisando no Diário Oficial…", "loading");
    modePill.textContent = "pesquisando";

    try {
      const payload = await window.OficioClaroSearch.searchActs(query, {
        apiUrl: apiBase,
      });
      setStatus("");
      renderResponse(payload);
      modePill.textContent = payload.mode === "ollama" ? "modo ollama" : "modo local";
    } catch (error) {
      console.error(error);
      setStatus(
        "Não foi possível concluir a busca. Verifique se a API local está em execução.",
        "error"
      );
      modePill.textContent = "erro";
    } finally {
      submitBtn.disabled = false;
    }
  });
})();
