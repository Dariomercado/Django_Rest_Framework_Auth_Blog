from rest_framework_api.views import StandardAPIView
from rest_framework.exceptions import NotFound, APIException, ValidationError
from rest_framework import permissions, status
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page
from django.db.models import Q, F, Prefetch, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django_redis import get_redis_connection
from pprint import pprint
from bs4 import BeautifulSoup

import logging

from core.cache_utils import (
    cache_delete,
    cache_get,
    cache_set,
    delete_pattern,
    log_failure_once,
)
from core.permissions import HasValidAPIKey
from apps.media.keys import clean_metadata, clean_upload_key
from .models import (
    Post, 
    Heading, 
    PostAnalytics, 
    Category, 
    CategoryAnalytics, 
    PostView, 
    PostInteraction, 
    Comment,
    PostLike,
    PostShare
)
from .serializers import CategorySerializer, PostListSerializer, PostSerializer, HeadingSerializer, CategoryListSerializer, CommentSerializer
from utils.ip_utils import get_client_ip
from apps.authentication.models import UserAccount
from apps.media.models import Media
from utils.string_utils import sanitize_string, sanitize_html

from faker import Faker
import random
import uuid
from django.utils.text import slugify


logger = logging.getLogger(__name__)


def _increment_impressions(key_prefix, objects):
    """Incrementa los contadores `<key_prefix>:<id>` de cada objeto.

    Usa la misma conexion Redis que el cache (`get_redis_connection`), asi que
    respeta `REDIS_URL` con su TLS y contraseña. El cliente anterior armaba
    `StrictRedis(host=settings.REDIS_HOST, port=6379, db=0)` y en produccion no
    conectaba nunca.

    Es best-effort: un contador caido se avisa una sola vez y el listado sigue
    respondiendo. Antes, un `incr` fallido tumbaba el endpoint.
    """
    try:
        client = get_redis_connection("default")
        for obj in objects:
            client.incr(f"{key_prefix}:{obj.id}")
    except Exception as error:
        log_failure_once("incr", error)


class CategoriesListView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def get(self,request):

        categories = Category.objects.all()

        serialized_categories = CategoryListSerializer(categories, many=True).data

        return self.response(serialized_categories)
    

class DetailCategoryView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def get(self, request):
        """
        Obtener la informacion de una categoria
        """

        slug = request.query_params.get('slug', None)

        if not slug:
            raise ValueError("Slug parameter must be provided")

        try:
            category = Category.objects.get(slug=slug)
        except Category.DoesNotExist:
            raise NotFound(detail=f"No category found for {slug}")
        
        serialized_category = CategorySerializer(category).data

        return self.response(serialized_category)


class DetailPostView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def get(self, request):
        """
        Obtener la informacion de un post
        """

        slug = request.query_params.get('slug', None)

        if not slug:
            raise ValueError("Slug parameter must be provided")

        try:
            post = Post.objects.get(slug=slug)
        except Post.DoesNotExist:
            raise NotFound(detail=f"No post found for {slug}")
        
        serialized_post = PostSerializer(post, context={'request': request}).data

        return self.response(serialized_post)
    

