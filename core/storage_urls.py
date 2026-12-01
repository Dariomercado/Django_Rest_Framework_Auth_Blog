"""Composición y validación de las URLs públicas de archivos.

`MEDIA_URL` y `STATIC_URL` cumplen dos papeles a la vez: son el prefijo que usa
Django para `.url()` de los storage y, en producción, la base absoluta que se
entrega al navegador. Para que un cambio de proveedor (AWS, Cloudflare R2,
Backblaze B2, MinIO) sea solo configuración, la composición vive acá y no
repartida en condicionales dentro de settings.
"""


def public_base_url(configured_base, cdn_domain, bucket_domain, location):
    """Devuelve la base pública de una carpeta de archivos, con barra final.

    Precedencia: `configured_base` (URL completa con esquema) > `cdn_domain`
    (dominio del CDN) > `bucket_domain` (host del bucket). Sin ninguno de los
    tres devuelve la ruta relativa local, que es lo que sirve Django en DEBUG.

    >>> public_base_url("", "", "", "media")
    '/media/'
    >>> public_base_url("https://pub-abc.r2.dev", "", "", "media")
    'https://pub-abc.r2.dev/media/'
    >>> public_base_url("", "d111.cloudfront.net", "bucket.s3.amazonaws.com", "media")
    'https://d111.cloudfront.net/media/'
    """
    base = (configured_base or cdn_domain or bucket_domain or "").strip().rstrip("/")

    if not base:
        return f"/{location}/"

    if "://" not in base:
        base = f"https://{base}"

    return f"{base}/{location}/"


def public_base_host(base_url, location=""):
    """Host de una base pública, que es lo que espera `custom_domain`.

    django-storages arma `url()` como `{protocolo}://{custom_domain}/{clave}`
    (la clave ya incluye el `location`), así que necesita la base sin esquema y
    sin el segmento final `/<location>/`. Ese segmento se descuenta pero el
    resto de la ruta se conserva, porque con direccionamiento por path el
    bucket forma parte de la ruta (`localhost:9000/blog-media`). Devuelve `""`
    cuando la base es relativa (modo local).

    >>> public_base_host("https://pub-abc.r2.dev/media/", "media")
    'pub-abc.r2.dev'
    >>> public_base_host("http://localhost:9000/blog-media/media/", "media")
    'localhost:9000/blog-media'
    >>> public_base_host("/media/")
    ''
    """
    if "://" not in (base_url or ""):
        return ""

    host = base_url.split("://", 1)[1]
    suffix = f"/{location}/" if location else ""
    if suffix and host.endswith(suffix):
        host = host[: -len(suffix)]

    return host.rstrip("/")


def validate_provider_config(use_s3, bucket, region, media_base="", cdn_domain=""):
    """Valida la configuración del almacenamiento externo al importar settings.

    Sin bucket y región, `S3Boto3Storage` no puede crear el cliente y botocore
    corta con `Invalid endpoint: https://s3..amazonaws.com`, un error opaco que
    aparece recién en la primera operación. Sin base pública, en cambio, arranca
    y sirve URLs relativas que dan 404 en producción.

    Devuelve `None` si la configuración alcanza, o el mensaje del problema.
    """
    if not use_s3:
        return None

    missing = []
    if not bucket:
        missing.append("AWS_STORAGE_BUCKET_NAME")
    if not region:
        missing.append("AWS_S3_REGION_NAME")
    if not (media_base or cdn_domain or bucket):
        missing.append("MEDIA_PUBLIC_BASE_URL")

    if not missing:
        return None

    return (
        "USE_S3=True requiere "
        + ", ".join(missing)
        + ". El bucket y la región son obligatorios para crear el cliente S3; "
        "sin base pública (MEDIA_PUBLIC_BASE_URL, AWS_CLOUDFRONT_DOMAIN o el host "
        "del bucket) las URLs de media quedarían relativas y darían 404 en producción."
    )
