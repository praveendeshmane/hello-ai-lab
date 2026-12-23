"""Hello AI Day 7: health, logs and metrics."""
import socket
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST
from pydantic import BaseModel, Field

from app.ai import router as ai_router
from app.rag_api import router as rag_router
from app.lab_api import router as lab_router
from app.observability import Telemetry, RequestTelemetryMiddleware

app = FastAPI(title="Hello AI API", version="0.7.0")
app.include_router(ai_router)
app.include_router(rag_router)
app.include_router(lab_router)
telemetry = Telemetry()
app.add_middleware(RequestTelemetryMiddleware, telemetry=telemetry)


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


@app.get("/metrics", include_in_schema=False)
def metrics():
    """Prometheus exposition; keep internal to the learning environment."""
    return Response(content=telemetry.render(), media_type=CONTENT_TYPE_LATEST)
