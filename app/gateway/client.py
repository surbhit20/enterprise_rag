from langchain_openai import ChatOpenAI

from app.config import settings


def get_langchain_llm(model: str | None = None) -> ChatOpenAI:
    """Return a ChatOpenAI client pointed at OpenRouter's OpenAI-compatible API."""
    return ChatOpenAI(
        api_key=settings.OPENROUTER_API_KEY,
        base_url="https://openrouter.ai/api/v1",
        model=model or settings.OPENROUTER_MODEL,
        temperature=0,
    )
