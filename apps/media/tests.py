"""Cobertura de la configuración de archivos públicos (media y static).

Reglas que estos tests fijan:

S1. Composición de la URL pública: la URL de un objeto de media tiene que ser la
    misma, después del host, en desarrollo y en producción:
    ``/media/<clave sin el prefijo media/>``. La clave que guarda la base ya
    incluye el segmento ``media/`` (viene del layout histórico del bucket), así
    que concatenarla tal cual con ``MEDIA_URL`` produce ``/media/media/...``.
S2. Portabilidad del proveedor: el almacenamiento tiene que funcionar contra
    cualquier proveedor compatible con S3 configurado por variables de entorno
    (endpoint propio, sin ACLs que proveedores como R2 rechazan) y el host de
    ``.url()`` tiene que salir de la base pública compuesta, nunca de un host
    con forma AWS (``bucket.s3.<region>.amazonaws.com``).
S3. Entorno del frontend: el backend y el route handler de Next leen la misma
    variable, ``AWS_S3_ADDRESSING_STYLE``, como único knob de direccionamiento
    por path. No se ejercita desde Python: vive en ``docker-compose.yaml`` y en
    ``frontend/src/pages/api/aws/getSignedURL.ts``.
S4. Validación al arrancar: con ``USE_S3=True`` y el entorno incompleto,
    settings tiene que fallar con un mensaje que nombre la variable que falta,
    en lugar de romper en la primera operación contra el bucket.
"""

from django.test import TestCase, override_settings

from apps.media.models import Media
from apps.media.serializers import MediaSerializer
from apps.media.utils import media_public_url
from core.storage_urls import public_base_host, public_base_url

KEY = "media/blog/posts/BoingaBoinga/boinga-boinga-boinga/foto.jpg"
EXPECTED_PATH = "blog/posts/BoingaBoinga/boinga-boinga-boinga/foto.jpg"


class MediaPublicUrlTests(TestCase):
    def test_dev_url_does_not_duplicate_the_media_segment(self):
        """S1: en desarrollo la URL no repite el segmento ``media/``."""
        with override_settings(MEDIA_URL="/media/", MEDIA_LOCATION="media"):
            self.assertEqual(media_public_url(KEY), f"/media/{EXPECTED_PATH}")

    def test_production_url_keeps_the_bucket_layout(self):
        """S1: con CloudFront la clave se publica sin duplicar ``media/``."""
        with override_settings(
            MEDIA_URL="https://d1d4k3x3vue16f.cloudfront.net/media/",
            MEDIA_LOCATION="media",
        ):
            self.assertEqual(
                media_public_url(KEY),
                f"https://d1d4k3x3vue16f.cloudfront.net/media/{EXPECTED_PATH}",
            )

    def test_url_follows_the_configured_provider(self):
        """S2: el mismo código sirve para R2, B2 o MinIO."""
        with override_settings(
            MEDIA_URL="https://pub-abc123.r2.dev/media/", MEDIA_LOCATION="media"
        ):
            self.assertEqual(
                media_public_url(KEY), f"https://pub-abc123.r2.dev/media/{EXPECTED_PATH}"
            )

    def test_media_url_without_trailing_slash_is_normalized(self):
        with override_settings(MEDIA_URL="/media", MEDIA_LOCATION="media"):
            self.assertEqual(
                media_public_url("media/blog/x.jpg"), "/media/blog/x.jpg"
            )

    def test_key_without_the_media_prefix_is_preserved(self):
        """S1: las claves sin prefijo (qr, subidas nuevas) no se alteran."""
        with override_settings(MEDIA_URL="/media/", MEDIA_LOCATION="media"):
            self.assertEqual(media_public_url("qrcode/abc123.png"), "/media/qrcode/abc123.png")

    def test_empty_key_returns_none(self):
        with override_settings(MEDIA_URL="/media/"):
            self.assertIsNone(media_public_url(""))
            self.assertIsNone(media_public_url(None))


