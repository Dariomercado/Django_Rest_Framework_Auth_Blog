from celery import shared_task

import logging
import redis
from django.conf import settings
from .models import PostAnalytics, Post, CategoryAnalytics, Category

logger = logging.getLogger(__name__)

redis_client = redis.StrictRedis(host=settings.REDIS_HOST, port=6379, db=0)

@shared_task
def increment_post_impressions(post_id):
    """Incrementa las impresiones del post asociado"""
    try:
        analytics, created = PostAnalytics.objects.get_or_create(post__id=post_id)
        analytics.increment_impression()
    except Exception as e:
        logger.info(f"Error incrementing impressions for post ID {post_id}: {str(e)}")


@shared_task
def increment_post_views_task(slug, ip_address):
    """Incrementa las vistas del post asociado"""
    try:
        post = Post.objects.get(slug=slug)
        post_analytics, _ = PostAnalytics.objects.get_or_create(post=post) #antes en vez de PostAnalytics.objects era PostAnalytics.postobjects
        post_analytics.increment_view(ip_address)
    except Exception as e:
        logger.info(f"Error incrementing views for post slug {slug}: {str(e)}")

@shared_task
def sync_impressions_to_db():
    """Sincroniza las impresiones almacenadas en Redis a la base de datos"""

    keys = redis_client.keys("post:impressions:*")
    for key in keys:
        try:
            post_id = key.decode('utf-8').split(":")[-1]

            #validar que el post existe
            try:
                category = Post.objects.get(id=post_id)
            except Post.DoesNotExist:
                logger.info(f"Post with id {post_id} does not exist. Skipping")
                continue
            #obtener impresiones de redis
            impressions = int (redis_client.get(key))
            if impressions == 0:
                redis_client.delete(key)
                continue
            
            #obtener y crear instancia de post analytics
            analytics, created = PostAnalytics.objects.get_or_create(post__id=post_id)
            analytics.impressions += impressions
            analytics.save()

            #incrementar la tasa de clics (CTR)
            analytics._update_click_through_rate()

            #eliminar la clave de redis despues de sincronizar
            redis_client.delete(key)  # Elimina la clave después de sincronizar
        except Exception as e:
            print(f"Error syncing impressions for {key}: {str(e)}")


@shared_task
def sync_category_impressions_to_db():
    """Sincroniza las impresiones almacenadas en Redis a la base de datos"""

    keys = redis_client.keys("category:impressions:*")
    for key in keys:
        try:
            #decodificar y extraer el id de la categoria desde la clave de redis
            category_id = key.decode('utf-8').split(":")[-1]

            #validar que la categoria existe
            try:
                category = Category.objects.get(id=category_id)
            except Category.DoesNotExist:
                logger.info(f"Category with id {category_id} does not exist. Skipping")
                continue
            #obtener impresiones de redis
            impressions = int (redis_client.get(key))
            if impressions == 0:
                redis_client.delete(key)
                continue

            #obtener y crear instancia de categoy analytics
            analytics, created = CategoryAnalytics.objects.get_or_create(category=category)

            #incrementar impresiones
            analytics.impressions += impressions
            analytics.save()

            #actualizar la tasa de clics (CTR)
            analytics._update_click_through_rate()

            #eliminar la clave de redis despues de sincronizar
            redis_client.delete(key)  # Elimina la clave después de sincronizar
        except Exception as e:
            print(f"Error syncing impressions for {key}: {str(e)}")
