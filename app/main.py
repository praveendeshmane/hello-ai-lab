"""Hello AI Day 4: add read-only agents and retrieval experiments."""
from fastapi import FastAPI
from pydantic import BaseModel, Field

from app.ai import router as ai_router
from app.rag_api import router as rag_router
from app.lab_api import router as lab_router

app = FastAPI(title="Hello AI API", version="0.4.0")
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
