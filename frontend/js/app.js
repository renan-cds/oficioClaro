(() => {
  const form = document.getElementById("search-form");
  const queryInput = document.getElementById("query");
  const submitBtn = document.getElementById("submit-btn");
  const statusEl = document.getElementById("status");
  const processEl = document.getElementById("process-steps");
  const resultsEl = document.getElementById("results");
  const modePill = document.getElementById("mode-pill");

  const apiBase = window.OFICIO_CLARO_API || `${window.location.origin}/api/search`;

  const PIPELINE_STEPS = [
    { id: "understand", label: "Entendendo sua pergunta" },
    { id: "corpus", label: "Consultando o Diário Oficial (DOM)" },
    { id: "rag", label: "Localizando trechos relevantes" },
    { id: "organize", label: "Organizando os resultados" },
  ];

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
    } else {
      modePill.textContent = "busca rápida (DOM)";
    }
  })();

  function setStatus(message, kind = "loading") {
    statusEl.hidden = !message;
    statusEl.dataset.kind = kind;
    statusEl.textContent = message || "";
  }

  function renderProcessSteps(activeIndex) {
    if (!processEl) return;
    processEl.hidden = false;
    processEl.innerHTML = `
      <ol class="process-steps" aria-label="Etapas da busca">
        ${PIPELINE_STEPS.map((step, index) => {
          let state = "pending";
          if (index < activeIndex) state = "done";
          if (index === activeIndex) state = "active";
          return `<li class="process-step" data-state="${state}">${escapeHtml(step.label)}</li>`;
        }).join("")}
      </ol>`;
  }

  function hideProcessSteps() {
    if (processEl) {
      processEl.hidden = true;
      processEl.innerHTML = "";
    }
  }

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  function escapeHtml(value) {
    return String(value)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function editionLabel(act) {
    if (act.edition_display) {
      return escapeHtml(act.edition_display);
    }
    if (act.edition_label) {
      const num = String(act.edition_label).replace("especial_", "");
      return `edição especial ${escapeHtml(num)}`;
    }
    if (act.edition != null) {
      return `Edição ${escapeHtml(act.edition)}`;
    }
    return "Edição";
  }

  function renderCard(card) {
    const pdfUrl = card.source_url || "#";
    return `
      <article class="result-card">
        <h2>${escapeHtml(card.title)}</h2>
        <div class="card-tags">
          <span class="tag">${escapeHtml(card.category || "DOM")}</span>
          ${card.publication_date ? `<span class="tag muted">${escapeHtml(card.publication_date)}</span>` : ""}
          ${card.page_label ? `<span class="tag muted">${escapeHtml(card.page_label)}</span>` : ""}
        </div>
        <p class="card-snippet">${escapeHtml(card.snippet || "")}</p>
        <p class="card-meta">${editionLabel(card)}</p>
        <a class="card-link" href="${escapeHtml(pdfUrl)}" target="_blank" rel="noopener noreferrer">
          Abrir PDF oficial
        </a>
      </article>
    `;
  }

  function renderAct(act) {
    const title = [act.act_type, act.act_number].filter(Boolean).join(" ") || "Ato localizado";
    const pdfUrl =
      act.source_url ||
      window.OficioClaroPdf.buildPdfUrl(act.source_url, act.page_number);

    return `
      <article class="result" data-status="found">
        <h2>${escapeHtml(title)}</h2>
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
      </article>
    `;
  }

  function renderResponse(payload) {
    const status = payload.status || "error";
    const count = (payload.result_cards || payload.acts || []).length;
    const blocks = [
      `<article class="result result-summary" data-status="${escapeHtml(status)}">
        <p class="result-count">${count} resultado${count === 1 ? "" : "s"}</p>
        <p>${escapeHtml(payload.answer || "")}</p>
        ${
          payload.scope_note
            ? `<p class="hint">${escapeHtml(payload.scope_note)}</p>`
            : ""
        }
      </article>`,
    ];

    const cards = payload.result_cards || [];
    if (cards.length) {
      for (const card of cards) {
        blocks.push(renderCard(card));
      }
    } else {
      for (const act of payload.acts || []) {
        blocks.push(renderAct(act));
      }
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
      hideProcessSteps();
      return;
    }

    submitBtn.disabled = true;
    resultsEl.innerHTML = "";
    setStatus("");
    renderProcessSteps(0);
    modePill.textContent = "processando";

    const progress = (async () => {
      await sleep(120);
      renderProcessSteps(1);
      await sleep(160);
      renderProcessSteps(2);
    })();

    try {
      const payload = await window.OficioClaroSearch.searchActs(query, {
        apiUrl: apiBase,
        fast: true,
        use_llm: false,
      });
      await progress;
      renderProcessSteps(3);
      await sleep(80);
      hideProcessSteps();
      renderResponse(payload);
      if (payload.mode === "static") {
        modePill.textContent = "modo estático";
      } else if (payload.mode === "ollama") {
        modePill.textContent = "resposta com IA";
      } else {
        modePill.textContent = "busca rápida (DOM)";
      }
    } catch (error) {
      console.error(error);
      hideProcessSteps();
      setStatus(
        "Não foi possível concluir a busca. Verifique se a API local está em execução.",
        "error"
      );
      resultsEl.textContent = "";
      modePill.textContent = "erro";
    } finally {
      submitBtn.disabled = false;
    }
  });
})();