class PostAuthorViews(StandardAPIView):
    permission_classes = [HasValidAPIKey, permissions.IsAuthenticated]

    def get(self, request):
        """
        Enlistar los posts de un autor
        """
        user = request.user
        # `403 Forbidden` es el semantico correcto: el customer esta
        # autenticado pero no autorizado. El frontend lo muestra como estado
        # sin toast porque `usePostsAuthor` lo sabe traducir.
        if user.role == 'customer':
            return self.response(
                "You do not have permission to view or create posts", status=status.HTTP_403_FORBIDDEN
            )
        
        posts = Post.objects.filter(user=user)
        # Un autor nuevo sin publicaciones es un estado normal, no un error:
        # el listado vacio llega con 200 y el frontend no muestra un toast.
        serialized_posts = PostListSerializer(posts, many=True).data

        return self.paginate(request, serialized_posts)

    def post(self, request):
        """
        Crear un post para un autor
        """
        user = request.user
        if user.role == 'customer':
            return self.error("You do not have permission to create posts")

        # Validar campos obligatorios
        required_fields = ["title", "content", "slug", "category"]
        missing_fields = [
            field for field in required_fields if not request.data.get(field)
        ]
        if missing_fields:
            return self.error(f"Missing required fields: {', '.join(missing_fields)}")

        # Obtener parametros
        title = sanitize_string(request.data.get('title', None))
        description = sanitize_string(request.data.get('description', ""))
        content = sanitize_html(request.data.get('content', None))        
        post_status = sanitize_string(request.data.get('status', 'draft'))        

        # Thumbnail params
        thumbnail_name = request.data.get("thumbnail_name", None)
        thumbnail_size = request.data.get("thumbnail_size", None)
        thumbnail_type = request.data.get("thumbnail_type", None)
        thumbnail_key = request.data.get("thumbnail_key", None)
        thumbnail_order = request.data.get("thumbnail_order", 0)
        thumbnail_media_type = request.data.get("thumbnail_media_type", 'image')

        # La clave la elige el cliente al pedir la URL prefirmada: se valida que
        # caiga en su propia carpeta antes de persistir nada.
        if thumbnail_key:
            try:
                thumbnail_key = clean_upload_key(
                    thumbnail_key, user.username, "posts"
                )
                thumbnail_name = clean_metadata(thumbnail_name)
                thumbnail_size = clean_metadata(thumbnail_size)
                thumbnail_type = clean_metadata(thumbnail_type)
            except ValueError as error:
                return self.error(str(error), status=status.HTTP_400_BAD_REQUEST)

        # Other params
        keywords = sanitize_string(request.data.get("keywords", ""))
        slug = slugify(request.data.get("slug", None))
        category_slug = slugify(request.data.get("category", None))

        # Validar existencia de la categoría
        try:
            category = Category.objects.get(slug=category_slug)
        except Category.DoesNotExist:
            return self.error(
                f"Category '{category_slug}' does not exist.", status=400
            )
        
        try:
            post = Post.objects.create(
                user=user,
                title=title,
                description=description,
                content=content,
                keywords=keywords,
                slug=slug,
                category=category,
                status=post_status
            )

            if thumbnail_key:
                thumbnail = Media.objects.create(
                    order=thumbnail_order,
                    name=thumbnail_name,
                    size=thumbnail_size,
                    type=thumbnail_type,
                    key=thumbnail_key,
                    media_type=thumbnail_media_type
                )

                post.thumbnail = thumbnail
                post.save()

            # Procesar encabezados dinámicamente desde el contenido HTML
            soup = BeautifulSoup(content, "html.parser")
            headings = soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])
            
            for order, heading in enumerate(headings, start=1):
                level = int(heading.name[1])  # Extract the level from 'h1', 'h2', etc.
                Heading.objects.create(
                    post=post,
                    title=heading.get_text(strip=True),
                    slug=slugify(heading.get_text(strip=True)),
                    level=level,
                    order=order,
                )

        except Exception:
            logger.exception("Fallo la creacion del post del autor %s", user.username)
            return self.error("An error occurred while creating the post")
        
        return self.response(
            f"Post '{post.title}' created successfully. It will be showed in a few minutes",
            status=status.HTTP_201_CREATED
        )

    def put(self, request):
        """
        Actualizar un post para un autor
        """
        user = request.user
        if user.role == 'customer':
            return self.error("You do not have permission to edit posts")
        
        post_slug = request.data.get("post_slug", None)
        title = sanitize_string(request.data.get('title', None))
        description = sanitize_string(request.data.get('description', ""))
        content = sanitize_html(request.data.get('content', None))        
        post_status = sanitize_string(request.data.get('status', 'draft'))   
        keywords = sanitize_string(request.data.get('keywords', ""))
        slug = slugify(request.data.get("slug", None))
        category_slug = slugify(request.data.get("category", None))

        thumbnail_name = request.data.get("thumbnail_name", None)
        thumbnail_size = request.data.get("thumbnail_size", None)
        thumbnail_type = request.data.get("thumbnail_type", None)
        thumbnail_key = request.data.get("thumbnail_key", None)
        thumbnail_order = request.data.get("thumbnail_order", 0)
        thumbnail_media_type = request.data.get("thumbnail_media_type", 'image')

        # Misma regla que en la creacion: la miniatura tiene que ser del autor.
        if thumbnail_key:
            try:
                thumbnail_key = clean_upload_key(
                    thumbnail_key, user.username, "posts"
                )
                thumbnail_name = clean_metadata(thumbnail_name)
                thumbnail_size = clean_metadata(thumbnail_size)
                thumbnail_type = clean_metadata(thumbnail_type)
            except ValueError as error:
                return self.error(str(error), status=status.HTTP_400_BAD_REQUEST)

        try:
            post = Post.objects.get(slug=post_slug, user=user)
        except Post.DoesNotExist:
            raise NotFound(detail=f"Post {post_slug} does not exist")
        
        try:
            category = Category.objects.get(slug=category_slug)
        except Category.DoesNotExist:
            return self.error(
                f"Category '{category_slug}' does not exist.", status=400
            )
        
        # Verificar si el slug ya existe en otro post
        existing_post = Post.objects.filter(slug=slug).exclude(id=post.id).first()
        if existing_post:
            return self.error(f"The slug '{slug}' is already in use by another post")
        
        post.title=title
        post.description = description
        post.content = content
        post.status = post_status
        post.keywords = keywords
        post.slug = slug
        post.category=category

        if thumbnail_key:
            thumbnail = Media.objects.create(
                order=thumbnail_order,
                name=thumbnail_name,
                size=thumbnail_size,
                type=thumbnail_type,
                key=thumbnail_key,
                media_type=thumbnail_media_type
            )

            post.thumbnail = thumbnail

        # Procesar encabezados dinámicamente desde el contenido HTML
        soup = BeautifulSoup(content, "html.parser")
        headings = soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])

        # Borrar los headings actuales del post
        Heading.objects.filter(post=post).delete()
        
        for order, heading in enumerate(headings, start=1):
            level = int(heading.name[1])  # Extract the level from 'h1', 'h2', etc.
            Heading.objects.create(
                post=post,
                title=heading.get_text(strip=True),
                slug=slugify(heading.get_text(strip=True)),
                level=level,
                order=order,
            )

        post.save()

        serialized_post = PostSerializer(post, context={'request': request}).data

        return self.response(serialized_post)

    def delete(self, request):
        """
        Borrar un post para un autor
        """

        user = request.user
        if user.role == 'customer':
            return self.error("You do not have permission to create posts")
        
        post_slug = request.query_params.get("slug", None)
        if not post_slug:
            raise NotFound(detail="Post slug must be provided.")
        
        try:
            post = Post.objects.get(slug=post_slug, user=user)
        except Post.DoesNotExist:
            raise NotFound(f"Post {post_slug} does not exist.")
        
        post.delete()

        # Invalidar caché relacionado con este post
        self._invalidate_post_list_cache()
        self._invalidate_post_detail_cache(post_slug)
        
        return self.response(f"Post with slug {post_slug} deleted successully.")

    def _invalidate_post_list_cache(self):
        """
        Invalida las claves de caché relacionadas con la lista de posts.
        """
        # SCAN y no KEYS: el comando KEYS está bloqueado por ACL en proveedores
        # gestionados (Upstash) y esta invalidación devolvía 500 en producción.
        delete_pattern("post_list:*")
    
    def _invalidate_post_detail_cache(self, slug):
        """
        Invalida el cache del post.
        """
        cache_key = f"post_detail:{slug}"
        cache_delete(cache_key)


