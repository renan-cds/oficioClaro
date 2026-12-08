/** UI única — desktop amplo ou fluxo em telas no mobile (breakpoint em CSS). */
document.addEventListener("DOMContentLoaded", () => {
  const DESKTOP_MQ = window.matchMedia("(min-width: 800px)");
  let mode = null;

  function initDesktop() {
    window.OficioClaroApp.init({ layout: "desktop" });
  }

  function initMobile() {
    const screens = {
      ask: document.getElementById("screen-ask"),
      process: document.getElementById("screen-process"),
      results: document.getElementById("screen-results"),
      detail: document.getElementById("screen-detail"),
    };
    // Tela inicial (hero) fica fora do fluxo — busca abre direto.
    const home = document.getElementById("screen-home");
    if (home) home.hidden = true;

    function show(name) {
      Object.entries(screens).forEach(([key, el]) => {
        if (el) el.hidden = key !== name;
      });
      document.body.dataset.screen = name;
    }

    document.querySelectorAll("[data-back]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.dataset.back || "ask";
        show(target === "home" ? "ask" : target);
      });
    });

    window.OficioClaroApp.init({
      layout: "mobile",
      formId: "search-form-mobile",
      queryId: "query-mobile",
      submitId: "submit-btn-mobile",
      processId: "process-steps-mobile",
      resultsId: "results-mobile",
      recentId: "recent-list-mobile",
      charCountId: "char-count-mobile",
      onAskScreen: () => show("ask"),
      onProcessScreen: () => show("process"),
      onResultsScreen: () => show("results"),
      onDetailScreen: () => show("detail"),
    });

    show("ask");
    document.getElementById("query-mobile")?.focus();
  }

  function boot() {
    const next = DESKTOP_MQ.matches ? "desktop" : "mobile";
    if (mode === next) return;
    mode = next;
    if (next === "desktop") initDesktop();
    else initMobile();
  }

  boot();
  DESKTOP_MQ.addEventListener("change", () => {
    window.location.reload();
  });
});