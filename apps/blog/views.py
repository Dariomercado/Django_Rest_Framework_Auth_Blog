from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.views import APIView
from rest_framework_api.views import StandardAPIView
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.exceptions import NotFound, APIException
import redis
from django.conf import settings
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page
from django.core.cache import cache
from django.db.models import Q, F, Prefetch
from django.shortcuts import get_object_or_404

from core.permissions import HasValidAPIKey
from .models import Post, Heading, PostAnalytics, Category, CategoryAnalytics
from .serializers import PostListSerializer, PostSerializer, HeadingSerializer, CategoryListSerializer

from .utils import get_client_ip
from .tasks import increment_post_views_task
#from .tasks import increment_post_impressions

from faker import Faker
import random
import uuid
from django.utils.text import slugify


redis_client = redis.StrictRedis(host=settings.REDIS_HOST, port=6379, db=0)

#class PostListView(ListAPIView):
#...    queryset = Post.objects.all()
#...    serializer_class = PostListSerializer

class PostListView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def get(self, request, *args, **kwargs):
        try:
            search = request.query_params.get("search", "").strip()
            sorting = request.query_params.get("sorting", None)
            ordering = request.query_params.get("ordering", None)
            categories = request.query_params.getlist("category", [])
            page = request.query_params.get("p", "1")

            # construir clave de cache para resultados paginados
            cache_key = f"post_list:{search}:{sorting}:{ordering}:{categories}:{page}"
            cached_posts = cache.get(cache_key)

            if cached_posts:
                #serializar los datos de cache
                #serializamos porque hacemos uso de el objeto media que se encarga de obtener de AWS las imagenes y el url que expira queremos que se refresque
                serialized_posts = PostListSerializer(cached_posts, many=True).data 
                # Incrementar impresiones en Redis para los posts de cache
                for post in cached_posts:
                    redis_client.incr(f"post:impressions:{post.id}")
                return self.paginate(request, serialized_posts)
            
            #consulta inicial optimizada
            posts = Post.postobjects.all().select_related("category").prefetch_related(
                Prefetch("post_analytics", to_attr="analytics_cache")
            )

            if not posts.exists():
                raise NotFound(detail="No posts found")


            #filtro por busqueda
            if search != "":
                posts = posts.filter(
                    Q(title__icontains=search)|
                    Q(description__icontains=search)|
                    Q(content__icontains=search)|
                    Q(keywords__icontains=search)
                )
                


            #filtrar por categorias
            if categories:
                category_queries = Q()
                for category in categories:
                    #check if category is a valid UUID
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
            
            #ordenamiento
            if sorting:
                if sorting == "newest":
                    posts = posts.order_by("-created_at")
                elif sorting == "recently_updated":
                    posts = posts.order_by("-updated_at")
                elif sorting == "most_viewed":
                    posts = posts.annotate(popularity=F("analytics_cache__views")).order_by("-popularity")
            
            if ordering:
                if ordering == "az":
                    posts = posts.order_by("title")
                if ordering == "za":
                    posts = posts.order_by("-title")

            
            # Guardamos los objetos en el cache
            cache.set(cache_key, posts, timeout=60 * 5)  # Cache for 5 minutes

            # Serializamos los posts    
            serialized_posts = PostListSerializer(posts, many=True).data

            # Incrementar impresiones en Redis para cada post
            for post in posts:
                redis_client.incr(f"post:impressions:{post.id}")

            return self.paginate(request, serialized_posts)
        except Exception as e:
            raise APIException(detail=f"An unexpected error occurred: {str(e)}")
        

#class PostDetailView(RetrieveAPIView):
#...    queryset = Post.objects.all()
#...    serializer_class = PostSerializer
#...    lookup_field = 'slug'

class PostDetailView(StandardAPIView):
    permission_classes = [HasValidAPIKey]
    #@method_decorator(cache_page(60 * 1))  # Cache for 1 minutes
    def get(self, request):
        ip_address = get_client_ip(request)
        slug = request.query_params.get('slug')
        try:
            #verificar si el post esta en cache
            cached_post = cache.get(f"post_detail:{slug}")
            if cached_post:
                #incrementar vistas del post
                increment_post_views_task.delay(cached_post['slug'], ip_address)
                return self.response(cached_post) 
            #si no esta en cache, obtener el post de la base de datos
            post = Post.postobjects.get(slug=slug)
            serialized_post = PostSerializer(post).data

            # Guardar el post en cache
            cache.set(f"post_detail_{slug}", serialized_post, timeout=60*5)

            # Incrementar vistas del post en segundo plano
            increment_post_views_task.delay(post.slug, ip_address)


        except Post.DoesNotExist:
            raise NotFound(detail="the requested post does not exist")
        
        except Exception as e:
            raise APIException(detail=f"An unexpected error occurred: {str(e)}")
        
        return self.response(serialized_post)



