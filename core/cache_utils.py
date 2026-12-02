"""Utilidades de cache que no dependen de comandos bloqueados.

El cache es una optimizacion: un fallo del proveedor (credencial de solo
lectura, red, comando bloqueado por ACL) no puede romper una lectura publica.
Por eso todas las operaciones de este modulo degradan a un valor por defecto y
dejan el problema en el log, nunca en la respuesta.
"""

import contextlib
import fnmatch
import logging

from django.core.cache import cache

logger = logging.getLogger(__name__)

# Tamaño de lote del SCAN y de los DEL: suficiente para no hacer un viaje por
# clave sin bloquear la base con una lista gigante.
BATCH_SIZE = 500

# Timeout de las escrituras: el mismo que usan las vistas del listado.
DEFAULT_TIMEOUT = 60 * 5

# Tope del registro de fallos ya avisados. Un error puede traer un mensaje
# distinto en cada request (por ejemplo con el id de la conexion); pasado el
# tope el registro se reinicia en lugar de crecer sin limite.
MAX_REPORTED_FAILURES = 256

_reported_failures = set()


def log_failure_once(operation, error):
    """Avisa en WARNING una sola vez por firma de fallo.

    Un cache caido o de solo lectura falla en cada request: loguear cada intento
    llena los logs sin agregar informacion. La firma es la operacion mas el tipo
    y el texto del error, asi que un error distinto si vuelve a avisar.

    Devuelve `True` si el aviso se emitio y `False` si ya estaba registrado.
    """
    signature = (operation, type(error).__name__, str(error)[:200])
    if signature in _reported_failures:
        return False

    if len(_reported_failures) >= MAX_REPORTED_FAILURES:
        _reported_failures.clear()

    _reported_failures.add(signature)
    logger.warning(
        "Cache: la operacion '%s' fallo y se ignora, el sitio sigue "
        "respondiendo igual: %s",
        operation,
        error,
    )
    return True


def cache_get(key, default=None):
    """Lee una clave del cache sin poder romper la lectura.

    Si el backend falla devuelve `default` (el cache nunca interrumpe el
    request). Un acierto se devuelve tal cual, incluido un valor falsy; la
    ausencia de la clave se informa con `default`, como en `cache.get()`.
    """
    try:
        return cache.get(key, default)
    except Exception as error:
        log_failure_once("get", error)
        return default


def cache_set(key, value, timeout=DEFAULT_TIMEOUT):
    """Escribe una clave y devuelve `True` o `False`; nunca levanta.

    Un backend de solo lectura (por ejemplo Upstash con credencial de lectura)
    rechaza `SET`: la escritura se descarta, el request continua y queda el
    aviso en el log. `True` significa que la escritura se completo y `False` es
    el indicador documentado de que no se guardo (no se propaga la excepcion).
    """
    try:
        cache.set(key, value, timeout=timeout)
    except Exception as error:
        log_failure_once("set", error)
        return False

    return True


def cache_delete(key):
    """Borra una clave y devuelve `True` o `False`; nunca levanta.

    Se usa en las invalidaciones: si el borrado falla, la respuesta se devuelve
    igual y la clave queda vieja hasta que expire, que es preferible a un 500.
    `True` significa que el borrado se ejecuto y `False` que se ignoro.
    """
    try:
        cache.delete(key)
    except Exception as error:
        log_failure_once("delete", error)
        return False

    return True


def delete_pattern(pattern):
    """Borra todas las claves que matchean `pattern`.

    Existe porque `cache.keys()` de django-redis emite `KEYS`, que recorre la
    base entera en una sola operación y está bloqueado por ACL en proveedores
    gestionados como Upstash: invalidar el listado devolvía 500 en producción.
    `SCAN` hace lo mismo por lotes y sí está permitido.

    El prefijo y la versión del cache se aplican igual que en `cache.keys()`,
    y el borrado va por el cliente crudo para no prefijar dos veces.

    Es una invalidacion best-effort: devuelve `True` si el barrido se completo
    y `False` si el backend fallo (el request sigue, la clave expira sola).
    """
    try:
        client = getattr(cache, "client", None)
        if client is None:
            # Backend sin cliente crudo (LocMemCache en tests y desarrollo).
            return _delete_pattern_in_memory(pattern)

        raw_client = client.get_client(write=True)
        pending = []

        for key in raw_client.scan_iter(cache.make_key(pattern), count=BATCH_SIZE):
            pending.append(key)
            if len(pending) >= BATCH_SIZE:
                raw_client.delete(*pending)
                pending = []

        if pending:
            raw_client.delete(*pending)

        return True
    except Exception as error:
        log_failure_once("delete_pattern", error)
        return False


def _delete_pattern_in_memory(pattern):
    """Fallback de `delete_pattern` para backends en memoria.

    `LocMemCache` no expone cliente crudo, pero guarda las claves ya prefijadas
    en su propio diccionario, asi que el patron se resuelve ahi. Solo aplica a
    tests y desarrollo: en produccion el backend es django-redis y el borrado
    va por `SCAN`.
    """
    store = getattr(cache, "_cache", None)
    if not isinstance(store, dict):
        return False

    expire_info = getattr(cache, "_expire_info", None)
    key_pattern = cache.make_key(pattern)
    lock = getattr(cache, "_lock", None) or contextlib.nullcontext()

    with lock:
        for key in [name for name in store if fnmatch.fnmatchcase(name, key_pattern)]:
            store.pop(key, None)
            if isinstance(expire_info, dict):
                expire_info.pop(key, None)

    return True
