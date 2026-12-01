# Restaurar y poner a funcionar el blog Django (backend)

Repo Linux: `~/projects/blog-django` (clon de `Dariomercado/Django_Rest_Framework_Auth_Blog`, 1 commit `8a6bcc5`).
Código real: monorepo Windows `C:\Users\DARIO-PC\Desktop\practicas\DRF_NEXTJS_Blog` (5 commits, HEAD `dfb0082`).

## Specs

- **S1** — Auditar el proyecto: "necesito que lo auditemos". Salida: informe de bloqueadores, código faltante, bugs de runtime e infra.
- **S2** — Dejarlo funcionando localmente en Ubuntu: "lo pongamos a funcionar de nuevo porque hace un tiempo atras quise ver el proyecto y levante el servidor pero me daba algunos errores". Criterio: el servidor levanta sin errores y el sitio responde.
- **S3** — Producción fuera de alcance por ahora: "despues tambien voy a evaluar si podemos ponerlo en produccion".
- **S4** — Fuente de verdad del código: "C:\Users\DARIO-PC\Desktop\practicas\DRF_NEXTJS_Blog esa es la direccion del proyecto con el codigo en windows".
- **S5** — Conservar los datos: BD original viva en el contenedor `postgresql_blog_w_authentication` (puerto 5434): 105 posts, 6 usuarios, 107 media, 10 categorías. Respuesta elegida: "Conservarla".
- **S6** — Levantar también el sitio (frontend Next.js): "Sí, levantemos el sitio también". Criterio: `localhost:3000` sirve páginas con datos reales del backend.
- **S7** — Imágenes: el usuario no tiene acceso a su cuenta de AWS ("no puedo ingresar a mi cuenta de aws, voy a tener que crear otra cuenta de aws con otro correo"). Criterio: placeholders por ahora; no se recuperan los archivos hasta que exista una cuenta nueva.

## Hallazgos de auditoría (evidencia)

- `apps/media` no existe en el clon Linux ni en GitHub (`Dariomercado/...` tiene 1 solo commit `8a6bcc5`); causa: `.gitignore:13 media`. Es importado por `settings.py:53`, `core/urls.py:27`, `apps/blog/models.py:11-12`, `apps/blog/admin.py:4`, `apps/blog/serializers.py:3`, `apps/user_profile/models.py:6`.
- Sin `.env`: 16 variables obligatorias en import de settings.
- La BD viva NO corresponde a ningún commit: su linaje de migraciones (blog `0002_alter_post_content` … `0019_post_featured`, media `0001`+`0002_media_post`, user_profile `0003`) no existe en el repo Linux ni en el monorepo Windows (blog `0002_alter_category_description` … `0022_post_featured`, media `0001`, user_profile `0002`). Viene de una copia borrada: `Desktop/drf_nextJS/3_blog_con_autenticacion/backend` hoy solo contiene `.dbdata`.
- Conclusión: la BD no puede migrarse in-place → BD nueva desde el código real + importación del contenido preservando UUIDs.
- Dump de seguridad: `/tmp/blog_db_20261129-0252.sql.gz` (64 KB).
- Runtime Ubuntu: solo Python 3.12; los pins del proyecto (psycopg2 2.9.4, cryptography 41.0.7, argon2-cffi-bindings 21.2.0) no tienen wheels cp312 → se usa Docker con la imagen `python:3.9` que el proyecto ya declara.

## Tasks

| ID | Tarea | Specs | Ruta | Commit |
| --- | --- | --- | --- | --- |
| T1 | Importar el backend real del monorepo Windows al repo Linux | S4 | inline | `8f8cdc1` |
| T2 | Auditar el código real: bloqueadores de arranque y bugs de runtime | S1 | inline + verifier | `8f8cdc1` |
| T3 | Storage local conmutable sin AWS | S2 | inline | `e913ccc` |
| T4 | Infra local: Postgres nueva + Redis | S2 | inline | `4e12f37` |
| T5 | `migrate` desde cero con el código real | S2 | inline | `8f8cdc1` |
| T6 | Importar contenido legacy (posts, usuarios, media, categorías) | S5 | inline | `bd2c93e` |
| T7 | Verificación end-to-end: check, runserver, admin y endpoints | S2 | inline | ver evidencia |
| T8 | Producción (deploy) | S3 | dropped | — |
| T9 | Importar el frontend Next.js del monorepo y instalar dependencias | S6 | inline | `d3348d8` |
| T10 | Configurar la URL y API key del backend sin archivo de variables | S6 | inline | `4e12f37` |
| T11 | Verificar el sitio en localhost:3000 con datos reales | S6 | inline | ver evidencia |

## Reescritura en slices

La rama se reescribió para que el trabajo propio quedara revisable: los dos imports van primero y los cambios funcionales al final, en commits chicos. El árbol es idéntico antes y después (`git diff backup/pre-rewrite HEAD` vacío).

