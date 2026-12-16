"""API local FastAPI — modo completo de desenvolvimento/demonstração."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from backend.api.routes.chat import router as chat_router
from backend.api.routes.documents import router as documents_router
from backend.api.routes.feedback import router as feedback_router
from backend.api.routes.usage import router as usage_router
from backend.api.routes.locate import router as locate_router
from backend.api.routes.search import router as search_router
from backend.api.routes.summary import router as summary_router
from backend.paths import ROOT


def _safe_warmup_embeddings() -> None:
    try:
        from backend.indexing.embeddings import warmup_embedding_index

        warmup_embedding_index()
    except Exception:  # noqa: BLE001
        # Embeddings opcionais — falha não derruba a API.
        pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _safe_warmup_embeddings()
    yield


def _docs_enabled() -> bool:
    raw = os.getenv("OFICIO_API_DOCS", "").strip().lower()
    if raw in ("1", "true", "yes"):
        return True
    if raw in ("0", "false", "no"):
        return False
    # Em Fly / Render (produção), desliga OpenAPI público.
    return not bool(
        (os.getenv("FLY_APP_NAME") or "").strip()
        or (os.getenv("RENDER") or "").strip()
    )


_show_docs = _docs_enabled()

app = FastAPI(
    title="Ofício Claro",
    description=(
        "Busca de atos do Diário Oficial do Município de Bauru com citação "
        "obrigatória ao PDF oficial. Custo operacional: R$ 0,00."
    ),
    version="0.2.0",
    lifespan=lifespan,
    docs_url="/docs" if _show_docs else None,
    redoc_url="/redoc" if _show_docs else None,
    openapi_url="/openapi.json" if _show_docs else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
app.include_router(search_router)
app.include_router(locate_router)
app.include_router(documents_router)
app.include_router(feedback_router)
app.include_router(usage_router)
app.include_router(summary_router)

FRONTEND_DIR = ROOT / "frontend"
DESIGN_DIR = ROOT / "docs" / "design"
if FRONTEND_DIR.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIR / "assets"), name="assets")
    app.mount("/css", StaticFiles(directory=FRONTEND_DIR / "css"), name="css")
    app.mount("/js", StaticFiles(directory=FRONTEND_DIR / "js"), name="js")
    if DESIGN_DIR.exists():
        app.mount("/design", StaticFiles(directory=DESIGN_DIR), name="design")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(FRONTEND_DIR / "index.html")

    @app.get("/mobile")
    def mobile() -> RedirectResponse:
        return RedirectResponse(url="/", status_code=302)

    @app.get("/manifest.webmanifest")
    def web_manifest() -> FileResponse:
        return FileResponse(
            FRONTEND_DIR / "manifest.webmanifest",
            media_type="application/manifest+json",
        )