class PostListView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def get(self, request, *args, **kwargs):
        try:
            # Parametros de solicitud
            search = request.query_params.get("search", "").strip()
            sorting = request.query_params.get("sorting", None)
            ordering = request.query_params.get("ordering", None)
            author = request.query_params.get("author", None)
            is_featured = request.query_params.get("is_featured", None)
            categories = request.query_params.getlist("categories", [])
            page = request.query_params.get("p", "1")

            # Construir clave de cache para resultados paginados
            cache_key = f"post_list:{search}:{sorting}:{ordering}:{author}:{categories}:{is_featured}:{page}"
            cached_posts = cache_get(cache_key)
            if cached_posts:
                # Serializar los datos del caché
                serialized_posts = PostListSerializer(cached_posts, many=True).data
                # Incrementar impresiones en Redis para los posts del caché
                _increment_impressions("post:impressions", cached_posts)
                return self.paginate(request, serialized_posts)

            # Consulta inicial optimizada con nombres de anotación únicos
            posts = Post.postobjects.all().select_related("category").annotate(
                analytics_views=Coalesce(F("post_analytics__views"), Value(0)),
                analytics_likes=Coalesce(F("post_analytics__likes"), Value(0)),
                analytics_comments=Coalesce(F("post_analytics__comments"), Value(0)),
                analytics_shares=Coalesce(F("post_analytics__shares"), Value(0)),
            )
            
            # Filtrar por autor
            if author:
                posts = posts.filter(user__username=author)

            # Si no hay posts del autor, responder inmediatamente
            if not posts.exists():
                raise NotFound(detail=f"No posts found for author: {author}")
            
            # Filtrar por busqueda
            if search:
                posts = posts.filter(
                    Q(title__icontains=search) |
                    Q(description__icontains=search) |
                    Q(content__icontains=search) |
                    Q(keywords__icontains=search) |
                    Q(category__name__icontains=search)
                )
            
            # Filtrar por categoria
            if categories:
                category_queries = Q()
                for category in categories:
                    # Check if category is a valid uuid
                    try:
                        uuid.UUID(category)
                        uuid_query = (
                            Q(category__id=category)
                        )
                        category_queries |= uuid_query
                    except ValueError:
                        slug_query = (
                            Q(category__slug=category)
                        )
                        category_queries |= slug_query
                posts = posts.filter(category_queries)
            
            # Filtrar por posts destacados
            if is_featured:
                # Convertir el valor del parámetro a booleano
                is_featured = is_featured.lower() in ['true', '1', 'yes']
                posts = posts.filter(featured=is_featured)
            
            # Ordenamiento
            if sorting:
                if sorting == "newest":
                    posts = posts.order_by("-created_at")
                elif sorting == 'az':
                    posts = posts.order_by("title")
                elif sorting == 'za':
                    posts = posts.order_by("-title")
                elif sorting == "recently_updated":
                    posts = posts.order_by("-updated_at")
                elif sorting == "most_viewed":
                    posts = posts.order_by("-analytics_views") 

            # if ordering:

            # Guardar los objetos en el caché
            cache_set(cache_key, posts, timeout=60 * 5)

            # Serializar los datos para la respuesta
            serialized_posts = PostListSerializer(posts, many=True).data

            # Incrementar impresiones en Redis
            _increment_impressions("post:impressions", posts)

            return self.paginate(request, serialized_posts)
        except NotFound:
            return self.response([], status=status.HTTP_404_NOT_FOUND)
        except Exception:
            logger.exception("Fallo el listado de posts")
            raise APIException(detail="An unexpected error occurred")