class PostHeadingView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def get(self, request):
        post_slug = request.query_params.get('slug')
        heading_objects = Heading.objects.filter(post__slug=post_slug)
        serialized_data = HeadingSerializer(heading_objects, many=True).data
        return self.response(serialized_data)


    #serializer_class = HeadingSerializer

    #def get_queryset(self):
        #post_slug = self.kwargs.get('slug')
        #return Heading.objects.filter(post__slug=post_slug)
    

class IncrementPostClickView(StandardAPIView):
    permission_classes = [HasValidAPIKey]
    def post(self, request):
        """Incremenenta el contador de clicks de un post basado en su slug."""
        data = request.data
        try:
            post = Post.postobjects.get(slug=data['slug'])
        except Post.DoesNotExist:
            raise NotFound(detail="the requested post does not exist")
        try:
            post_analytics, created = PostAnalytics.objects.get_or_create(post=post)
            post_analytics.increment_click()
        except Exception as e:
            raise APIException(detail=f"An error occurred while updating post analytics: {str(e)}")
        
        return self.response({
            "message": "Click incremented successfully.",
            "clicks": post_analytics.clicks,
            })

class CategoryListView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def get(self, request):
        try:
            #parametros de la solicitud
            parent_slug = request.query_params.get("parent_slug", None)
            search = request.query_params.get("search", "").strip()
            sorting = request.query_params.get("sorting", None)
            ordering = request.query_params.get("ordering", None)
            page = request.query_params.get("p", "1")

            # construir clave de cache para resultados paginados
            cache_key = f"category_list:{page}:{search}:{sorting}:{ordering}:{parent_slug}"
            cached_categories = cache.get(cache_key)
            if cached_categories:
                #serializar los datos de cache
                serialized_categories = CategoryListSerializer(cached_categories, many=True).data 
                # Incrementar impresiones en Redis para los posts de cache
                for category in cached_categories:
                    redis_client.incr(f"category:impressions:{category.id}")
                return self.paginate(request, serialized_categories)
                       
            #consulta inicial optimizada
            if parent_slug:
                categories = Category.objects.filter(parent__slug=parent_slug).prefetch_related(
                    Prefetch("category_analytics", to_attr="analytics_cache")
                )
            else:
                #si no especifficamos un parent_id obetemos las cagetorias
                categories = Category.objects.filter(parent__isnull=True).prefetch_related(
                    Prefetch("category_analytics", to_attr="analytics_cache")
                )

            if not categories.exists():
                raise NotFound(detail="No categories found")

            #filtro por busqueda
            if search != "":
                categories = categories.filter(
                    Q(name__icontains=search)|
                    Q(slug__icontains=search)|
                    Q(title__icontains=search)|
                    Q(description__icontains=search)
                )

            #ordenamiento
            if sorting:
                if sorting == "newest":
                    categories = categories.order_by("-created_at")
                elif sorting == "recently_updated":
                    categories = categories.order_by("-updated_at")
                elif sorting == "most_viewed":
                    categories = categories.annotate(popularity=F("analytics_cache__views")).order_by("-popularity")

            if ordering:
                if ordering == "az":
                    posts = posts.order_by("name")
                if ordering == "za":
                    posts = posts.order_by("-name")

            #Guardamos los objetos en el cache
            cache.set(cache_key, categories, timeout=60 * 5)  # Cache for 5 minutes

            #serializacion
            serialized_categories = CategoryListSerializer(categories, many=True).data

            #incrementar impresiones en redis para categorias
            for category in categories:
                redis_client.incr(f"category:impressions:{category.id}") #usar category.id

            return self.paginate(request,serialized_categories)
        except Exception as e:
                raise APIException(detail=f"An unexpected error occurred: {str(e)}")  