class PublicBaseUrlCompositionTests(TestCase):
    """S1: la base pública se compone en un solo lugar, sin condicionales."""

    def test_local_fallback_is_a_relative_path(self):
        self.assertEqual(public_base_url("", "", "", "media"), "/media/")

    def test_configured_base_wins_and_keeps_its_scheme(self):
        self.assertEqual(
            public_base_url("https://pub-abc123.r2.dev/", "", "", "media"),
            "https://pub-abc123.r2.dev/media/",
        )

    def test_cdn_domain_gets_https(self):
        self.assertEqual(
            public_base_url("", "d111111abcdef8.cloudfront.net", "", "media"),
            "https://d111111abcdef8.cloudfront.net/media/",
        )

    def test_bucket_domain_is_the_last_fallback(self):
        self.assertEqual(
            public_base_url("", "", "blog-media.s3.us-east-1.amazonaws.com", "static"),
            "https://blog-media.s3.us-east-1.amazonaws.com/static/",
        )


class PublicBaseHostTests(TestCase):
    """S2: `custom_domain` del storage es la base sin esquema ni `/location/`."""

    def test_absolute_base_returns_only_the_host(self):
        self.assertEqual(
            public_base_host("https://pub-abc.r2.dev/media/", "media"), "pub-abc.r2.dev"
        )

    def test_path_style_bucket_stays_in_the_host(self):
        """Con direccionamiento por path el bucket es parte de la ruta."""
        self.assertEqual(
            public_base_host("http://localhost:9000/blog-media/media/", "media"),
            "localhost:9000/blog-media",
        )

    def test_relative_base_has_no_host(self):
        self.assertEqual(public_base_host("/media/"), "")


class MediaSerializerUrlTests(TestCase):
    def test_serializer_returns_the_public_url(self):
        """S1: el contrato que consumen los serializers de blog y perfil."""
        media = Media.objects.create(
            name="foto.jpg",
            size="1024",
            type="image/jpeg",
            key=KEY,
            media_type="image",
        )
        with override_settings(MEDIA_URL="/media/", MEDIA_LOCATION="media"):
            self.assertEqual(
                MediaSerializer(media).data["url"], f"/media/{EXPECTED_PATH}"
            )


AWS_BASE = {
    "AWS_ACCESS_KEY_ID": "test-key",
    "AWS_SECRET_ACCESS_KEY": "test-secret",
    "AWS_STORAGE_BUCKET_NAME": "blog-media",
    "AWS_S3_REGION_NAME": "us-east-1",
    "AWS_DEFAULT_ACL": None,
}


class PublicMediaStorageTests(TestCase):
    """S2: portabilidad del storage hacia proveedores S3-compatibles."""

    @override_settings(**AWS_BASE)
    def test_storage_does_not_force_a_public_acl(self):
        from core.storage_backends import PublicMediaStorage

        self.assertIsNone(PublicMediaStorage().default_acl)

    @override_settings(**AWS_BASE, AWS_S3_ENDPOINT_URL="https://r2.ejemplo.com")
    def test_custom_endpoint_is_applied(self):
        from core.storage_backends import PublicMediaStorage

        client = PublicMediaStorage().connection.meta.client
        self.assertEqual(client.meta.endpoint_url, "https://r2.ejemplo.com")

    @override_settings(**AWS_BASE)
    def test_default_storage_is_local_when_s3_is_off(self):
        from django.conf import settings

        self.assertFalse(settings.USE_S3)
        self.assertEqual(
            settings.DEFAULT_FILE_STORAGE, "django.core.files.storage.FileSystemStorage"
        )
        self.assertEqual(settings.MEDIA_URL, "/media/")
        self.assertEqual(settings.STATIC_URL, "/static/")


