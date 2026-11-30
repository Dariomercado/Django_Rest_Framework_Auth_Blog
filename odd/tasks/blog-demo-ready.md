# Dejar el blog presentable (datos + header + perfil)

Repo: `~/projects/blog-django`. Backend Django 4.2 en la raíz, frontend Next.js en `frontend/`.
Stack local en Docker (`docker compose up -d`), storage en S3 + CloudFront (`USE_S3=True`).

## Specs

- **S1** — Quitar el escudo de Racing del header: "en el header esta el escudo de Racing eso tambien lo agregue en su momento porque estaba probando cosas pero hay que sacarlo".
- **S2** — El avatar del header tiene que cargar: "el menu dropdown que sale cuando le damos click a la foto de perfil (que ahora no esta cargando)".
- **S3** — El perfil público tiene que abrir el perfil del usuario logueado: "public profile es la pagina del perfil publico donde se muestra la foto de portada y la foto de perfil y una breve descripcion, tambien nos ofrece ver posts y crear posts". Hoy la URL queda `localhost:3000/@/undefined` y la página muestra tres errores.
- **S4** — "Account settings" tiene que llevar a una página real: "tambien esta el item 'account settings' pero esta pagina no esta creada y de momento apunta a la home, si le damos click nos lleva a la home".
- **S5** — Reemplazar todos los posts por un set nuevo y creíble: "podemos de ultima borrar todos los posts y volver a crearlos con el faker, tenemos 10 categorias [...] podemos crear no se, 25 o 35 posts con titulo descripcion y todo lo que requiere la card y el post como tal y repartimos estos 25 o 35 entre las 10 categorias".
- **S6** — El contenido tiene que ser coherente, no relleno: "actualmente lo que hay son posts pero que dicen cualquier cosa por ejemplo hay uno que dice 'boinga boinga boinga' [...] limpiemos el sitio y volvamos a crear unos posts y dejemos el blog mas realista".

## Alcance y fuera de alcance

Dentro: header, avatares por defecto, ruta de perfil público, acceso a account settings, datos de posts y sus imágenes.

Fuera (se avisa, no se toca): copys del hero ("Data to enrich your business"), textos lorem del template, autenticación del endpoint de subida (`R1-001`), producción/Vercel, dominio propio.

## Hallazgos de la exploración (evidencia)

- Escudo: SVG inline en `frontend/src/features/navbar/desktop/index.tsx:31-86`, hijo directo de un flex con `space-x-6`; **no hay asset** en `public/` y no deja hueco al quitarlo.
- Avatar del header: `frontend/src/features/navbar/auth/AuthLinks.tsx:23-30` usa `state.auth.profile.profile_picture.url`; el thunk `loadProfile` (`frontend/src/redux/actions/auth/actions.ts:217-232`) falla con la sesión caída y deja `profile = null` → `<Image src={undefined}>`.
- Perfil público: `AuthLinks.tsx:44` arma `href={'/@/' + user?.username}`; la ruta `frontend/src/pages/@/[...slug].tsx:22` lee `context.params.slug` como si fuera string, pero en un catch-all es **array** → `"undefined"` (bug real, independiente de la sesión).
- Account settings: `AuthLinks.tsx:50-58` apunta a `/profile`, que **sí existe** (`frontend/src/pages/profile/index.tsx`); lo que lo manda a la home es `verifyAccess` → `verified: false` (el usuario tiene `verified=false` en la base) en `frontend/src/utils/api/auth/VerifyAccess.ts:14-21`.
- Claves por defecto del modelo inexistentes: `apps/user_profile/models.py:107-110` usa `media/profiles/default/user_default_profile.png` y `user_default_bg.jpg`, que dan **403** en CloudFront. La base usa `profiles/default/default_profile.png` y `default_banner.jpg`, que sí existen.
- Datos actuales: 105 posts, 10 categorías, **solo 5 posts con thumbnail**, autores repartidos (`pizzaEyurvay`, `BoingaBoinga`, `test_editor`). El generador Faker existente (`apps/blog/views.py:1110-1141`) no sirve para esto: no tiene auth, hardcodea un usuario (`SoloPython`, que no existe), no setea thumbnail ni featured, y escribe `content` en texto plano.
- `Post` requiere: `user`, `title`, `description`, `content` (RichTextField), `keywords`, `slug` (único), `category` (FK PROTECT). Opcionales: `thumbnail` (FK SET_NULL), `featured=False`, `status='draft'`.

## Tasks