class PostDetailView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def get(self, request):
        ip_address = get_client_ip(request)
        slug = request.query_params.get("slug")
        user = request.user if request.user.is_authenticated else None

        if not slug:
            raise NotFound(detail="A valid slug must be provided")

        try:
            # Verificar si los datos están en caché
            cache_key = f"post_detail:{slug}"
            cached_post = cache_get(cache_key)
            if cached_post:
                serialized_post = PostSerializer(cached_post, context={'request': request}).data
                self._register_view_interaction(cached_post, ip_address, user)
                return self.response(serialized_post)

            # Si no está en caché, obtener el post de la base de datos
            post = Post.objects.get(slug=slug)

            serialized_post = PostSerializer(post, context={'request': request}).data

            # Guardar en el caché
            cache_set(cache_key, post, timeout=60 * 5)

            # Registrar interaccion
            self._register_view_interaction(post, ip_address, user)
            

        except Post.DoesNotExist:
            raise NotFound(detail="The requested post does not exist")
        except APIException:
            # Un 404 o un 400 ya tiene su contrato: convertirlo en 500 lo rompe.
            raise
        except Exception:
            logger.exception("Fallo el detalle del post %s", slug)
            raise APIException(detail="An unexpected error occurred")

        return self.response(serialized_post)

    def _register_view_interaction(self, post, ip_address, user):
        """
        Registra la interacción de tipo 'view', maneja incrementos de vistas únicas 
        y totales, y actualiza PostAnalytics.
        """
        # Verifica si esta IP y usuario ya registraron una vista única
        if not PostView.objects.filter(post=post, ip_address=ip_address, user=user).exists():
            # Crea un registro de vista unica
            PostView.objects.create(post=post, ip_address=ip_address, user=user)

            try:
                PostInteraction.objects.create(
                    user=user,
                    post=post,
                    interaction_type="view",
                    ip_address=ip_address,
                )
            except Exception as e:
                raise ValueError(f"Error creeating PostInteraction: {e}")

            analytics, _ = PostAnalytics.objects.get_or_create(post=post)
            analytics.increment_metric('views')
        

class PostHeadingsView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def get(self,request):
        post_slug = request.query_params.get("slug")
        heading_objects = Heading.objects.filter(post__slug = post_slug)
        serialized_data = HeadingSerializer(heading_objects, many=True).data
        return self.response(serialized_data)
    

class IncrementPostClickView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def post(self, request):
        """
        Incrementa el contador de clics de un post basado en su slug.
        """
        data = request.data

        try:
            post = Post.postobjects.get(slug=data['slug'])
        except Post.DoesNotExist:
            raise NotFound(detail="The requested post does not exist")
        
        try:
            post_analytics, created = PostAnalytics.objects.get_or_create(post=post)
            # `PostAnalytics` no tiene `increment_click`: su unica puerta es
            # `increment_metric`, igual que en el detalle del post.
            post_analytics.increment_metric("clicks")
        except Exception:
            logger.exception("Fallo el incremento de clics del post %s", post.slug)
            raise APIException(detail="An error ocurred while updating post analytics")

        return self.response({
            "message": "Click incremented successfully",
            "clicks": post_analytics.clicks
        })


