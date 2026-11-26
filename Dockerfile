# Basics: API + front end in one image. Build from the repository root:
#   docker build -t basics .
# Multi-arch (Oracle's free servers are ARM): the CI builds linux/amd64 and linux/arm64.

FROM python:3.12-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY basics-backend/requirements.txt .
RUN python -m venv /venv && /venv/bin/pip install -r requirements.txt

FROM python:3.12-slim
LABEL org.opencontainers.image.title="basics" \
      org.opencontainers.image.description="Basics: AI learning diagnosis for schools"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/venv/bin:$PATH" \
    BASICS_FRONTEND_DIR=/srv/basics-app \
    BASICS_UPLOAD_DIR=/data/uploads

# A user with no login shell and no home: the app never runs as root.
RUN groupadd --system --gid 10001 basics \
 && useradd --system --uid 10001 --gid basics --no-create-home --shell /usr/sbin/nologin basics \
 && mkdir -p /data/uploads && chown -R basics:basics /data

COPY --from=build /venv /venv
WORKDIR /srv/basics-backend
COPY --chown=root:root basics-backend/app ./app
COPY --chown=root:root basics-app /srv/basics-app

USER basics
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:' + __import__('os').environ.get('PORT', '8000') + '/health', timeout=4).status == 200 else 1)"

# PORT is set by hosts such as Render; 8000 otherwise.
# Workers: BASICS_WEB_WORKERS processes (default 2). Proxy headers are trusted only
# from FORWARDED_ALLOW_IPS (set to the reverse proxy's address in docker-compose).
CMD ["sh", "-c", "python -m app.cli migrate && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${BASICS_WEB_WORKERS:-2} --proxy-headers --forwarded-allow-ips ${FORWARDED_ALLOW_IPS:-127.0.0.1} --timeout-keep-alive 15 --limit-concurrency ${BASICS_MAX_CONNECTIONS:-400} --no-server-header"]
