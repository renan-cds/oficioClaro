/**
 * Lógica compartilhada de busca — desktop e mobile.
 */
(function () {
  const RECENT_KEY = "oficio_claro_recent";
  const RECENT_MAX = 5;

  const PIPELINE_STEPS = [
    { id: "understand", label: "Entendendo sua pergunta" },
    { id: "corpus", label: "Consultando os repositórios" },
    { id: "rag", label: "Localizando documentos relevantes" },
    { id: "organize", label: "Organizando os resultados" },
  ];

  function escapeHtml(value) {
    return String(value)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  /**
   * Preenche o bloco "Trecho na página": texto ou tabela (quadro nome/matrícula).
   */
  function renderExcerptInto(el, data, fallbackText) {
    if (!el) return;
    const kind = data && data.excerpt_kind;
    const rows = (data && data.excerpt_rows) || [];
    const headers = (data && data.excerpt_headers) || [];
    const focus = (data && data.excerpt_focus) || [];
    if (kind === "table" && rows.length) {
      const focusKey = focus.length >= 2 ? `${focus[0]}|${focus[1]}` : "";
      const head =
        headers.length >= 2
          ? `<thead><tr><th>${escapeHtml(headers[0])}</th><th>${escapeHtml(
              headers[1]
            )}</th></tr></thead>`
          : "";
      const body = rows
        .map((row) => {
          const name = String((row && row[0]) || "");
          const code = String((row && row[1]) || "");
          const isFocus = focusKey && `${name}|${code}` === focusKey;
          return `<tr class="${isFocus ? "is-focus-row" : ""}"><td>${escapeHtml(
            name
          )}</td><td>${escapeHtml(code)}</td></tr>`;
        })
        .join("");
      el.classList.remove("is-empty");
      el.classList.add("is-table");
      el.innerHTML = `<table class="excerpt-table">${head}<tbody>${body}</tbody></table>`;
      return;
    }
    const text = ((data && data.excerpt) || fallbackText || "").trim();
    el.classList.remove("is-table");
    el.textContent = text || "Não há trecho indexado para este resultado.";
    el.classList.toggle("is-empty", !text);
  }

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  function loadRecent() {
    try {
      return JSON.parse(localStorage.getItem(RECENT_KEY) || "[]").slice(0, RECENT_MAX);
    } catch {
      return [];
    }
  }

  function saveRecent(query) {
    const list = loadRecent().filter((q) => q !== query);
    list.unshift(query);
    localStorage.setItem(RECENT_KEY, JSON.stringify(list.slice(0, RECENT_MAX)));
  }

  function editionLabel(cardOrAct) {
    if (cardOrAct.edition_display) {
      return escapeHtml(cardOrAct.edition_display);
    }
    if (cardOrAct.edition_label) {
      const num = String(cardOrAct.edition_label).replace("especial_", "");
      return `Edição especial ${escapeHtml(num)}`;
    }
    if (cardOrAct.edition != null) {
      return `Edição ${escapeHtml(cardOrAct.edition)}`;
    }
    return "";
  }

  function pdfFilename(card) {
    const raw =
      card.official_url || card.source_url || card.download_url || card.viewer_url || "";
    const path = String(raw).split("?")[0].split("#")[0];
    const name = path.split("/").pop() || "";
    return name.toLowerCase().endsWith(".pdf") ? name : "";
  }

  function formatDateBr(raw) {
    if (!raw) return "";
    const text = String(raw).trim();
    const iso = text.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (iso) {
      return `${iso[3]}/${iso[2]}/${iso[1]}`;
    }
    return text;
  }

  function dateSortKey(item) {
    const raw = String((item && item.publication_date) || "").trim();
    const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (iso) return `${iso[1]}-${iso[2]}-${iso[3]}`;
    const br = raw.match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
    if (br) return `${br[3]}-${br[2]}-${br[1]}`;
    const doc = String((item && item.document_id) || "");
    const dm = doc.match(/dom_(\d{4})(\d{2})(\d{2})_/i);
    if (dm) return `${dm[1]}-${dm[2]}-${dm[3]}`;
    return "";
  }

  function sortItemsNewestFirst(items) {
    return [...items].sort((a, b) => {
      const da = dateSortKey(a);
      const db = dateSortKey(b);
      if (da !== db) return db.localeCompare(da);
      const pa = a && a.page_number != null ? Number(a.page_number) : 999999;
      const pb = b && b.page_number != null ? Number(b.page_number) : 999999;
      return pa - pb;
    });
  }

  function cardMetaParts(card) {
    const dateLabel = card.publication_date_display || formatDateBr(card.publication_date);
    return [dateLabel, editionLabel(card), card.page_label]
      .map((part) => String(part || "").trim())
      .filter(Boolean);
  }

  function renderProcessStepsHtml(activeIndex) {
    return `
      <ol class="process-steps" aria-label="Etapas da busca">
        ${PIPELINE_STEPS.map((step, index) => {
          let state = "pending";
          if (index < activeIndex) state = "done";
          if (index === activeIndex) state = "active";
          return `<li class="process-step" data-state="${state}">${escapeHtml(step.label)}</li>`;
        }).join("")}
      </ol>`;
  }

  function renderCard(card, opts) {
    const pdfUrl = card.viewer_url || card.download_url || card.source_url || "#";
    let downloadUrl = card.download_url || pdfUrl;
    if (downloadUrl.includes("/api/pdf/") && !downloadUrl.includes("download=1")) {
      downloadUrl = `${downloadUrl.split("?")[0]}?download=1`;
    }
    const mirrored =
      card.pdf_mirrored === true || (card.pdf_mirrored === undefined && pdfUrl.includes("/api/pdf/"));
    const viewer = card.viewer_url || pdfUrl;
    const title = card.title || "Documento";
    const snippet = card.snippet || "";
    const meta = cardMetaParts(card);
    const metaHtml = meta
      .map((part, i) => {
        const text = i === 0 ? escapeHtml(part) : `· ${escapeHtml(part)}`;
        return `<span class="card-meta-part">${text}</span>`;
      })
      .join(" ");
    const badge = card.source_badge
      ? `<span class="card-badge ${card.provenance === "pmb" ? "tag-pmb" : "tag-local"}">${escapeHtml(card.source_badge)}</span>`
      : "";
    const file = pdfFilename(card);
    const docId = card.document_id || "";
    const pageNum = card.page_number != null ? String(card.page_number) : "";
    // encodeURIComponent evita quebrar o atributo com aspas/quebras de linha do trecho
    const extra = ` data-card-title="${escapeHtml(title)}" data-card-url="${escapeHtml(pdfUrl)}" data-card-viewer="${escapeHtml(viewer)}" data-card-download="${escapeHtml(downloadUrl)}" data-card-snippet="${encodeURIComponent(snippet)}" data-card-mirrored="${mirrored ? "1" : "0"}" data-card-doc="${escapeHtml(docId)}" data-card-page="${escapeHtml(pageNum)}"`;
    // Mobile (B): lista compacta — toque abre o documento no app
    if (opts.layout === "mobile") {
      return `
      <article class="result-card result-row"${extra} role="button" tabindex="0">
        <div class="card-row-main">
          <div class="card-row-head">
            <h2>${escapeHtml(title)}</h2>
            ${metaHtml ? `<p class="card-meta-line">${metaHtml}</p>` : ""}
          </div>
          ${snippet ? `<p class="card-snippet">${escapeHtml(snippet)}</p>` : ""}
        </div>
        <span class="card-link card-link-pdf" aria-hidden="true">Abrir</span>
      </article>`;
    }

    // Desktop (A): card limpo — título, meta, trecho, CTA principal + Resumo
    const canResumo = Boolean(docId && pageNum);
    return `
      <article class="result-card result-card-clean"${extra}>
        <div class="card-top">
          <div class="card-identity">
            <h2>${escapeHtml(title)}</h2>
            ${metaHtml ? `<p class="card-meta-line">${metaHtml}</p>` : ""}
          </div>
          ${badge}
        </div>
        ${snippet ? `<p class="card-snippet">${escapeHtml(snippet)}</p>` : ""}
        <div class="card-actions">
          ${file ? `<span class="card-filename">${escapeHtml(file)}</span>` : `<span class="card-filename"></span>`}
          <div class="card-ctas">
            ${
              canResumo
                ? `<button type="button" class="card-link card-resumo-btn" data-card-resumo>Resumo</button>`
                : ""
            }
            <a class="card-link" href="${escapeHtml(pdfUrl)}" target="_blank" rel="noopener noreferrer">Abrir PDF</a>
            <a class="card-link secondary" href="${escapeHtml(downloadUrl)}" target="_blank" rel="noopener noreferrer" download>Baixar</a>
          </div>
        </div>
        <div class="card-resumo-panel" hidden>
          <p class="excerpt-label">Por que aparece</p>
          <p class="card-resumo-status pdf-status" hidden></p>
          <p class="card-resumo-why summary-text why-summary"></p>
          <p class="excerpt-label">Trecho na página</p>
          <blockquote class="doc-excerpt card-resumo-excerpt"></blockquote>
          ${
            canResumo
              ? `<div class="doc-qa-box" data-doc-qa-box data-doc-id="${escapeHtml(docId)}" data-page-num="${escapeHtml(pageNum)}">
            <p class="excerpt-label">Perguntar sobre esta edição</p>
            <div class="doc-qa-chips">
              <button type="button" class="doc-qa-chip" data-doc-qa-chip="O que foi decidido neste ato?">O que foi decidido?</button>
              <button type="button" class="doc-qa-chip" data-doc-qa-chip="Quais regras, requisitos ou prazos estão definidos?">Regras e prazos</button>
              <button type="button" class="doc-qa-chip" data-doc-qa-chip="Quem é afetado ou citado neste documento?">Quem é afetado?</button>
            </div>
            <div class="doc-qa-thread" data-doc-qa-thread hidden></div>
            <p class="doc-qa-status pdf-status" data-doc-qa-status hidden aria-live="polite"></p>
            <form class="doc-qa-form" data-doc-qa-form>
              <input type="text" class="doc-qa-input" data-doc-qa-input maxlength="250" placeholder="Pergunte algo sobre este PDF…" aria-label="Perguntar sobre esta edição" />
              <button type="submit" class="doc-qa-submit" data-doc-qa-submit>Perguntar</button>
            </form>
          </div>`
              : ""
          }
        </div>
      </article>
    `;
  }

  function renderResponseHtml(payload, opts) {
    const status = payload.status || "error";
    const cards = sortItemsNewestFirst(payload.result_cards || []);
    const acts = sortItemsNewestFirst(payload.acts || []);
    const count = cards.length || acts.length;
    const answer = (payload.answer || "").trim();
    const resolved = (payload.query_resolved || "").trim();
    const original = (payload.query_original || (opts && opts.query) || "").trim();
    const rewriteNote =
      payload.rewrite_method &&
      payload.rewrite_method !== "identity" &&
      resolved &&
      resolved.toLowerCase() !== original.toLowerCase()
        ? `<p class="rewrite-note">Buscando por: <strong>${escapeHtml(resolved)}</strong></p>`
        : "";
    const blocks = [
      `<article class="result result-summary" data-status="${escapeHtml(status)}">
        <p class="result-count">${count} resultado${count === 1 ? "" : "s"}</p>
        ${rewriteNote}
        ${answer ? `<p class="summary-text">${escapeHtml(answer)}</p>` : ""}
      </article>`,
    ];
    if (!count && status === "not_found") {
      blocks.push(
        '<p class="state-empty">Nenhum ato localizado. Refine tipo, número ou assunto.</p>'
      );
    }
    if (cards.length) {
      for (const card of cards) {
        blocks.push(renderCard(card, opts));
      }
    } else {
      for (const act of acts) {
        blocks.push(
          renderCard(
            {
              title:
                act.title ||
                [act.act_type, act.act_number].filter(Boolean).join(" "),
              category: act.act_type || "DOM",
              publication_date: act.publication_date,
              page_label: act.page_number ? `p. ${act.page_number}` : "",
              snippet: act.excerpt,
              source_url: act.source_url,
              edition: act.edition,
              edition_label: act.edition_label,
            },
            opts
          )
        );
      }
    }
    return blocks.join("");
  }

  function paintRecentList(container, queryInput, charCountEl, layout) {
    if (!container) return;
    const items = loadRecent();
    if (!items.length) {
      container.innerHTML =
        '<li class="recent-item recent-empty muted">Nenhuma busca recente</li>';
      return;
    }
    container.innerHTML = items
      .map(
        (q) =>
          `<li class="recent-item"><button type="button" class="recent-btn" data-query="${escapeHtml(q)}">${escapeHtml(q)}</button></li>`
      )
      .join("");
    container.querySelectorAll(".recent-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (!queryInput) return;
        const max = Number(queryInput.getAttribute("maxlength") || 200);
        const q = String(btn.dataset.query || "").slice(0, max);
        queryInput.value = q;
        if (charCountEl) charCountEl.textContent = String(queryInput.value.length);
        queryInput.focus();
      });
    });
  }

  function init(options) {
    const opts = options || {};
    const layout = opts.layout || "desktop";
    // Não fixar /api/search aqui — search.js roteia protocolo (5+ dígitos) para /api/locate.
    const apiOrigin = opts.apiOrigin || window.location.origin;
    const form = document.getElementById(opts.formId || "search-form");
    const queryInput = document.getElementById(opts.queryId || "query");
    const submitBtn = document.getElementById(opts.submitId || "submit-btn");
    const statusEl = document.getElementById(opts.statusId || "status");
    const processEl = document.getElementById(opts.processId || "process-steps");
    const resultsEl = document.getElementById(opts.resultsId || "results");
    const modePill = document.getElementById(opts.modePillId || "mode-pill");
    const recentEl = document.getElementById(opts.recentId || "recent-list");
    const charCountEl = document.getElementById(opts.charCountId || "char-count");
    const onProcessScreen = opts.onProcessScreen;
    const onResultsScreen = opts.onResultsScreen;
    const onDetailScreen = opts.onDetailScreen;
    const detailTitle = document.getElementById("detail-title");
    const detailBody = document.getElementById("detail-body");
    const detailSummary = document.getElementById("detail-summary");
    const detailWhySummary = document.getElementById("detail-why-summary");
    const detailWhyStatus = document.getElementById("detail-why-status");
    const detailPdfWrap = document.getElementById("detail-pdf-wrap");
    const detailPdfPages = document.getElementById("detail-pdf-pages");
    const detailPdfStatus = document.getElementById("detail-pdf-status");
    const detailPdfHint = document.getElementById("detail-pdf-hint");
    let activePdfJob = null;
    let activeSummaryToken = 0;

    paintRecentList(recentEl, queryInput, charCountEl, layout);

    const QUERY_MAX = 200;
    if (queryInput) {
      queryInput.setAttribute("maxlength", String(QUERY_MAX));
      if (charCountEl) {
        const updateCount = () => {
          if (queryInput.value.length > QUERY_MAX) {
            queryInput.value = queryInput.value.slice(0, QUERY_MAX);
          }
          charCountEl.textContent = String(queryInput.value.length);
        };
        queryInput.addEventListener("input", updateCount);
        updateCount();
      }
    }

    function setStatus(message, kind = "loading") {
      if (!statusEl) return;
      statusEl.hidden = !message;
      statusEl.dataset.kind = kind;
      statusEl.textContent = message || "";
    }

    let processBusyTimer = null;
    let processPulseTimer = null;

    function renderProcessSteps(activeIndex) {
      if (!processEl) return;
      processEl.hidden = false;
      processEl.classList.add("is-busy");
      processEl.innerHTML = renderProcessStepsHtml(activeIndex);
    }

    function hideProcessSteps() {
      if (processBusyTimer) {
        clearInterval(processBusyTimer);
        processBusyTimer = null;
      }
      if (processPulseTimer) {
        clearInterval(processPulseTimer);
        processPulseTimer = null;
      }
      if (processEl) {
        processEl.classList.remove("is-busy", "is-slow");
        processEl.hidden = true;
        processEl.innerHTML = "";
      }
    }

    function mapStageToIndex(stageName) {
      if (stageName === "classify") return 0;
      if (stageName.startsWith("local")) return 1;
      if (
        stageName.startsWith("pmb") ||
        stageName === "skip_pmb"
      ) {
        return 2;
      }
      return 3;
    }

    function applyLiveStage(stageName) {
      const idx = mapStageToIndex(stageName);
      renderProcessSteps(idx);
      if (stageName === "pmb_portal" || stageName === "pmb_enrich") {
        processEl?.classList.add("is-slow");
      }
    }

    function startProcessAnimation(query) {
      renderProcessSteps(0);
      processPulseTimer = setInterval(() => {
        if (processEl) processEl.classList.toggle("is-pulse");
      }, 700);
      // Fallback se o stream não emitir estágios (protocolo / locate).
      if (/\d{5,}/.test(String(query || "").trim())) {
        renderProcessSteps(2);
      }
    }

    (async () => {
      if (!modePill) return;
      if (window.OficioClaroSearch?.preferStaticMode?.()) {
        modePill.textContent = "modo estático";
      } else {
        modePill.textContent = "DOM · Bauru";
      }
    })();

    document.querySelectorAll("[data-go-search]").forEach((el) => {
      el.addEventListener("click", () => {
        if (opts.onAskScreen) opts.onAskScreen();
        queryInput?.focus();
      });
    });

    function resetDocQaBox(box, docId, pageNum) {
      if (!box) return;
      box.dataset.docId = docId || "";
      box.dataset.pageNum = pageNum ? String(pageNum) : "";
      box._qaHistory = [];
      const thread = box.querySelector("[data-doc-qa-thread]");
      const status = box.querySelector("[data-doc-qa-status]");
      const input = box.querySelector("[data-doc-qa-input]");
      if (thread) {
        thread.innerHTML = "";
        thread.hidden = true;
      }
      if (status) {
        status.textContent = "";
        status.hidden = true;
      }
      if (input) input.value = "";
      box.hidden = !(docId && pageNum);
    }

    function appendDocQaTurn(thread, role, text, citations) {
      if (!thread) return;
      thread.hidden = false;
      const item = document.createElement("div");
      item.className = `doc-qa-item ${role === "user" ? "is-user" : "is-assistant"}`;
      const p = document.createElement("p");
      p.style.margin = "0";
      p.textContent = text;
      item.appendChild(p);
      if (role === "assistant" && Array.isArray(citations) && citations.length) {
        const cites = document.createElement("div");
        cites.className = "doc-qa-cites";
        const label = document.createElement("span");
        label.textContent = "Fontes:";
        cites.appendChild(label);
        for (const c of citations) {
          if (!c || !c.page) continue;
          if (c.pdf_url) {
            const a = document.createElement("a");
            a.className = "doc-qa-cite-link";
            a.href = c.pdf_url;
            a.target = "_blank";
            a.rel = "noopener noreferrer";
            a.textContent = `p. ${c.page}`;
            cites.appendChild(a);
          } else {
            const span = document.createElement("span");
            span.className = "doc-qa-cite-link";
            span.textContent = `p. ${c.page}`;
            cites.appendChild(span);
          }
        }
        item.appendChild(cites);
      }
      thread.appendChild(item);
    }

    async function runDocumentQa(box, rawQuestion) {
      if (!box) return;
      const question = String(rawQuestion || "").trim().slice(0, 300);
      const docId = box.dataset.docId || "";
      const pageNum = parseInt(box.dataset.pageNum || "0", 10) || 1;
      if (!docId || question.length < 2) return;
      if (box.dataset.qaBusy === "1") return;

      const thread = box.querySelector("[data-doc-qa-thread]");
      const status = box.querySelector("[data-doc-qa-status]");
      const input = box.querySelector("[data-doc-qa-input]");
      const submit = box.querySelector("[data-doc-qa-submit]");
      const chips = box.querySelectorAll("[data-doc-qa-chip]");

      box.dataset.qaBusy = "1";
      if (submit) submit.disabled = true;
      chips.forEach((c) => {
        c.disabled = true;
      });
      if (input) input.value = "";

      const history = Array.isArray(box._qaHistory) ? box._qaHistory : [];
      appendDocQaTurn(thread, "user", question, null);
      if (status) {
        status.hidden = false;
        status.textContent = "Consultando esta edição…";
      }

      try {
        const res = await fetch("/api/document-qa", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
          },
          credentials: "same-origin",
          body: JSON.stringify({
            document_id: docId,
            page: pageNum,
            question,
            history: history.slice(-6),
          }),
        });
        const data = res.ok ? await res.json() : null;
        if (!box.isConnected) return;
        if (status) {
          status.hidden = true;
          status.textContent = "";
        }
        if (!data || !data.answer) {
          const msg =
            res.status === 429
              ? "Muitas perguntas seguidas. Aguarde alguns segundos e tente de novo."
              : "Não foi possível consultar esta edição agora.";
          if (status) {
            status.hidden = false;
            status.textContent = msg;
          }
          return;
        }
        appendDocQaTurn(thread, "assistant", data.answer, data.citations || []);
        history.push({ role: "user", content: question });
        history.push({ role: "assistant", content: data.answer });
        box._qaHistory = history.slice(-8);
      } catch {
        if (!box.isConnected) return;
        if (status) {
          status.hidden = false;
          status.textContent = "Falha de conexão ao consultar esta edição.";
        }
      } finally {
        box.dataset.qaBusy = "0";
        if (submit) submit.disabled = false;
        chips.forEach((c) => {
          c.disabled = false;
        });
      }
    }

    if (resultsEl) {
      resultsEl.addEventListener("submit", (event) => {
        const qaForm = event.target.closest("[data-doc-qa-form]");
        if (!qaForm) return;
        event.preventDefault();
        event.stopPropagation();
        const box = qaForm.closest("[data-doc-qa-box]");
        const input = qaForm.querySelector("[data-doc-qa-input]");
        runDocumentQa(box, input ? input.value : "");
      });

      resultsEl.addEventListener("click", (event) => {
        const qaChip = event.target.closest("[data-doc-qa-chip]");
        if (qaChip) {
          event.preventDefault();
          event.stopPropagation();
          const box = qaChip.closest("[data-doc-qa-box]");
          runDocumentQa(box, qaChip.dataset.docQaChip || qaChip.textContent || "");
          return;
        }
        if (event.target.closest("[data-doc-qa-box]")) {
          if (!event.target.closest("a.doc-qa-cite-link")) {
            event.stopPropagation();
          }
          return;
        }

        const resumoBtn = event.target.closest("[data-card-resumo]");
        if (resumoBtn) {
          event.preventDefault();
          event.stopPropagation();
          const card = resumoBtn.closest(".result-card");
          if (!card) return;
          const panel = card.querySelector(".card-resumo-panel");
          const whyEl = card.querySelector(".card-resumo-why");
          const statusEl = card.querySelector(".card-resumo-status");
          const excerptEl = card.querySelector(".card-resumo-excerpt");
          if (!panel) return;
          const opening = panel.hidden;
          panel.hidden = !opening;
          resumoBtn.classList.toggle("is-open", opening);
          resumoBtn.setAttribute("aria-expanded", opening ? "true" : "false");
          if (!opening) return;

          const docId = card.dataset.cardDoc || "";
          const pageNum = parseInt(card.dataset.cardPage || "0", 10) || 0;
          const searchQuery = (queryInput?.value || "").trim();
          let snippet = "";
          try {
            snippet = decodeURIComponent(card.dataset.cardSnippet || "");
          } catch {
            snippet = card.dataset.cardSnippet || "";
          }
          if (excerptEl) {
            renderExcerptInto(excerptEl, null, snippet);
          }
          if (whyEl) {
            whyEl.textContent = "";
            whyEl.hidden = true;
          }
          if (!docId || !pageNum || !searchQuery) {
            if (statusEl) {
              statusEl.hidden = false;
              statusEl.textContent =
                "Não foi possível montar o resumo desta ocorrência.";
            }
            return;
          }
          if (statusEl) {
            statusEl.hidden = false;
            statusEl.textContent = "Montando resumo da ocorrência…";
          }
          const params = new URLSearchParams({
            document_id: docId,
            page: String(pageNum),
            query: searchQuery.slice(0, 200),
          });
          fetch(`/api/summary?${params.toString()}`, {
            headers: { Accept: "application/json" },
            credentials: "same-origin",
          })
            .then((res) => (res.ok ? res.json() : null))
            .then((data) => {
              if (!panel.isConnected || panel.hidden) return;
              if (statusEl) {
                statusEl.hidden = true;
                statusEl.textContent = "";
              }
              if (!data) {
                if (statusEl) {
                  statusEl.hidden = false;
                  statusEl.textContent =
                    "Não foi possível montar o resumo contextual agora.";
                }
                return;
              }
              if (whyEl && data.summary) {
                whyEl.hidden = false;
                whyEl.textContent = data.summary;
              }
              if (excerptEl) {
                renderExcerptInto(excerptEl, data, snippet);
              }
            })
            .catch(() => {
              if (!panel.isConnected || panel.hidden) return;
              if (statusEl) {
                statusEl.hidden = false;
                statusEl.textContent =
                  "Não foi possível montar o resumo contextual agora.";
              }
            });
          return;
        }

        const card = event.target.closest(".result-card");
        if (!card || layout !== "mobile" || !onDetailScreen) return;
        if (event.target.closest("a.card-link")) {
          event.preventDefault();
        }
        const title = card.dataset.cardTitle || "Documento";
        let snippet = "";
        try {
          snippet = decodeURIComponent(card.dataset.cardSnippet || "");
        } catch {
          snippet = card.dataset.cardSnippet || "";
        }
        const downloadUrl = card.dataset.cardDownload || card.dataset.cardUrl || "#";
        const viewerUrl = card.dataset.cardViewer || downloadUrl;
        const mirrored = card.dataset.cardMirrored === "1";
        const docId = card.dataset.cardDoc || "";
        const pageNum = parseInt(card.dataset.cardPage || "0", 10) || 0;
        // Preferir cópia local /api/pdf (mesma origem) para render in-app.
        let inAppUrl = "";
        if (docId) {
          inAppUrl = `/api/pdf/${encodeURIComponent(docId)}`;
        } else if (viewerUrl.includes("/api/pdf/")) {
          inAppUrl = viewerUrl.split("#")[0].split("?")[0];
        }
        const canInApp = Boolean(inAppUrl) && (mirrored || docId);
        if (detailTitle) detailTitle.textContent = title;
        if (detailBody) {
          // No documento, o trecho fica na aba Resumo; aqui só fallback sem PDF.
          detailBody.textContent = snippet;
          detailBody.hidden = canInApp;
          detailBody.dataset.pdfUrl = downloadUrl;
        }
        if (activePdfJob && activePdfJob.cancel) activePdfJob.cancel();
        if (detailPdfWrap && detailPdfPages) {
          detailPdfPages.innerHTML = "";
          if (canInApp && window.OficioClaroPdf?.renderInApp) {
            detailPdfWrap.hidden = false;
            if (detailPdfHint) {
              detailPdfHint.hidden = true;
              detailPdfHint.textContent = "";
            }
            if (detailPdfStatus) detailPdfStatus.hidden = false;
            activePdfJob = window.OficioClaroPdf.renderInApp(inAppUrl, detailPdfPages, {
              page: pageNum || 1,
              pageRadius: 0,
              onStatus(msg) {
                if (!detailPdfStatus) return;
                if (msg) {
                  detailPdfStatus.hidden = false;
                  detailPdfStatus.textContent = msg;
                } else {
                  detailPdfStatus.hidden = true;
                  detailPdfStatus.textContent = "";
                }
              },
              onError() {
                if (detailBody) detailBody.hidden = false;
                if (detailPdfHint) {
                  detailPdfHint.hidden = false;
                  detailPdfHint.textContent =
                    "Não deu para mostrar o PDF aqui. Use Salvar PDF.";
                }
              },
            });
          } else {
            detailPdfWrap.hidden = true;
            if (detailPdfStatus) {
              detailPdfStatus.hidden = true;
              detailPdfStatus.textContent = "";
            }
            if (detailPdfHint) {
              detailPdfHint.hidden = false;
              detailPdfHint.textContent = "Use Salvar PDF para abrir o arquivo.";
            }
          }
        }
        if (detailSummary) {
          if (snippet.trim()) {
            renderExcerptInto(detailSummary, null, snippet);
          } else {
            detailSummary.classList.remove("is-table");
            detailSummary.textContent =
              "Não há trecho indexado para este resultado. Abra o documento para conferir o PDF.";
            detailSummary.classList.add("is-empty");
          }
        }
        if (detailWhySummary) {
          detailWhySummary.textContent = "";
          detailWhySummary.hidden = true;
        }
        if (detailWhyStatus) {
          detailWhyStatus.hidden = true;
          detailWhyStatus.textContent = "";
        }

        // Com trecho/doc: abre em Resumo; senão Documento/PDF.
        const openResumo = Boolean(snippet.trim() || (docId && pageNum));
        document.querySelectorAll("[data-detail-tab]").forEach((t) => {
          t.classList.toggle(
            "is-active",
            t.dataset.detailTab === (openResumo ? "resumo" : "documento")
          );
        });
        document.getElementById("detail-pane-documento")?.classList.toggle(
          "hidden",
          openResumo
        );
        document.getElementById("detail-pane-resumo")?.classList.toggle(
          "hidden",
          !openResumo
        );

        // Resumo contextual (texto das páginas vizinhas só no backend).
        const detailQaBox = document.getElementById("detail-doc-qa-box");
        resetDocQaBox(detailQaBox, docId, pageNum);
        const searchQuery = (queryInput?.value || "").trim();
        if (docId && pageNum && searchQuery && detailWhySummary) {
          const token = ++activeSummaryToken;
          if (detailWhyStatus) {
            detailWhyStatus.hidden = false;
            detailWhyStatus.textContent = "Montando resumo da ocorrência…";
          }
          const params = new URLSearchParams({
            document_id: docId,
            page: String(pageNum),
            query: searchQuery.slice(0, 200),
          });
          fetch(`/api/summary?${params.toString()}`, {
            headers: { Accept: "application/json" },
            credentials: "same-origin",
          })
            .then((res) => (res.ok ? res.json() : null))
            .then((data) => {
              if (token !== activeSummaryToken || !data) return;
              if (detailWhyStatus) {
                detailWhyStatus.hidden = true;
                detailWhyStatus.textContent = "";
              }
              if (data.summary) {
                detailWhySummary.hidden = false;
                detailWhySummary.textContent = data.summary;
              }
              if (detailSummary) {
                renderExcerptInto(detailSummary, data, snippet);
              }
            })
            .catch(() => {
              if (token !== activeSummaryToken) return;
              if (detailWhyStatus) {
                detailWhyStatus.hidden = false;
                detailWhyStatus.textContent =
                  "Não foi possível montar o resumo contextual agora.";
              }
            });
        }

        window.OficioClaroUsage?.track?.("card_open", {
          document_id: docId || null,
          page_number: pageNum || null,
          title: String(title || "").slice(0, 120),
        });
        if (canInApp) {
          window.OficioClaroUsage?.track?.("pdf_view", {
            document_id: docId || null,
            page_number: pageNum || null,
            in_app: true,
          });
        }
        onDetailScreen({ title, snippet, url: downloadUrl });
      });
    }

    document.querySelectorAll("[data-detail-tab]").forEach((tab) => {
      tab.addEventListener("click", () => {
        const target = tab.dataset.detailTab;
        document.querySelectorAll("[data-detail-tab]").forEach((t) => {
          t.classList.toggle("is-active", t === tab);
        });
        document.getElementById("detail-pane-documento")?.classList.toggle(
          "hidden",
          target !== "documento"
        );
        document.getElementById("detail-pane-resumo")?.classList.toggle(
          "hidden",
          target !== "resumo"
        );
      });
    });

    const downloadBtn = document.getElementById("detail-download");
    if (downloadBtn) {
      downloadBtn.addEventListener("click", () => {
        const url = detailBody?.dataset.pdfUrl;
        if (url) window.open(url, "_blank", "noopener,noreferrer");
      });
    }

    const detailQaBoxEl = document.getElementById("detail-doc-qa-box");
    if (detailQaBoxEl && !detailQaBoxEl.dataset.qaBound) {
      detailQaBoxEl.dataset.qaBound = "1";
      detailQaBoxEl.addEventListener("click", (event) => {
        const chip = event.target.closest("[data-doc-qa-chip]");
        if (!chip) return;
        event.preventDefault();
        runDocumentQa(
          detailQaBoxEl,
          chip.dataset.docQaChip || chip.textContent || ""
        );
      });
      detailQaBoxEl.addEventListener("submit", (event) => {
        const qaForm = event.target.closest("[data-doc-qa-form]");
        if (!qaForm) return;
        event.preventDefault();
        const input = qaForm.querySelector("[data-doc-qa-input]");
        runDocumentQa(detailQaBoxEl, input ? input.value : "");
      });
    }

    if (window.OficioClaroSearch?.preferStaticMode?.()) {
      const banner = document.getElementById("pages-fly-banner");
      if (banner) banner.hidden = false;
      if (statusEl) {
        setStatus(
          "Modo demo (Pages): só o índice estático — busca limitada nesta versão.",
          "error"
        );
      }
    }

    if (!form) return;

    form.addEventListener("submit", async (event) => {
      event.preventDefault();

      // Nome primeiro: sem HTML required no form (novalidate), para o aviso
      // customizado aparecer em vez do balão nativo só na pergunta.
      if (!window.OficioClaroUsage?.requireNameForSearch?.(layout)) {
        setStatus("Informe seu nome antes de buscar.", "error");
        if (resultsEl) resultsEl.innerHTML = "";
        hideProcessSteps();
        return;
      }

      let query = (queryInput?.value || "").trim();
      if (query.length > QUERY_MAX) {
        query = query.slice(0, QUERY_MAX);
        if (queryInput) queryInput.value = query;
      }
      if (!query) {
        setStatus("Digite o que você precisa encontrar.", "error");
        queryInput?.focus();
        if (resultsEl) resultsEl.innerHTML = "";
        hideProcessSteps();
        return;
      }

      submitBtn.disabled = true;
      if (resultsEl) resultsEl.innerHTML = "";
      setStatus("");
      startProcessAnimation(query);
      if (modePill) modePill.textContent = "processando";
      if (onProcessScreen) onProcessScreen();

      const slowStatusTimer = setTimeout(() => {
        setStatus("Ainda processando.", "info");
      }, 3500);

      try {
        const yearDesktop = document.getElementById("year-filter");
        const yearMobile = document.getElementById("year-filter-mobile");
        const yearSource =
          layout === "mobile" && yearMobile ? yearMobile : yearDesktop;
        const year = yearSource && yearSource.value ? yearSource.value : undefined;
        window.OficioClaroUsage?.track?.("search_submit", {
          query: String(query).slice(0, 200),
          year: year || null,
          layout,
        });
        const payload = await window.OficioClaroSearch.searchActs(query, {
          apiOrigin,
          fast: true,
          use_llm: false,
          limit: 20,
          year,
          stream: true,
          onStage: applyLiveStage,
        });
        clearTimeout(slowStatusTimer);
        saveRecent(query);
        paintRecentList(recentEl, queryInput, charCountEl, layout);
        renderProcessSteps(3);
        await sleep(200);
        hideProcessSteps();
        setStatus("");
        if (resultsEl) {
          resultsEl.innerHTML = renderResponseHtml(payload, { layout, query });
        }
        const cards = payload.result_cards || payload.acts || [];
        window.OficioClaroUsage?.track?.("search_result", {
          query: String(query).slice(0, 200),
          query_resolved: (payload.query_resolved || "").slice(0, 200) || null,
          rewrite_method: payload.rewrite_method || null,
          status: payload.status || null,
          result_count: cards.length,
          year: year || null,
        });
        if (onResultsScreen) onResultsScreen(payload);
        if (modePill) {
          if (payload.mode === "locator_pmb" || payload.mode === "locator") {
            modePill.textContent = "localizador";
          } else if (payload.mode === "ollama") {
            modePill.textContent = "com IA";
          } else if (payload.mode === "search_pmb") {
            modePill.textContent =
              (payload.enriched_count || 0) > 0
                ? "busca ampliada + PDF"
                : "busca ampliada";
          } else {
            modePill.textContent = "busca rápida";
          }
        }
      } catch (error) {
        clearTimeout(slowStatusTimer);
        console.error(error);
        hideProcessSteps();
        setStatus(
          "Não foi possível concluir a busca. Verifique se a API local está em execução.",
          "error"
        );
        if (resultsEl) resultsEl.textContent = "";
        if (modePill) modePill.textContent = "erro";
      } finally {
        submitBtn.disabled = false;
      }
    });
  }

  window.OficioClaroApp = { init, loadRecent, PIPELINE_STEPS };
})();