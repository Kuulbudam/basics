"""Retries and fallbacks around the real provider.

Free AI tiers answer "429: slow down" often. Instead of failing the student's
request, wait briefly and try again, then try the next model in the list
(BASICS_AI_FALLBACK_MODELS). Each model on a free tier has its own quota, so a
fallback model usually still has room."""

import logging
import time

from app.engine.providers.base import LLMRequest, ProviderError

logger = logging.getLogger("basics.provider")


class ResilientProvider:
    def __init__(self, providers: list, retries: int = 2, max_wait: float = 20.0, sleep=time.sleep):
        if not providers:
            raise ValueError("At least one provider is needed.")
        self.providers = providers
        self.retries = retries
        self.max_wait = max_wait
        self._sleep = sleep
        self.name = providers[0].name
        self.model = getattr(providers[0], "model", "")

    def complete(self, request: LLMRequest) -> str:
        last: ProviderError | None = None

        for provider in self.providers:
            for attempt in range(self.retries + 1):
                try:
                    return provider.complete(request)
                except ProviderError as exc:
                    last = exc
                    if not exc.transient:
                        raise
                    if attempt < self.retries:
                        wait = min(self.max_wait, exc.retry_after or (2 ** attempt) * 1.5)
                        logger.warning("AI call to %s failed (%s); retrying in %.1fs",
                                       getattr(provider, "model", "?"), str(exc)[:120], wait)
                        self._sleep(wait)
            logger.warning("AI model %s unavailable; trying the next one", getattr(provider, "model", "?"))

        raise last or ProviderError("No AI provider answered.", transient=True)
