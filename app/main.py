"""Day 1: A simple, typed API and a health endpoint."""
from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI(title="Hello AI API", version="0.1.0")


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