class IncrementCategoryClickView(StandardAPIView):
    permission_classes = [HasValidAPIKey]
    def post(self, request):
        """Incremenenta el contador de clicks de una categoria basado en su slug."""
        data = request.data
        try:
            category = Category.objects.get(slug=data['slug'])
        except Post.DoesNotExist:
            raise NotFound(detail="the requested category does not exist")
        try:
            category_analytics, created = CategoryAnalytics.objects.get_or_create(category=category)
            category_analytics.increment_click()
        except Exception as e:
            raise APIException(detail=f"An error occurred while updating category analytics: {str(e)}")
        
        return self.response({
            "message": "Click incremented successfully.",
            "clicks": category_analytics.clicks,
            })

class CategoryDetailView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def get(self, request):

        try:
            #obetener parametros
            slug = request.query_params.get("slug", None)
            page = request.query_params.get("p", "1")

            if not slug:
                return self.error("missing slug parameter")
            
            #construir cache
            cache_key = f"category_posts:{slug}:{page}"
            cached_posts = cache.get(cache_key)
            if cached_posts:
                #serializar los datos de cache
                serialized_posts = PostListSerializer(cached_posts, many=True).data 
                # Incrementar impresiones en Redis para los posts de cache
                for post in cached_posts:
                    redis_client.incr(f"post:impressions:{post.id}")
                return self.paginate(request, serialized_posts)
        
            #obtener la categoria por slug
            category = get_object_or_404(Category, slug=slug)

            #obtener los posts que pertenecen a esta categoria
            posts = Post.postobjects.filter(category=category).select_related("category").prefetch_related(
                Prefetch("post_analytics", to_attr="analytics_cache")
            )
        
            if not posts.exists():
                raise NotFound(detail=f"no posts found for category '{category.name}'")
            # Guardamos los objetos en el cache
            cache.set(cache_key, posts, timeout=60 * 5)
        
            #serializar los posts
            serialized_posts = PostListSerializer(posts, many=True).data

            # Incrementar impresiones en Redis
            for post in posts:
                redis_client.incr(f"post:impressions:{post.id}")

            return self.paginate(request, serialized_posts)
        except Exception as e:
            raise APIException(detail=f"An unexpected error occurred: {str(e)}") 


class GenerateFakePostsView(StandardAPIView):
    def get(self, request):
        #configurar faker
        fake = Faker()

        #obtener todas las categorias existentes
        categories = list(Category.objects.all())

        if not categories:
            return self.response("No hay categorias disponibles para asignar a los posts.", 400)
        
        posts_to_generate = 100 #numero de posts ficticios a generar
        status_options = ["published"]

        for _ in range(posts_to_generate):
            title = fake.sentence(nb_words=6) #generar titulo aleatorio
            post = Post(
                id = uuid.uuid4(),
                title = title,
                description = fake.sentence(nb_words=12),
                content = fake.paragraph(nb_sentences=5),
                keywords = ", ".join(fake.words(nb=5)),
                slug = slugify(title), #generar slug a partir del titulo
                category = random.choice(categories),
                status = random.choice(status_options),
            )
            post.save()

        return self.response(f"{posts_to_generate} posts generados exitosamente.")
    


class GenerateFakeAnalyticsView(StandardAPIView):
    def get(self, request):
        #configurar faker
        fake = Faker()

        #obetner todos los posts existentes
        posts = Post.objects.all()

        if not posts:
            return self.response({"error": "no hay psots disponibles para generar analiticas"}, status=400)
        
        analytics_to_generate = len(posts) #una analitica por post

        #generar analiticas para cada post
        for post in posts:
            views = random.randint(50, 1000) #numero aleatorio de vistas entre 50 y 1000
            impressions = views + random.randint(100, 2000) #impresiones >= vistas
            clicks = random.randint(0, views) #los clicks son <= vistas
            avg_time_on_page = round(random.uniform(10, 300), 2) #tiempo promedio en segundos

            #crear actualizar analiticas para el post
            analytics, created = PostAnalytics.objects.get_or_create(post=post)
            analytics.views = views
            analytics.impressions = impressions
            analytics.clicks = clicks
            analytics.avg_time_on_page = avg_time_on_page
            analytics._update_click_through_rate() #recalcular el CTR
            analytics.save()

        return self.response({"message": f"analitcas generadas para{analytics_to_generate} posts."})


