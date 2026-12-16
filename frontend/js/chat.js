/**
 * Motor de conversa v2 (Desktop + Mobile unificado, Chatbot-First).
 * Thread persistida em sessionStorage, streaming SSE com fallback POST /api/chat
 * e bloco obrigatório "Documentos oficiais de referência" com botão "Baixar PDF".
 */
(function () {
  const THREAD_KEY = "oficio_claro_chat_thread_v2";
  const MAX_QUERY = 400;
  const DEFAULT_OFFICIAL_DOM = "https://www2.bauru.sp.gov.br/juridico/diariooficial.aspx";

  let brandName = "Ofício Claro";
  let thread = [];
  let isBusy = false;

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function preferStaticMode() {
    const params = new URLSearchParams(window.location.search);
    if (params.get("static") === "1") return true;
    return (window.location.hostname || "").endsWith("github.io");
  }

  function computeInitials(name) {
    const parts = String(name || "")
      .trim()
      .split(/\s+/)
      .filter(Boolean);
    if (!parts.length) return "OC";
    return parts
      .slice(0, 2)
      .map((p) => p[0].toUpperCase())
      .join("");
  }

  function applyBrand(cfg) {
    const params = new URLSearchParams(window.location.search);
    const paramBrand = (params.get("brand") || "").trim().slice(0, 36);
    brandName = paramBrand || (cfg && cfg.brand_name) || "Ofício Claro";
    const shortMark = paramBrand
      ? computeInitials(paramBrand)
      : (cfg && cfg.brand_short) || computeInitials(brandName);
    const subtitle =
      (cfg && cfg.brand_subtitle) || "Diário Oficial · Prefeitura de Bauru";

    document.title = brandName;
    window.OficioClaroBrandName = brandName;

    document.querySelectorAll("[data-brand-name]").forEach((el) => {
      el.textContent = brandName;
    });
    document.querySelectorAll("[data-brand-mark]").forEach((el) => {
      el.textContent = shortMark;
    });
    document.querySelectorAll("[data-brand-subtitle]").forEach((el) => {
      el.textContent = subtitle;
    });

    if (cfg && cfg.puv_headline) {
      const h1 = document.getElementById("puv-headline");
      if (h1) h1.textContent = cfg.puv_headline;
    }
    if (cfg && cfg.puv_subheadline) {
      const sub = document.getElementById("puv-subheadline");
      if (sub) sub.textContent = cfg.puv_subheadline;
    }

    try {
      document.dispatchEvent(
        new CustomEvent("oficio:brandchange", { detail: { brandName } })
      );
    } catch {
      /* ignore */
    }
  }

  async function loadConfig() {
    if (preferStaticMode()) {
      applyBrand(null);
      return;
    }
    try {
      const res = await fetch("/api/config", {
        headers: { Accept: "application/json" },
        credentials: "same-origin",
      });
      if (!res.ok) {
        applyBrand(null);
        return;
      }
      const cfg = await res.json();
      applyBrand(cfg);
      const pill = document.getElementById("mode-pill");
      if (pill) {
        pill.textContent = cfg.pmb_live_enabled ? "DOM + PMB ao vivo" : "DOM local";
      }
    } catch {
      applyBrand(null);
    }
  }

  function loadThread() {
    try {
      const raw = sessionStorage.getItem(THREAD_KEY);
      if (!raw) return [];
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }

  function saveThread() {
    try {
      sessionStorage.setItem(THREAD_KEY, JSON.stringify(thread.slice(-30)));
    } catch {
      /* ignore quota */
    }
  }

  function formatRichText(text, msgId) {
    const lines = String(text || "").split(/\r?\n/);
    const out = [];
    let inList = false;

    function formatInline(raw) {
      let safe = escapeHtml(raw);
      safe = safe.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
      safe = safe.replace(
        /\[E(\d+)\]/g,
        (_, num) =>
          `<button type="button" class="cite-chip" data-cite-msg="${escapeHtml(msgId)}" data-cite-ref="E${escapeHtml(num)}" title="Ver documento E${escapeHtml(num)}">[E${escapeHtml(num)}]</button>`
      );
      return safe;
    }

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) {
        if (inList) {
          out.push("</ul>");
          inList = false;
        }
        continue;
      }
      if (/^[-•*]\s+/.test(trimmed)) {
        if (!inList) {
          out.push('<ul class="answer-list">');
          inList = true;
        }
        out.push(`<li>${formatInline(trimmed.replace(/^[-•*]\s+/, ""))}</li>`);
      } else {
        if (inList) {
          out.push("</ul>");
          inList = false;
        }
        out.push(`<p>${formatInline(trimmed)}</p>`);
      }
    }
    if (inList) out.push("</ul>");
    return out.join("");
  }

  function renderReconciliationChips(rec) {
    if (!rec) return "";
    const pills = [];
    if (rec.active_count > 0) {
      pills.push(
        `<span class="rec-pill rec-active">Ativos segundo o DOM: ${rec.active_count}</span>`
      );
    }
    if (rec.exited_count > 0) {
      pills.push(
        `<span class="rec-pill rec-exit">Exonerados/desligados: ${rec.exited_count}</span>`
      );
    }
    if (rec.transferred_count > 0) {
      pills.push(
        `<span class="rec-pill rec-transfer">Transferidos: ${rec.transferred_count}</span>`
      );
    }
    if (rec.pending_count > 0) {
      pills.push(
        `<span class="rec-pill rec-pending">Em edital sem posse localizada: ${rec.pending_count}</span>`
      );
    }
    if (!pills.length) return "";
    return `<div class="rec-summary" aria-label="Resumo da reconciliação">${pills.join("")}</div>`;
  }

  function renderReferencesBlock(references, msgId) {
    const refs = Array.isArray(references) ? references : [];
    const header = `
      <div class="refs-header">
        <h3 class="refs-title">Documentos oficiais de referência</h3>
        <span class="refs-count">${refs.length} PDF${refs.length === 1 ? "" : "s"}</span>
      </div>`;

    if (!refs.length) {
      return `
        <section class="refs-block refs-empty" aria-label="Documentos oficiais de referência">
          ${header}
          <p class="refs-empty-note">
            Nenhum documento oficial correspondente localizado para download nesta consulta.
            Você também pode consultar o <a href="${DEFAULT_OFFICIAL_DOM}" target="_blank" rel="noopener noreferrer">Diário Oficial de Bauru</a>.
          </p>
        </section>`;
    }

    const cardsHtml = refs
      .map((ref) => {
        const refId = ref.ref_id || "E1";
        const metaParts = [
          ref.publication_date_display || ref.publication_date,
          ref.edition_display,
          ref.page_number ? `p. ${ref.page_number}` : "",
          ref.lifecycle_label,
        ]
          .map((x) => String(x || "").trim())
          .filter(Boolean);

        const dlUrl = ref.download_url || ref.viewer_url || ref.official_url || "";
        const vwUrl = ref.viewer_url || ref.download_url || ref.official_url || "";
        const offUrl = ref.official_url || "";

        const dlBtn = dlUrl
          ? `<a class="ref-btn ref-btn-download" href="${escapeHtml(dlUrl)}" download data-ref-download data-doc-id="${escapeHtml(ref.document_id || "")}" data-ref-id="${escapeHtml(refId)}">Baixar PDF</a>`
          : "";
        const vwBtn = vwUrl
          ? `<a class="ref-btn ref-btn-view" href="${escapeHtml(vwUrl)}" target="_blank" rel="noopener noreferrer" data-ref-view data-doc-id="${escapeHtml(ref.document_id || "")}" data-ref-id="${escapeHtml(refId)}">Abrir PDF</a>`
          : "";
        const offLink =
          offUrl && offUrl !== vwUrl
            ? `<a class="ref-btn ref-btn-official" href="${escapeHtml(offUrl)}" target="_blank" rel="noopener noreferrer">Origem PMB</a>`
            : "";

        return `
          <article class="ref-card" id="ref-card-${escapeHtml(msgId)}-${escapeHtml(refId)}" data-ref-id="${escapeHtml(refId)}">
            <div class="ref-card-head">
              <div class="ref-title-row">
                <span class="ref-badge-id">[${escapeHtml(refId)}]</span>
                <h4 class="ref-card-title">${escapeHtml(ref.title || "Diário Oficial de Bauru")}</h4>
              </div>
              <span class="ref-source-badge ${ref.provenance === "pmb" ? "is-pmb" : "is-local"}">
                ${escapeHtml(ref.source_badge || "Oficial")}
              </span>
            </div>
            ${
              metaParts.length
                ? `<p class="ref-meta">${metaParts.map(escapeHtml).join(" · ")}</p>`
                : ""
            }
            ${
              ref.snippet
                ? `<p class="ref-snippet">${escapeHtml(ref.snippet)}</p>`
                : ""
            }
            <div class="ref-actions">
              ${dlBtn}
              ${vwBtn}
              ${offLink}
            </div>
          </article>`;
      })
      .join("");

    return `
      <section class="refs-block" aria-label="Documentos oficiais de referência">
        ${header}
        <div class="refs-list">${cardsHtml}</div>
      </section>`;
  }

  function renderMessageNode(msg) {
    const article = document.createElement("article");
    article.className = `chat-msg ${msg.role === "user" ? "is-user" : "is-assistant"}`;
    article.dataset.msgId = msg.id;

    if (msg.role === "user") {
      article.innerHTML = `
        <div class="bubble bubble-user">
          <p class="bubble-text">${escapeHtml(msg.content)}</p>
        </div>`;
      return article;
    }

    const payload = msg.payload || {};
    const status = payload.status || "ok";
    const coverage = payload.coverage_warning || "";
    const acronyms = payload.acronyms_expanded || {};
    const acronymKeys = Object.keys(acronyms);

    const acronymNote = acronymKeys.length
      ? `<p class="meta-chip-line">Siglas expandidas: ${acronymKeys
          .map((k) => `<span><strong>${escapeHtml(k)}</strong> (${escapeHtml((acronyms[k] || [])[0] || "")})</span>`)
          .join(", ")}</p>`
      : "";

    const coverageHtml = coverage
      ? `<div class="coverage-banner" role="note">${escapeHtml(coverage)}</div>`
      : "";

    const recHtml = renderReconciliationChips(payload.reconciliation);
    const refsHtml = renderReferencesBlock(payload.references || [], msg.id);

    article.innerHTML = `
      <div class="bubble bubble-assistant" data-status="${escapeHtml(status)}">
        ${acronymNote}
        ${recHtml}
        <div class="assistant-answer">
          ${formatRichText(payload.answer || msg.content || "", msg.id)}
        </div>
        ${coverageHtml}
        ${refsHtml}
      </div>`;

    return article;
  }

  function renderThread() {
    const threadEl = document.getElementById("chat-thread");
    const welcomeEl = document.getElementById("chat-welcome");
    const resetBtn = document.getElementById("chat-reset-btn");
    if (!threadEl) return;

    const hasMsgs = thread.length > 0;
    threadEl.hidden = !hasMsgs;
    if (welcomeEl) welcomeEl.classList.toggle("is-compact", hasMsgs);
    if (resetBtn) resetBtn.hidden = !hasMsgs;

    threadEl.innerHTML = "";
    for (const msg of thread) {
      threadEl.appendChild(renderMessageNode(msg));
    }
    if (hasMsgs) {
      threadEl.lastElementChild?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }

  function buildHistoryForApi() {
    return thread.slice(-10).map((m) => ({
      role: m.role,
      content: String(m.content || (m.payload && m.payload.answer) || "").slice(0, 1100),
    }));
  }

  async function callChatStream(body, onStage) {
    const res = await fetch("/api/chat/stream", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      credentials: "same-origin",
      body: JSON.stringify(body),
    });
    if (!res.ok || !res.body) {
      throw new Error(`HTTP ${res.status}`);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let result = null;

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const chunks = buffer.split("\n\n");
      buffer = chunks.pop() || "";

      for (const chunk of chunks) {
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
          onStage(data.stage, data.label || data.stage, data.detail || {});
        }
        if (data.event === "result") {
          result = data.payload;
        }
        if (data.event === "error") {
          throw new Error(data.message || "Falha no streaming");
        }
      }
    }

    if (!result) {
      throw new Error("Stream encerrado sem payload");
    }
    return result;
  }

  async function callChatPost(body) {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      credentials: "same-origin",
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData.detail || `Erro HTTP ${res.status}`);
    }
    return res.json();
  }

  async function staticFallbackPayload(message) {
    if (!window.OficioClaroStaticSearch) {
      throw new Error("API indisponível no modo estático.");
    }
    const res = await window.OficioClaroStaticSearch.searchStatic(message, { limit: 10 });
    const cards = res.result_cards || [];
    const refs = cards.map((card, i) => ({
      ref_id: `E${i + 1}`,
      title: card.title || "Diário Oficial de Bauru",
      document_id: card.document_id || null,
      edition_display: card.edition_display || null,
      publication_date: card.publication_date || null,
      publication_date_display: card.publication_date_display || null,
      page_number: card.page_number || null,
      lifecycle_label: card.category || "Publicação",
      snippet: card.snippet || "",
      provenance: "local",
      source_badge: "Demo estática",
      official_url: card.official_url || card.source_url || null,
      viewer_url: card.viewer_url || card.source_url || null,
      download_url: card.download_url || card.source_url || null,
    }));
    const citeList = refs.map((r) => `- **[${r.ref_id}]** ${r.title}: ${r.snippet}`).join("\n");
    return {
      status: refs.length ? "ok" : "not_found",
      intent: "static_demo",
      answer: refs.length
        ? `Resultados da demo estática (GitHub Pages):\n${citeList}`
        : "Nenhum ato encontrado no índice estático de demonstração.",
      coverage_warning:
        "Modo demonstração estática (índice parcial sem consulta ao vivo na PMB).",
      references: refs,
      reconciliation: { active_count: 0, exited_count: 0, transferred_count: 0, pending_count: 0 },
      sources_used: ["static_index"],
      pmb_live_status: "disabled",
      planner_mode: "static",
      synthesizer_mode: "static",
      query_original: message,
      query_resolved: message,
    };
  }

  function setStatus(msg, isError) {
    const el = document.getElementById("chat-status");
    if (!el) return;
    el.hidden = !msg;
    el.textContent = msg || "";
    el.classList.toggle("is-error", Boolean(isError));
  }

  function createThinkingNode() {
    const node = document.createElement("article");
    node.className = "chat-msg is-assistant is-thinking";
    node.innerHTML = `
      <div class="bubble bubble-assistant bubble-thinking">
        <div class="thinking-head">
          <span class="thinking-dot" aria-hidden="true"></span>
          <span class="thinking-title">Analisando publicações oficiais…</span>
        </div>
        <ol class="thinking-steps" aria-live="polite"></ol>
      </div>`;
    return node;
  }

  function appendThinkingStep(node, stageKey, label) {
    const list = node.querySelector(".thinking-steps");
    if (!list) return;
    list.querySelectorAll("li.is-active").forEach((li) => {
      li.classList.remove("is-active");
      li.classList.add("is-done");
    });
    const li = document.createElement("li");
    li.className = "is-active";
    li.dataset.stage = stageKey;
    li.textContent = label || stageKey;
    list.appendChild(li);
    node.scrollIntoView({ behavior: "smooth", block: "end" });
  }

  async function submitPrompt(rawText) {
    if (isBusy) return;
    const input = document.getElementById("chat-input");
    const submitBtn = document.getElementById("chat-submit");
    const yearEl = document.getElementById("year-filter");
    const threadEl = document.getElementById("chat-thread");

    if (!window.OficioClaroUsage?.requireNameForSearch?.("unified")) {
      setStatus("Informe seu nome antes de consultar.", true);
      return;
    }

    const message = String(rawText || "").trim().slice(0, MAX_QUERY);
    if (!message) {
      setStatus("Digite sua pergunta sobre o Diário Oficial.", true);
      input?.focus();
      return;
    }

    setStatus("");
    isBusy = true;
    if (submitBtn) submitBtn.disabled = true;

    const historyBefore = buildHistoryForApi();
    const isFollowup = historyBefore.length > 0;
    const userMsg = {
      id: `u_${Date.now()}`,
      role: "user",
      content: message,
      at: Date.now(),
    };
    thread.push(userMsg);
    saveThread();
    renderThread();

    if (input) {
      input.value = "";
      input.style.height = "auto";
      const countEl = document.getElementById("char-count");
      if (countEl) countEl.textContent = "0";
    }

    const thinkingNode = createThinkingNode();
    if (threadEl) {
      threadEl.hidden = false;
      threadEl.appendChild(thinkingNode);
      appendThinkingStep(thinkingNode, "start", "Enviando consulta…");
    }

    const year = yearEl && yearEl.value ? yearEl.value : null;
    window.OficioClaroUsage?.track?.(isFollowup ? "chat_followup" : "chat_submit", {
      message: message.slice(0, 200),
      year,
      history_len: historyBefore.length,
    });

    const reqBody = {
      message,
      history: historyBefore,
      year,
      use_pmb_live: true,
    };

    try {
      let payload;
      if (preferStaticMode()) {
        payload = await staticFallbackPayload(message);
      } else {
        try {
          payload = await callChatStream(reqBody, (stage, label) => {
            appendThinkingStep(thinkingNode, stage, label);
          });
        } catch (streamErr) {
          console.warn("SSE fallback -> POST /api/chat:", streamErr);
          appendThinkingStep(thinkingNode, "fallback", "Concluindo resposta…");
          payload = await callChatPost(reqBody);
        }
      }

      const assistantMsg = {
        id: `a_${Date.now()}`,
        role: "assistant",
        content: payload.answer || "",
        payload,
        at: Date.now(),
      };
      thread.push(assistantMsg);
      saveThread();
      thinkingNode.remove();
      renderThread();

      window.OficioClaroUsage?.track?.("chat_response", {
        intent: payload.intent || null,
        status: payload.status || null,
        ref_count: (payload.references || []).length,
        synthesizer_mode: payload.synthesizer_mode || null,
        pmb_live_status: payload.pmb_live_status || null,
        duration_ms: payload.duration_ms || 0,
      });
    } catch (err) {
      thinkingNode.remove();
      const errText = (err && err.message) || "Não foi possível concluir a consulta.";
      setStatus(errText, true);
      window.OficioClaroUsage?.track?.("chat_error", { error: errText.slice(0, 200) });
    } finally {
      isBusy = false;
      if (submitBtn) submitBtn.disabled = false;
      input?.focus();
    }
  }

  function bindEvents() {
    const form = document.getElementById("chat-form");
    const input = document.getElementById("chat-input");
    const charCount = document.getElementById("char-count");
    const resetBtn = document.getElementById("chat-reset-btn");
    const threadEl = document.getElementById("chat-thread");
    const yearEl = document.getElementById("year-filter");

    if (input) {
      const resizeAndCount = () => {
        if (input.value.length > MAX_QUERY) {
          input.value = input.value.slice(0, MAX_QUERY);
        }
        if (charCount) charCount.textContent = String(input.value.length);
        input.style.height = "auto";
        input.style.height = `${Math.min(160, Math.max(44, input.scrollHeight))}px`;
      };
      input.addEventListener("input", resizeAndCount);
      input.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.shiftKey) {
          event.preventDefault();
          form?.requestSubmit();
        }
      });
      resizeAndCount();
    }

    form?.addEventListener("submit", (event) => {
      event.preventDefault();
      submitPrompt(input ? input.value : "");
    });

    document.querySelectorAll("[data-chat-prompt]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const prompt = btn.dataset.chatPrompt || btn.textContent || "";
        if (input) {
          input.value = prompt.trim();
          input.dispatchEvent(new Event("input"));
        }
        submitPrompt(prompt);
      });
    });

    resetBtn?.addEventListener("click", () => {
      thread = [];
      try {
        sessionStorage.removeItem(THREAD_KEY);
      } catch {
        /* ignore */
      }
      renderThread();
      setStatus("");
      window.OficioClaroUsage?.track?.("chat_new_thread", {});
      input?.focus();
    });

    yearEl?.addEventListener("change", () => {
      window.OficioClaroUsage?.track?.("year_filter_change", {
        year: yearEl.value || null,
      });
    });

    threadEl?.addEventListener("click", (event) => {
      const citeBtn = event.target.closest("[data-cite-ref]");
      if (citeBtn) {
        const msgId = citeBtn.dataset.citeMsg;
        const refId = citeBtn.dataset.citeRef;
        const target = document.getElementById(`ref-card-${msgId}-${refId}`);
        if (target) {
          target.scrollIntoView({ behavior: "smooth", block: "center" });
          target.classList.add("is-highlighted");
          setTimeout(() => target.classList.remove("is-highlighted"), 1600);
        }
        return;
      }

      const dlLink = event.target.closest("[data-ref-download]");
      if (dlLink) {
        window.OficioClaroUsage?.track?.("chat_reference_download", {
          document_id: dlLink.dataset.docId || null,
          ref_id: dlLink.dataset.refId || null,
        });
        window.OficioClaroUsage?.track?.("pdf_download", {
          document_id: dlLink.dataset.docId || null,
        });
        return;
      }

      const vwLink = event.target.closest("[data-ref-view]");
      if (vwLink) {
        window.OficioClaroUsage?.track?.("chat_reference_view", {
          document_id: vwLink.dataset.docId || null,
          ref_id: vwLink.dataset.refId || null,
        });
        window.OficioClaroUsage?.track?.("pdf_view", {
          document_id: vwLink.dataset.docId || null,
          in_app: false,
        });
      }
    });
  }

  function init() {
    if (preferStaticMode()) {
      const banner = document.getElementById("pages-fly-banner");
      if (banner) banner.hidden = false;
      const pill = document.getElementById("mode-pill");
      if (pill) pill.textContent = "Demo estática";
    }
    loadConfig();
    thread = loadThread();
    renderThread();
    bindEvents();
  }

  window.OficioClaroChat = {
    init,
    submitPrompt,
    preferStaticMode,
  };
})();
