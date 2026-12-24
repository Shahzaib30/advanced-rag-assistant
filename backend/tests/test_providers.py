import pytest

from app.providers import ProviderConfigError, get_chat_model, get_embeddings, get_helper_model, get_reranker


def test_deepseek_is_the_default_provider():
    model = get_chat_model({"DEEPSEEK_API_KEY": "k"})
    assert model.model_name == "deepseek-flash"
    assert model.openai_api_base == "https://api.deepseek.com"


def test_deepseek_thinking_is_off_so_support_replies_start_quickly():
    assert get_chat_model({"DEEPSEEK_API_KEY": "k"}).extra_body == {"thinking": {"type": "disabled"}}


def test_llm_model_overrides_the_provider_default():
    assert get_chat_model({"DEEPSEEK_API_KEY": "k", "LLM_MODEL": "deepseek-v4-pro"}).model_name == "deepseek-v4-pro"


@pytest.mark.parametrize(
    ("env", "missing"),
    [
        ({}, "DEEPSEEK_API_KEY"),
        ({"DEEPSEEK_API_KEY": "  "}, "DEEPSEEK_API_KEY"),
        ({"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "k"}, "LLM_MODEL"),
        ({"LLM_PROVIDER": "gemini", "LLM_MODEL": "m"}, "GEMINI_API_KEY"),
        ({"LLM_PROVIDER": "anthropic"}, "ANTHROPIC_API_KEY"),
        ({"LLM_PROVIDER": "openai_compatible", "LLM_MODEL": "m"}, "OPENAI_COMPATIBLE_BASE_URL"),
    ],
)
def test_missing_setting_is_named_in_the_error(env, missing):
    with pytest.raises(ProviderConfigError, match=missing):
        get_chat_model(env)


def test_unknown_provider_lists_the_valid_ones():
    with pytest.raises(ProviderConfigError, match="deepseek"):
        get_chat_model({"LLM_PROVIDER": "nope"})


def test_gemini_uses_its_openai_compatible_endpoint():
    model = get_chat_model({"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "k", "LLM_MODEL": "m"})
    assert "generativelanguage.googleapis.com" in model.openai_api_base


def test_openai_compatible_works_without_a_key_for_local_servers():
    model = get_chat_model(
        {
            "LLM_PROVIDER": "openai_compatible",
            "OPENAI_COMPATIBLE_BASE_URL": "http://localhost:11434/v1",
            "LLM_MODEL": "qwen3:4b",
            "LLM_EXTRA_BODY": '{"reasoning_effort": "none"}',
        }
    )
    assert model.openai_api_base == "http://localhost:11434/v1"
    assert model.extra_body == {"reasoning_effort": "none"}


def test_invalid_extra_body_is_reported():
    with pytest.raises(ProviderConfigError, match="LLM_EXTRA_BODY"):
        get_chat_model({"DEEPSEEK_API_KEY": "k", "LLM_EXTRA_BODY": "{oops"})


def test_anthropic_model():
    model = get_chat_model({"LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "k"})
    assert model.model == "claude-haiku-5-5"
    assert model.thinking == {"type": "disabled"}


def test_gemini_embeddings_need_a_model():
    with pytest.raises(ProviderConfigError, match="EMBEDDING_MODEL"):
        get_embeddings({"EMBEDDING_PROVIDER": "gemini", "GEMINI_API_KEY": "k"})


def test_openai_embeddings_have_a_default_model():
    assert get_embeddings({"EMBEDDING_PROVIDER": "openai", "OPENAI_API_KEY": "k"}).model == "text-embedding-3-small"


def test_unknown_embedding_provider_is_rejected():
    with pytest.raises(ProviderConfigError, match="EMBEDDING_PROVIDER"):
        get_embeddings({"EMBEDDING_PROVIDER": "nope"})


def test_reranker_can_be_switched_off():
    assert get_reranker({"RERANKER_MODEL": "none"}) is None


def test_unknown_reranker_model_is_reported():
    with pytest.raises(ProviderConfigError, match="RERANKER_MODEL"):
        get_reranker({"RERANKER_MODEL": "no/such-model"})


@pytest.mark.parametrize(
    "env",
    [
        {"DEEPSEEK_API_KEY": "k"},
        {"LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "k"},
    ],
)
def test_helper_model_gives_up_quickly(env):
    helper = get_helper_model(env)
    timeout = getattr(helper, "request_timeout", None) or helper.default_request_timeout
    assert timeout <= 20
    assert helper.max_retries == 0
