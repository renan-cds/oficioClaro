/**
 * Visualização in-app de PDF (mobile) com PDF.js — estilo WhatsApp:
 * baixa o arquivo e renderiza páginas em canvas, sem sair do app.
 */
(function () {
  const PDFJS_CDN = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174";
  let pdfjsLib = null;
  let loadPromise = null;
  let activeRenderToken = 0;

  function buildPdfUrl(sourceUrl, pageNumber) {
    if (!sourceUrl) return null;
    const base = String(sourceUrl).split("#")[0];
    if (!pageNumber) return base;
    return `${base}#page=${pageNumber}`;
  }

  function openOfficialPdf(sourceUrl, pageNumber) {
    const url = buildPdfUrl(sourceUrl, pageNumber);
    if (!url) return;
    window.open(url, "_blank", "noopener,noreferrer");
  }

  function loadPdfJs() {
    if (pdfjsLib) return Promise.resolve(pdfjsLib);
    if (loadPromise) return loadPromise;
    loadPromise = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = `${PDFJS_CDN}/pdf.min.js`;
      script.async = true;
      script.onload = () => {
        const lib = window["pdfjs-dist/build/pdf"] || window.pdfjsLib;
        if (!lib) {
          reject(new Error("PDF.js não carregou"));
          return;
        }
        lib.GlobalWorkerOptions.workerSrc = `${PDFJS_CDN}/pdf.worker.min.js`;
        pdfjsLib = lib;
        resolve(lib);
      };
      script.onerror = () => reject(new Error("Falha ao carregar PDF.js"));
      document.head.appendChild(script);
    });
    return loadPromise;
  }

  function parsePageFromUrl(url) {
    const m = String(url || "").match(/[#&?]page=(\d+)/i);
    return m ? Math.max(1, parseInt(m[1], 10)) : 1;
  }

  /**
   * Renderiza PDF em `container` (limpa o conteúdo).
   * Retorna { cancel() }.
   */
  function renderInApp(url, container, opts) {
    const token = ++activeRenderToken;
    const options = opts || {};
    const focusPage = options.page || parsePageFromUrl(url);
    const onStatus = typeof options.onStatus === "function" ? options.onStatus : () => {};

    if (!container) {
      return { cancel() {} };
    }

    container.innerHTML = "";
    container.hidden = false;
    onStatus("Baixando documento…");

    const baseUrl = String(url || "").split("#")[0].split("?")[0];
    // Preferir visualização (sem download=1) para Content-Disposition inline
    const fetchUrl = baseUrl.includes("/api/pdf/")
      ? `${baseUrl}${baseUrl.includes("?") ? "" : ""}`
      : baseUrl;

    const job = (async () => {
      const lib = await loadPdfJs();
      if (token !== activeRenderToken) return;

      onStatus("Abrindo documento…");
      const loadingTask = lib.getDocument({
        url: fetchUrl,
        withCredentials: false,
      });
      const pdf = await loadingTask.promise;
      if (token !== activeRenderToken) return;

      const total = pdf.numPages;
      onStatus(`Documento · ${total} página${total === 1 ? "" : "s"}`);

      const maxPages = Math.min(total, options.maxPages || 40);
      for (let pageNum = 1; pageNum <= maxPages; pageNum++) {
        if (token !== activeRenderToken) return;
        const page = await pdf.getPage(pageNum);
        const baseViewport = page.getViewport({ scale: 1 });
        const width = Math.max(280, container.clientWidth || window.innerWidth - 32);
        const scale = width / baseViewport.width;
        const viewport = page.getViewport({ scale: Math.min(scale, 2.2) });
        const canvas = document.createElement("canvas");
        canvas.className = "pdf-page-canvas";
        canvas.width = viewport.width;
        canvas.height = viewport.height;
        canvas.dataset.page = String(pageNum);
        const ctx = canvas.getContext("2d");
        await page.render({ canvasContext: ctx, viewport }).promise;
        if (token !== activeRenderToken) return;
        container.appendChild(canvas);
        if (pageNum === focusPage) {
          canvas.scrollIntoView({ block: "start" });
        }
      }
      if (maxPages < total) {
        const more = document.createElement("p");
        more.className = "hint";
        more.textContent = `Mostrando ${maxPages} de ${total} páginas. Use Salvar PDF para o arquivo completo.`;
        container.appendChild(more);
      }
      onStatus("");
    })().catch((err) => {
      if (token !== activeRenderToken) return;
      onStatus("");
      container.innerHTML = "";
      const errEl = document.createElement("p");
      errEl.className = "hint";
      errEl.textContent =
        (err && err.message) ||
        "Não foi possível abrir o PDF aqui. Use Salvar PDF.";
      container.appendChild(errEl);
      if (typeof options.onError === "function") options.onError(err);
    });

    return {
      cancel() {
        if (token === activeRenderToken) activeRenderToken += 1;
      },
      done: job,
    };
  }

  window.OficioClaroPdf = {
    buildPdfUrl,
    openOfficialPdf,
    renderInApp,
    loadPdfJs,
  };
})();
