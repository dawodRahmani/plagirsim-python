"""FastAPI app for the plagiarism Layer-2 (semantic / paraphrase) service.

Endpoints (see plan/nestjs-integration-guide.md):
    GET    /health
    GET    /view                  HTML dashboard (add doc, check, list)
    POST   /v1/documents          index a corpus document
    GET    /v1/documents          list indexed documents
    DELETE /v1/documents/{id}     remove a document
    POST   /v1/check              find paraphrase matches for a thesis
"""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import schemas
from .config import get_settings
from .dashboard import render_dashboard
from .services import build_engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    app.state.engine = build_engine(settings)  # builds embedder + store once
    yield


app = FastAPI(title="Plagiarism Layer-2 Service", version="0.1.0", lifespan=lifespan)


@app.exception_handler(StarletteHTTPException)
async def _error_shape(request: Request, exc: StarletteHTTPException):
    """Match the contract's error body: {"error": {"code", "message"}}."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.status_code, "message": exc.detail}},
    )


def get_engine(request: Request):
    return request.app.state.engine


def require_api_key(request: Request, x_api_key: str | None = Header(default=None)):
    api_key = request.app.state.settings.api_key
    if api_key and x_api_key != api_key:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/view")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)


@app.get("/health", response_model=schemas.Health)
def health(engine=Depends(get_engine)):
    return engine.health()


@app.get("/view", response_class=HTMLResponse)
def view(engine=Depends(get_engine)):
    h = engine.health()
    return render_dashboard(h.model, h.dim, h.documents_indexed, engine.list_documents())


@app.get("/v1/documents", response_model=list[schemas.DocumentSummary], dependencies=[Depends(require_api_key)])
def list_documents(engine=Depends(get_engine)):
    return engine.list_documents()


@app.post("/v1/documents", response_model=schemas.IndexResult, dependencies=[Depends(require_api_key)])
def index_document(doc: schemas.DocumentIn, engine=Depends(get_engine)):
    return engine.index_document(doc)


@app.delete("/v1/documents/{doc_id}", response_model=schemas.DeleteResult, dependencies=[Depends(require_api_key)])
def delete_document(doc_id: int, engine=Depends(get_engine)):
    return engine.delete_document(doc_id)


@app.post("/v1/check", response_model=schemas.CheckResult, dependencies=[Depends(require_api_key)])
def check(q: schemas.CheckIn, engine=Depends(get_engine)):
    return engine.check(q)
