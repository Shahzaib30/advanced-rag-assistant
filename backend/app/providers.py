"""Builds the chat and embedding models selected by the environment variables in .env.example."""

import json
from collections.abc import Callable, Mapping

from fastembed import TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
CHAT_PROVIDERS = ("deepseek", "openai", "gemini", "anthropic", "openai_compatible")
DEFAULT_LOCAL_EMBEDDINGS = "BAAI/bge-small-en-v1.5"
DEFAULT_RERANKER = "Xenova/ms-marco-MiniLM-L-6-v2"
EMBEDDING_PROVIDERS = ("local", "openai", "gemini")
MAX_ANSWER_TOKENS = 1024
ANSWER_TIMEOUT_SECONDS = 60
HELPER_TIMEOUT_SECONDS = 15


class ProviderConfigError(RuntimeError):
    """A provider setting is missing or invalid."""


def _get(env: Mapping[str, str], name: str) -> str | None:
    return (env.get(name) or "").strip() or None


def _require(env: Mapping[str, str], name: str, provider: str) -> str:
    value = _get(env, name)
    if value is None:
        raise ProviderConfigError(f"{name} must be set when using the '{provider}' provider.")
    return value


def _extra_body(env: Mapping[str, str]) -> dict | None:
    raw = _get(env, "LLM_EXTRA_BODY")
    if raw is None:
        return None
    try:
        value = json.loads(raw)
    except ValueError as exc:
        raise ProviderConfigError("LLM_EXTRA_BODY must be a JSON object.") from exc
    if not isinstance(value, dict):
        raise ProviderConfigError("LLM_EXTRA_BODY must be a JSON object.")
    return value


def get_chat_model(
    env: Mapping[str, str], timeout: float = ANSWER_TIMEOUT_SECONDS, max_retries: int = 1
) -> BaseChatModel:
    # No temperature is sent anywhere: several current models reject or ignore it.
    provider = (_get(env, "LLM_PROVIDER") or "deepseek").lower()
    extra_body = _extra_body(env)

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=_get(env, "LLM_MODEL") or "claude-haiku-5-5",
            api_key=_require(env, "ANTHROPIC_API_KEY", provider),
            max_tokens=MAX_ANSWER_TOKENS,
            timeout=timeout,
            max_retries=max_retries,
            thinking={"type": "disabled"},
        )

    if provider == "deepseek":
        settings = {
            "model": _get(env, "LLM_MODEL") or "deepseek-flash",
            "api_key": _require(env, "DEEPSEEK_API_KEY", provider),
            "base_url": _get(env, "DEEPSEEK_BASE_URL") or "https://api.deepseek.com",
        }
        # DeepSeek thinks before answering by default, which delays every support reply.
        extra_body = extra_body or {"thinking": {"type": "disabled"}}
    elif provider == "openai":
        settings = {
            "model": _require(env, "LLM_MODEL", provider),
            "api_key": _require(env, "OPENAI_API_KEY", provider),
            "base_url": _get(env, "OPENAI_BASE_URL"),
        }
    elif provider == "gemini":
        settings = {
            "model": _require(env, "LLM_MODEL", provider),
            "api_key": _require(env, "GEMINI_API_KEY", provider),
            "base_url": GEMINI_BASE_URL,
        }
    elif provider == "openai_compatible":
        settings = {
            "model": _require(env, "LLM_MODEL", provider),
            "api_key": _get(env, "OPENAI_COMPATIBLE_API_KEY") or "not-needed",
            "base_url": _require(env, "OPENAI_COMPATIBLE_BASE_URL", provider),
        }
    else:
        raise ProviderConfigError(f"Unknown LLM_PROVIDER '{provider}'. Use one of: {', '.join(CHAT_PROVIDERS)}.")

    from langchain_openai import ChatOpenAI

    return ChatOpenAI(**settings, extra_body=extra_body, timeout=timeout, max_retries=max_retries)


def get_helper_model(env: Mapping[str, str]) -> BaseChatModel:
    """The same model for side tasks that have a fallback, so a slow provider cannot hold up the reply."""
    return get_chat_model(env, timeout=HELPER_TIMEOUT_SECONDS, max_retries=0)


class LocalEmbeddings(Embeddings):
    """FastEmbed models, run on the CPU inside this process."""

    def __init__(self, model: str):
        self.model = model
        self._model = TextEmbedding(model)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self._model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self._model.query_embed(text))).tolist()


def get_embeddings(env: Mapping[str, str]) -> Embeddings:
    provider = (_get(env, "EMBEDDING_PROVIDER") or "local").lower()

    if provider == "local":
        return LocalEmbeddings(_get(env, "EMBEDDING_MODEL") or DEFAULT_LOCAL_EMBEDDINGS)

    from langchain_openai import OpenAIEmbeddings

    if provider == "openai":
        return OpenAIEmbeddings(
            model=_get(env, "EMBEDDING_MODEL") or "text-embedding-3-small",
            api_key=_require(env, "OPENAI_API_KEY", provider),
            base_url=_get(env, "OPENAI_BASE_URL"),
        )
    if provider == "gemini":
        return OpenAIEmbeddings(
            model=_require(env, "EMBEDDING_MODEL", provider),
            api_key=_require(env, "GEMINI_API_KEY", provider),
            base_url=GEMINI_BASE_URL,
            # Gemini accepts text only, not the token arrays the OpenAI client sends by default.
            check_embedding_ctx_length=False,
        )
    raise ProviderConfigError(f"Unknown EMBEDDING_PROVIDER '{provider}'. Use one of: {', '.join(EMBEDDING_PROVIDERS)}.")


def get_reranker(env: Mapping[str, str]) -> Callable[[str, list[str]], list[float]] | None:
    """Return a function scoring how well each text answers the query, or None when switched off."""
    name = _get(env, "RERANKER_MODEL") or DEFAULT_RERANKER
    if name.lower() == "none":
        return None
    if name not in {model["model"] for model in TextCrossEncoder.list_supported_models()}:
        raise ProviderConfigError(f"RERANKER_MODEL '{name}' is not a FastEmbed reranker. Use 'none' to disable it.")
    model = TextCrossEncoder(name)
    return lambda query, texts: list(model.rerank(query, texts))
