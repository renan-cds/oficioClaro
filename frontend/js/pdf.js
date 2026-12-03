/**
 * Abertura do PDF oficial com fragmento de página.
 * A numeração deve ser a do visualizador (1-based).
 */
(function () {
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

  window.OficioClaroPdf = { buildPdfUrl, openOfficialPdf };
})();
