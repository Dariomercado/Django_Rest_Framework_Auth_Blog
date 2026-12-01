from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse


class HealthzViewTests(TestCase):
    """El contrato de `/healthz/` es lo que la plataforma usa para reiniciar.

    Si devuelve 200 con la base caída, Fly mantiene una máquina que no puede
    atender el sitio; si devuelve 503 con la base sana, la reinicia en loop.
    """

    def test_reports_ok_when_the_database_answers(self):
        response = self.client.get(reverse("healthz"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_reports_unavailable_when_the_database_fails(self):
        with patch(
            "core.views.connection.cursor", side_effect=RuntimeError("db down")
        ):
            response = self.client.get(reverse("healthz"))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(), {"status": "error", "database": "unreachable"}
        )
