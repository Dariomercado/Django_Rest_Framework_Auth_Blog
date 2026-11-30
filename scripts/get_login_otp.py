"""Muestra el código OTP vigente para entrar al sitio en desarrollo.

El login del frontend es *passwordless*: se pide el email, el backend genera un
secreto TOTP y manda el código por mail. En desarrollo `EMAIL_BACKEND` es el
backend de consola, así que el mail termina en el log del contenedor en vez de
llegar al correo. Además el código vive **30 segundos**, que es menos de lo que
tarda uno en ir a buscar el mail.

Como el secreto queda guardado en `UserAccount.otp_secret`, este script calcula
el código vigente en el momento: es la forma práctica de entrar sin pelearse con
el log ni con la ventana de validez.

Uso:
    docker compose exec -T blog_w_authentication_backend python scripts/get_login_otp.py
    docker compose exec -T blog_w_authentication_backend python scripts/get_login_otp.py --watch
    docker compose exec -T blog_w_authentication_backend python scripts/get_login_otp.py --email otro@ejemplo.com
"""

import argparse
import os
import sys
import time
from pathlib import Path

import django

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
django.setup()

import pyotp  # noqa: E402

from django.contrib.auth import get_user_model  # noqa: E402

# ventana de pyotp: el código cambia cada 30 segundos
STEP_SECONDS = 30


def seconds_left():
    return STEP_SECONDS - int(time.time()) % STEP_SECONDS


def print_code(totp):
    print(f"CODIGO: {totp.now()}  | quedan {seconds_left()} s", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", default="mercadadi@gmail.com", help="usuario del que se calcula el código")
    parser.add_argument("--watch", action="store_true", help="repite el código cada 5 segundos hasta Ctrl+C")
    args = parser.parse_args()

    user = get_user_model().objects.filter(email=args.email).first()
    if user is None:
        print(f"No existe un usuario con el email {args.email}")
        return 1

    if not user.otp_secret:
        print(
            "El usuario no tiene secreto TOTP todavía: pedí un código desde el formulario "
            "de login del sitio y volvé a correr este script."
        )
        return 1

    totp = pyotp.TOTP(user.otp_secret)

    if not args.watch:
        print_code(totp)
        return 0

    try:
        while True:
            print_code(totp)
            time.sleep(5)
    except KeyboardInterrupt:
        print("\nListo.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
