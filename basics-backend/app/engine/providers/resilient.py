"""Shares AI calls across several models, and gets past rate limits fast.

Free AI tiers limit each model to a few thousand tokens a minute. Each model has
its own allowance, so a list of models (BASICS_AI_MODEL plus
BASICS_AI_FALLBACK_MODELS) gives several allowances at once.

  * spread=True: calls take turns across the models that are free right now.
  * When a model answers "429: slow down", it rests for the time it asked for,
    and the call moves straight to the next model, with no waiting.
  * Only when every model is resting does the call wait, and then only until the
    first one is free again.
  * Backup providers (tier 1, for example Gemini) are used only when every main
    provider is resting.
  * A permanent error (wrong key, bad request) is raised at once, unless it comes
    from a backup: then the main providers are waited for instead."""

import itertools
import logging
import threading
import time

from app.engine.providers.base import LLMRequest, ProviderError

logger = logging.getLogger("basics.provider")

DEFAULT_REST = 20.0          # seconds a model rests after a 429 that gave no Retry-After


class ResilientProvider:
    def __init__(self, providers: list, retries: int = 2, max_wait: float = 30.0,
                 sleep=time.sleep, clock=time.monotonic, spread: bool = True):
        if not providers:
            raise ValueError("At least one provider is needed.")
        self.providers = providers
        self.retries = retries
        self.max_wait = max_wait
        self.spread = spread
        self._sleep = sleep
        self._clock = clock
        self._resting: dict[int, float] = {}      # provider index -> time it may be used again
        self._turn = itertools.count()
        self._lock = threading.Lock()
        self.name = providers[0].name
        self.model = getattr(providers[0], "model", "")

    def _order(self) -> list[int]:
        """Providers to try, in order: free ones first (taking turns), resting ones last."""
        count = len(self.providers)
        with self._lock:
            start = next(self._turn) % count if self.spread else 0
            now = self._clock()
            ring = [(start + i) % count for i in range(count)]
            tier = lambda i: getattr(self.providers[i], "tier", 0)
            free = [i for i in ring if self._resting.get(i, 0) <= now]
            free.sort(key=tier)                 # main models first, backups only after them
            resting = sorted((i for i in ring if i not in free), key=lambda i: (self._resting[i], tier(i)))
            return free + resting

    def _rest(self, index: int, seconds: float) -> None:
        with self._lock:
            self._resting[index] = max(self._resting.get(index, 0), self._clock() + seconds)

    def complete(self, request: LLMRequest) -> str:
        last: ProviderError | None = None
        rounds = 0

        while rounds <= self.retries:
            for index in self._order():
                wait = self._resting.get(index, 0) - self._clock()
                if wait > 0:
                    if wait > self.max_wait:
                        continue
                    self._sleep(wait)
                provider = self.providers[index]
                try:
                    return provider.complete(request)
                except ProviderError as exc:
                    last = exc
                    if not exc.transient:
                        if getattr(provider, "tier", 0) > 0:
                            # A broken backup (wrong key, retired model) must not break
                            # anything: rest it for a long time and carry on without it.
                            logger.warning("backup AI %s failed (%s); not using it for 10 minutes",
                                           getattr(provider, "model", "?"), str(exc)[:120])
                            self._rest(index, 600)
                            continue
                        raise
                    rest = min(max(exc.retry_after or DEFAULT_REST, 1.0), 120.0)
                    self._rest(index, rest)
                    logger.info("AI model %s busy (%s); resting it %.0fs and trying another",
                                getattr(provider, "model", "?"), str(exc)[:80], rest)
            rounds += 1

        if last is None or not last.transient:     # e.g. only a broken backup answered
            raise ProviderError("Every AI model is busy. Try again in a minute.", transient=True)
        raise last
