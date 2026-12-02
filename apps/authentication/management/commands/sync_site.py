"""Sincroniza la fila de `django.contrib.sites` con el dominio publico real.

`django.contrib.sites` crea la fila 1 con `example.com`, un dominio de reserva
de la IANA que no nos pertenece. Djoser arma el link absoluto del correo de
activacion con `get_current_site(request).domain`, asi que con ese valor el
correo manda al visitante a `https://example.com/activate/?uid=...`.

El dominio tiene que salir de la configuracion y no de un dato cargado a mano en
la base de cada entorno, asi que este comando lo aplica en el arranque del
contenedor. Es idempotente: correrlo dos veces deja la misma fila.
"""

from django.conf import settings
from django.contrib.sites.models import Site
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Aplica SITE_DOMAIN y SITE_NAME a la fila de django.contrib.sites."

    def handle(self, *args, **options):
        domain = (settings.SITE_DOMAIN or "").strip()
        name = (settings.SITE_NAME or "").strip()

        if not domain:
            # Sin dominio configurado no se toca nada: es preferible un correo
            # con el dominio viejo que uno con un host inventado.
            self.stdout.write(
                "sync_site: SITE_DOMAIN vacio, la fila del sitio queda como esta"
            )
            return

        try:
            site, created = Site.objects.update_or_create(
                id=settings.SITE_ID,
                defaults={"domain": domain, "name": name or domain},
            )
            # `get_current_site` lee de cache: sin esto el valor viejo sigue vivo
            # en los workers ya levantados.
            Site.objects.clear_cache()
        except Exception as error:
            # Este comando corre en el arranque: un fallo de base con `set -e`
            # tumbaria el contenedor y dejaria el sitio caido por un link de
            # correo. Se avisa fuerte y la API arranca igual.
            self.stdout.write(
                self.style.WARNING(
                    "sync_site: no se pudo aplicar el dominio del sitio, la API "
                    f"arranca con el valor que ya tenga la base: {error}"
                )
            )
            return

        accion = "creada" if created else "actualizada"
        self.stdout.write(
            self.style.SUCCESS(f"sync_site: fila {accion} -> {site.domain} ({site.name})")
        )
