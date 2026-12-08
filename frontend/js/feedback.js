/**
 * Pesquisa de adoção / disposição a pagar.
 * Botão "Feedback" sempre visível; formulário em dialog.
 * Trava: localStorage + cookie no servidor (1 resposta por visitante).
 */
(function () {
  const STORAGE_KEY = "oficio_claro_feedback_v1";
  const CLIENT_KEY = "oficio_claro_feedback_cid";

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
          at: Date.now(),
        })
      );
    } catch {
      /* ignore quota */
    }
  }

  function panelHtml() {
    return `
      <div class="feedback-inner">
        <p class="feedback-kicker">Sua opinião (1 vez)</p>
        <h3 class="feedback-title">Isso ajudaria no seu trabalho?</h3>
        <p class="feedback-sub">Duas perguntas rápidas — resposta definitiva.</p>

        <fieldset class="feedback-q" data-q="adopt_daily">
          <legend>Você usaria o Ofício Claro no dia a dia de trabalho?</legend>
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

        <button type="button" class="btn-primary full feedback-submit" disabled>
          Enviar respostas
        </button>
        <p class="feedback-msg" hidden></p>
      </div>
      <div class="feedback-done" hidden>
        <p class="feedback-kicker">Obrigado</p>
        <p class="feedback-done-text">Você já respondeu esta pesquisa. Não é possível alterar.</p>
      </div>
    `;
  }

  function bindPanel(panel) {
    const state = { adopt_daily: null, would_pay: null };
    const submitBtn = panel.querySelector(".feedback-submit");
    const msg = panel.querySelector(".feedback-msg");
    const formBlock = panel.querySelector(".feedback-inner");
    const doneBlock = panel.querySelector(".feedback-done");

    function refreshSubmit() {
      if (!submitBtn) return;
      submitBtn.disabled = state.adopt_daily === null || state.would_pay === null;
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
            `Uso no dia a dia: ${state.adopt_daily ? "Sim" : "Não"} · ` +
            `Pagaria: ${state.would_pay ? "Sim" : "Não"}`;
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

      try {
        const res = await fetch("/api/feedback", {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          credentials: "same-origin",
          body: JSON.stringify({
            adopt_daily: state.adopt_daily,
            would_pay: state.would_pay,
            client_id: getClientId(),
          }),
        });
        if (res.status === 409) {
          writeLocalDone(state);
          showDone();
          return;
        }
        if (!res.ok) {
          const detail = await res.json().catch(() => ({}));
          throw new Error(detail.detail || `Erro ${res.status}`);
        }
        writeLocalDone(state);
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

    return { showDone, showForm };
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
      if (data.answered) {
        writeLocalDone({
          adopt_daily: data.adopt_daily,
          would_pay: data.would_pay,
        });
        apis.forEach((api) => api.showDone());
        return true;
      }
    } catch {
      /* offline / pages demo */
    }
    return false;
  }

  function openSheet(sheet) {
    if (!sheet) return;
    if (typeof sheet.showModal === "function") {
      if (!sheet.open) sheet.showModal();
    } else {
      sheet.setAttribute("open", "");
    }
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
    if (window.OficioClaroSearch?.preferStaticMode?.()) return;

    const fab = document.getElementById("feedback-open");
    const sheet = document.getElementById("feedback-sheet");
    const panels = Array.from(document.querySelectorAll("[data-feedback-panel]"));
    if (!fab || !sheet || !panels.length) return;

    fab.hidden = false;

    const apis = panels.map((panel) => {
      panel.innerHTML = panelHtml();
      return bindPanel(panel);
    });

    fab.addEventListener("click", () => openSheet(sheet));
    sheet.querySelectorAll("[data-feedback-close]").forEach((btn) => {
      btn.addEventListener("click", () => closeSheet(sheet));
    });
    sheet.addEventListener("click", (event) => {
      // Clique no backdrop (o próprio dialog) fecha.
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
