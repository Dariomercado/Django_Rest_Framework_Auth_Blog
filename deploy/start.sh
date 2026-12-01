#!/usr/bin/env bash
# Arranque de producción: un solo contenedor con la API, el worker y el beat.
#
# Fly cobra por máquina, así que con el plan free conviene una máquina y no
# tres procesos separados. Los pasos previos al `uvicorn` son deterministas a
# propósito: si las migraciones o los estáticos fallan, el contenedor muere y
# Fly reintenta, en lugar de servir una API a medio configurar.
set -euo pipefail

PORT="${PORT:-8000}"

python manage.py migrate --noinput
python manage.py collectstatic --noinput

if [ "${RUN_CELERY:-1}" = "1" ]; then
    celery -A core worker --loglevel=INFO --concurrency="${CELERY_CONCURRENCY:-1}" &
    celery -A core beat --loglevel=INFO \
        --scheduler django_celery_beat.schedulers:DatabaseScheduler &
fi

# `exec` deja a uvicorn como PID 1: la señal de parada de Fly llega directo y
# el contenedor termina cuando termina el servidor web.
exec uvicorn core.asgi:application \
    --host 0.0.0.0 \
    --port "${PORT}" \
    --workers "${UVICORN_WORKERS:-1}" \
    --proxy-headers \
    --forwarded-allow-ips='*'
