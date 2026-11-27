#!/usr/bin/env bash
# Реліз Docker-образа crosseedarr у Docker Hub.
#
#   ./scripts/release-docker.sh 0.1.2
#
# Кроки: зібрати мультиархітектурний образ (linux/amd64 + linux/arm64),
# прогнати smoke-тест і запушити в Docker Hub.
#
# Передумова: `docker login` (Hub-токен з правом write), створений builder
# `crosseedarr-builder` (див. нижче) та залогінений власник репозиторію.

set -euo pipefail

VERSION="${1:-}"
HUB_USER="${DOCKERHUB_USER:-andrey4korop}"
IMAGE_NAME="${DOCKERHUB_IMAGE:-crosseedarr}"
BUILDER="${BUILDX_BUILDER:-crosseedarr-builder}"
PLATFORMS="${PLATFORMS:-linux/amd64,linux/arm64}"
REPO="${HUB_USER}/${IMAGE_NAME}"

cd "$(dirname "$0")/.."

if [ -z "$VERSION" ]; then
    echo "usage: $0 <version>   (напр. 0.1.2)" >&2
    exit 2
fi

echo "==> Реліз ${IMAGE_NAME} ${VERSION} → ${REPO}"

# 1. Версія в коді має збігатися з тегом
CODE_VERSION="$(.venv/bin/python -c 'import crosseedarr; print(crosseedarr.__version__)' 2>/dev/null \
    || python3 -c 'import crosseedarr; print(crosseedarr.__version__)')"
if [ "$CODE_VERSION" != "$VERSION" ]; then
    echo "!! Версія в crosseedarr/__init__.py ($CODE_VERSION) != тег ($VERSION)" >&2
    exit 1
fi

# 2. Тести
echo "==> Тести"
(.venv/bin/python -m unittest discover -s tests || python3 -m unittest discover -s tests)

# 3. Збірка
if ! docker buildx inspect "$BUILDER" >/dev/null 2>&1; then
    echo "==> Створюю builder $BUILDER"
    docker buildx create --name "$BUILDER" --driver docker-container --use \
        --platform "$PLATFORMS"
fi
docker buildx use "$BUILDER"
docker buildx inspect --bootstrap >/dev/null

echo "==> Збірка $REPO:$VERSION ($PLATFORMS)"
docker buildx build \
    --platform "$PLATFORMS" \
    --build-arg "VERSION=${VERSION}" \
    --label "org.opencontainers.image.version=${VERSION}" \
    --tag "${REPO}:${VERSION}" \
    --tag "${REPO}:latest" \
    --push \
    .

echo "==> Завантажено: ${REPO}:${VERSION}, ${REPO}:latest"

# 4. Локальні теги без namespace (зручно для docker run) + smoke-тест
echo "==> Smoke-тест"
docker pull --platform linux/amd64 "${REPO}:${VERSION}" >/dev/null
docker tag "${REPO}:${VERSION}" "crosseedarr:${VERSION}"
docker tag "${REPO}:${VERSION}" "crosseedarr:latest"
docker run -d --name crosseedarr-smoke -p 18086:8085 \
    "${REPO}:${VERSION}" >/dev/null
trap 'docker rm -f crosseedarr-smoke >/dev/null 2>&1 || true' EXIT
sleep 6
curl -fsS http://127.0.0.1:18086/api/summary >/dev/null
curl -fsS http://127.0.0.1:18086/static/vendor/bootstrap/bootstrap.min.css >/dev/null
echo "    UI, /api/summary і локальний Bootstrap відповідають — OK"
docker rm -f crosseedarr-smoke >/dev/null
trap - EXIT

echo "==> Готово"
