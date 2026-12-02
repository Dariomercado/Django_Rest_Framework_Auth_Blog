# Poner el blog en producción (portfolio)

Repo: `~/projects/blog-django`. Backend Django 4.2 en la raíz, frontend Next 15 en `frontend/`.
Local: `docker compose up -d`. Media en S3 + CloudFront (no cambia).

## Specs

- **S1** — El sitio tiene que quedar público en producción: "antes de subirlo vamos a ponerlo en produccion asi en el portfolio ademas de poder ver el codigo pueden ver el sitio".
- **S2** — Arquitectura elegida: frontend Next en Vercel (Hobby), backend Django + Celery en una máquina Fly.io, Postgres en Neon (free), Redis en Upstash (free). Costo objetivo: $0/mes.
- **S3** — Dominio: "Subdominio gratuito del proveedor" — `*.vercel.app` para el frontend y `*.fly.dev` para la API. Sin dominio propio ni TLS propio.
- **S4** — Email: "estoy entre resend o brevo, da igual si ambos son gratis cualquiera de los dos esta bien, en otro proyecto que habiamos hecho que era "curso-de-bordados" ahi habiamos configurado brevo" → SMTP de Brevo; el OTP tiene que llegar a una casilla real (hoy `EMAIL_BACKEND` es console).
- **S5** — Antes de exponer el sitio hay que cerrar la deuda de seguridad y de contenido: los endpoints de subida no exigen autenticación (`R1-001`) y los autores de los 30 posts demo son usuarios del curso (`test123`, `test_editor`, `BoingaBoinga`, `pizzaEyurvay`, `dadi`), con el *username* a la vista en las cards.
- **S6** — "dejar el proyecto bien": copys del template que delatan que es de prueba (hero "Data to enrich your business") y el redirect de `profile/security`.

## Fuera de alcance

- Dominio propio y certificados propios.
- Mover la media fuera de S3 + CloudFront.
- Rehacer la autenticación: sigue passwordless con TOTP por email.

## Evidencia (exploración)

- `core/settings.py:30` — `DEBUG = True` hardcodeado. `ALLOWED_HOSTS`, `CORS_ORIGIN_WHITELIST` y `CSRF_TRUSTED_ORIGINS` ya se leen de env con `env.list`.
- `core/settings.py:286` — `EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"`: en producción el OTP nunca llega al usuario.
- `whitenoise==6.8.2` ya está en `requirements.txt`, pero sin S3 `STATICFILES_STORAGE` cae en `StaticFilesStorage` y no hay `collectstatic` servido.
- `dockerfile` termina en `CMD python manage.py runserver 0.0.0.0:8000`; no hay gunicorn en requirements (sí `uvicorn` y `channels`, o sea ASGI).
- `apps/user_profile/views.py:100` `UploadProfilePictureView` y `:127` `UploadBannerPictureView` son los endpoints de `R1-001`.
- El frontend llama a la API con `process.env.API_URL` desde las rutas Next (`frontend/src/pages/api/**`), que hacen de proxy server-side.
- `docker-compose.yaml` levanta `blog_w_authentication_backend`, `blog_w_authentication_django_redis`, `blog_w_authentication_django_db`, `frontend`, `celery_worker` y `celery_beat`.

## Tasks

| ID | Tarea | Specs | Ruta |
| --- | --- | --- | --- |
| T1 | Exigir autenticación en los endpoints de subida de perfil | S5 | **hecho · `4d47355`** |
| T2 | Autores creíbles y nombre completo en las cards | S5 | **hecho · `ad55bb5`** |
| T3 | Copys del hero y redirect de `profile/security` | S6 | **hecho · `4ee0a70`** |
| T4 | Settings de producción conmutables por entorno | S1 | **hecho · `af52eea`** |
| T5 | Arranque de producción: ASGI, migrate, celery, healthz, `fly.toml` | S1, S2 | **hecho · `6b525b6`** |
| T6 | Build de producción del frontend contra la API pública | S1, S2 | **hecho · `1a66871`** |
| T7 | Cuentas y secretos: Neon, Upstash, Brevo, Fly y Vercel | S2, S3, S4 | **hecho** |
| T8 | Migraciones, datos y superusuario en producción | S1 | **datos hechos** |
| T9 | Verificación end-to-end en el dominio público | S1-S6 | **en curso** |