class CategoryListView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def get(self, request):

        try:
            # Parametros de solicitud
            parent_slug = request.query_params.get("parent_slug", None)
            ordering = request.query_params.get("ordering", None)
            sorting = request.query_params.get("sorting", None)
            search = request.query_params.get("search", "").strip()
            page = request.query_params.get("p", "1")

            # Construir clave de cache para resultados paginados
            cache_key = f"category_list:{page}:{ordering}:{sorting}:{search}:{parent_slug}"
            cached_categories = cache_get(cache_key)
            if cached_categories:
                # Serializar los datos del caché
                serialized_categories = CategoryListSerializer(cached_categories, many=True).data
                # Incrementar impresiones en Redis para los posts del caché
                _increment_impressions("category:impressions", cached_categories)
                return self.paginate(request, serialized_categories)

            # Consulta inicial optimizada
            if parent_slug:
                categories = Category.objects.filter(parent__slug=parent_slug).prefetch_related(
                    Prefetch("category_analytics", to_attr="analytics_cache")
                )
            else:
                # Si no especificamos un parent_slug buscamos las categorias padre
                categories = Category.objects.filter(parent__isnull=True).prefetch_related(
                    Prefetch("category_analytics", to_attr="analytics_cache")
                )

            if not categories.exists():
                raise NotFound(detail="No categories found.")
            
            # Filtrar por busqueda
            if search != "":
                categories = categories.filter(
                    Q(name__icontains=search) |
                    Q(slug__icontains=search) |
                    Q(title__icontains=search) |
                    Q(description__icontains=search)
                )
            
            # Ordenamiento
            if sorting:
                if sorting == 'newest':
                    categories = categories.order_by("-created_at")
                elif sorting == 'recently_updated':
                    categories = categories.order_by("-updated_at")
                elif sorting == 'most_viewed':
                    categories = categories.annotate(popularity=F("analytics_cache__views")).order_by("-popularity")

            if ordering:
                if ordering == 'az':
                    posts = posts.order_by("name")
                if ordering == 'za':
                    posts = posts.order_by("-name")

            # Guardar los objetos en el caché
            cache_set(cache_key, categories, timeout=60 * 5)

            # Serializacion
            serialized_categories = CategoryListSerializer(categories, many=True).data

            # Incrementar impresiones en Redis
            _increment_impressions("category:impressions", categories)

            return self.paginate(request, serialized_categories)
        except Exception:
            logger.exception("Fallo el listado de categorias")
            raise APIException(detail="An unexpected error occurred")


class CategoryDetailView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def get(self, request):

        try:
            # Obtener parametros
            slug = request.query_params.get("slug", None)
            page = request.query_params.get("p", "1")

            if not slug:
                return self.error("Missing slug parameter")
            
            # Construir cache
            cache_key = f"category_posts:{slug}:{page}"
            cached_posts = cache_get(cache_key)
            if cached_posts:
                # Serializar los datos del caché
                serialized_posts = PostListSerializer(cached_posts, many=True).data
                # Incrementar impresiones en Redis para los posts del caché
                _increment_impressions("post:impressions", cached_posts)
                return self.paginate(request, serialized_posts)

            # Obtener la categoria por slug
            category = get_object_or_404(Category, slug=slug)

            # Obtener los posts que pertenecen a esta categoria
            posts = Post.postobjects.filter(category=category).select_related("category").prefetch_related(
                Prefetch("post_analytics", to_attr="analytics_cache")
            )
            
            if not posts.exists():
                raise NotFound(detail=f"No posts found for category '{category.name}'")
            
            # Guardar los objetos en el caché
            cache_set(cache_key, posts, timeout=60 * 5)

            # Serializar los posts
            serialized_posts = PostListSerializer(posts, many=True).data

            # Incrementar impresiones en Redis
            _increment_impressions("post:impressions", posts)

            return self.paginate(request, serialized_posts)
        except APIException:
            raise
        except Exception:
            logger.exception("Fallo el listado de posts de la categoria %s", slug)
            raise APIException(detail="An unexpected error occurred")


class IncrementCategoryClickView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def post(self, request):
        """
        Incrementa el contador de clics de una categoria basado en su slug.
        """
        data = request.data

        try:
            category = Category.objects.get(slug=data['slug'])
        except Category.DoesNotExist:
            raise NotFound(detail="The requested category does not exist")
        
        try:
            category_analytics, created = CategoryAnalytics.objects.get_or_create(category=category)
            category_analytics.increment_click()
        except Exception:
            logger.exception(
                "Fallo el incremento de clics de la categoria %s", category.slug
            )
            raise APIException(detail="An error ocurred while updating category analytics")

        return self.response({
            "message": "Click incremented successfully",
            "clicks": category_analytics.clicks
        })


