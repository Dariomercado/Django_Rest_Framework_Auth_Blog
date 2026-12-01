#!/usr/bin/env bash
# Levanta el frontend en modo desarrollo contra el backend local.
#
# El proyecto Next.js lee la URL y la API key del backend desde el entorno
# del proceso. Se usan defaults locales para no depender de un archivo .env:
# se pueden pisar exportando las variables antes de correr el script.
#
#   API_URL=http://localhost:8003 BACKEND_API_KEY=otra-clave ./dev.sh
set -euo pipefail

export API_URL="${API_URL:-http://localhost:8003}"
export BACKEND_API_KEY="${BACKEND_API_KEY:-dev-api-key-local}"

exec npm run dev