## Log

- **L1** — Pedido del usuario (verbatim): "continuamos, dime en que nos quedamos y que queda por hacer para dejar el proyecto bien y ya poder subirlo al portfolio. antes de subirlo vamos a ponerlo en produccion asi en el portfolio ademas de poder ver el codigo pueden ver el sitio"
- **L2** — Decisiones del usuario: hosting → Vercel + Fly.io + Neon + Upstash con costo objetivo $0/mes; dominio → "Subdominio gratuito del proveedor"; email → Brevo (ya configurado antes en `curso-de-bordados`).
- **L3** — Deuda heredada de `blog-demo-ready`: la revisión nativa del slice `dcf3b83..HEAD` quedó sin veredicto porque el revisor de la lente `risk` devolvía JSON truncado.
- **L4** — T1 cerrado (2026-12-01, commit `4d47355`). La etiqueta `R1-001` se había perdido con el artefacto de revisión, así que la exposición se re-derivó con evidencia:
  - Los dos endpoints de perfil **sí** exigían `HasValidAPIKey` + `IsAuthenticated` (401 anónimo verificado). Lo que estaba abierto era otra cosa: `frontend/src/pages/api/aws/getSignedURL.ts` firmaba un `PUT` **sin sesión**, o sea cualquiera podía escribir objetos arbitrarios en el bucket; y el backend aceptaba cualquier `key` del cliente, así que un usuario podía publicar en su perfil o en su miniatura cualquier objeto del bucket, incluido `qrcode/*` (el QR del secreto TOTP).
  - Fix: el prefirmador exige la cookie `access`, resuelve el username contra el backend y solo firma claves dentro de `media/users/pictures/<username>/`, `media/users/banners/<username>/` y `media/blog/posts/<username>/`. El backend aplica la misma regla en `apps/media/keys.py` (nuevo) para perfil, banner, creación y edición de posts, y rechaza metadatos de más de 256 caracteres antes de tocar la base.
  - Evidencia: 7 tests nuevos (`apps/user_profile/tests.py`, `apps/blog/tests.py`), RED observado antes del fix (200/201 donde corresponde 400). Suite completa: 52 tests, **12 fallos idénticos a `HEAD`** (10 errores por tests que crean `Post` sin `user` y 2 por `USE_S3=True` en el contenedor) → sin regresiones, deuda previa.
  - Revisión nativa: linaje `review-906ed55abb41e04d`, **aprobada**, autoridad consumida. 8 hallazgos informativos (no bloqueantes): guard de username con `/` o `..` (R1-001), falta test del path de edición de post (R3-003), `UserProfile.objects.get` sin manejo de ausencia (R3-004, previo) y el round-trip extra al backend por subida (R3-005, por diseño).

## Deuda detectada para los próximos slices

- **`frontend/src/redux/store.ts:13` no pasa `tsc --noEmit`** (Reducer con estado `State | undefined`). Va a romper `next build`, así que entra en T6.
- Autores demo: hay que renombrar los 6 usuarios del curso y mostrar nombre completo en las cards (T2).
- El prefirmador acepta `bucket` del cliente cuando `AWS_S3_BUCKET_NAME` no está definido (R1-003, previo): en producción la variable va siempre definida.