class ListPostCommentsView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def get(self, request):

        post_slug = request.query_params.get("slug", None)
        page = request.query_params.get("p", "1")

        if not post_slug:
            raise NotFound(detail="A valid post slug must be provided")
        
        # Definir clave cache
        cache_key = f"post_comments:{post_slug}:{page}"
        cached_comments = cache_get(cache_key)
        if cached_comments:
            return self.paginate(request, cached_comments)
        
        try:
            post = Post.objects.get(slug=post_slug)
        except Post.DoesNotExist:
            raise ValueError(f"Post: {post_slug} does not exist")
        
        # Obtener solo los comentarios principales
        comments = Comment.objects.filter(post=post, parent=None)

        serialized_comments = CommentSerializer(comments, many=True).data

        # Guardar clave en el índice
        cache_index_key = f"post_comments_cache_keys:{post_slug}"
        cache_keys = cache_get(cache_index_key, [])
        cache_keys.append(cache_key)
        cache_set(cache_index_key, cache_keys, timeout=60 * 5)

        # Almacenar los datos en caché
        cache_set(cache_key, serialized_comments, timeout=60 * 5)

        return self.paginate(request, serialized_comments)


class PostCommentViews(StandardAPIView):
    permission_classes = [HasValidAPIKey, permissions.IsAuthenticated]
    
    def post(self, request):
        """
        Crear un comentario para un post
        """
        # Obtener parametros
        post_slug = request.data.get("slug", None)
        user = request.user
        ip_address = get_client_ip(request)
        content = sanitize_html(request.data.get("content", None))

        if not post_slug:
            raise NotFound(detail="A valid post slug must be provided")
        
        try:
            post = Post.objects.get(slug=post_slug)
        except Post.DoesNotExist:
            raise NotFound(detail=f"Post: {post_slug} does not exist")
        
        # Crear comentario
        comment = Comment.objects.create(
            user=user,
            post=post,
            content=content,
        )

        # Invalidar el cache de comentarios para el post
        self._invalidate_post_comments_cache(post_slug)

        # Actualizar interaccion de post
        self._register_comment_interaction(comment, post, ip_address, user)

        return self.response(f"Comment created for post {post.title}")
    
    def put(self, request):
        """
        Modificar un comentario
        """
        # Obtener parametros
        comment_id = request.data.get("comment_id", None)
        content = sanitize_html(request.data.get("content", None))

        if not comment_id:
            raise NotFound(detail="A valid comment id must be provided")
        
        try:
            comment = Comment.objects.get(id=comment_id, user=request.user)
        except Comment.DoesNotExist:
            raise NotFound(detail=f"Comment with id: {comment_id} does not exist")
        
        comment.content = content
        comment.save()

        # Invalidar el cache de comentarios para el post
        self._invalidate_post_comments_cache(comment.post.slug)

        if comment.parent and comment.parent.replies.exists():
            self._invalidate_comment_replies_cache(comment.parent.id)

        return self.response("Comment content updated successfully")
    
    def delete(self, request):
        """
        Borrar un comentario
        """
        comment_id = request.query_params.get("comment_id", None)

        if not comment_id:
            raise NotFound(detail="A valid comment id must be provided")
        
        try:
            comment = Comment.objects.get(id=comment_id, user=request.user)
        except Comment.DoesNotExist:
            raise NotFound(detail=f"Comment with id: {comment_id} does not exist")
        
        post = comment.post
        post_analytics, _ = PostAnalytics.objects.get_or_create(post=post)

        if comment.parent and comment.parent.replies.exists():
            self._invalidate_comment_replies_cache(comment.parent.id)

        comment.delete()

        # Actualizar metricas
        comments_count = Comment.objects.filter(post=post, is_active=True).count()

        post_analytics.comments = comments_count
        post_analytics.save()

        # Invalidar el cache de comentarios para el post
        self._invalidate_post_comments_cache(post.slug)

        return self.response("Comment deleted successfully")
    
    def _register_comment_interaction(self, comment, post, ip_address, user):

        PostInteraction.objects.create(
            user=user,
            post=post,
            interaction_type="comment",
            comment=comment,
            ip_address=ip_address
        )

        analytics, _ = PostAnalytics.objects.get_or_create(post=post)
        analytics.increment_metric("comments")

    def _invalidate_post_comments_cache(self, post_slug):
        """
        Invalida todas las claves de caché relacionadas con los comentarios de un post.
        """
        # definir clave cache
        cache_index_key = f"post_comments_cache_keys:{post_slug}"
        cache_keys = cache_get(cache_index_key, [])

        # Eliminar cada clave almacenada en el indice
        for key in cache_keys:
            cache_delete(key)

        # Limpiar el indice de claves
        cache_delete(cache_index_key)

    def _invalidate_comment_replies_cache(self, comment_id):
        """
        Invalida todas las claves de caché relacionadas con las respuestas de un comentario.
        """
        cache_index_key = f"comment_replies_cache_keys:{comment_id}"
        cache_keys = cache_get(cache_index_key, [])

        for key in cache_keys:
            cache_delete(key)

        cache_delete(cache_index_key)


