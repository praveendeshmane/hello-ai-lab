"""Typed API contract for the Day 2 LLM endpoint."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.llm import (
    AIResult,
    LLMUnavailableError,
    Mode,
    Provider,
    ProviderDisabledError,
    generate,
)

router = APIRouter(prefix="/api/v1/ai", tags=["AI"])


class AIRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=4000)
    provider: Provider = "ollama"
    mode: Mode = "zero_shot"


@router.post("/chat", response_model=AIResult)
def chat(request: AIRequest) -> AIResult:
    try:
        return generate(request.question, request.provider, request.mode)
    except ProviderDisabledError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except LLMUnavailableError:
        raise HTTPException(
            status_code=503,
            detail="Model unavailable. Check the provider configuration and service.",
        ) from None