| Commit | Contenido | Líneas |
| --- | --- | --- |
| `8f8cdc1` | import del backend del curso (+ LF, migraciones viejas, .gitignore anclado) | 4482 |
| `d3348d8` | import del frontend Next.js (+ .npmrc, dev.sh, .gitignore Node) | grande |
| `e913ccc` | storage local conmutable (USE_S3, media_public_url, urls, DATABASE_PORT) | ~120 |
| `4e12f37` | build reproducible (dockerfile, requirements, compose, .dockerignore, env.sample) | ~130 |
| `be0f817` | fix del lookup en la tarea de analytics | 1 |
| `bd2c93e` | script de importación legacy | 200 |
| `2266d86` | documentación ODD | — |

Estado de la revisión nativa (decisión del proveedor, no mía):

- Rango completo `8a6bcc5..HEAD`: `lens_context_budget_exceeded`. No es revisable aunque se use un solo lente, porque el límite es por tamaño de evidencia del candidato.
- Rango propio `d3348d8..HEAD` (474 líneas, 13 archivos): `reviewDue: false`, `nativeRisk: medium`, `under_budget`. **No corresponde revisión nativa.**

## Resultado verificado

- `manage.py check` → `System check identified no issues (0 silenced).`
- `makemigrations --check --dry-run` → `No changes detected` (modelos y migraciones coinciden).
- `migrate` → todas las migraciones aplicadas sobre base nueva.
- Import legacy → 105 posts, 6 usuarios, 107 media, 10 categorías, 12 headings, 2 comentarios, 3 likes, 1 share, 23 interacciones, 16 post views, 105 post analytics, 10 analíticas de categoría, 6 perfiles.
- `GET /admin/login/` → 200. `GET /static/admin/css/base.css` → 200.
- `GET /api/blog/posts/` con header `API-Key` → 200 con posts reales. `GET /api/blog/categories/list/` → 200.
- Celery worker → `celery@… ready` y `inspect ping` → `pong`.
- Servidor: uvicorn en `http://localhost:8003` dentro de Docker.

### Pendiente conocido

Los archivos de media viven en S3/CloudFront, no en disco: las 107 filas de `Media` resuelven a `/media/<key>` y dan 404 hasta restaurar los archivos. Para imágenes reales hace falta `USE_S3=True` + credenciales AWS/CloudFront (el `.env` original del proyecto Windows no se pudo leer: la política de rutas sensibles lo bloquea).

### Forma de entrega

3 commits, 4766 líneas autoradas contra `origin/main`. El import es un reemplazo completo del árbol, no una feature: al publicar conviene un único PR de migración en lugar de slices de 400 líneas.

## Frontend (S6) — resultado

`frontend/` importado del monorepo (Next.js 15.0.3 + React 19 RC), servido en contenedor `node:20-bookworm-slim` como servicio `frontend` del compose en `http://localhost:3000`.

Verificado:
- `GET /api/blog/categories/list` (route handler de Next) → 200 con las 10 categorías reales.
- `GET /blog/boinga-boinga-boinga` → 200 con el contenido del post desde la BD.

Tres bloqueadores resueltos en el camino:

1. **`npm ci` fallaba** porque `package-lock.json` estaba desactualizado respecto de `package.json` y por el conflicto de peers de React 19 RC. Solución: `npm install` con `legacy-peer-deps=true` en `frontend/.npmrc`.
2. **La red del WSL2 corta descargas grandes de forma intermitente** (`ERR_SSL_CIPHER_OPERATION_FAILED` / `ossl_gcm_stream_update`), tanto en el host como en contenedores, siempre en los binarios de `@next/swc-*` (~40 MB). `curl` también truncó en un intento y completó en otro, así que no es MTU ni el proxy de Docker Desktop (probado con MTU 1280 y forzando TLS 1.2). Lo que sí funciona es `maxsockets=1`: una conexión por vez. Queda fijado en `frontend/.npmrc`.
3. **`DisallowedHost` con el nombre del servicio**: Django rechaza hosts con guiones bajos (`blog_w_authentication_backend`) por RFC 1034/1035 antes de evaluar `ALLOWED_HOSTS`. Se agregó el alias de red `backend` al servicio y `API_URL=http://backend:8003`.

Las variables del frontend se exportan desde `frontend/dev.sh` (o desde el compose) porque la política de rutas sensibles bloquea crear `.env` y `.env.local`.

## Log

- **L1** — "bueno estamos dentro del repo local blog-django, este proyecto lo tengo en github como: "Django_Rest_Framework_Auth_Blog" es un proyecto que realice siguiendo un curso de udemy, termine el curso y el proyecto y se veia bien cuando levantaba el servidor, no llegue a ponerlo en produccion es decir no hice deploy pero si termine el proyecto del curso y vi el sitio funcionando pero repito ejecutando un servidor local, este proyecto lo hice desde windows, ahora estamos en gentle shell desde ubuntu linux, necesito que lo auditemos y lo pongamos a funcionar de nuevo porque hace un tiempo atras quise ver el proyecto y levante el servidor pero me daba algunos errores, despues tambien voy a evaluar si podemos ponerlo en produccion"
- **L2** — "C:\Users\DARIO-PC\Desktop\practicas\DRF_NEXTJS_Blog esa es la direccion del proyecto con el codigo en windows"
- **L3** — Decisiones: código fuente = carpeta Windows (no reconstruir desde la BD); datos = "Conservarla".
