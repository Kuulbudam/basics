"""Provider contract. The engine only ever talks to this interface, so moving
from a local MLX server to a hosted API is a configuration change."""

from dataclasses import dataclass, field
from typing import Any, Protocol


class ProviderError(RuntimeError):
    """The model backend failed (network, HTTP error, truncation, ...).
    transient=True means the same call may work later (rate limit, 5xx, timeout)."""

    def __init__(self, message: str, transient: bool = False, retry_after: float | None = None):
        super().__init__(message)
        self.transient = transient
        self.retry_after = retry_after


def is_transient_status(status: int) -> bool:
    return status in (408, 409, 425, 429) or status >= 500


def retry_after_seconds(response) -> float | None:
    try:
        value = response.headers.get("retry-after")
        return float(value) if value is not None else None
    except (TypeError, ValueError, AttributeError):
        return None


@dataclass
class LLMRequest:
    task: str
    system: str
    user: str
    payload: dict[str, Any] = field(default_factory=dict)   # structured input (used by the mock)
    schema: dict[str, Any] | None = None                     # JSON schema of the expected answer
    images: list[str] = field(default_factory=list)          # data: URLs or https URLs
    max_tokens: int = 3000
    temperature: float = 0.2


class LLMProvider(Protocol):
    name: str
    model: str

    def complete(self, request: LLMRequest) -> str:
        """Return the model's raw text answer (ideally one JSON object)."""
        ...


def default_post(url: str, **kwargs):
    """Thin wrapper so tests can inject a fake HTTP client."""
    import httpx

    return httpx.post(url, **kwargs)
