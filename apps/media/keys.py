"""Reglas de namespacing de las claves de media que el cliente puede reclamar.

El frontend sube el archivo directo al bucket con una URL prefirmada y despues
manda la clave al backend. Si el backend aceptara cualquier clave, un usuario
autenticado podria publicar en su perfil el objeto de otro usuario, o el QR del
secreto TOTP, que vive en la misma media publica.
"""

import re

from django.conf import settings

MAX_KEY_LENGTH = 200
MAX_METADATA_LENGTH = 256

# Caracteres que rompen una URL, una cabecera o la propia ruta del objeto.
_UNSAFE = re.compile(r"[\x00-\x1f\x7f\\?#]")

# Tipos de subida que el backend acepta para una imagen de perfil o de post.
_PREFIX_TEMPLATES = {
    "pictures": "{media}/users/pictures/{username}/",
    "banners": "{media}/users/banners/{username}/",
    "posts": "{media}/blog/posts/{username}/",
}

UPLOAD_KINDS = tuple(_PREFIX_TEMPLATES)


def media_location():
    """Prefijo historico de las claves del bucket (`media/`)."""
    return getattr(settings, "MEDIA_LOCATION", "media")


def user_upload_prefix(username, kind):
    """Carpeta del bucket que le pertenece a un usuario para un tipo de subida."""
    template = _PREFIX_TEMPLATES.get(kind)
    if template is None:
        raise ValueError(f"Unknown upload kind: {kind}")
    return template.format(media=media_location(), username=username)


def clean_upload_key(key, username, kind):
    """Valida que `key` caiga en la carpeta del usuario y la devuelve.

    Levanta `ValueError` con un mensaje apto para devolver al cliente.
    """
    if not isinstance(key, str) or not key:
        raise ValueError("A valid key must be provided")
    if key != key.strip() or len(key) > MAX_KEY_LENGTH:
        raise ValueError("The key is not valid")
    if _UNSAFE.search(key):
        raise ValueError("The key contains unsupported characters")

    prefix = user_upload_prefix(username, kind)
    if not key.startswith(prefix):
        raise ValueError("The key must be inside the uploader's own folder")

    remainder = key[len(prefix) :]
    if not remainder:
        raise ValueError("The key must name a file")

    for segment in remainder.split("/"):
        # Vacio, `.` o `..` permitirian salir de la carpeta del usuario.
        if segment in ("", ".", ".."):
            raise ValueError("The key must name a file")

    return key


def clean_metadata(value):
    """Normaliza un metadato del archivo (`name`, `size`, `type`).

    El modelo guarda los tres en `CharField(max_length=256)`: sin este limite un
    valor largo terminaba en un error de base de datos y un 500.
    """
    if value is None:
        raise ValueError("The file metadata is incomplete")

    text = str(value).strip()
    if not text or len(text) > MAX_METADATA_LENGTH:
        raise ValueError("The file metadata is not valid")

    return text
