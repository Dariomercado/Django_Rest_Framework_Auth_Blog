"""Utilidades de cache que no dependen de comandos bloqueados."""

from django.core.cache import cache

# Tamaño de lote del SCAN y de los DEL: suficiente para no hacer un viaje por
# clave sin bloquear la base con una lista gigante.
BATCH_SIZE = 500


def delete_pattern(pattern):
    """Borra todas las claves que matchean `pattern`.

    Existe porque `cache.keys()` de django-redis emite `KEYS`, que recorre la
    base entera en una sola operación y está bloqueado por ACL en proveedores
    gestionados como Upstash: invalidar el listado devolvía 500 en producción.
    `SCAN` hace lo mismo por lotes y sí está permitido.

    El prefijo y la versión del cache se aplican igual que en `cache.keys()`,
    y el borrado va por el cliente crudo para no prefijar dos veces.
    """
    client = cache.client.get_client(write=True)
    pending = []

    for key in client.scan_iter(cache.make_key(pattern), count=BATCH_SIZE):
        pending.append(key)
        if len(pending) >= BATCH_SIZE:
            client.delete(*pending)
            pending = []

    if pending:
        client.delete(*pending)

    return True