| ID | Tarea | Specs | Ruta |
| --- | --- | --- | --- |
| T1 | Fijar en commits el refactor de media ya revisado | S5 | parent |
| T2 | Subir las dos claves por defecto que faltan en el bucket | S2 | parent |
| T3 | Quitar el escudo de Racing del navbar | S1 | worker |
| T4 | Corregir el slug catch-all de la ruta de perfil público | S3 | worker |
| T5 | Permitir llegar a account settings sin quedar en la home | S4 | worker |
| T6 | Script de posts demo: borrar los actuales y crear 30 con imagen | S5, S6 | worker |
| T7 | Verificación end-to-end del sitio | S1-S6 | parent + verify |

## Log

- **L1** — Pedido del usuario (verbatim): "bueno revisa las imagenes mira un poco el sitio, usa el navegador que te da ojos tambien si podes ademas de ver las imagenes, el sitio actualmente muestra algunos posts con imagenes, calculo que son las imagenes que definiste vos como placeholder, lo que te iba a decir es que podemos de ultima borrar todos los posts y volver a crearlos con el faker, tenemos 10 categorias podes apreciarlo en la barra de filtro de categoria que tiene este sitio de blog podemos crear no se, 25 o 35 posts con titulo descripcion y todo lo que requiere la card y el post como tal y repartimos estos 25 o 35 entre las 10 categorias, propongo esto porque actualmente lo que hay son posts pero que dicen cualquier cosa por ejemplo hay uno que dice "boinga boinga boinga" jajaja y eso era porque en su momento probe si podia publicar un posteo y escribi esa tonteria, pero bueno limpiemos el sitio y volvamos a crear unos posts y dejemos el blog mas realista. luego por otra parte te queria comentar que en el header esta el escudo de Racing eso tambien lo agregue en su momento porque estaba probando cosas pero hay que sacarlo, luego tambien si ves la imagen mnt/c/users/dario-pc/Downloads/descarga (87).png que te pase vas a ver que tenemos el menu dropdown que sale cuando le damos click a la foto de perfil (que ahora no esta cargando) pero cuando le damos click se despliega este dropdown con las opciones "Signed in as: Public Profile Account settings Sign out" public profile es la pagina del perfil publico donde se muestra la foto de portada y la foto de perfil y una breve descripcion, tambien nos ofrece ver posts y crear posts, es decir public profile es la pagina que podes apreciar en esta imagen que te mande mnt/c/users/dario-pc/Downloads/descarga (88).png, luego ademas de public profile en el dropdown tambiene esta el item "account settings" pero esta pagina no esta creada y de momento apunta a la home, si le damos click nos lleva a la home. bueno con todo esto que te comento pongamonos en campaña de dejarlo bien listo y luego veremos lo de produccion"
- **L2** — Diagnóstico (2026-11-30): el avatar y los tres toasts de la captura 88 son sesión de navegador caída, no backend: `/api/profile/my_profile/`, `/auth/users/me/` responden 200 con un JWT fresco, y `SIMPLE_JWT.ACCESS_TOKEN_LIFETIME` es de 30 días. `/api/blog/post/author/` da 404 porque el usuario `dadi` no tiene posts propios. Decisión: el bug real a corregir es el slug catch-all; el resto se resuelve re-logueando, salvo el gate de `verified` que hay que abrir (T5).
- **L3** — Resultado (2026-11-30):
  - **T2** — `media/profiles/default/user_default_*.{png,jpg}` daban 403 porque el generador de placeholders solo recorría filas de `Media` y esas dos claves las crea el modelo al vuelo. Se agregaron a `EXTRA_KEYS`; ahora 200.
  - **T3** — SVG del escudo eliminado (~57 líneas). `grep -i racing frontend/src/features/navbar/desktop/index.tsx` = 0.
  - **T4** — El slug catch-all se lee como array y se encodea. `/@/dadi` → 200 con `"username":"dadi"`, sin `undefined`. Rutas multi-segmento (`/@/dadi/extra`) toman el primer segmento.
  - **T5** — Visitante anónimo en `/profile` → 307 a `/login` (antes `/`). Usuario autenticado con `verified=false` → 200. `frontend/src/pages/profile/security/index.tsx` sigue redirigiendo a `/` (fuera de superficie): follow-up de una línea.
  - **T6** — `scripts/seed_demo_posts.py --reset`: 30 posts (3 por categoría), 30 miniaturas subidas, 89 headings, 4 destacados, `created_at` entre 2026-02-03 y 2026-11-29. Borró 105 posts viejos y sus dependientes; el media de perfil quedó intacto (96 filas).
  - **Verificación**: 30/30 miniaturas → 200 vía CloudFront; `/`, `/blog` y un detalle de post → 200; la API devuelve los 30 títulos nuevos y ninguno dice "boinga".
  - **Deuda detectada**: los autores siguen siendo los usuarios del curso (`test123`, `test_editor`, `BoingaBoinga`, `pizzaEyurvay`, `dadi`), 6 posts cada uno; las cards muestran el *username*, no el nombre completo. Es el último detalle que delata que el contenido es de prueba.
