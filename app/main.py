"""Hello AI Day 5: container and Kubernetes health endpoints."""
import socket
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.ai import router as ai_router
from app.rag_api import router as rag_router
from app.lab_api import router as lab_router

app = FastAPI(title="Hello AI API", version="0.5.0")
app.include_router(ai_router)
app.include_router(rag_router)
app.include_router(lab_router)


class GreetingRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class GreetingResponse(BaseModel):
    message: str


@app.get("/")
def hello_world() -> GreetingResponse:
    return GreetingResponse(message="Hello World from Recursive AI Lab!")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/greet", response_model=GreetingResponse)
def greet(request: GreetingRequest) -> GreetingResponse:
    return GreetingResponse(message=f"Hello, {request.name}!")


# Deliberately separate process health from dependency health. A broken model or
# database should not restart an otherwise healthy API. See /api/v1/rag/readiness.
@app.get("/health/live")
def live():
    blocked = Path("/tmp/hello-ai-not-live").exists()
    return JSONResponse(
        status_code=503 if blocked else 200,
        content={"status": "unhealthy" if blocked else "alive"},
    )


@app.get("/health/startup")
def startup():
    return {"status": "started"}


@app.get("/health/ready")
def ready():
    # Local lab fault injection: only an operator with exec access can set this.
    blocked = Path("/tmp/hello-ai-not-ready").exists()
    return JSONResponse(
        status_code=503 if blocked else 200,
        content={"status": "not_ready" if blocked else "ready"},
    )


@app.get("/api/v1/runtime")
def runtime():
    return {"instance": socket.gethostname(), "version": app.version}
