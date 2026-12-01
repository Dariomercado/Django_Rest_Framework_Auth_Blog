#!/usr/bin/env bash
# Arranque de producción: un solo contenedor con la API, el worker y el beat.
#
# Fly cobra por máquina, así que con el plan free conviene una máquina y no
# tres procesos separados. Los pasos previos son deterministas a propósito: si
# las migraciones o los estáticos fallan, el contenedor muere y la plataforma
# reintenta, en lugar de servir una API a medio configurar.
set -euo pipefail

PORT="${PORT:-8000}"
PIDS=()

# Sin supervisión, la señal de parada llega sólo al proceso principal y el
# worker y el beat quedan huérfanos hasta que se destruye la máquina.
stop_all() {
    for pid in "${PIDS[@]}"; do
        kill -TERM "${pid}" 2>/dev/null || true
    done
    wait 2>/dev/null || true
}

trap 'stop_all; exit 0' TERM INT

python manage.py migrate --noinput
python manage.py collectstatic --noinput

if [ "${RUN_CELERY:-1}" = "1" ]; then
    celery -A core worker --loglevel=INFO --concurrency="${CELERY_CONCURRENCY:-1}" &
    PIDS+=("$!")
    celery -A core beat --loglevel=INFO \
        --scheduler django_celery_beat.schedulers:DatabaseScheduler &
    PIDS+=("$!")
fi

uvicorn core.asgi:application \
    --host 0.0.0.0 \
    --port "${PORT}" \
    --workers "${UVICORN_WORKERS:-1}" \
    --proxy-headers \
    --forwarded-allow-ips='*' &
PIDS+=("$!")

# El contenedor vive mientras viva cualquiera de los procesos. Si uno muere
# —uvicorn incluido— apagamos el resto para que la plataforma reinicie la
# máquina entera en lugar de dejar media aplicación corriendo.
set +e
wait -n
status=$?
set -e

stop_all
exit "${status}"
