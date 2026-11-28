"""Provider factory: the one place that decides which AI backend is used."""

from app.engine.providers.anthropic import AnthropicProvider
from app.engine.providers.base import LLMProvider, LLMRequest, ProviderError
from app.engine.providers.mock import MockProvider
from app.engine.providers.openai_compat import OpenAICompatProvider
from app.engine.providers.resilient import ResilientProvider
from app.engine.settings import EngineSettings

DEFAULT_LOCAL_MODEL = "mlx-community/Qwen3-VL-2B-Instruct-4bit"
DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5-5"   # confirm in Anthropic's model docs before launch


def _single(settings: EngineSettings, name: str, model: str):
    if name in {"openai_compat", "mlx", "ollama", "openai", "local", "groq"}:
        return OpenAICompatProvider(
            base_url=settings.base_url,
            model=model or DEFAULT_LOCAL_MODEL,
            api_key=settings.api_key,
            timeout=settings.timeout,
            use_json_schema=settings.use_json_schema,
            send_temperature=settings.send_temperature,
            reasoning_effort=settings.reasoning_effort,
        )

    if name == "anthropic":
        return AnthropicProvider(
            model=model or DEFAULT_ANTHROPIC_MODEL,
            api_key=settings.api_key,
            timeout=settings.timeout,
            send_temperature=settings.send_temperature,
            use_tools=settings.anthropic_tools,
        )
    return None


def _backup(settings: EngineSettings, models: tuple[str, ...]) -> list:
    """Backup providers (tier 1): used only when every main model is busy."""
    if not settings.backup_api_key:
        return []
    out = []
    for model in models:
        provider = OpenAICompatProvider(
            base_url=settings.backup_base_url, model=model, api_key=settings.backup_api_key,
            timeout=settings.timeout, use_json_schema=False, send_temperature=settings.send_temperature,
            reasoning_effort=settings.reasoning_effort,
        )
        provider.tier = 1
        out.append(provider)
    return out


def get_provider(settings: EngineSettings, model: str | None = None, *, vision: bool = False) -> LLMProvider:
    name = settings.provider.strip().lower()

    if name == "mock":
        return MockProvider()

    primary = _single(settings, name, model or settings.model)
    if primary is not None:
        chain = [primary]
        if not vision:      # the fallback models are text-only: never send them a photo
            chain += [_single(settings, name, m) for m in settings.fallback_models if m and m != primary.model]
        chain += _backup(settings, settings.backup_models)
        return ResilientProvider(chain, retries=settings.provider_retries, spread=settings.spread)

    raise ValueError(
        f"Unknown BASICS_PROVIDER {settings.provider!r}. "
        "Use mock, openai_compat or anthropic."
    )


__all__ = [
    "LLMProvider",
    "LLMRequest",
    "ProviderError",
    "get_provider",
    "MockProvider",
    "OpenAICompatProvider",
    "AnthropicProvider",
]
