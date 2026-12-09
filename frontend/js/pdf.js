/**
 * Visualização in-app de PDF (mobile) com PDF.js — estilo WhatsApp:
 * baixa o arquivo e renderiza a página do trecho em alta nitidez.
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
   * Renderiza uma página em canvas nítido (respeita devicePixelRatio).
   */
  async function renderPageCanvas(page, cssWidth) {
    const dpr = Math.min(window.devicePixelRatio || 1, 3);
    const baseViewport = page.getViewport({ scale: 1 });
    const width = Math.max(280, cssWidth || 320);
    const scale = (width * dpr) / baseViewport.width;
    const viewport = page.getViewport({ scale });
    const canvas = document.createElement("canvas");
    canvas.className = "pdf-page-canvas";
    canvas.width = Math.floor(viewport.width);
    canvas.height = Math.floor(viewport.height);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${Math.floor(viewport.height / dpr)}px`;
    const ctx = canvas.getContext("2d", { alpha: false });
    if (ctx) {
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = "high";
    }
    await page.render({ canvasContext: ctx, viewport }).promise;
    return canvas;
  }

  /**
   * Renderiza PDF em `container` (limpa o conteúdo).
   * Prioriza a página do trecho (opts.page) em alta qualidade.
   * Retorna { cancel() }.
   */
  function renderInApp(url, container, opts) {
    const token = ++activeRenderToken;
    const options = opts || {};
    const focusPage = Math.max(1, options.page || parsePageFromUrl(url) || 1);
    const onStatus = typeof options.onStatus === "function" ? options.onStatus : () => {};
    // Só a página da ocorrência por padrão (sem N-1/N+1 no visualizador).
    const radius = Math.max(0, options.pageRadius ?? 0);

    if (!container) {
      return { cancel() {} };
    }

    container.innerHTML = "";
    container.hidden = false;
    onStatus("Baixando documento…");

    const baseUrl = String(url || "").split("#")[0].split("?")[0];
    const fetchUrl = baseUrl;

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
      const target = Math.min(focusPage, total);
      const from = Math.max(1, target - radius);
      const to = Math.min(total, target + radius);
      const cssWidth = Math.max(
        280,
        container.clientWidth || window.innerWidth - 32
      );

      onStatus(
        total === 1
          ? "Documento · 1 página"
          : `Página ${target} de ${total}`
      );

      for (let pageNum = from; pageNum <= to; pageNum++) {
        if (token !== activeRenderToken) return;
        const page = await pdf.getPage(pageNum);
        const canvas = await renderPageCanvas(page, cssWidth);
        if (token !== activeRenderToken) return;
        canvas.dataset.page = String(pageNum);
        if (pageNum === target) {
          canvas.classList.add("is-focus-page");
          const label = document.createElement("p");
          label.className = "pdf-page-label";
          label.textContent =
            from === to
              ? `Página ${pageNum}`
              : `Página do trecho · ${pageNum}`;
          container.appendChild(label);
        }
        container.appendChild(canvas);
        if (pageNum === target) {
          canvas.scrollIntoView({ block: "nearest" });
        }
      }

      if (from > 1 || to < total) {
        const more = document.createElement("p");
        more.className = "hint";
        more.textContent =
          `Mostrando página${from === to ? "" : "s"} ${from === to ? String(from) : `${from}–${to}`} de ${total}. Use Salvar PDF para o arquivo completo.`;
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