class ListCommentRepliesView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def get(self, request):

        comment_id = request.query_params.get("comment_id")
        page = request.query_params.get("p", "1")

        if not comment_id:
            raise NotFound(detail="A valid comment_id must be provided")
        
        # Definir la clave cache
        cache_key = f"comment_replies:{comment_id}:{page}"
        cached_replies = cache_get(cache_key)
        if cached_replies:
            return self.paginate(request, cached_replies)
        
        # Obtener el comentario padre
        try:
            parent_comment = Comment.objects.get(id=comment_id)
        except Comment.DoesNotExist:
            raise NotFound(detail=f"Comment with id: {comment_id} does not exist")
        
        # Filtrar las respuestas activas del comentario padre
        replies = parent_comment.replies.filter(is_active=True).order_by("-created_at")

        # Serializar respuesta
        serialized_replies = CommentSerializer(replies, many=True).data

        # Registrar la clave en el índice de caché
        self._register_comment_reply_cache_key(comment_id, cache_key)

        # Guardar las respuestas en el caché
        cache_set(cache_key, serialized_replies, timeout=60 * 5)

        return self.paginate(request, serialized_replies)
    
    def _register_comment_reply_cache_key(self, comment_id, cache_key):
        """
        Registrar claves de caché relacionadas con las respuestas de un comentario.
        """
        cache_index_key = f"comment_replies_cache_keys:{comment_id}"
        cache_keys = cache_get(cache_index_key, [])
        if cache_key not in cache_keys:
            cache_keys.append(cache_key)
        cache_set(cache_index_key, cache_keys, timeout=60 * 5)

    
class CommentReplyViews(StandardAPIView):
    permission_classes = [HasValidAPIKey, permissions.IsAuthenticated]

    def post(self, request):

        # Obtener parametros
        comment_id = request.data.get("comment_id")
        user = request.user
        ip_address = get_client_ip(request)
        content = sanitize_html(request.data.get("content", None))

        if not comment_id:
            raise NotFound(detail="A valid comment_id must be provided")

        # Obtener el comentario padre
        try:
            parent_comment = Comment.objects.get(id=comment_id)
        except Comment.DoesNotExist:
            raise NotFound(detail=f"Comment with id: {comment_id} does not exist")
        
        # Crear el reply
        comment = Comment.objects.create(
            user=user,
            post=parent_comment.post,
            parent=parent_comment,
            content=content,
        )

        # Invalidar caché de respuestas
        self._invalidate_comment_replies_cache(comment_id)

        # Actualiizar metricas
        self._register_comment_interaction(comment, comment.post, ip_address, user)

        return self.response("Comment reply created successfully")

    def _register_comment_interaction(self, comment, post, ip_address, user):

        PostInteraction.objects.create(
            user=user,
            post=post,
            interaction_type="comment",
            comment=comment,
            ip_address=ip_address
        )

        analytics, _ = PostAnalytics.objects.get_or_create(post=post)
        analytics.increment_metric("comments")

    def _invalidate_comment_replies_cache(self, comment_id):
        """
        Invalida todas las claves de caché relacionadas con las respuestas de un comentario.
        """
        cache_index_key = f"comment_replies_cache_keys:{comment_id}"
        cache_keys = cache_get(cache_index_key, [])

        for key in cache_keys:
            cache_delete(key)

        cache_delete(cache_index_key)