class StorageConfigValidationTests(TestCase):
    """S4: el modo S3 con el entorno incompleto falla al arrancar, no en silencio.

    Firma: ``validate_provider_config(use_s3, bucket, region, media_base, cdn_domain)``.
    """

    def test_local_mode_needs_nothing(self):
        from core.storage_urls import validate_provider_config

        self.assertIsNone(validate_provider_config(False, "", "", "", ""))

    def test_public_base_alone_is_not_enough(self):
        """S4: sin bucket ni región no hay cliente S3 aunque la base sea válida."""
        from core.storage_urls import validate_provider_config

        message = validate_provider_config(
            True, "", "", "https://pub-abc.r2.dev", ""
        )
        self.assertIsNotNone(message)
        self.assertIn("AWS_STORAGE_BUCKET_NAME", message)

    def test_bucket_and_region_alone_are_enough(self):
        """S4: la base pública cae al host del bucket, así que no es obligatoria."""
        from core.storage_urls import validate_provider_config

        self.assertIsNone(validate_provider_config(True, "blog-media", "us-east-1"))

    def test_cdn_domain_counts_as_the_public_base(self):
        from core.storage_urls import validate_provider_config

        self.assertIsNone(
            validate_provider_config(True, "blog-media", "us-east-1", "", "d111.cloudfront.net")
        )

    def test_bucket_alone_is_not_enough(self):
        """Sin región, el host del bucket queda `bucket.s3..amazonaws.com`."""
        from core.storage_urls import validate_provider_config

        self.assertIsNotNone(validate_provider_config(True, "blog-media", ""))

    def test_incomplete_configuration_explains_the_fix(self):
        from core.storage_urls import validate_provider_config

        message = validate_provider_config(True, "", "", "", "")
        self.assertIn("MEDIA_PUBLIC_BASE_URL", message)


R2_SETTINGS = {
    "MEDIA_CUSTOM_DOMAIN": "pub-abc.r2.dev",
    "AWS_S3_ENDPOINT_URL": "https://acct.r2.cloudflarestorage.com",
    "AWS_S3_SECURE_URLS": True,
    "AWS_ACCESS_KEY_ID": "k",
    "AWS_SECRET_ACCESS_KEY": "s",
    "AWS_STORAGE_BUCKET_NAME": "blog-media",
    "AWS_S3_REGION_NAME": "auto",
}


class StorageUrlHostTests(TestCase):
    """S2: `.url()` toma el host de la base pública, no del bucket AWS."""

    @override_settings(
        USE_S3=True,
        DEFAULT_FILE_STORAGE="core.storage_backends.PublicMediaStorage",
        **R2_SETTINGS,
    )
    def test_media_storage_url_uses_the_public_base_host(self):
        from apps.authentication.models import UserAccount

        url = UserAccount._meta.get_field("qr_code").storage.url("qrcode/a.png")
        self.assertEqual(url, "https://pub-abc.r2.dev/media/qrcode/a.png")
        self.assertNotIn("amazonaws.com", url)

    @override_settings(STATIC_CUSTOM_DOMAIN="pub-abc.r2.dev", **R2_SETTINGS)
    def test_static_storage_url_uses_the_public_base_host(self):
        from core.storage_backends import StaticStorage

        url = StaticStorage().url("css/app.css")
        self.assertEqual(url, "https://pub-abc.r2.dev/static/css/app.css")
        self.assertNotIn("amazonaws.com", url)


class ExistingStorageBehaviorTests(TestCase):
    """S1/S2: fija el comportamiento que el pedido no nombra y no debe cambiar."""

    def test_qr_code_still_uses_the_local_media_url(self):
        from apps.authentication.models import UserAccount

        storage = UserAccount._meta.get_field("qr_code").storage
        self.assertEqual(storage.url("qrcode/abc123.png"), "/media/qrcode/abc123.png")

    def test_media_root_is_unchanged(self):
        from django.conf import settings

        self.assertEqual(str(settings.MEDIA_ROOT).rsplit("/", 1)[-1], "media")
