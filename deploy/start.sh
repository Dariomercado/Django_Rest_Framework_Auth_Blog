#!/usr/bin/env bash
# Arranque de producción: un solo contenedor con la API, el worker y el beat.
#
# Fly cobra por máquina, así que con el plan free conviene una máquina y no
# tres procesos separados. Los pasos previos son deterministas a propósito: si
# las migraciones o los estáticos fallan, el contenedor muere y la plataforma
# reintenta, en lugar de servir una API a medio configurar.
set -euo pipefail

PORT="${PORT:-8000}"
BOOTSTRAP_PID=""
PIDS=()

# Apagado ordenado con escalada: primero TERM a todo lo que esté corriendo
# —incluido `migrate` o `collectstatic` si la señal llega durante el arranque—,
# y si algo lo ignora, KILL a los 10 s en lugar de colgar la parada.
shutdown() {
    local reason="${1:-TERM}"

    if [ -n "${BOOTSTRAP_PID}" ]; then
        kill -TERM "${BOOTSTRAP_PID}" 2>/dev/null || true
    fi

    for pid in "${PIDS[@]}"; do
        kill -TERM "${pid}" 2>/dev/null || true
    done

    (
        sleep 10
        [ -n "${BOOTSTRAP_PID}" ] && kill -KILL "${BOOTSTRAP_PID}" 2>/dev/null
        for pid in "${PIDS[@]}"; do
            kill -KILL "${pid}" 2>/dev/null || true
        done
    ) &

    # 128+15 / 128+2: la plataforma tiene que ver una parada por señal, no un
    # éxito limpio con procesos todavía vivos.
    if [ "${reason}" = "INT" ]; then
        exit 130
    fi
    exit 143
}

trap 'shutdown TERM' TERM
trap 'shutdown INT' INT

# El bootstrap corre en segundo plano para que la señal también lo alcance.
python manage.py migrate --noinput &
BOOTSTRAP_PID=$!
wait "${BOOTSTRAP_PID}"

python manage.py collectstatic --noinput &
BOOTSTRAP_PID=$!
wait "${BOOTSTRAP_PID}"

# El link del correo de activacion sale del dominio de `django.contrib.sites`,
# que arranca en `example.com`. Se aplica en cada arranque para que la fila
# siga a SITE_DOMAIN y no a un dato cargado a mano en cada base.
python manage.py sync_site &
BOOTSTRAP_PID=$!
wait "${BOOTSTRAP_PID}"
BOOTSTRAP_PID=""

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

if [ "${status}" -ne 0 ]; then
    echo "arranque: un proceso terminó con estado ${status}, apagando el resto" >&2
fi

shutdown TERM
