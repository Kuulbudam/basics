import logging
import os
from contextlib import asynccontextmanager

try:  # reads BASICS_* and DATABASE_URL from a .env file in the project root
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from app.api.v1 import api_router
from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError
from app.core.logging_setup import setup_logging
from app.core.middleware import SecurityMiddleware
from app.services import jobs, register_jobs

logger = logging.getLogger("basics")


def check_production(settings) -> None:
    problems = settings.production_problems()
    if problems:
        for p in problems:
            logger.critical("UNSAFE SETTING: %s", p)
        raise SystemExit("Refusing to start in production with unsafe settings (see the log above).")


def create_app(settings=None) -> FastAPI:
    settings = settings or get_settings()
    state = {"worker": None}

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        check_production(settings)

        import anyio.to_thread

        anyio.to_thread.current_default_thread_limiter().total_tokens = int(os.getenv("BASICS_THREADS", "64"))

        db = get_db()                       # opens the database and applies pending migrations
        register_jobs()
        try:
            from app.services.reset import reset_if_requested

            reset_if_requested(db)
        except Exception:
            logger.exception("could not run the requested full reset")
        try:
            from app.services.first_run import create_first_school

            create_first_school(db)
        except Exception:
            logger.exception("could not create the first school")
        requeued = jobs.requeue_expired(db)
        if requeued:
            logger.warning("%d interrupted job(s) were put back in the queue.", requeued)

        if settings.run_worker and not jobs.is_inline():
            state["worker"] = jobs.Worker(db, threads=settings.worker_threads)
            state["worker"].start()

        if settings.dev_mode:
            logger.warning("DEV MODE is on: sign-in codes are shown on screen. Never use this in production.")
        yield

        if state["worker"] is not None:
            state["worker"].shutdown()
            state["worker"] = None
        db.close()

    app = FastAPI(
        title="Basics",
        description="AI learning diagnosis for schools and independent learners.",
        version="2.0.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.dev_mode else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.dev_mode else None,
    )

    # Order: the last one added runs first. CORS must see a request before our checks.
    app.add_middleware(SecurityMiddleware, settings=settings)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[o for o in settings.cors_origins if o != "*"] or ["*"],
            allow_credentials="*" not in settings.cors_origins,
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["Content-Type", "X-Requested-With", "Authorization"],
            max_age=600,
        )

    if settings.trusted_hosts:
        from starlette.middleware.trustedhost import TrustedHostMiddleware

        app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.trusted_hosts))

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        headers = {}
        retry = getattr(exc, "retry_after", None)
        if retry:
            headers["Retry-After"] = str(retry)
        return JSONResponse(status_code=exc.status, content={"detail": exc.detail}, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        problems = []
        for e in exc.errors()[:10]:
            where = e.get("loc", [])[-1] if e.get("loc") else ""
            problems.append(f"{where}: {e.get('msg', 'invalid')}" if where else e.get("msg", "invalid"))
        return JSONResponse(status_code=422, content={"detail": ". ".join(str(p) for p in problems) or "Invalid request."})

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Something went wrong on our side. Please try again."},
        )

    # The product API
    app.include_router(api_router)

    # Raw developer routes (no sign-in). Only in dev mode, never in production.
    if settings.dev_mode and not settings.production:
        from app.api.analysis import router as analysis_router
        from app.api.engine import router as engine_router
        from app.api.script_analysis import router as script_analysis_router
        from app.api.transcription import router as transcription_router

        app.include_router(engine_router)
        app.include_router(analysis_router)
        app.include_router(transcription_router)
        app.include_router(script_analysis_router)

    @app.get("/health", include_in_schema=False)
    def health_check():
        """Liveness: the process answers. Cheap; no database."""
        return {"status": "ok"}

    @app.get("/ready", include_in_schema=False)
    def ready():
        """Readiness: the database answers."""
        ok = get_db().ping()
        return JSONResponse(status_code=200 if ok else 503,
                            content={"status": "ok" if ok else "database unavailable"})

    @app.get("/robots.txt", include_in_schema=False)
    def robots():
        from fastapi.responses import PlainTextResponse

        return PlainTextResponse("User-agent: *\nDisallow: /api/\n")

    # Serve the front end from the same address (no CORS, cookies stay first-party).
    frontend = settings.frontend_path()

    if settings.serve_frontend and (frontend / "index.html").exists():
        from fastapi.staticfiles import StaticFiles

        class FreshStaticFiles(StaticFiles):
            """The app's files change on every deploy. "no-cache" makes the browser
            check each file with the server (a quick 304 when unchanged), so it
            never mixes an old index.html with new scripts after a deploy."""

            async def get_response(self, path, scope):
                response = await super().get_response(path, scope)
                response.headers["Cache-Control"] = "no-cache"
                return response

        app.mount("/app", FreshStaticFiles(directory=str(frontend), html=True), name="frontend")

        @app.get("/", include_in_schema=False)
        def root():
            return RedirectResponse("/app/")
    else:
        @app.get("/", include_in_schema=False)
        def root():
            return {"service": "basics", "status": "ok"}

    return app


setup_logging(get_settings().log_json)
app = create_app()