- **L5** — T2 y T3 cerrados (2026-12-01).
  - **T2** (`ad55bb5`): `scripts/seed_demo_authors.py` crea cuatro autores con nombre y apellido y reparte los posts en round-robin; las cinco variantes de card y el perfil público muestran el nombre completo con caída al username (`frontend/src/utils/authorName.ts`), y los enlaces de perfil siguen usando el username.
  - **Hallazgo bloquante del ensayo**: en una base recién migrada el seed fallaba con "categorías que no existen", porque las diez categorías llegaban del import legacy. `load_categories()` ahora las crea desde el slug. **Orden de siembra en producción: `migrate` → `seed_demo_authors` → `seed_demo_posts`.**
  - **Verificación** (base local recién migrada): 30 posts, 10 categorías, autores 8/8/7/7 con nombre completo, cero usernames del curso, 30 miniaturas subidas, 89 encabezados, 4 destacados. `makemigrations --check` → sin cambios.
  - **T3** (`4ee0a70`): hero reescrito ("A blog about building software" + bajada real, fuera el lorem) y `/profile/security` anónimo → **307 a `/login`** (antes `/`), verificado por HTTP.
  - **Límite de la verificación**: las cards se renderizan en el cliente, así que `curl` no puede confirmar el nombre en pantalla; queda `tsc` limpio y la mirada del humano en `localhost:3000`.
  - **Revisión nativa**: linaje `review-6b3ad7068d1da775`, **aprobada**, autoridad consumida. El revisor de `reliability` devolvió JSON truncado en el primer intento (4.002 bytes, objeto incompleto) y el proveedor rechazó la admisión sin consumir el slot; STATUS reofreció ese mismo slot y la segunda corrida cerró. Cuatro hallazgos informativos: nombre vacío si el usuario no tiene username (R2-001), el script sobrescribe campos aunque diga "idempotente" (R2-002), falta test del helper (R3-001) y `load_categories` muta la base dentro de una función con forma de lectura (R3-002).

- **L6** — T4, T5 y T6 cerrados (2026-12-01).
  - **T4** (`af52eea`): `DEBUG` sale de env con default **False** (docker-compose lo fuerza a True en local); en producción se activan la cabecera de proxy para Fly/Vercel, HSTS, cookies seguras y `SECURE_SSL_REDIRECT` con `/healthz` exento. El email SMTP quedó en un solo bloque, con `EMAIL_PORT`/`EMAIL_USE_TLS` tolerantes.
  - **Desvío encontrado y corregido**: `collectstatic` contra S3 en el arranque tardaba **más de un minuto** (y en WSL2 directamente se colgaba). Los estáticos del admin pasan a WhiteNoise desde la imagen (`STATIC_USE_S3=False` por defecto); la media sigue en el object store. Arranque medido después del cambio: **7 s**.
  - **T5** (`6b525b6`): `deploy/start.sh` migra, colecta estáticos, levanta Celery worker y beat y hace `exec uvicorn`; `core/views.py` expone `/healthz/` con chequeo de base; `fly.toml` con una máquina siempre encendida, `force_https` y healthcheck cada 30 s.
  - **T6** (`1a66871`): `next build` pasó a ser el test real y encontró dos defectos propios: el reducer de auth inferido como unión que Redux Toolkit rechaza, el `src` del avatar potencialmente `undefined`, y en `getSignedURL.ts` el validador de claves violaba `no-control-regex` y `no-restricted-syntax`. Reescrito por códigos de carácter, sin regex ni `for-of`.
  - **Verificación**: contenedor con `DEBUG=False` → `/healthz/` 200 `{"status":"ok"}`, `/admin/login/` 301 a HTTPS, `/static/admin/css/base.css` 200 (21 KB) vía WhiteNoise; suite del backend con los mismos 12 fallos previos; `next build` completo.
  - **Revisión nativa**: linaje `review-14e56ecff9bb7020`, **aprobada**, autoridad consumida. Ocho hallazgos informativos: `/healthz` público revela si la base responde (R1), el worker de Celery corre sin supervisión ni apagado coordinado (R3-002), y faltan tests para el contrato 200/503 de `/healthz` y para la tabla de caracteres del validador (R3-003, R3-004). El hallazgo R3-001 (estáticos servidos sólo si WhiteNoise está en el middleware) queda desmentido por la verificación empírica: devuelve 200 con 21 KB.

