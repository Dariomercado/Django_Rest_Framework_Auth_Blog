# Entrega encadenada de `feature/restore-running` a `main`

> **Campaña archivada (L5).** No se continúa: `main` ya contiene todo el
> trabajo vía los PRs #1-#3. Los PRs #4 y #5 se cerraron sin fusionar y las
> ramas `deliver/*` quedan solo como referencia del historial partido.

Campaña de entrega: pasar los 54 commits de la rama de trabajo a `main` como una
cadena de PRs revisables, respetando el guard de RDD.

## Specs

- **S1**: cada PR entra por `main`, en orden, y se puede revertir sola.
- **S2**: ningún candidato de revisión puede superar el presupuesto de contexto
  del revisor nativo; los imports se parten hasta entrar.
- **S3**: el contenido del árbol final no cambia por el partido del historial.

## Hecho

- **T1** · S2-S3 · El import del backend (`8f8cdc1`) se partió en 6 commits por
  app y el del frontend (`d3348d8`) en 5 por subcarpeta. Los 43 commits
  restantes se rebasearon encima; el árbol final es idéntico al original.
  Respaldos: `backup/pre-import-split`, `backup/pre-fe-split`.
- **T2** · S1 · PR #4 (`deliver/01-base`, 639 líneas) abierto contra `main`,
  revisión nativa aprobada, linaje `review-8b0de487e5174a60`.
  La revisión encontró un CRITICAL real: el import bajaba `Django` de 4.2.21 a
  4.2.16 y reintroducía CVEs parcheados. Corregido a 4.2.21 y validado.

- **T3** · S1-S3 · PR #5 (`deliver/02-auth`, 421 líneas incrementales) abierto contra
  `deliver/01-base`; revisión nativa cerrada en `escalated`, linaje
  `review-a8f772f349a95695` (ver L4). El árbol del slice es idéntico a
  `deliver/rewrite` y `Django==4.2.21` sigue intacto.

## Pendiente (16 slices)

`#3` blog · `#4` media · `#5` newsletter · `#6` profile ·
`#7` andamiaje frontend · `#8` estilos/tipos/hocs · `#9` utils/hooks/redux ·
`#10` componentes · `#11` páginas · `#12` entorno local y storage ·
`#13` media portable · `#14` demo-ready · `#15` seguridad de uploads ·
`#16` deploy a producción · `#17` upgrade de Next por CVE · `#18` arreglos de la visita.

## Log

- **L1**: el PR de 4.816 líneas del import fue rechazado por el proveedor con
  `lens_context_budget_exceeded` dos veces (2 lentes y 1 lente). Sin autoridad
  creada; el propio proveedor pide candidatos más chicos.
- **L2** (decisión del dueño): reescribir el historial para partir los imports,
  aceptando que la aprobación previa del slice de visit-fixes (`review-4f7f2b5c72a16db0`,
  candidato `fe0ed1bc..d1d6bb2`) queda invalidada por el cambio de hashes.
- **L3**: `REDIS_URL` en Fly ya tiene una credencial con escritura; verificado en
  producción: frontend 200 y sin el toast `Error fetching posts`.
- **L4** (resultado de la revisión de PR #5, linaje `review-a8f772f349a95695`):
  estado `escalated` por `unknown_causality`; no hubo aprobación ni corrección
  pedida. Hallazgos severos no concluyentes: `R1-001`, `R3-B`, `R3-C`, `R4-S1`.
  Un hallazgo corroborado por el refuter: `R3-A` en
  `apps/authentication/urls.py:9-11`. Los hallazgos causales que los revisores
  declararon fueron descendidos por `unverified_location`. Acción del
  mantenedor: informativa.
- **L5** (decisión del dueño): se archiva la campaña sin fusionar nada. Al
  comprobar `origin/main` resultó estar en `2a04efa` (merge del PR #3), o sea con
  el trabajo ya adentro; contra ese `main` los slices de import reimportaban
  contenido fusionado y el base borraba ~25.000 líneas. Hacerlos entrar exigía
  reescribir el historial publicado de `main`. Consecuencia: PRs #4 y #5
  cerrados con el motivo escrito; `deliver/*` queda como referencia. Queda
  pendiente como follow-up real el hallazgo `R3-A` sobre el login por OTP.

## Riesgos abiertos

- El modelo revisor (`nan/glm5.3-flash`) rechazó tres admisiones seguidas por
  artefactos inválidos: rutas de inspección fuera del candidato, `severity`
  fuera del enum y JSON truncado. Cada rechazo se resolvió pidiendo STATUS y
  reejecutando solo el slot reofrecido. Es un defecto del proveedor, no del
  candidato: conviene reportarlo.
- Las comprobaciones funcionales de Django (`manage.py check`,
  `makemigrations --check`) no se pudieron completar acá: el storage S3 exige
  una clave PEM real de CloudFront al instanciarse. Hay que correrlas con el
  `.env` real o dentro de docker compose.
- `apps/blog` (2.599 líneas) y el andamiaje del frontend (13.392, casi todo
  `package-lock.json`) pueden chocar con el mismo presupuesto; se parten solo si
  la revisión real falla.
- Los pins downgradeados que el revisor marcó como no bloqueantes (Pillow,
  djoser, simplejwt, django-axes, boto3, celery) siguen sin verificar contra un
  inventario de CVEs.
