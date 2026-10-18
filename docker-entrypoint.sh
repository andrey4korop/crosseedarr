#!/bin/sh
set -e

# Якщо конфіга ще немає — створюємо його з прикладу, щоб веб-UI міг стартувати
# й дозволити налаштування через інтерфейс.
if [ ! -f /data/config.yaml ] && [ -f /app/config.example.yaml ]; then
    echo "crosseedarr: /data/config.yaml відсутній — створюю з config.example.yaml"
    cp /app/config.example.yaml /data/config.yaml
fi

exec python -m crosseedarr "$@"
