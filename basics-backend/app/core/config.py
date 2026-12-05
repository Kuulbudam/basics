"""Application settings (everything comes from environment variables / .env).

BASICS_ENV=production turns on strict start-up checks (see production_problems):
the server refuses to start with settings that are unsafe on the internet."""

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _list(name: str, default: str) -> tuple[str, ...]:
    return tuple(x.strip() for x in os.getenv(name, default).split(",") if x.strip())


@dataclass(frozen=True)
class AppSettings:
    # development | production
    env: str = "development"

    # Database: sqlite:///./basics.db  or  postgresql://user:pass@host:5432/basics
    database_url: str = "sqlite:///./basics.db"
    db_pool_min: int = 1
    db_pool_max: int = 10
    db_statement_timeout_ms: int = 15000

    # Dev mode: shows the login code in the API response and in the server log,
    # exposes the raw /engine, /analysis and /transcription routes and /docs.
    dev_mode: bool = False

    # Public address of the app, used in emailed links (password reset).
    public_url: str = "http://127.0.0.1:8000"

    session_hours: int = 24 * 7
    session_idle_hours: int = 72          # signed out after this long without any request
    code_ttl_minutes: int = 10
    email_code_required: bool = True
    trusted_device_days: int = 30         # skip the emailed code on a device that passed it
    allow_signup: bool = True             # rogue learners can create accounts
    password_min_length: int = 8
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    reset_ttl_minutes: int = 30

    # Cookies. secure must be on whenever the site is served over HTTPS.
    cookie_secure: bool = False
    cookie_samesite: str = "lax"          # lax | strict | none (none only for a cross-site front end)
    cookie_domain: str = ""

    # Email (optional in development). Without SMTP the login code is printed in the
    # server log in development, and sign-in is refused in production.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "Basics <no-reply@basics.local>"
    smtp_starttls: bool = True
    smtp_ssl: bool = False
    brevo_api_key: str = ""               # send through Brevo's HTTPS API instead of SMTP
    youtube_api_key: str = ""             # YouTube Data API v3 key: suggested videos per note module
    paystack_secret_key: str = ""         # Paystack secret key (sk_test_... while testing)

    # Files: local (a folder on a disk that survives restarts) or database.
    storage: str = "local"
    upload_dir: str = "./uploads"
    max_upload_mb: int = 10
    upload_retention_days: int = 365      # uploaded script photos are deleted after this
    max_image_side: int = 2200            # photos are resized and re-encoded (also strips GPS/EXIF)

    # Background work (diagnosis, Basics generation)
    worker_threads: int = 2
    run_worker: bool = True               # run the job worker inside the web process

    # Abuse protection
    rate_limit_enabled: bool = True
    global_rate_per_minute: int = 600     # per IP, per process, all requests
    ai_daily_limit_school: int = 3000     # AI actions per school per day
    ai_daily_limit_rogue: int = 150       # AI actions per independent learner per day
    ai_max_concurrency: int = 8           # AI calls running at once in one process
    max_json_kb: int = 1024               # largest JSON request body

    # Web
    cors_origins: tuple[str, ...] = ()
    trusted_hosts: tuple[str, ...] = ()
    serve_frontend: bool = True
    frontend_dir: str = ""                # empty -> ../basics-app next to the backend
    log_json: bool = False

    @property
    def production(self) -> bool:
        return self.env == "production"

    def frontend_path(self) -> Path:
        if self.frontend_dir:
            return Path(self.frontend_dir).expanduser().resolve()
        return (BACKEND_ROOT.parent / "basics-app").resolve()

    def production_problems(self) -> list[str]:
        """Settings that are unsafe on the internet. Empty list means OK."""
        if not self.production:
            return []

        problems = []
        if self.dev_mode:
            problems.append("BASICS_DEV_MODE must be 0 in production.")
        if not self.database_url.startswith(("postgres://", "postgresql://")):
            problems.append("Use PostgreSQL (DATABASE_URL=postgresql://...) in production.")
        if not self.cookie_secure:
            problems.append("BASICS_COOKIE_SECURE must be 1 in production (the site must use HTTPS).")
        if not self.public_url.startswith("https://"):
            problems.append("BASICS_PUBLIC_URL must be your https:// address.")
        if "*" in self.cors_origins:
            problems.append("BASICS_CORS_ORIGINS cannot be * in production.")
        if not self.smtp_host and not self.brevo_api_key:
            problems.append("Set BASICS_BREVO_API_KEY (or BASICS_SMTP_HOST, user and password): "
                            "sign-in codes and password resets are emailed.")
        if self.cookie_samesite == "none" and not self.cors_origins:
            problems.append("BASICS_COOKIE_SAMESITE=none needs BASICS_CORS_ORIGINS set to the front end's address.")
        return problems

    @classmethod
    def from_env(cls) -> "AppSettings":
        env = os.getenv("BASICS_ENV", "development").strip().lower()
        production = env == "production"
        dev_mode = _bool("BASICS_DEV_MODE", False)
        samesite = os.getenv("BASICS_COOKIE_SAMESITE", "lax").strip().lower()
        if samesite not in ("lax", "strict", "none"):
            samesite = "lax"

        return cls(
            env=env,
            database_url=os.getenv("DATABASE_URL", "sqlite:///./basics.db"),
            db_pool_min=max(1, _int("BASICS_DB_POOL_MIN", 1)),
            db_pool_max=max(2, _int("BASICS_DB_POOL_MAX", 10)),
            db_statement_timeout_ms=_int("BASICS_DB_STATEMENT_TIMEOUT_MS", 15000),
            dev_mode=dev_mode,
            public_url=os.getenv("BASICS_PUBLIC_URL", "http://127.0.0.1:8000").rstrip("/"),
            session_hours=_int("BASICS_SESSION_HOURS", 24 * 7),
            session_idle_hours=_int("BASICS_SESSION_IDLE_HOURS", 72),
            code_ttl_minutes=_int("BASICS_CODE_TTL_MINUTES", 10),
            email_code_required=_bool("BASICS_EMAIL_CODE_REQUIRED", True),
            trusted_device_days=_int("BASICS_TRUSTED_DEVICE_DAYS", 30),
            allow_signup=_bool("BASICS_ALLOW_SIGNUP", True),
            password_min_length=max(8, _int("BASICS_PASSWORD_MIN_LENGTH", 8)),
            max_failed_logins=_int("BASICS_MAX_FAILED_LOGINS", 5),
            lockout_minutes=_int("BASICS_LOCKOUT_MINUTES", 15),
            reset_ttl_minutes=_int("BASICS_RESET_TTL_MINUTES", 30),
            cookie_secure=_bool("BASICS_COOKIE_SECURE", production),
            cookie_samesite=samesite,
            cookie_domain=os.getenv("BASICS_COOKIE_DOMAIN", ""),
            smtp_host=os.getenv("BASICS_SMTP_HOST", ""),
            smtp_port=_int("BASICS_SMTP_PORT", 587),
            smtp_user=os.getenv("BASICS_SMTP_USER", ""),
            smtp_password=os.getenv("BASICS_SMTP_PASSWORD", ""),
            smtp_from=os.getenv("BASICS_SMTP_FROM", "Basics <no-reply@basics.local>"),
            smtp_starttls=_bool("BASICS_SMTP_STARTTLS", True),
            smtp_ssl=_bool("BASICS_SMTP_SSL", False),
            brevo_api_key=os.getenv("BASICS_BREVO_API_KEY", ""),
            youtube_api_key=os.getenv("BASICS_YOUTUBE_API_KEY", "").strip(),
            paystack_secret_key=os.getenv("BASICS_PAYSTACK_SECRET_KEY", "").strip(),
            storage=os.getenv("BASICS_STORAGE", "local").strip().lower(),
            upload_dir=os.getenv("BASICS_UPLOAD_DIR", "./uploads"),
            max_upload_mb=max(1, _int("BASICS_MAX_UPLOAD_MB", 10)),
            upload_retention_days=_int("BASICS_UPLOAD_RETENTION_DAYS", 365),
            max_image_side=_int("BASICS_MAX_IMAGE_SIDE", 2200),
            worker_threads=max(1, _int("BASICS_WORKER_THREADS", 2)),
            run_worker=_bool("BASICS_RUN_WORKER", True),
            rate_limit_enabled=_bool("BASICS_RATE_LIMIT", True),
            global_rate_per_minute=_int("BASICS_GLOBAL_RATE_PER_MINUTE", 600),
            ai_daily_limit_school=_int("BASICS_AI_DAILY_LIMIT_SCHOOL", 3000),
            ai_daily_limit_rogue=_int("BASICS_AI_DAILY_LIMIT_ROGUE", 150),
            ai_max_concurrency=max(1, _int("BASICS_AI_MAX_CONCURRENCY", 8)),
            max_json_kb=_int("BASICS_MAX_JSON_KB", 1024),
            cors_origins=_list("BASICS_CORS_ORIGINS", ""),
            trusted_hosts=_list("BASICS_TRUSTED_HOSTS", ""),
            serve_frontend=_bool("BASICS_SERVE_FRONTEND", True),
            frontend_dir=os.getenv("BASICS_FRONTEND_DIR", ""),
            log_json=_bool("BASICS_LOG_JSON", production),
        )


_settings: AppSettings | None = None


def get_settings() -> AppSettings:
    global _settings
    if _settings is None:
        _settings = AppSettings.from_env()
    return _settings


def set_settings(settings: AppSettings | None) -> None:
    """Replace (or clear, with None) the cached settings. Used by tests."""
    global _settings
    _settings = settings