- **L7** — Endurecimiento del arranque (commit `b2494c2`, revisión `review-1cfff4672d92c6d6` y luego `review-6d7a100e21abb3a5`, ambas aprobadas).
  - El primer script hacía `exec uvicorn`, lo que **anulaba el trap**: la señal llegaba sólo al servidor web y el worker y el beat quedaban huérfanos.
  - El segundo encontró dos defectos más de resiliencia: un TERM durante `migrate`/`collectstatic` salía **0** (apagado "limpio" con un paso a medias) y no había escalada a SIGKILL. Ahora el bootstrap corre en segundo plano para que la señal lo alcance, la parada escala a KILL a los 10 s y el código de salida es 128+señal.
  - **Verificación**: `docker stop` → `exit_code=143` y `worker: Warm shutdown (MainProcess)` en los logs; `/healthz/` sigue en 200.
  - **Deuda declarada (R4-001)**: tras `wait -n` el script sale siempre 143, así que un crash de Celery no se distingue de una parada externa. El efecto en la plataforma es el correcto (código no cero → reinicio) y hay una línea de diagnóstico por stderr, pero conviene propagar el estado del hijo que murió.

- **L8** — API desplegada y verificada en producción (2026-12-01).
  - La app vive en `https://blog-django-api.fly.dev`, una máquina `shared-cpu-1x` en `gru` siempre encendida, con Celery apagado (`RUN_CELERY=0`).
  - **Evidencia medida en producción**: `/healthz/` 200 con `SELECT 1` a Neon en 0,36 s; migraciones aplicadas; 30 posts, 10 categorías y 4 autores con nombre completo sembrados; una miniatura real devuelve 200 (20 KB, `image/jpeg`) por CloudFront; `/api/blog/posts/` responde 401 sin API key.
  - **Tres defectos que sólo aparecieron al desplegar**, todos corregidos en código: `cache.keys()` emitía `KEYS` (bloqueado por ACL en Upstash, devolvía 500 al crear o editar un post), el healthcheck HTTP chocaba con `ALLOWED_HOSTS` por el `Host` interno (pasó a TCP) y `frontend/node_modules` entraba al contexto de build (816 MB).
  - **Secretos**: 24 variables en Fly. La clave `AWS_ACCESS_KEY_ID` se había pegado incompleta y el síntoma fue `InvalidClientTokenId`, no 403 — vale como diagnóstico futuro.
  - **Pendiente**: superusuario de producción (lo crea el usuario) y el frontend en Vercel (`blog-dariodev.vercel.app`), con las 9 variables ya cargadas y esperando el primer build.

- **L9** — Frontend publicado y primer estado real del sitio (2026-12-01, fin de jornada).
  - **Vercel**: proyecto `blog-dariodev`, root `frontend`, 9 variables cargadas. El primer `fly`-style deploy que hizo Vercel **bloqueó el build por seguridad**: Next 15.0.3 está afectado por **CVE-2025-66478 (React2Shell)**, RCE crítico en React Server Components. Se subió a **15.0.8** (mismo minor, por encima del 15.0.5 que pide el advisory para 15.0.x, compatible con el React 19 RC del proyecto) y se eliminó `yarn.lock`, que hacía que Vercel ignorara el `.npmrc` con `legacy-peer-deps`. Preview verde y mergeado; `main = 2a04efae`.
  - **Sitio**: `https://blog-dariodev.vercel.app` responde 200 y renderiza. El superusuario de producción existe (`dadidev98`).
  - **Bloqueante detectado en la verificación**: el proxy de Next hacia la API devuelve `this user has no permissions to run the 'set' command`. Diagnóstico desde la máquina: `GET` funciona y `SET` está denegado → en `REDIS_URL` quedó el **Readonly Token** de Upstash. Con `GET` andando el `PING` y el seed pasaron sin síntoma, porque el seed sólo borra claves cuando existen. **Fix de un comando**: reemplazar el token por el de escritura y redeployar no hace falta (los secretos se aplican al reiniciar).
  - **Pendiente para la próxima**: corregir el token de Redis, revisar los detalles de UI que el usuario vio, y la verificación end-to-end completa (login con OTP real, subida de foto de perfil desde el sitio).
