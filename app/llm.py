"""LLM provider selection and LangChain prompt orchestration.

No model is loaded or called at application startup.
Cloud inference requires explicit server-side permission.
"""
import logging
import os
from time import perf_counter
from typing import Literal

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel

logger = logging.getLogger(__name__)
Provider = Literal["ollama", "openai"]
Mode = Literal["zero_shot", "few_shot", "chain"]


class ProviderDisabledError(Exception):
    """The operator has not enabled paid cloud requests."""


class LLMUnavailableError(Exception):
    """Model invocation failed or returned an empty response."""


class AIResult(BaseModel):
    answer: str
    provider: Provider
    model: str
    mode: Mode
    latency_ms: float
    model_calls: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    intermediate: str | None = None


ZERO_SHOT = ChatPromptTemplate.from_messages([
    ("system", "You are a concise technical assistant. Answer in English in no more than three sentences."),
    ("human", "{question}"),
])

FEW_SHOT = ChatPromptTemplate.from_messages([
    ("system", "Classify the project note as RISK (possible future problem), ISSUE (an existing problem), or REQUEST (a desired change). Reply with only one label."),
    ("human", "The vendor might miss the delivery date."),
    ("ai", "RISK"),
    ("human", "The production service is currently unavailable."),
    ("ai", "ISSUE"),
    ("human", "The customer asks to add an export feature."),
    ("ai", "REQUEST"),
    ("human", "{question}"),
])

SUMMARY = ChatPromptTemplate.from_messages([
    ("system", "Summarize the following fictional project note in three short bullets. Do not invent facts or use outside information."),
    ("human", "{question}"),
])

ACTION = ChatPromptTemplate.from_messages([
    ("system", "Based on the summary, propose three practical follow-up actions. Clearly mark unknown facts as unknown."),
    ("human", "Summary:\n{summary}"),
])


def build_model(provider: Provider):
    """Create only the adapter selected by the caller."""
    if provider == "ollama":
        from langchain_ollama import ChatOllama

        model_name = os.getenv("OLLAMA_MODEL", "qwen3:1.7b")
        return ChatOllama(
            model=model_name,
            base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
            temperature=0,
            reasoning=False,
            num_predict=256,
            num_thread=int(
                os.getenv("OLLAMA_NUM_THREAD", "8")
            ),
            num_ctx=int(
                os.getenv("OLLAMA_NUM_CTX", "4096")
            ),
            keep_alive="30m",
            client_kwargs={"timeout": 120.0, "trust_env": False},
        ), model_name

    if os.getenv("ENABLE_OPENAI", "").lower() != "true":
        raise ProviderDisabledError("OpenAI inference is disabled.")
    if not os.getenv("OPENAI_API_KEY"):
        raise ProviderDisabledError("OpenAI API key is not configured.")

    from langchain_openai import ChatOpenAI

    model_name = os.getenv("OPENAI_MODEL", "gpt-6-luna")
    return ChatOpenAI(
        model=model_name,
        use_responses_api=True,
        reasoning={"effort": "none"},
        max_tokens=256,
        timeout=30,
        max_retries=0,
        store=False,
    ), model_name


def generate(question: str, provider: Provider, mode: Mode) -> AIResult:
    started = perf_counter()
    calls = 0
    input_counts: list[int | None] = []
    output_counts: list[int | None] = []
    intermediate = None
    try:
        model, model_name = build_model(provider)

        def invoke(prompt, variables: dict[str, str]) -> str:
            nonlocal calls
            message = (prompt | model).invoke(variables)
            calls += 1
            usage = getattr(message, "usage_metadata", None) or {}
            input_counts.append(usage.get("input_tokens"))
            output_counts.append(usage.get("output_tokens"))
            text = StrOutputParser().invoke(message).strip()
            if not text:
                raise ValueError("Empty model output")
            return text

        if mode == "chain":
            intermediate = invoke(SUMMARY, {"question": question})
            answer = invoke(ACTION, {"summary": intermediate})
        else:
            prompt = FEW_SHOT if mode == "few_shot" else ZERO_SHOT
            answer = invoke(prompt, {"question": question})
    except ProviderDisabledError:
        raise
    except Exception as exc:
        # Do not log prompts, API keys or provider exception bodies.
        logger.warning("LLM request failed: provider=%s error_type=%s", provider, type(exc).__name__)
        raise LLMUnavailableError("The selected model is unavailable or returned no usable response.") from None

    # Avoid claiming zero usage if a provider does not report it.
    input_tokens = sum(input_counts) if all(x is not None for x in input_counts) else None
    output_tokens = sum(output_counts) if all(x is not None for x in output_counts) else None
    return AIResult(
        answer=answer,
        provider=provider,
        model=model_name,
        mode=mode,
        latency_ms=round((perf_counter() - started) * 1000, 2),
        model_calls=calls,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        intermediate=intermediate,
    )
