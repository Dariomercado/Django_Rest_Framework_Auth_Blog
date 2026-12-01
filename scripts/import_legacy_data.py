"""Importa el contenido de la base legacy (Windows) a la base nueva.

Las tablas legacy se exportaron a CSV con:
    COPY (SELECT * FROM <tabla>) TO STDOUT WITH CSV HEADER

Uso:
    docker compose run --rm -v /tmp/legacy:/legacy -e LEGACY_DIR=/legacy \
        blog_w_authentication_backend python scripts/import_legacy_data.py

Es idempotente: usa ON CONFLICT DO NOTHING, así que se puede correr dos veces.
Los UUID originales se preservan, de modo que las relaciones siguen intactas.
"""

import csv
import os
import sys
from pathlib import Path

import django

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
django.setup()

from django.apps import apps  # noqa: E402
from django.utils.dateparse import parse_datetime  # noqa: E402

LEGACY_DIR = Path(os.environ.get("LEGACY_DIR", "/legacy"))

# (archivo CSV, modelo, columnas a ignorar, campos auto que hay que restaurar)
STEPS = [
    (
        "authentication_useraccount",
        "authentication.UserAccount",
        {"otp_base32"},
        ["updated_at"],
    ),
    ("media_media", "media.Media", {"post_id"}, []),
    ("user_profile_userprofile", "user_profile.UserProfile", set(), []),
    ("blog_category", "blog.Category", set(), []),
    ("blog_post", "blog.Post", set(), ["updated_at"]),
    ("blog_heading", "blog.Heading", set(), []),
    ("blog_comment", "blog.Comment", set(), ["updated_at"]),
    ("blog_postlike", "blog.PostLike", set(), ["timestamp"]),
    ("blog_postshare", "blog.PostShare", set(), ["timestamp"]),
    ("blog_postinteraction", "blog.PostInteraction", set(), ["timestamp"]),
    ("blog_postview", "blog.PostView", set(), ["timestamp"]),
    ("blog_postanalytics", "blog.PostAnalytics", set(), []),
    ("blog_categoryanalytics", "blog.CategoryAnalytics", set(), []),
    ("blog_categoryview", "blog.CategoryView", set(), ["timestamp"]),
]

NUMERIC = {
    "IntegerField",
    "BigIntegerField",
    "SmallIntegerField",
    "PositiveIntegerField",
    "PositiveBigIntegerField",
    "PositiveSmallIntegerField",
}
TEXT_LIMITED = {"CharField", "EmailField", "URLField", "SlugField"}


def build_field_map(model):
    field_map = {}
    for field in model._meta.concrete_fields:
        field_map[field.name] = field
        field_map[field.attname] = field
    return field_map


def coerce(field, value):
    """Convierte un string de CSV al tipo que espera el campo."""
    if value == "":
        return None

    internal = field.get_internal_type()

    if internal == "BooleanField":
        return value in ("t", "True", "true", "1")
    if internal == "FloatField":
        return float(value)
    if internal in NUMERIC:
        return int(float(value))
    if internal in TEXT_LIMITED and field.max_length:
        return value[: field.max_length]
    return value


def read_rows(csv_path):
    with csv_path.open(newline="", encoding="utf-8") as handle:
        yield from csv.DictReader(handle)


def import_step(csv_name, model_label, skip_columns, auto_fields):
    csv_path = LEGACY_DIR / f"{csv_name}.csv"
    model = apps.get_model(model_label)

    if not csv_path.exists():
        print(f"  ! falta {csv_path}, se omite {model_label}")
        return 0, 0

    field_map = build_field_map(model)
    rows = list(read_rows(csv_path))
    objects = []
    pending_auto = []

    for row in rows:
        data = {}
        for column, value in row.items():
            if column in skip_columns:
                continue
            field = field_map.get(column)
            if field is None:
                continue
            if column in auto_fields:
                pending_auto.append((row.get("id"), column, value))
                continue
            coerced = coerce(field, value)
            if coerced is None and not field.null:
                # Deja que aplique el default del modelo en lugar de romper el NOT NULL
                continue
            data[column] = coerced
        objects.append(model(**data))

    created = model.objects.bulk_create(objects, ignore_conflicts=True)

    restored = 0
    for pk, column, value in pending_auto:
        if not value or pk is None:
            continue
        parsed = parse_datetime(value)
        if parsed is None:
            continue
        restored += model.objects.filter(pk=pk).update(**{column: parsed})

    return len(created), restored


def main():
    print(f"Importando desde {LEGACY_DIR}\n")
    for csv_name, model_label, skip_columns, auto_fields in STEPS:
        created, restored = import_step(csv_name, model_label, skip_columns, auto_fields)
        extra = f" ({restored} marcas de tiempo restauradas)" if restored else ""
        print(f"  {model_label:<32} {created:>4} filas{extra}")
    print("\nImportación terminada.")


if __name__ == "__main__":
    main()
