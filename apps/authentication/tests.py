from io import StringIO
from unittest.mock import patch

from django.conf import settings
from django.contrib.sites.models import Site
from django.core import mail
from django.core.management import call_command
from django.db import DatabaseError
from django.test import TestCase, override_settings

# El sitio publico: el frontend, que es donde vive la pagina de activacion.
PUBLIC_DOMAIN = "blog-dariodev.vercel.app"
PUBLIC_NAME = "Blog de Dario"


@override_settings(
    SITE_DOMAIN=PUBLIC_DOMAIN,
    SITE_NAME=PUBLIC_NAME,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class SiteDomainTest(TestCase):
    """S3: el link de activacion tiene que apuntar al sitio real.

    `django.contrib.sites` arranca con `example.com` (dominio de reserva de la
    IANA) y Djoser arma el link absoluto con `get_current_site(request).domain`.
    Por eso el correo llevaba a `https://example.com/activate/...`. El dominio
    del sitio pasa a salir de `SITE_DOMAIN`.
    """

    def setUp(self):
        Site.objects.clear_cache()

    def tearDown(self):
        Site.objects.clear_cache()

    def current_site(self):
        return Site.objects.get(id=settings.SITE_ID)

    def test_sync_site_sets_the_configured_domain_and_name(self):
        call_command("sync_site", stdout=open("/dev/null", "w"))

        site = self.current_site()

        self.assertEqual(site.domain, PUBLIC_DOMAIN)
        self.assertEqual(site.name, PUBLIC_NAME)

    def test_sync_site_is_idempotent(self):
        """Correrlo en cada arranque no puede duplicar filas."""
        call_command("sync_site", stdout=open("/dev/null", "w"))
        call_command("sync_site", stdout=open("/dev/null", "w"))

        self.assertEqual(Site.objects.count(), 1)
        self.assertEqual(self.current_site().domain, PUBLIC_DOMAIN)

    @override_settings(SITE_DOMAIN="")
    def test_without_site_domain_the_row_is_left_alone(self):
        """Sin `SITE_DOMAIN` el comando no inventa un dominio."""
        call_command("sync_site", stdout=open("/dev/null", "w"))

        self.assertEqual(self.current_site().domain, "example.com")

    def test_activation_email_points_at_the_configured_site(self):
        """El correo de activacion lleva al frontend real, no a example.com."""
        call_command("sync_site", stdout=open("/dev/null", "w"))

        response = self.client.post(
            "/auth/users/",
            {
                "email": "visitante@example.com",
                "username": "visitante",
                "password": "clave-segura-123",
                "re_password": "clave-segura-123",
                "first_name": "Visit",
                "last_name": "Ante",
            },
            secure=True,
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(mail.outbox), 1)

        body = mail.outbox[0].body

        self.assertIn(f"https://{PUBLIC_DOMAIN}/activate/?uid=", body)
        self.assertIn("&token=", body)
        self.assertNotIn("example.com", body)

    def test_activation_email_does_not_use_the_public_host_as_sender(self):
        """El remitente no puede ser `noreply@` del dominio del frontend.

        Ese host no tiene buzon ni dominio autenticado en el proveedor de
        correo, asi que `DEFAULT_FROM_EMAIL` es el unico remitente valido.
        """
        call_command("sync_site", stdout=open("/dev/null", "w"))

        self.client.post(
            "/auth/users/",
            {
                "email": "remitente@example.com",
                "username": "remitente",
                "password": "clave-segura-123",
                "re_password": "clave-segura-123",
                "first_name": "Remi",
                "last_name": "Tente",
            },
            secure=True,
        )

        self.assertEqual(len(mail.outbox), 1)
        self.assertNotIn(f"@{PUBLIC_DOMAIN}", mail.outbox[0].from_email)

    def test_a_broken_database_does_not_break_the_container_boot(self):
        """Corre en el arranque: un fallo de base tiene que avisar, no tumbar."""
        output = StringIO()

        with patch.object(
            Site.objects,
            "update_or_create",
            side_effect=DatabaseError('relation "django_site" does not exist'),
        ):
            call_command("sync_site", stdout=output)

        self.assertIn("no se pudo aplicar el dominio del sitio", output.getvalue())
