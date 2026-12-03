/** Mobile — fluxo em telas como no mock (início → pergunta → processo → resultados → consulta). */
document.addEventListener("DOMContentLoaded", () => {
  const screens = {
    home: document.getElementById("screen-home"),
    ask: document.getElementById("screen-ask"),
    process: document.getElementById("screen-process"),
    results: document.getElementById("screen-results"),
    detail: document.getElementById("screen-detail"),
  };

  function show(name) {
    Object.entries(screens).forEach(([key, el]) => {
      if (el) el.hidden = key !== name;
    });
    document.body.dataset.screen = name;
  }

  document.querySelectorAll("[data-back]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.back || "home";
      show(target);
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

  show("home");
});