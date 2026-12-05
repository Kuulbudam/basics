"""Engine configuration. Everything is driven by environment variables so the
same code runs on a local MLX server today and on a hosted AI API at launch."""

import os
from dataclasses import dataclass


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class EngineSettings:
    # Which backend answers the engine's prompts: mock | openai_compat | anthropic
    provider: str = "mock"
    base_url: str = "http://127.0.0.1:8080/v1"
    model: str = ""          # empty -> provider default
    api_key: str = ""
    timeout: float = 180.0
    max_tokens: int = 3000
    temperature: float = 0.2
    send_temperature: bool = True
    use_json_schema: bool = False   # ask an OpenAI-compatible server to enforce the JSON schema
    anthropic_tools: bool = True    # force structured output through a tool call on Anthropic

    # Engine behaviour
    strategy: str = "staged"        # staged (4 small calls) | single (1 big call)
    max_retries: int = 2            # extra attempts after a rejected answer
    workers: int = 1                # >1 runs independent calls in parallel (API use)
    max_context_chars: int = 6000
    max_map_nodes: int = 14
    max_note_sections: int = 6       # a long note is read in up to this many parts
    max_note_nodes: int = 40         # concepts kept for a note read in parts
    mastery_on_correct: bool = True  # build a mastery check even for correct work
    mastery_pass: float = 0.7        # score needed to count as mastered
    cache_items: int = 512
    fallback_models: tuple[str, ...] = ()   # tried in order when the main model is rate-limited
    provider_retries: int = 2
    vision_model: str = ""                  # model that reads photographed scripts ("" = main model)
    vision: str = "auto"                    # auto | provider | mlx | off
    reasoning_effort: str = "low"           # low | medium | high | default (gpt-oss / qwen3 models)
    spread: bool = True                     # share calls across the model list (more free quota per minute)
    # Backup AI, used only when every main model is busy (for example Google Gemini).
    backup_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    backup_api_key: str = ""
    backup_models: tuple[str, ...] = ()

    @classmethod
    def from_env(cls) -> "EngineSettings":
        return cls(
            provider=os.getenv("BASICS_PROVIDER", "mock"),
            base_url=os.getenv("BASICS_AI_BASE_URL", "http://127.0.0.1:8080/v1"),
            model=os.getenv("BASICS_AI_MODEL", ""),
            api_key=os.getenv("BASICS_AI_API_KEY", ""),
            timeout=_float("BASICS_AI_TIMEOUT", 180.0),
            max_tokens=_int("BASICS_AI_MAX_TOKENS", 3000),
            temperature=_float("BASICS_AI_TEMPERATURE", 0.2),
            send_temperature=_bool("BASICS_AI_SEND_TEMPERATURE", True),
            use_json_schema=_bool("BASICS_AI_JSON_SCHEMA", False),
            anthropic_tools=_bool("BASICS_ANTHROPIC_TOOLS", True),
            strategy=os.getenv("BASICS_STRATEGY", "staged"),
            max_retries=_int("BASICS_MAX_RETRIES", 2),
            workers=max(1, _int("BASICS_WORKERS", 1)),
            max_context_chars=_int("BASICS_MAX_CONTEXT_CHARS", 6000),
            max_map_nodes=_int("BASICS_MAX_MAP_NODES", 14),
            max_note_sections=max(1, _int("BASICS_MAX_NOTE_SECTIONS", 6)),
            max_note_nodes=max(1, _int("BASICS_MAX_NOTE_NODES", 40)),
            mastery_on_correct=_bool("BASICS_MASTERY_ON_CORRECT", True),
            mastery_pass=_float("BASICS_MASTERY_PASS", 0.7),
            cache_items=_int("BASICS_CACHE_ITEMS", 512),
            fallback_models=tuple(
                m.strip() for m in os.getenv("BASICS_AI_FALLBACK_MODELS", "").split(",") if m.strip()
            ),
            provider_retries=_int("BASICS_AI_RETRIES", 2),
            vision_model=os.getenv("BASICS_VISION_MODEL", ""),
            vision=os.getenv("BASICS_VISION", "auto").strip().lower(),
            reasoning_effort=os.getenv("BASICS_AI_REASONING_EFFORT", "low").strip().lower(),
            spread=_bool("BASICS_AI_SPREAD", True),
            backup_base_url=os.getenv("BASICS_BACKUP_AI_BASE_URL",
                                      "https://generativelanguage.googleapis.com/v1beta/openai"),
            backup_api_key=os.getenv("BASICS_BACKUP_AI_API_KEY", ""),
            backup_models=tuple(
                m.strip() for m in os.getenv("BASICS_BACKUP_AI_MODELS", "gemini-3.8-flash").split(",") if m.strip()
            ),
        )
