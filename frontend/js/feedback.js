/**
 * Pesquisa de adoção / disposição a pagar.
 * Nome fica na página (acima da busca); aqui só sim/não + opinião opcional.
 */
(function () {
  const STORAGE_KEY = "oficio_claro_feedback_v1";
  const CLIENT_KEY = "oficio_claro_feedback_cid";
  const NAME_KEY = "oficio_claro_display_name";
  const TESTER_NAME = "TESTE OficioClaro";

  function uuid() {
    if (window.crypto?.randomUUID) return window.crypto.randomUUID().replaceAll("-", "");
    return `c${Date.now().toString(16)}${Math.random().toString(16).slice(2, 10)}`;
  }

  function getClientId() {
    try {
      let id = localStorage.getItem(CLIENT_KEY);
      if (!id || id.length < 8) {
        id = uuid();
        localStorage.setItem(CLIENT_KEY, id);
      }
      return id;
    } catch {
      return uuid();
    }
  }

  function getStoredName() {
    if (window.OficioClaroUsage?.getDisplayName) {
      return window.OficioClaroUsage.getDisplayName();
    }
    try {
      return (localStorage.getItem(NAME_KEY) || "").trim();
    } catch {
      return "";
    }
  }

  function isTesterName(name) {
    return String(name || "").trim().toLowerCase() === TESTER_NAME.toLowerCase();
  }

  function readLocalDone() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return null;
      return JSON.parse(raw);
    } catch {
      return null;
    }
  }

  function writeLocalDone(payload) {
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({
          answered: true,
          adopt_daily: payload.adopt_daily,
          would_pay: payload.would_pay,
          display_name: payload.display_name,
          at: Date.now(),
        })
      );
    } catch {
      /* ignore quota */
    }
  }

  function currentBrandName() {
    return (window.OficioClaroBrandName || "Ofício Claro").trim();
  }

  function panelHtml(displayName) {
    const who = displayName
      ? `<p class="feedback-who">Respondendo como <strong>${escapeHtml(displayName)}</strong></p>`
      : `<p class="feedback-who feedback-who-warn">Informe seu nome na página inicial antes de enviar.</p>`;
    return `
      <div class="feedback-inner">
        ${who}
        <p class="feedback-lead">Duas perguntas rápidas — resposta definitiva (1 vez).</p>

        <fieldset class="feedback-q" data-q="adopt_daily">
          <legend data-feedback-brand-legend>Você usaria o ${escapeHtml(currentBrandName())} no dia a dia de trabalho?</legend>
          <div class="feedback-choices" role="group">
            <button type="button" class="feedback-choice" data-value="yes">Sim</button>
            <button type="button" class="feedback-choice" data-value="no">Não</button>
          </div>
        </fieldset>

        <fieldset class="feedback-q" data-q="would_pay">
          <legend>Você pagaria para utilizar?</legend>
          <div class="feedback-choices" role="group">
            <button type="button" class="feedback-choice" data-value="yes">Sim</button>
            <button type="button" class="feedback-choice" data-value="no">Não</button>
          </div>
        </fieldset>

        <label class="feedback-field">
          <span class="feedback-field-label">Comentário <em>(opcional)</em></span>
          <textarea
            class="feedback-textarea"
            name="opinion_text"
            data-feedback-opinion
            maxlength="2000"
            rows="3"
            placeholder="O que achou? O que esperava ver?"
          ></textarea>
        </label>

        <button type="button" class="btn-primary full feedback-submit" disabled>
          Enviar respostas
        </button>
        <p class="feedback-msg" hidden></p>
      </div>
      <div class="feedback-done" hidden>
        <div class="feedback-done-mark" aria-hidden="true">✓</div>
        <p class="feedback-kicker">Obrigado</p>
        <p class="feedback-done-text">Você já respondeu esta pesquisa. Não é possível alterar.</p>
      </div>
    `;
  }

  function escapeHtml(value) {
    return String(value || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function focusPageName() {
    const el = document.getElementById("visitor-name");
    el?.focus();
    el?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  function refreshWho(panel) {
    const legend = panel.querySelector("[data-feedback-brand-legend]");
    if (legend) {
      legend.textContent = `Você usaria o ${currentBrandName()} no dia a dia de trabalho?`;
    }
    const who = panel.querySelector(".feedback-who");
    if (!who || panel.dataset.state === "done") return;
    const name = getStoredName();
    if (name) {
      who.classList.remove("feedback-who-warn");
      who.innerHTML = `Respondendo como <strong>${escapeHtml(name)}</strong>`;
    } else {
      who.classList.add("feedback-who-warn");
      who.textContent = "Informe seu nome antes de enviar.";
    }
  }

  function bindPanel(panel) {
    const state = { adopt_daily: null, would_pay: null };
    const submitBtn = panel.querySelector(".feedback-submit");
    const msg = panel.querySelector(".feedback-msg");
    const formBlock = panel.querySelector(".feedback-inner");
    const doneBlock = panel.querySelector(".feedback-done");
    const opinionInput = panel.querySelector("[data-feedback-opinion]");

    function refreshSubmit() {
      if (!submitBtn) return;
      const nameOk = getStoredName().length >= 2;
      submitBtn.disabled =
        !nameOk || state.adopt_daily === null || state.would_pay === null;
    }

    function showDone() {
      if (formBlock) formBlock.hidden = true;
      if (doneBlock) doneBlock.hidden = false;
      panel.dataset.state = "done";
      const fab = document.getElementById("feedback-open");
      if (fab) fab.dataset.answered = "1";
    }

    function showForm() {
      if (formBlock) formBlock.hidden = false;
      if (doneBlock) doneBlock.hidden = true;
      panel.dataset.state = "open";
      refreshWho(panel);
      refreshSubmit();
    }

    panel.querySelectorAll(".feedback-q").forEach((fieldset) => {
      const key = fieldset.dataset.q;
      fieldset.querySelectorAll(".feedback-choice").forEach((btn) => {
        btn.addEventListener("click", () => {
          if (panel.dataset.state === "done") return;
          fieldset.querySelectorAll(".feedback-choice").forEach((b) => {
            b.classList.toggle("is-selected", b === btn);
          });
          state[key] = btn.dataset.value === "yes";
          refreshSubmit();
        });
      });
    });

    submitBtn?.addEventListener("click", async () => {
      if (submitBtn.disabled || panel.dataset.state === "done") return;
      if (state.adopt_daily === null || state.would_pay === null) return;
      const displayName = getStoredName();
      if (displayName.length < 2) {
        if (msg) {
          msg.hidden = false;
          msg.dataset.kind = "error";
          msg.textContent = "Preencha seu nome na página (acima da busca).";
        }
        closeSheet(document.getElementById("feedback-sheet"));
        focusPageName();
        return;
      }
      const opinionText = (opinionInput?.value || "").trim();

      const dialog = document.getElementById("feedback-confirm");
      if (!dialog || typeof dialog.showModal !== "function") {
        const ok = window.confirm(
          "Confirma o envio? Não será possível responder de novo."
        );
        if (!ok) return;
      } else {
        const summary = dialog.querySelector("[data-feedback-summary]");
        if (summary) {
          summary.textContent =
            `Nome: ${displayName} · ` +
            `Uso no dia a dia: ${state.adopt_daily ? "Sim" : "Não"} · ` +
            `Pagaria: ${state.would_pay ? "Sim" : "Não"}` +
            (opinionText ? " · Com comentário" : "");
        }
        const confirmed = await new Promise((resolve) => {
          const onClose = () => {
            dialog.removeEventListener("close", onClose);
            resolve(dialog.returnValue === "confirm");
          };
          dialog.addEventListener("close", onClose);
          dialog.returnValue = "cancel";
          dialog.showModal();
        });
        if (!confirmed) return;
      }

      submitBtn.disabled = true;
      if (msg) {
        msg.hidden = false;
        msg.textContent = "Enviando…";
        msg.dataset.kind = "loading";
      }

      const payload = {
        adopt_daily: state.adopt_daily,
        would_pay: state.would_pay,
        display_name: displayName,
        opinion_text: opinionText || null,
        client_id: getClientId(),
        is_test: isTesterName(displayName) || window.OficioClaroUsage?.isTester?.() || false,
      };

      try {
        const res = await fetch("/api/feedback", {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          credentials: "same-origin",
          body: JSON.stringify(payload),
        });
        if (res.status === 409) {
          writeLocalDone(payload);
          showDone();
          return;
        }
        if (!res.ok) {
          const detail = await res.json().catch(() => ({}));
          throw new Error(detail.detail || `Erro ${res.status}`);
        }
        writeLocalDone(payload);
        window.OficioClaroUsage?.track?.("feedback_submit", {
          adopt_daily: payload.adopt_daily,
          would_pay: payload.would_pay,
          has_opinion: Boolean(opinionText),
          is_test: payload.is_test,
        });
        window.OficioClaroUsage?.flush?.();
        showDone();
      } catch (err) {
        if (msg) {
          msg.hidden = false;
          msg.dataset.kind = "error";
          msg.textContent =
            (err && err.message) || "Não foi possível enviar. Tente de novo.";
        }
        refreshSubmit();
      }
    });

    refreshWho(panel);
    refreshSubmit();
    return {
      showDone,
      showForm,
      refreshWho: () => refreshWho(panel),
      refreshSubmit,
    };
  }

  async function syncStatus(apis) {
    const local = readLocalDone();
    if (local?.answered) {
      apis.forEach((api) => api.showDone());
      return true;
    }
    try {
      const res = await fetch(
        `/api/feedback/status?client_id=${encodeURIComponent(getClientId())}`,
        { credentials: "same-origin", headers: { Accept: "application/json" } }
      );
      if (!res.ok) return false;
      const data = await res.json();
      if (data.client_id) {
        try {
          localStorage.setItem(CLIENT_KEY, data.client_id);
        } catch {
          /* ignore */
        }
      }
      if (data.display_name && window.OficioClaroUsage?.setDisplayName) {
        window.OficioClaroUsage.setDisplayName(data.display_name);
        window.OficioClaroUsage.syncNameInputs?.();
      }
      if (data.answered) {
        writeLocalDone({
          adopt_daily: data.adopt_daily,
          would_pay: data.would_pay,
          display_name: data.display_name,
        });
        apis.forEach((api) => api.showDone());
        return true;
      }
    } catch {
      /* offline */
    }
    return false;
  }

  function openSheet(sheet, apis) {
    if (!sheet) return;
    apis.forEach((api) => {
      api.refreshWho?.();
      api.refreshSubmit?.();
    });
    if (typeof sheet.showModal === "function") {
      if (!sheet.open) sheet.showModal();
    } else {
      sheet.setAttribute("open", "");
    }
    window.OficioClaroUsage?.track?.("feedback_open", {});
  }

  function closeSheet(sheet) {
    if (!sheet) return;
    if (typeof sheet.close === "function") {
      if (sheet.open) sheet.close();
    } else {
      sheet.removeAttribute("open");
    }
  }

  function init() {
    if (window.OficioClaroChat?.preferStaticMode?.() || window.OficioClaroSearch?.preferStaticMode?.()) return;

    const fab = document.getElementById("feedback-open");
    const sheet = document.getElementById("feedback-sheet");
    const panels = Array.from(document.querySelectorAll("[data-feedback-panel]"));
    if (!fab || !sheet || !panels.length) return;

    fab.hidden = false;

    const savedName = getStoredName();
    const apis = panels.map((panel) => {
      panel.innerHTML = panelHtml(savedName);
      return bindPanel(panel);
    });

    document.addEventListener("oficio:namechange", () => {
      apis.forEach((api) => {
        api.refreshWho?.();
        api.refreshSubmit?.();
      });
    });

    document.addEventListener("oficio:brandchange", () => {
      apis.forEach((api) => {
        api.refreshWho?.();
      });
    });

    fab.addEventListener("click", () => openSheet(sheet, apis));
    sheet.querySelectorAll("[data-feedback-close]").forEach((btn) => {
      btn.addEventListener("click", () => closeSheet(sheet));
    });
    sheet.addEventListener("click", (event) => {
      if (event.target === sheet) closeSheet(sheet);
    });

    syncStatus(apis);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
