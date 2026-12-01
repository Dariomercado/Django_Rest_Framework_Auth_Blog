from django.conf import settings


def media_public_url(key):
    """Devuelve la URL pública de un objeto de media.

    `Media.key` guarda la clave del bucket, que incluye el segmento `media/`
    (layout histórico del proyecto). La base pública ya apunta a ese prefijo,
    así que el segmento se descuenta una sola vez: la ruta queda igual en
    desarrollo (`/media/...`) y detrás de un CDN, R2 o MinIO
    (`https://host/media/...`).

    Precedencia de la base: `MEDIA_PUBLIC_BASE_URL` si está definida; si no,
    `MEDIA_URL`, que ya apunta al CDN cuando `USE_S3=True`.

    No firma nada: la media del blog es pública. Las URLs firmadas de
    CloudFront que se usaban antes expiraban en 60 segundos y rompían cualquier
    página cacheada, además de no tener equivalente en otros proveedores.
    """
    if not key:
        return None

    # `MEDIA_URL` ya la compone `core.storage_urls.public_base_url`: en
    # desarrollo es "/media/" y en producción la URL del CDN con el mismo
    # segmento. Es la única fuente de verdad de la base.
    base = settings.MEDIA_URL
    prefix = f"{getattr(settings, 'MEDIA_LOCATION', 'media')}/"
    relative = key[len(prefix) :] if key.startswith(prefix) else key

    return f"{base.rstrip('/')}/{relative}"
