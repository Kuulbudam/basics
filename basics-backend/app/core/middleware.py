"""One ASGI middleware that every request passes through:

  * a request id (X-Request-ID) for tracing problems in the logs;
  * a per-IP flood guard;
  * a request-size limit (JSON bodies small, uploads bounded);
  * CSRF protection: state-changing /api requests must carry the
    X-Requested-With: basics header, which a hostile site cannot add without
    our CORS permission, and must not come from a foreign Origin;
  * security headers on every response, and no caching of API answers."""

import json
import logging
import time
import uuid
from urllib.parse import urlsplit

from app.core.config import AppSettings
from app.core.ratelimit import GlobalLimiter

logger = logging.getLogger("basics.http")

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
UPLOAD_PATHS = ("/api/submissions/upload", "/api/notes/extract")
# Called by payment providers, not browsers: they prove themselves with a signature instead.
WEBHOOK_PATHS = ("/api/school/paystack/webhook",)


def _csp() -> str:
    return "; ".join([
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
        "font-src 'self' https://fonts.gstatic.com",
        "img-src 'self' data: blob: https://i.ytimg.com",
        "frame-src https://www.youtube-nocookie.com",
        "connect-src 'self'",
        "frame-ancestors 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "object-src 'none'",
    ])


class TooLarge(Exception):
    pass


class SecurityMiddleware:
    def __init__(self, app, settings: AppSettings):
        self.app = app
        self.settings = settings
        self.limiter = GlobalLimiter(settings.global_rate_per_minute) if settings.rate_limit_enabled else None
        self.allowed_origins = {o.rstrip("/") for o in settings.cors_origins if o != "*"}
        public = urlsplit(settings.public_url)
        if public.scheme and public.netloc:
            self.allowed_origins.add(f"{public.scheme}://{public.netloc}")
        self.csp = _csp()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        started = time.perf_counter()
        method = scope["method"]
        path = scope["path"]
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        request_id = headers.get("x-request-id", "")[:64] or uuid.uuid4().hex[:16]
        client = (scope.get("client") or ("unknown", 0))[0]
        status_holder = {"status": 500}

        async def reply(status: int, detail: str, extra: list | None = None):
            body = json.dumps({"detail": detail}).encode()
            await send_wrapper({
                "type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
                + (extra or []),
            })
            await send_wrapper({"type": "http.response.body", "body": body})

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
                out = list(message.get("headers", []))
                names = {k.lower() for k, _ in out}

                def add(name: str, value: str):
                    if name.encode() not in names:
                        out.append((name.encode(), value.encode()))

                add("x-request-id", request_id)
                add("x-content-type-options", "nosniff")
                add("referrer-policy", "no-referrer")
                add("x-frame-options", "DENY")
                add("permissions-policy", "camera=(), microphone=(), geolocation=(), payment=()")
                add("cross-origin-opener-policy", "same-origin")
                add("cross-origin-resource-policy", "same-origin")
                if self.settings.cookie_secure:
                    add("strict-transport-security", "max-age=31536000; includeSubDomains")
                if path.startswith("/api/") or path in ("/health", "/ready"):
                    add("cache-control", "no-store")
                else:
                    add("content-security-policy", self.csp)
                    # Re-check the app's own files on every load (a cheap 304 when
                    # unchanged), so a deploy reaches browsers at once instead of
                    # an old stylesheet or script lingering until a hard refresh.
                    if path.endswith((".html", "/", ".css", ".js")):
                        add("cache-control", "no-cache")
                message = {**message, "headers": out}
            await send(message)

        # ---- flood guard
        if self.limiter is not None and not path.startswith(("/health", "/ready")):
            if not self.limiter.allow(client):
                await reply(429, "Too many requests. Slow down a little.", [(b"retry-after", b"10")])
                return

        # ---- CSRF
        if method in UNSAFE and path.startswith("/api/") and path not in WEBHOOK_PATHS:
            origin = headers.get("origin")
            if origin and origin.rstrip("/") not in self.allowed_origins and not self._same_origin(origin, headers):
                await reply(403, "This request came from another website and was blocked.")
                return
            if headers.get("x-requested-with", "").lower() != "basics" and "authorization" not in headers:
                await reply(403, "Missing request header. Reload the page and try again.")
                return

        # ---- size limit
        limit = (self.settings.max_upload_mb * 31 + 1) * 1024 * 1024 if path.startswith(UPLOAD_PATHS) \
            else self.settings.max_json_kb * 1024
        declared = headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > limit:
            await reply(413, "That request is too large.")
            return

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise TooLarge()
            return message

        try:
            await self.app(scope, limited_receive, send_wrapper)
        except TooLarge:
            await reply(413, "That request is too large.")
        finally:
            elapsed = (time.perf_counter() - started) * 1000
            if not path.startswith(("/health", "/ready")):
                logger.info(
                    "%s %s %s %.0fms", method, path, status_holder["status"], elapsed,
                    extra={"request_id": request_id, "client": client, "status": status_holder["status"],
                           "ms": round(elapsed)},
                )

    @staticmethod
    def _same_origin(origin: str, headers: dict) -> bool:
        host = headers.get("x-forwarded-host") or headers.get("host") or ""
        parts = urlsplit(origin)
        return bool(host) and parts.netloc == host
