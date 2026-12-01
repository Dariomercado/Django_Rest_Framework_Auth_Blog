# Despliegue a producción

Arquitectura elegida: **Vercel** (frontend) + **Fly.io** (API Django + Celery) + **Neon**
(Postgres) + **Upstash** (Redis) + **Brevo** (email del OTP). La media sigue en **S3 +
CloudFront**. Dominio: subdominios gratuitos (`*.vercel.app` y `*.fly.dev`).

Este documento no contiene valores: los secretos se cargan con `fly secrets` y en el panel de
Vercel, nunca en el repositorio.

## 0. Requisitos en tu máquina

```bash
curl -sL https://fly.io/install.sh | sh   # instala flyctl en ~/.fly/bin
exec $SHELL                              # recarga el PATH
fly auth login                            # abre el navegador
```

## 1. Crear la app de Fly

```bash
fly apps create blog-django-api     # el nombre tiene que estar libre; si no, cambiá app= en fly.toml
```

## 2. Cargar los secretos de la API

```bash
fly secrets set \
  SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(50))')" \
  VALID_API_KEYS="<la misma clave que usa el frontend en BACKEND_API_KEY>" \
  ALLOWED_HOSTS="blog-django-api.fly.dev" \
  CORS_ORIGIN_WHITELIST="https://<proyecto>.vercel.app" \
  CSRF_TRUSTED_ORIGINS="https://<proyecto>.vercel.app" \
  DATABASE_NAME="<neon: database>" \
  DATABASE_USER="<neon: user>" \
  DATABASE_PASSWORD="<neon: password>" \
  DATABASE_HOST="<neon: host>" \
  DATABASE_PORT="5432" \
  REDIS_URL="<upstash: rediss://...>" \
  REDIS_HOST="<upstash: host>" \
  EMAIL_HOST="smtp-relay.brevo.com" \
  EMAIL_PORT="587" \
  EMAIL_HOST_USER="<brevo: login SMTP>" \
  EMAIL_HOST_PASSWORD="<brevo: clave SMTP>" \
  EMAIL_USE_TLS="True" \
  DEFAULT_FROM_EMAIL="<remitente verificado en Brevo>" \
  AWS_ACCESS_KEY_ID="<aws>" \
  AWS_SECRET_ACCESS_KEY="<aws>" \
  AWS_STORAGE_BUCKET_NAME="<bucket>" \
  AWS_S3_REGION_NAME="us-east-1" \
  AWS_CLOUDFRONT_DOMAIN="<cloudfront>" \
  USE_S3="True"
```

Notas:

- `SECRET_KEY` se genera en el momento; no hace falta guardarla en ningún lado más que en Fly.
- `REDIS_URL` de Upstash **tiene que ser `rediss://`** (TLS). Celery lo usa como broker.
- Las variables `AWS_*` son las mismas que ya usa el sitio local, así la media sigue resolviendo
  por CloudFront sin tocar nada.
- `STATIC_USE_S3` queda en `False` por defecto: los estáticos del admin los sirve WhiteNoise.

## 3. Desplegar

```bash
fly deploy
fly logs          # tiene que aparecer "migrate" y después uvicorn
```

El arranque corre `migrate` y `collectstatic` antes de aceptar tráfico. El healthcheck pega en
`/healthz/` cada 30 s.

## 4. Datos iniciales (una sola vez)

```bash
fly ssh console -C "python manage.py createsuperuser"
fly ssh console -C "python scripts/seed_demo_authors.py"
fly ssh console -C "python scripts/seed_demo_posts.py --reset"
```

El orden importa: los autores se crean primero y el seed de posts los usa y crea las categorías si
no existen. **No** corras `--reset` sobre datos que quieras conservar.

## 5. Vercel (frontend)

1. **Add New → Project** e importá `Dariomercado/Django_Rest_Framework_Auth_Blog`.
2. **Root Directory: `frontend`**. Framework: Next.js (lo detecta solo).
3. Variables de entorno (Production y Preview):

| Variable | Valor |
| --- | --- |
| `API_URL` | `https://blog-django-api.fly.dev` |
| `BACKEND_API_KEY` | la misma que `VALID_API_KEYS` |
| `NEXT_PUBLIC_AWS_S3_BUCKET_NAME` | el bucket de media |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | credenciales para firmar las subidas |
| `AWS_S3_REGION` | región del bucket |
| `AWS_S3_BUCKET_NAME` | el bucket (el prefirmador lo prefiere sobre el valor del cliente) |
| `MEDIA_PUBLIC_BASE_URL` | `https://<cloudfront>/media` |

4. Deploy. La primera build tarda unos minutos.

## 6. Verificación

```bash
curl -s https://blog-django-api.fly.dev/healthz/     # {"status": "ok"}
```

En el sitio: home con los 30 posts y autores con nombre completo, login con OTP que llega al
correo, y una subida de foto de perfil (para probar el prefirmador con sesión).

## Problemas que aparecieron en el primer despliegue

Quedan documentados porque cada uno costó un deploy fallido:

- **`CORS_ORIGIN_WHITELIST` y `CSRF_TRUSTED_ORIGINS` son obligatorias.** `settings.py` las lee
  sin default: si faltan, ni siquiera se importa la configuración y el contenedor muere antes de
  escuchar. Ojo: en `django-cors-headers` 4.x el nombre vigente es `CORS_ALLOWED_ORIGINS`, así que
  `CORS_ORIGIN_WHITELIST` sólo se define para satisfacer el import.
- **El healthcheck de Fly tiene que ser TCP, no HTTP.** El chequeo llega con un `Host` interno que
  no está (ni puede estar) en `ALLOWED_HOSTS`, y `CommonMiddleware` llama `get_host()` en cada
  request: Django responde 400 antes de llegar a la vista. `fly.toml` usa `type = "tcp"`, y
  `/healthz/` queda disponible por el dominio público para verificar la base a mano.
- **`KEYS` está bloqueado en Redis gestionado.** La invalidación del listado usaba `cache.keys()`,
  que emite `KEYS`; Upstash lo rechaza por ACL y crear o editar un post devolvía 500. El borrado por
  patrón va con `SCAN` (`core/cache_utils.delete_pattern`).
- **`collectstatic` contra S3 en el arranque tarda más de un minuto**, así que los estáticos del
  admin se sirven con WhiteNoise desde la imagen (`STATIC_USE_S3=False` por defecto).
- **`AWS_ACCESS_KEY_ID` inválido se ve como `InvalidClientTokenId`**, no como 403: significa que esa
  clave no existe en AWS, no que le falten permisos.
- **El contexto de build incluye `frontend/`** si no está en `.dockerignore`: eran 816 MB por
  `node_modules`, que la imagen de la API nunca usa.