class PostLikeViews(StandardAPIView):
    permission_classes = [HasValidAPIKey, permissions.IsAuthenticated]

    def post(self, request):
        """
        Crear un 'like' para un post.
        """
        post_slug = request.data.get("slug", None)
        user = request.user

        ip_address = get_client_ip(request)

        if not post_slug:
            raise NotFound(detail="A valid post slug must be provided")
        
        try:
            post = Post.objects.get(slug=post_slug)
        except Post.DoesNotExist:
            raise NotFound(detail=f"Post: {post_slug} does not exist")
        
        # Verificar si el usuario ya ha dado like al post
        if PostLike.objects.filter(post=post, user=user).exists():
            raise ValidationError(detail="You have already liked this post.")
        
        # Crear 'like'
        PostLike.objects.create(post=post, user=user)

        # Registrar interacción
        PostInteraction.objects.create(
            user=user,
            post=post,
            interaction_type="like",
            ip_address=ip_address
        )

        # Incrementar métricas
        analytics, _ = PostAnalytics.objects.get_or_create(post=post)
        analytics.increment_metric("likes")

        return self.response(f"You have liked the post: {post.title}")
    
    def delete(self, request):
        """
        Eliminar un 'like' de un post.
        """
        post_slug = request.query_params.get("slug", None)
        user = request.user

        if not post_slug:
            raise NotFound(detail="A valid post slug must be provided")

        try:
            post = Post.objects.get(slug=post_slug)
        except Post.DoesNotExist:
            raise NotFound(detail=f"Post with slug: {post_slug} does not exist")
        
        # Verificar si el usuario ha dado like al post
        try:
            like = PostLike.objects.get(post=post, user=user)
        except PostLike.DoesNotExist:
            raise ValidationError(detail="You have not liked this post.")
        
        # Eliminar 'like'
        like.delete()

        # Actualizar métricas
        analytics, _ = PostAnalytics.objects.get_or_create(post=post)
        analytics.likes = PostLike.objects.filter(post=post).count()
        analytics.save()

        return self.response(f"You have unliked the post: {post.title}")


class PostShareView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def post(self, request):
        """
        Maneja la acción de compartir un post.
        """
        # Obtener parámetros
        post_slug = request.data.get("slug", None)
        platform = request.data.get("platform", "other").lower()
        user = request.user if request.user.is_authenticated else None
        ip_address = get_client_ip(request)

        if not post_slug:
            raise NotFound(detail="A valid post slug must be provided")
        
        try:
            post = Post.objects.get(slug=post_slug)
        except Post.DoesNotExist:
            raise NotFound(detail=f"Post: {post_slug} does not exist")

        # Verificar que la plataforma es válida
        valid_platforms = [choice[0] for choice in PostShare._meta.get_field("platform").choices]
        if platform not in valid_platforms:
            raise ValidationError(detail=f"Invalid platform. Valid options are: {', '.join(valid_platforms)}")
        
        # Crear un registro de 'share'
        PostShare.objects.create(
            post=post,
            user=user,
            platform=platform
        )

        # Registrar interacción
        PostInteraction.objects.create(
            user=user,
            post=post,
            interaction_type="share",
            ip_address=ip_address
        )

        # Actualizar métricas
        analytics, _ = PostAnalytics.objects.get_or_create(post=post)
        analytics.increment_metric("shares")

        return self.response(f"Post '{post.title}' shared successfully on {platform.capitalize()}")


class GenerateFakePostsView(StandardAPIView):

    def get(self,request):
        # Configurar Faker
        fake = Faker()

        # Obtener todas las categorías existentes
        categories = list(Category.objects.all())

        if not categories:
            return self.response("No hay categorías disponibles para asignar a los posts", 400)

        posts_to_generate = 100  # Número de posts ficticios a generar
        status_options = ["draft", "published"]

        for _ in range(posts_to_generate):
            title = fake.sentence(nb_words=6)  # Generar título aleatorio
            user = UserAccount.objects.get(username="SoloPython")
            post = Post(
                id=uuid.uuid4(),
                user=user,
                title=title,
                description=fake.sentence(nb_words=12),
                content=fake.paragraph(nb_sentences=5),
                keywords=", ".join(fake.words(nb=5)),
                slug=slugify(title),  # Generar slug a partir del título
                category=random.choice(categories),  # Asignar una categoría aleatoria
                status=random.choice(status_options),
            )
            post.save()

        return self.response(f"{posts_to_generate} posts generados exitosamente.")
    

class GenerateFakeAnalyticsView(StandardAPIView):

    def get(self, request):
        fake = Faker()

        # Obtener todos los posts existentes
        posts = Post.objects.all()

        if not posts:
            return self.response({"error": "No hay posts disponibles para generar analíticas"}, status=400)

        analytics_to_generate = len(posts)  # Una analítica por post

        # Generar analíticas para cada post
        for post in posts:
            views = random.randint(50, 1000)  # Número aleatorio de vistas
            impressions = views + random.randint(100, 2000)  # Impresiones >= vistas
            clicks = random.randint(0, views)  # Los clics son <= vistas
            avg_time_on_page = round(random.uniform(10, 300), 2)  # Tiempo promedio en segundos
            
            # Crear o actualizar analíticas para el post
            analytics, created = PostAnalytics.objects.get_or_create(post=post)
            analytics.views = views
            analytics.impressions = impressions
            analytics.clicks = clicks
            analytics.avg_time_on_page = avg_time_on_page
            analytics._update_click_through_rate()  # Recalcular el CTR
            analytics.save()

        return self.response({"message": f"Analíticas generadas para {analytics_to_generate} posts."})