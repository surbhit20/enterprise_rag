from langchain_core.messages import BaseMessage
from langchain_openai import ChatOpenAI

from app.config import settings

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# Retries after the first attempt. The SDK retries 429 and 5xx with backoff.
MAX_RETRIES = 2

# Try Groq first. If it fails, OpenRouter tries other providers of the same model.
PROVIDER = {"order": ["groq"]}

# Exact-match response cache, kept for 24h (OpenRouter's maximum; its default is 5 min).
CACHE_HEADERS = {
    "X-OpenRouter-Cache": "true",
    "X-OpenRouter-Cache-TTL": "86400",
}


def get_langchain_llm(feature: str = "rag") -> ChatOpenAI:
    """
    LLM for the RAG pipeline, routed through OpenRouter with:
      - Fallback: OPENROUTER_MODEL, then OPENROUTER_FALLBACK_MODEL on failure
      - Cache: identical requests are served from OpenRouter's cache
      - Retry: 2 retries on rate limits and server errors
      - Tags: feature, user and environment on every request
    """
    return ChatOpenAI(
        api_key=settings.OPENROUTER_API_KEY,
        base_url=OPENROUTER_BASE_URL,
        model=settings.OPENROUTER_MODEL,
        temperature=0,
        max_retries=MAX_RETRIES,
        default_headers=CACHE_HEADERS,
        include_response_headers=True,  # needed by extract_cache_status
        extra_body={
            "models": [settings.OPENROUTER_MODEL, settings.OPENROUTER_FALLBACK_MODEL],
            "provider": PROVIDER,
            "user": "rag-system",
            # Only visible in tools connected through OpenRouter Broadcast
            "trace": {"trace_name": feature, "environment": "production"},
        },
        # Filterable in LangSmith
        metadata={"feature": feature, "environment": "production"},
    )


def small_model_body() -> dict:
    """
    OpenRouter request options for small tasks:
      - Fallback: OPENROUTER_SMALL_MODEL, then OPENROUTER_SMALL_FALLBACK_MODEL on failure
      - Reasoning: low effort and hidden from the reply (gpt-oss is a reasoning model;
        models without reasoning ignore this)
    """
    return {
        "models": [settings.OPENROUTER_SMALL_MODEL, settings.OPENROUTER_SMALL_FALLBACK_MODEL],
        "provider": PROVIDER,
        "reasoning": {"effort": "low", "exclude": True},
    }


def get_guard_llm() -> ChatOpenAI:
    """Small, fast model for the guardrails gate, with a small fallback. No cache."""
    return ChatOpenAI(
        api_key=settings.OPENROUTER_API_KEY,
        base_url=OPENROUTER_BASE_URL,
        model=settings.OPENROUTER_SMALL_MODEL,
        temperature=0,
        max_retries=MAX_RETRIES,
        extra_body=small_model_body(),
    )


def extract_cache_status(message: BaseMessage) -> str:
    """Return OpenRouter's cache status, 'HIT' or 'MISS' ('MISS' if absent)."""
    headers = message.response_metadata.get("headers", {})
    return headers.get("x-openrouter-cache-status", "MISS").upper()
