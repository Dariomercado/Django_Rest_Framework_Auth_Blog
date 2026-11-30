from django.conf import settings
from storages.backends.s3boto3 import S3Boto3Storage


class StaticStorage(S3Boto3Storage):
    location = "static"

    @property
    def custom_domain(self):
        """Host público ya compuesto por settings, sin esquema ni ruta.

        Es una propiedad y no un atributo de clase para que tome el valor en
        cada `.url()`: `STATIC_CUSTOM_DOMAIN` se compone al final de settings,
        así que congelarlo en el import deja las URLs con el host de AWS aunque
        el proveedor sea otro. `None` deja que django-storages arme la URL.
        """
        return settings.STATIC_CUSTOM_DOMAIN or None


class PublicMediaStorage(S3Boto3Storage):
    """Media sobre un proveedor compatible con S3 (AWS, R2, B2, MinIO).

    El ACL por objeto no se fija acá: lo decide `AWS_DEFAULT_ACL`, vacío por
    defecto. Forzar `public-read` rompe la portabilidad porque R2 y otros
    proveedores responden `AccessControlListNotSupported`, y AWS recomienda
    bucket privado con CloudFront + OAC en lugar de ACLs por objeto.

    El endpoint lo aporta `AWS_S3_ENDPOINT_URL`, así que el mismo código sirve
    para cualquier proveedor cambiando variables de entorno.
    """

    location = "media"
    file_overwrite = False

    @property
    def custom_domain(self):
        """Host público de la media, el mismo que compone `MEDIA_URL`.

        Sale de `MEDIA_CUSTOM_DOMAIN` en cada `.url()` para que un proveedor
        con endpoint propio (R2, MinIO) nunca filtre el host con forma
        `bucket.s3.<region>.amazonaws.com`. `None` deja la URL a cargo de
        django-storages.
        """
        return settings.MEDIA_CUSTOM_DOMAIN or None
