"""REST endpoints for the local knowledge retrieval lab."""
import logging

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from app import rag, rag_store

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/rag", tags=["RAG"])


def service_error(operation, exc):
    # Do not return raw database connections, provider errors, or prompts.
    logger.warning("RAG operation failed: operation=%s error_type=%s", operation, type(exc).__name__)
    return HTTPException(status_code=503, detail=f"{operation} unavailable. Check local services and configuration.")


@router.get("/readiness")
def readiness():
    status = rag_store.database_status()
    ready = all(status.values())
    return JSONResponse(
        status_code=200 if ready else 503,
        content={"status": "ready" if ready else "not_ready", **status},
    )


@router.post("/documents", response_model=rag.DocumentInfo)
def ingest_document(request: rag.DocumentRequest):
    try:
        return rag.ingest(request)
    except Exception as exc:
        raise service_error("Document ingestion", exc) from None


@router.get("/documents", response_model=list[rag.DocumentInfo])
def documents():
    try:
        return rag_store.list_documents()
    except Exception as exc:
        raise service_error("Document listing", exc) from None


@router.post("/search", response_model=rag.SearchResult)
def search(request: rag.SearchRequest):
    try:
        return rag.retrieve(request)
    except Exception as exc:
        raise service_error("Vector search", exc) from None


@router.post("/ask", response_model=rag.AskResult)
def ask(request: rag.SearchRequest):
    try:
        return rag.ask(request)
    except Exception as exc:
        raise service_error("RAG question answering", exc) from None


@router.get("/history", response_model=list[rag.HistoryEntry])
def history(limit: int = Query(default=10, ge=1, le=50)):
    try:
        return rag_store.list_history(limit)
    except Exception as exc:
        raise service_error("Query history", exc) from None
