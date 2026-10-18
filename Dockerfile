FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    PIP_NO_CACHE_DIR=1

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

ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["web", "--config", "/data/config.yaml"]
