"""Genera imágenes de relleno para las claves de ``Media`` sin archivo.

Contexto: las filas de ``Media`` apuntan a objetos que vivían en la cuenta AWS
vieja, que se cerró al vencer el plan gratuito. Sin esos archivos, cada URL de
media devuelve 404 en CloudFront.

Este script crea un placeholder determinístico por cada clave distinta y lo
sube al bucket actual. El color y la forma salen de un hash de la clave, así que
la misma clave siempre produce la misma imagen: el sitio se ve variado en lugar
de un listado de cajas grises idénticas, y correrlo dos veces no cambia nada.

Uso:
    docker compose exec -T blog_w_authentication_backend \
        python scripts/generate_placeholder_media.py --dry-run
    docker compose exec -T blog_w_authentication_backend \
        python scripts/generate_placeholder_media.py
    docker compose exec -T blog_w_authentication_backend \
        python scripts/generate_placeholder_media.py --force

Es idempotente: saltea las claves cuyo objeto ya existe en el bucket salvo que
se pase ``--force``, que lo reemplaza.
"""

import argparse
import hashlib
import io
import os
import sys
from pathlib import Path

import django

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
django.setup()

from django.core.files.base import ContentFile  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter  # noqa: E402

from apps.media.models import Media  # noqa: E402
from core.storage_backends import PublicMediaStorage  # noqa: E402

# Las claves guardadas pueden o no traer el prefijo `media/`: la base pública ya
# lo aporta, así que se descuenta antes de tocar el storage (que además agrega
# su propio `location`). Sin esto quedan objetos en `media/media/...`.
KEY_PREFIX = "media/"

# Claves que el código crea al vuelo y por eso no aparecen en las filas de
# `Media` existentes: son los valores por defecto de `UserProfile`
# (apps/user_profile/models.py). Un usuario nuevo sin foto propia las usa, así
# que también tienen que existir en el bucket.
EXTRA_KEYS = (
    "media/profiles/default/user_default_profile.png",
    "media/profiles/default/user_default_bg.jpg",
)

# formato según la extensión de la clave: el navegador la usa para interpretar
# la respuesta y django-storages deduce el Content-Type del nombre.
FORMATS = {
    "png": ("PNG", "image/png"),
    "jpg": ("JPEG", "image/jpeg"),
    "jpeg": ("JPEG", "image/jpeg"),
    "webp": ("WEBP", "image/webp"),
}

# (ancho, alto) según el uso que le da el frontend
SIZES = {
    "avatar": (512, 512),  # foto de perfil
    "banner": (1600, 400),  # banner de perfil
    "thumbnail": (1280, 720),  # thumbnail de post, 16:9
}


def normalize_key(key):
    """Clave relativa al bucket, sin el prefijo que ya aporta la base pública."""
    return key[len(KEY_PREFIX) :] if key.startswith(KEY_PREFIX) else key


def classify(key):
    if "/pictures/" in key or "default_profile" in key or "/profiles/" in key:
        return "avatar"
    if "/banners/" in key or "default_banner" in key:
        return "banner"
    return "thumbnail"


def palette(key):
    """Dos colores estables derivados de la clave.

    Las imágenes por defecto van en gris neutro: son el reemplazo de todo
    usuario o post sin imagen propia, así que no conviene que griten un color
    elegido al azar.
    """
    if key.startswith("profiles/default/"):
        return (150, 155, 165), (95, 100, 112)

    digest = hashlib.sha256(key.encode("utf-8")).digest()
    hue = digest[0] / 255.0
    return _hsv(hue, 0.55, 0.85), _hsv((hue + 0.12) % 1.0, 0.70, 0.45)


def _hsv(h, s, v):
    i = int(h * 6)
    f = h * 6 - i
    p, q, t = v * (1 - s), v * (1 - f * s), v * (1 - (1 - f) * s)
    r, g, b = [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)][i % 6]
    return int(r * 255), int(g * 255), int(b * 255)


def _gradient(size, start, end):
    """Degradado diagonal suave: se arma chico y se escala (rápido y prolijo)."""
    w, h = size
    small = Image.new("RGB", (32, 32))
    pixels = small.load()
    for y in range(32):
        for x in range(32):
            t = (x + y) / 62.0
            pixels[x, y] = tuple(int(start[c] + (end[c] - start[c]) * t) for c in range(3))
    return small.resize((w, h), Image.BICUBIC)


def render(key):
    """Bytes de la imagen y formato de salida para una clave."""
    kind = classify(key)
    extension = key.rsplit(".", 1)[-1].lower() if "." in key else "jpg"
    image_format, _ = FORMATS.get(extension, FORMATS["jpg"])
    width, height = SIZES[kind]

    start, end = palette(key)
    image = _gradient((width, height), start, end).convert("RGBA")

    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    if kind == "avatar":
        # silueta de persona: cabeza + hombros
        cx, cy = width // 2, int(height * 0.42)
        radius = int(width * 0.17)
        draw.ellipse(
            [cx - radius, cy - radius, cx + radius, cy + radius], fill=(255, 255, 255, 220)
        )
        shoulders = int(width * 0.30)
        draw.ellipse(
            [
                cx - shoulders,
                cy + int(radius * 0.55),
                cx + shoulders,
                cy + int(radius * 0.55) + int(height * 0.55),
            ],
            fill=(255, 255, 255, 190),
        )
    else:
        # círculos suaves: da textura sin depender de tipografías
        digest = hashlib.sha256(key.encode("utf-8")).digest()
        for index in range(3):
            r = int(min(width, height) * (0.18 + digest[index] / 255.0 * 0.22))
            cx = int(width * (digest[index + 3] / 255.0))
            cy = int(height * (digest[index + 6] / 255.0))
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, 40))

    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=max(1, min(width, height) // 120)))
    image = Image.alpha_composite(image, overlay).convert("RGB")

    buffer = io.BytesIO()
    save_kwargs = {"quality": 82} if image_format in ("JPEG", "WEBP") else {"optimize": True}
    image.save(buffer, format=image_format, **save_kwargs)
    return buffer.getvalue(), image_format


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="no sube nada, solo informa")
    parser.add_argument("--force", action="store_true", help="reemplaza objetos existentes")
    args = parser.parse_args()

    keys = sorted(
        {media.key for media in Media.objects.all() if media.key} | set(EXTRA_KEYS)
    )
    storage = PublicMediaStorage()

    created = skipped = 0
    for key in keys:
        name = normalize_key(key)
        url = storage.url(name)

        if storage.exists(name) and not args.force:
            skipped += 1
            print(f"  = {url}")
            continue

        data, image_format = render(key)
        if args.dry_run:
            print(f"  + {url}  ({image_format}, {len(data) / 1024:.0f} KB)")
        else:
            if args.force:
                storage.delete(name)
            saved = storage.save(name, ContentFile(data))
            print(f"  + {storage.url(saved)}  ({image_format}, {len(data) / 1024:.0f} KB)")
        created += 1

    verb = "a crear" if args.dry_run else "creados"
    print(f"\n{len(keys)} claves distintas: {created} {verb}, {skipped} ya existían")


if __name__ == "__main__":
    main()
