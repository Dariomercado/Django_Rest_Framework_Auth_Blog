from celery import shared_task

import logging

from django_redis import get_redis_connection

from .models import PostAnalytics, Post, CategoryAnalytics, Category

logger = logging.getLogger(__name__)


def _redis_client():
    """Conexion Redis configurada, la misma que usa el cache.

    Antes se armaba `StrictRedis(host=REDIS_HOST, port=6379, db=0)`, sin TLS ni
    contraseña: contra Upstash no conectaba nunca. `get_redis_connection` toma
    `REDIS_URL` con su esquema, TLS y credenciales.
    """
    return get_redis_connection("default")


@shared_task
def increment_post_impressions(post_id):
    """
    Incrementa las impresiones del post asociado
    """
    try:
        analytics, created = PostAnalytics.objects.get_or_create(post_id=post_id)
        analytics.increment_impression()
    except Exception as e:
        logger.info(f"Error incrementing impressions for Post ID {post_id}: {str(e)}")


@shared_task
def increment_post_views_task(slug, ip_address, user=None):
    """
    Incrementa las vistas de un post.
    """
    try:
        post = Post.objects.get(slug=slug)
        post_analytics, _ = PostAnalytics.objects.get_or_create(post=post)
        post_analytics.increment_view(ip_address , user=user)
    except Post.DoesNotExist:
        logger.error(f"Post with slug {slug} does not exist.")
    except Exception as e:
        logger.error(f"Error incrementing views for Post slug {slug}: {str(e)}")


@shared_task
def sync_impressions_to_db():
    """
    Sincronizar las impresiones almacenadas en redis con la base de datos
    """
    try:
        redis_client = _redis_client()
        keys = list(redis_client.scan_iter("post:impressions:*"))
    except Exception as error:
        # Sin Redis accesible la tarea no tiene nada que sincronizar: se avisa
        # y termina, en lugar de dejar la excepcion para el worker.
        logger.warning(f"No se pudieron leer las impresiones desde Redis: {str(error)}")
        return

    for key in keys:
        try:
            post_id = key.decode("utf-8").split(":")[-1]

            # Validar que el post existe
            try:
                post = Post.objects.get(id=post_id)
            except Post.DoesNotExist:
                logger.info(f"Post with ID {post_id} does not exist. Skipping.")
                continue

            # Obtener impresiones de redis
            impressions = int(redis_client.get(key))
            if impressions == 0:
                redis_client.delete(key)
                continue
            
            # Obtener y crear instancia de category analytics
            analytics, created = PostAnalytics.objects.get_or_create(post=post)

            # Incrementar impresiones
            analytics.impressions += impressions
            analytics.save()

            # Incrementar la tasa de clics (CTR)
            analytics._update_click_through_rate()

            # Eliminar la clave de redis despues de sincronizar
            redis_client.delete(key)
        except Exception as e:
            print(f"Error syncing impressions for {key}: {str(e)}")


@shared_task
def sync_category_impressions_to_db():
    """
    Sincronizar las impresiones almacenadas en redis con la base de datos
    """
    try:
        redis_client = _redis_client()
        keys = list(redis_client.scan_iter("category:impressions:*"))
    except Exception as error:
        logger.warning(
            f"No se pudieron leer las impresiones de categorias desde Redis: {str(error)}"
        )
        return

    for key in keys:
        try:
            # Decodificar y extraer el ID de la categoría desde la clave Redis
            category_id = key.decode("utf-8").split(":")[-1]

            # Validar que la categoria existe
            try:
                category = Category.objects.get(id=category_id)
            except Category.DoesNotExist:
                logger.info(f"Category with ID {category_id} does not exist. Skipping.")
                continue
            
            # Obtener impresiones de redis
            impressions = int(redis_client.get(key))
            if impressions == 0:
                redis_client.delete(key)
                continue

            # Obtener y crear instancia de category analytics
            analytics, created = CategoryAnalytics.objects.get_or_create(category=category)

            # Incrementar impresiones
            analytics.impressions += impressions
            analytics.save()

            # Actualizar tasa de clics (CTR)
            analytics._update_click_through_rate()

            # Eliminar la clave de redis despues de sincronizar
            redis_client.delete(key)
        except Exception as e:
            print(f"Error syncing impressions for {key}: {str(e)}")