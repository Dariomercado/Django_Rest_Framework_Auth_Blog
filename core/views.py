from django.db import connection
from django.http import JsonResponse


def healthz(request):
    """Chequeo de salud del despliegue.

    Fly reinicia la máquina cuando esto falla, así que además de "el proceso
    responde" verifica que la base esté alcanzable: un contenedor vivo contra
    una base caída no puede atender el sitio y conviene que se reintente.
    Está exento del redirect a HTTPS (`SECURE_REDIRECT_EXEMPT`) porque el
    healthcheck llega por HTTP a la máquina.
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return JsonResponse(
            {"status": "error", "database": "unreachable"}, status=503
        )

    return JsonResponse({"status": "ok"})
