FROM python:3.12-slim-bookworm

ARG VERSION=0.1.0

LABEL org.opencontainers.image.title="crosseedarr" \
      org.opencontainers.image.description="Крос-сід торрентів між приватними трекерами: Prowlarr + qBittorrent" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.source="https://github.com/andrey4korop/crosseedarr" \
      org.opencontainers.image.documentation="https://github.com/andrey4korop/crosseedarr#readme"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY crosseedarr ./crosseedarr
COPY config.example.yaml README.md ./
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh

RUN useradd --uid 1000 --create-home --shell /usr/sbin/nologin app \
    && mkdir -p /data \
    && chmod +x /usr/local/bin/docker-entrypoint.sh \
    && chown -R app:app /app /data

USER app

WORKDIR /data
VOLUME ["/data"]

EXPOSE 8085

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8085/api/summary', timeout=4).status==200 else 1)"

ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["web", "--config", "/data/config.yaml"]
