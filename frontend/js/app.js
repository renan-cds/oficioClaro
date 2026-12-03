(() => {
  const form = document.getElementById("search-form");
  const queryInput = document.getElementById("query");
  const submitBtn = document.getElementById("submit-btn");
  const statusEl = document.getElementById("status");
  const resultsEl = document.getElementById("results");
  const modePill = document.getElementById("mode-pill");

  const apiBase = window.OFICIO_CLARO_API || `${window.location.origin}/api/search`;

  (async () => {
    if (window.OficioClaroSearch?.preferStaticMode?.()) {
      modePill.textContent = "modo estático";
      try {
        const meta = await window.OficioClaroStaticSearch.loadMeta();
        if (meta.fixture_mode) {
          modePill.textContent = "demo (fixtures)";
        }
      } catch {
        /* ignore */
      }
    }
  })();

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

  function editionLabel(act) {
    if (act.edition_label) {
      const num = String(act.edition_label).replace("especial_", "");
      return `edição especial ${escapeHtml(num)}`;
    }
    if (act.edition != null) {
      return `Edição ${escapeHtml(act.edition)}`;
    }
    return "Edição";
  }

  function renderAct(act) {
    const title = [act.act_type, act.act_number].filter(Boolean).join(" ") || "Ato localizado";
    const pdfUrl =
      act.source_url ||
      window.OficioClaroPdf.buildPdfUrl(act.source_url, act.page_number);

    return `
      <article class="result" data-status="found">
        <h2>${escapeHtml(title)}</h2>
        <p>${escapeHtml(act.title || "")}</p>
        <div class="meta">
          <span>${editionLabel(act)}</span>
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
        <p class="hint">O fragmento #page=N depende do visualizador PDF.</p>
      </article>
    `;
  }

  function renderResponse(payload) {
    const status = payload.status || "error";
    const blocks = [
      `<article class="result" data-status="${escapeHtml(status)}">
        <h2>${escapeHtml(status === "not_found" ? "Nenhum resultado" : "Resultado")}</h2>
        <p>${escapeHtml(payload.answer || "")}</p>
        <div class="meta">
          <span>status: ${escapeHtml(status)}</span>
          <span>confiança: ${escapeHtml(payload.confidence)}</span>
          <span>modo: ${escapeHtml(payload.mode || "deterministic")}</span>
        </div>
        ${
          payload.scope_note
            ? `<p class="hint">${escapeHtml(payload.scope_note)}</p>`
            : ""
        }
      </article>`,
    ];

    if (status === "ambiguous" && (payload.acts || []).length > 1) {
      blocks.push(
        `<article class="result" data-status="ambiguous"><p>Múltiplos candidatos — escolha o ato correto.</p></article>`
      );
    }

    for (const act of payload.acts || []) {
      blocks.push(renderAct(act));
    }

    if (payload.clarification_prompt) {
      blocks.push(
        `<article class="result" data-status="needs_clarification"><p>${escapeHtml(
          payload.clarification_prompt
        )}</p></article>`
      );
    }

    resultsEl.innerHTML = blocks.join("");
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const query = queryInput.value.trim();
    if (!query) {
      setStatus("Digite uma pergunta sobre o Diário Oficial.", "error");
      resultsEl.innerHTML = "";
      return;
    }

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
      if (payload.mode === "static") {
        modePill.textContent = "modo estático";
      } else {
        modePill.textContent = payload.mode === "ollama" ? "modo ollama" : "modo local";
      }
    } catch (error) {
      console.error(error);
      setStatus(
        "Não foi possível concluir a busca. Verifique se a API local está em execução.",
        "error"
      );
      resultsEl.textContent = "";
      modePill.textContent = "erro de processamento";
    } finally {
      submitBtn.disabled = false;
    }
  });
})();