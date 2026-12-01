#!/usr/bin/env python
"""Crea el plantel de autores demo y les reparte los posts existentes.

Los posts del seed quedaron firmados por los usuarios del curso (`test123`,
`test_editor`, `BoingaBoinga`, `pizzaEyurvay`, `dadi`), y las cards muestran el
*username*: es lo que mas delata que el contenido es de prueba. Este script
crea autores con nombre y apellido y los reparte en round-robin.

Es idempotente: se puede correr las veces que haga falta sobre una base recien
migrada o sobre una ya sembrada.

Uso:
    python scripts/seed_demo_authors.py
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")

import django  # noqa: E402

django.setup()

from django.db import transaction  # noqa: E402

from apps.authentication.models import UserAccount  # noqa: E402
from apps.blog.models import Post  # noqa: E402

# (username, nombre, apellido, email). El username es el que aparece en la URL
# publica (`/@/username`), por eso va en slug y no lleva espacios.
DEMO_AUTHORS = [
    ("helena-vidal", "Helena", "Vidal", "helena.vidal@demo.blog"),
    ("martin-oyola", "Martin", "Oyola", "martin.oyola@demo.blog"),
    ("sofia-brenner", "Sofia", "Brenner", "sofia.brenner@demo.blog"),
    ("tomas-arrieta", "Tomas", "Arrieta", "tomas.arrieta@demo.blog"),
]


def ensure_authors():
    """Crea (o actualiza) los autores demo y devuelve los objetos ordenados."""
    authors = []

    for username, first_name, last_name, email in DEMO_AUTHORS:
        user, created = UserAccount.objects.get_or_create(
            username=username,
            defaults={"email": email},
        )

        # El login del sitio es por OTP: la cuenta no necesita password usable.
        if created:
            user.set_unusable_password()

        user.first_name = first_name
        user.last_name = last_name
        user.email = email
        user.role = "editor"
        user.is_active = True
        user.verified = True
        user.save()

        authors.append(user)

    return authors


def reassign_posts(authors):
    """Reparte los posts existentes en round-robin entre los autores demo."""
    posts = list(Post.objects.order_by("created_at", "id"))

    if not posts:
        return 0

    with transaction.atomic():
        for index, post in enumerate(posts):
            author = authors[index % len(authors)]
            if post.user_id == author.id:
                continue
            post.user = author
            post.save(update_fields=["user"])

    return len(posts)


def main():
    authors = ensure_authors()
    print("Autores demo: " + ", ".join(f"{a.first_name} {a.last_name}" for a in authors))

    total = reassign_posts(authors)
    if not total:
        print("No hay posts para repartir: corré scripts/seed_demo_posts.py primero.")
        return

    print(f"Posts repartidos: {total}")


if __name__ == "__main__":
    main()
