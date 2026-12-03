import uuid
from unittest.mock import MagicMock, patch

from django.test import TestCase, override_settings
from django.urls import reverse
from django.conf import settings
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework import status


from django.contrib.auth import get_user_model
from core.cache_utils import cache_delete, cache_get, cache_set, delete_pattern
from .models import Category, Post, PostAnalytics, PostView, Heading


def create_author(username="test-author"):
    """Autor que exige `Post.user`.

    La columna es NOT NULL desde que el modelo pide dueño, y estos `setUp`
    creaban el post sin autor: la suite quedaba en rojo por un `IntegrityError`
    que no tenía nada que ver con lo que probaba cada test.
    """
    from django.contrib.auth import get_user_model

    return get_user_model().objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="x",
        first_name="Test",
        last_name="Author",
        role="editor",
    )

### MODELS TESTS

class CategoryModelTest(TestCase):
    def setUp(self):
        self.category = Category.objects.create(
            name="Tech",
            title="Technology",
            description="All about technology",
            slug="tech"
        )
    
    def test_category_creation(self):
        self.assertEqual(str(self.category), 'Tech')
        self.assertEqual(self.category.title, 'Technology')


class PostModelTest(TestCase):
    def setUp(self):
        self.category = Category.objects.create(
            name="Tech",
            title="Technology",
            description="All about technology",
            slug="tech"
        )

        self.post = Post.objects.create(
            user=create_author(),
            title="Post 1",
            description="A test post",
            content="Content for the post",
            thumbnail=None,
            keywords="test, post",
            slug="post-1",
            category=self.category,
            status="published"
        )
    
    def test_post_creation(self):
        self.assertEqual(str(self.post), "Post 1")
        self.assertEqual(self.post.category.name, "Tech")
    
    def test_post_published_manager(self):
        self.assertTrue(Post.postobjects.filter(status="published").exists())
    

class PostAnalyticsModelTest(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Analytics", slug="analytics")
        self.post = Post.objects.create(
            user=create_author(),
            title="Analytics Post",
            description="Post for analytics",
            content="Analytics content",
            slug="analytics-post",
            category=self.category
        )
        # El signal `create_post_analytics` ya crea la fila al guardar el post.
        self.analytics, _ = PostAnalytics.objects.get_or_create(post=self.post)

    def test_metrics_are_incremented_through_increment_metric(self):
        self.analytics.increment_metric("impressions")
        self.analytics.increment_metric("clicks")
        self.analytics.refresh_from_db()

        self.assertEqual(self.analytics.impressions, 1)
        self.assertEqual(self.analytics.clicks, 1)


class HeadingModelTest(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Heading", slug="heading")
        self.post = Post.objects.create(
            user=create_author(),
            title="Post with Headings",
            description="Post containing headings",
            content="Content with headings",
            slug="post-with-headings",
            category=self.category
        )
        self.heading = Heading.objects.create(
            post=self.post,
            title="Heading 1",
            slug="heading-1",
            level=1,
            order=1
        )

    def test_heading_creation(self):
        self.assertEqual(self.heading.slug, "heading-1")
        self.assertEqual(self.heading.level, 1)


# VIEWS TESTS
class PostListViewTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        cache.clear()  # Limpia el caché antes de cada prueba

        self.category = Category.objects.create(name="API", slug="api")
        self.api_key = settings.VALID_API_KEYS[0]
        self.post = Post.objects.create(
            user=create_author(),
            title="API Post",
            description="API post description",
            content="API content",
            slug="api-post",
            category=self.category,
            status="published"
        )

    def tearDown(self):
        cache.clear() 
    
    def test_get_post_list(self):
        url = reverse('post-list')
        response = self.client.get(
            url,
            HTTP_API_KEY=self.api_key
        )

        data = response.json()

        self.assertIn('success', data)
        self.assertTrue(data['success'])
        self.assertIn('status', data)
        self.assertEqual(data['status'], 200)
        self.assertIn('results', data)
        self.assertEqual(data['count'], 1)

        results = data['results']
        self.assertEqual(len(results), 1)

        post_data = results[0]
        self.assertEqual(post_data['id'], str(self.post.id))
        self.assertEqual(post_data['title'], self.post.title)
        self.assertEqual(post_data['description'], self.post.description)
        self.assertIsNone(post_data['thumbnail'])
        self.assertEqual(post_data['slug'], self.post.slug)

        category_data = post_data['category']
        self.assertEqual(category_data['name'], self.category.name)
        self.assertEqual(category_data['slug'], self.category.slug)

        self.assertEqual(post_data['view_count'], 0)

        self.assertIsNone(data['next'])
        self.assertIsNone(data['previous'])


class PostDetailViewTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        cache.clear()

        # Configuración de la API-Key de prueba
        self.api_key = settings.VALID_API_KEYS[0]

        # Crear datos de prueba
        self.category = Category.objects.create(name="Detail Category", slug="detail-category")
        self.post = Post.objects.create(
            user=create_author(),
            title="Detail Post",
            description="Detailed post description",
            content="Detailed content",
            slug="detail-post",
            category=self.category,
            status="published"
        )

    def tearDown(self):
        cache.clear() 
    
    def test_get_post_detail_success(self):
        """
        Test para verificar que se obtienen los detalles de un post existente
        y que se registra la interaccion de lectura.
        """
        # Ruta hacia la vista con query parameter 'slug'
        url = reverse('post-detail') + f"?slug={self.post.slug}"

        # Simula una solicitud GET con encabezado API-Key
        response = self.client.get(
            url,
            HTTP_API_KEY=self.api_key
        )

        # Verifica el estado de la respuesta
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Decodifica la respuesta JSON
        data = response.json()

        # Verifica el formato de la respuesta
        self.assertIn('success', data)
        self.assertTrue(data['success'])
        self.assertIn('status', data)
        self.assertEqual(data['status'], 200)
        self.assertIn('results', data)

        post_data = data['results']

        self.assertEqual(post_data['id'], str(self.post.id))
        self.assertEqual(post_data['title'], self.post.title)
        self.assertEqual(post_data['description'], self.post.description)
        self.assertIsNone(post_data['thumbnail'])
        self.assertEqual(post_data['slug'], self.post.slug)

        # Verifica los detalles de la categoría
        category_data = post_data['category']
        self.assertEqual(category_data['name'], self.category.name)
        self.assertEqual(category_data['slug'], self.category.slug)

        # Verifica que el conteo de vistas sea inicial (0)
        self.assertEqual(post_data['view_count'], 0)

        # El registro real es local: una vista unica y el contador de analitica.
        self.assertTrue(
            PostView.objects.filter(post=self.post, ip_address='127.0.0.1').exists()
        )
        analytics = PostAnalytics.objects.get(post=self.post)
        self.assertEqual(analytics.views, 1)

    def test_get_post_detail_not_found(self):
        """
        Test para verificar que se devuelve un error 404 si el post no existe.
        """
        # Ruta hacia la vista con un slug inexistente
        url = reverse('post-detail') + "?slug=non-existent-slug"

        # Simula una solicitud GET con encabezado API-Key
        response = self.client.get(
            url,
            HTTP_API_KEY=self.api_key
        )

        # Verifica el estado de la respuesta
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        # Decodifica la respuesta JSON
        data = response.json()

        # Verifica el mensaje de error
        self.assertIn('detail', data)
        self.assertEqual(data['detail'], "The requested post does not exist")


class PostHeadingsViewTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        cache.clear()

        # Configuración de la API-Key de prueba
        self.api_key = settings.VALID_API_KEYS[0]

        # Crear datos de prueba
        self.category = Category.objects.create(name="Test Category", slug="test-category")
        self.post = Post.objects.create(
            user=create_author(),
            title="Post with Headings",
            description="Post with multiple headings",
            content="Content",
            slug="post-with-headings",
            category=self.category,
            status="published"
        )
        self.heading1 = Heading.objects.create(
            post=self.post,
            title="Heading 1",
            slug="heading-1",
            level=1,
            order=1
        )
        self.heading2 = Heading.objects.create(
            post=self.post,
            title="Heading 2",
            slug="heading-2",
            level=2,
            order=2
        )

    def tearDown(self):
        cache.clear() 
    
    def test_get_post_headings_success(self):
        """
        Test para obtener encabezados de un post existente.
        """
        url = reverse('post-headings') + f"?slug={self.post.slug}"

        response = self.client.get(
            url,
            HTTP_API_KEY=self.api_key
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()

        self.assertTrue(data['success'])
        self.assertEqual(data['status'], 200)
        self.assertIn('results', data)

        # Verificar los encabezados
        results = data['results']
        self.assertEqual(len(results), 2)

        self.assertEqual(results[0]['title'], self.heading1.title)
        self.assertEqual(results[0]['slug'], self.heading1.slug)
        self.assertEqual(results[0]['level'], self.heading1.level)

        self.assertEqual(results[1]['title'], self.heading2.title)
        self.assertEqual(results[1]['slug'], self.heading2.slug)
        self.assertEqual(results[1]['level'], self.heading2.level)

    def test_get_post_headings_not_found(self):
        """
        Test para verificar que no se encuentran encabezados para un slug inexistente.
        """
        url = reverse('post-headings') + "?slug=non-existent-slug"

        response = self.client.get(
            url,
            HTTP_API_KEY=self.api_key
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()

        self.assertTrue(data['success'])
        self.assertEqual(data['status'], 200)
        self.assertEqual(len(data['results']), 0)


class IncrementPostClickViewTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        cache.clear()

        self.api_key = settings.VALID_API_KEYS[0]

        self.category = Category.objects.create(name="Analytics Category", slug="analytics-category")
        self.post = Post.objects.create(
            user=create_author(),
            title="Post for Analytics",
            description="Post description",
            content="Content",
            slug="post-for-analytics",
            category=self.category,
            status="published"
        )

    def tearDown(self):
        cache.clear() 
    
    def test_increment_post_click_success(self):
        """
        Test para incrementar clics exitosamente.
        """
        url = reverse('increment-post-click')

        response = self.client.post(
            url,
            {"slug": self.post.slug},
            HTTP_API_KEY=self.api_key,
            format='json'
        )

        # Verifica el estado de la respuesta
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Decodifica la respuesta JSON
        data = response.json()

        # Verifica la estructura de la respuesta
        self.assertIn('success', data)
        self.assertTrue(data['success'])
        self.assertIn('status', data)
        self.assertEqual(data['status'], 200)
        self.assertIn('results', data)

        # Verifica el contenido de los resultados
        results = data['results']
        self.assertIn('message', results)
        self.assertEqual(results['message'], "Click incremented successfully")
        self.assertIn('clicks', results)

        # Verifica que los clics han incrementado correctamente
        self.assertEqual(results['clicks'], 1)  # El contador debe ser 1 en la primera llamada

        # Verifica el estado del modelo `PostAnalytics`
        from apps.blog.models import PostAnalytics
        post_analytics = PostAnalytics.objects.get(post=self.post)
        self.assertEqual(post_analytics.clicks, 1)

class PostThumbnailAuthorizationTest(TestCase):
    """La miniatura la sube el cliente al bucket y despues manda la clave.

    Sin validacion, un autor podia apuntar la miniatura de su post a cualquier
    objeto del bucket (media de otro usuario incluida).
    """

    def setUp(self):
        from django.contrib.auth import get_user_model

        self.client = APIClient()
        self.api_key = settings.VALID_API_KEYS[0]
        self.author = get_user_model().objects.create_user(
            username="autor",
            email="autor@example.com",
            password="x",
            first_name="Autor",
            last_name="Demo",
            role="editor",
        )
        self.client.force_authenticate(user=self.author)
        self.category = Category.objects.create(name="Data", slug="data")

    def payload(self, key):
        return {
            "title": "Post con miniatura",
            "content": "<p>Contenido</p>",
            "slug": "post-miniatura",
            "category": "data",
            "thumbnail_key": key,
            "thumbnail_name": "foto.png",
            "thumbnail_size": 1234,
            "thumbnail_type": "image/png",
        }

    def test_rejects_thumbnail_key_outside_the_author_folder(self):
        before = Post.objects.count()
        response = self.client.post(
            "/api/blog/post/author/",
            self.payload("media/users/pictures/otro/foto.png"),
            format="json",
            HTTP_API_KEY=self.api_key,
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Post.objects.count(), before)
        self.assertFalse(Post.objects.filter(slug="post-miniatura").exists())

    def test_accepts_thumbnail_key_inside_the_author_folder(self):
        response = self.client.post(
            "/api/blog/post/author/",
            self.payload("media/blog/posts/autor/post-miniatura/foto.png"),
            format="json",
            HTTP_API_KEY=self.api_key,
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Post.objects.filter(slug="post-miniatura").exists())


### CACHE RESILIENCE TESTS

# Cache de pruebas en memoria: la resiliencia se prueba con un backend que
# falla cuando la prueba se lo pide, sin necesitar un Redis vivo.
LOCMEM_CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "blog-cache-resilience-tests",
    }
}

# Mensaje real del proveedor de cache cuando la credencial es de solo lectura.
CACHE_WRITE_ERROR = (
    "this user has no permissions to run the 'set' command or its subcommand"
)

# Dato interno que antes se filtraba en el cuerpo de la respuesta.
INTERNAL_ERROR_DETAIL = (
    "redis://default:secreto@daring-frog-78048.upstash.io:6379 fallo tras 3 reintentos"
)

COUNTER_ERROR = (
    "Error 111 connecting to blog_w_authentication_django_redis:6379. Connection refused."
)


class PostAuthorListViewTest(TestCase):
    """El listado de posts del propio autor tolera el estado vacio.

    El frontend (`usePostsAuthor`) solo pinta el listado sin toast si la
    respuesta HTTP lo permite: un 404 de "no posts" o un 403 de customer
    rompen la UX al ver su perfil sin publicaciones.
    """

    def setUp(self):
        self.client = APIClient()
        self.api_key = settings.VALID_API_KEYS[0]
        self.category = Category.objects.create(name="Data", slug="data")
        self.author = get_user_model().objects.create_user(
            username="autor-lista",
            email="autor-lista@example.com",
            password="x",
            first_name="Autor",
            last_name="Lista",
            role="editor",
        )
        self.customer = get_user_model().objects.create_user(
            username="cliente-lista",
            email="cliente-lista@example.com",
            password="x",
            first_name="Cliente",
            last_name="Lista",
            role="customer",
        )

    def test_empty_list_returns_empty_200_for_editor(self):
        """Un editor sin posts ve su listado vacio con 200, no un 404."""
        self.client.force_authenticate(user=self.author)

        response = self.client.get(
            "/api/blog/post/author/",
            HTTP_API_KEY=self.api_key,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["count"], 0)
        self.assertEqual(data["results"], [])

    def test_customer_gets_a_forbidden_error(self):
        """Un customer recibe 403 con el mensaje de permisos, no un 500."""
        self.client.force_authenticate(user=self.customer)

        response = self.client.get(
            "/api/blog/post/author/",
            HTTP_API_KEY=self.api_key,
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_only_own_posts_are_listed(self):
        other = get_user_model().objects.create_user(
            username="otro-autor",
            email="otro-autor@example.com",
            password="x",
            first_name="Otro",
            last_name="Autor",
            role="editor",
        )
        Post.objects.create(
            user=other,
            title="Post ajeno",
            description="no es mio",
            content="<p>xyz</p>",
            slug="post-ajeno",
            category=self.category,
            status="published",
        )
        mine = Post.objects.create(
            user=self.author,
            title="Post mio",
            description="si es mio",
            content="<p>abc</p>",
            slug="post-mio",
            category=self.category,
            status="published",
        )
        self.client.force_authenticate(user=self.author)

        response = self.client.get(
            "/api/blog/post/author/",
            HTTP_API_KEY=self.api_key,
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["slug"], mine.slug)


@override_settings(CACHES=LOCMEM_CACHES)
class CacheResilienceTest(TestCase):
    """El cache es una optimizacion: nunca puede romper una lectura publica.

    En produccion la credencial de Upstash es de solo lectura, asi que
    `cache.set` levanta `NoPermissionError` y el listado respondia 500 a todos
    los visitantes anonimos. El contador de impresiones tambien apuntaba a un
    Redis sin TLS ni contraseña, asi que fallaba en cada visita.
    """

    def setUp(self):
        from django.contrib.auth import get_user_model

        self.client = APIClient()
        self.api_key = settings.VALID_API_KEYS[0]
        cache.clear()

        self.author = get_user_model().objects.create_user(
            username="autor-resiliente",
            email="autor-resiliente@example.com",
            password="x",
            first_name="Autor",
            last_name="Resiliente",
            role="editor",
        )
        self.category = Category.objects.create(
            name="Resiliencia", slug="resiliencia"
        )
        self.post = Post.objects.create(
            user=self.author,
            title="Resilient Post",
            description="Public post description",
            content="Public content",
            slug="resilient-post",
            category=self.category,
            status="published",
        )

    def tearDown(self):
        cache.clear()

    def fetch_post_list(self):
        return self.client.get(reverse('post-list'), HTTP_API_KEY=self.api_key)

    def assert_public_post_list(self, response):
        """El listado publico responde 200 con el post publicado."""
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['status'], 200)
        self.assertEqual(data['count'], 1)
        self.assertEqual(
            [post_data['slug'] for post_data in data['results']],
            [self.post.slug],
        )

    def broken_counter(self):
        connection = MagicMock()
        connection.incr.side_effect = Exception(COUNTER_ERROR)
        return connection

    def test_post_list_still_answers_when_cache_write_fails(self):
        """S1: un SET rechazado por el proveedor de cache no puede dar 500."""
        with patch.object(cache, 'set', side_effect=Exception(CACHE_WRITE_ERROR)):
            response = self.fetch_post_list()

        self.assert_public_post_list(response)

    def test_post_list_still_answers_when_impression_counter_fails(self):
        """S1: el contador caido no puede tumbar el listado (camino sin cache)."""
        with patch(
            'apps.blog.views.get_redis_connection',
            return_value=self.broken_counter(),
        ):
            response = self.fetch_post_list()

        self.assert_public_post_list(response)

    def test_post_list_still_answers_when_cached_impression_counter_fails(self):
        """S1: tampoco en el camino de cache-acierto."""
        self.assert_public_post_list(self.fetch_post_list())

        with patch(
            'apps.blog.views.get_redis_connection',
            return_value=self.broken_counter(),
        ):
            response = self.fetch_post_list()

        self.assert_public_post_list(response)

    def test_internal_error_detail_is_not_revealed(self):
        """S4: el detalle interno se queda en el log, no en la respuesta."""
        with patch(
            'apps.blog.views.PostListSerializer',
            side_effect=Exception(INTERNAL_ERROR_DETAIL),
        ):
            response = self.fetch_post_list()

        body = response.content.decode()

        self.assertEqual(response.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertNotIn(INTERNAL_ERROR_DETAIL, body)
        self.assertNotIn('upstash', body)
        self.assertEqual(response.json()['detail'], 'An unexpected error occurred')

    def test_cache_wrappers_keep_working_on_a_healthy_cache(self):
        """PRESERVE: guardar, leer y borrar siguen funcionando igual que antes."""
        self.assertTrue(cache_set('post_list:uno', [{'id': 1}]))
        self.assertEqual(cache_get('post_list:uno'), [{'id': 1}])
        self.assertEqual(cache_get('post_list:falta', 'por-defecto'), 'por-defecto')

        self.assertTrue(cache_delete('post_list:uno'))
        self.assertIsNone(cache_get('post_list:uno'))

    def test_delete_pattern_keeps_deleting_matching_keys(self):
        """PRESERVE: la invalidacion por patron borra sus claves y nada mas."""
        cache_set('post_list:uno', [{'id': 1}])
        cache_set('post_list:dos', [{'id': 2}])
        cache_set('post_detail:un-post', {'slug': 'un-post'})

        self.assertTrue(delete_pattern('post_list:*'))

        self.assertIsNone(cache_get('post_list:uno'))
        self.assertIsNone(cache_get('post_list:dos'))
        self.assertEqual(cache_get('post_detail:un-post'), {'slug': 'un-post'})

    def test_cache_read_failure_returns_the_default(self):
        """Una lectura fallida devuelve el default documentado."""
        with patch.object(cache, 'get', side_effect=Exception(CACHE_WRITE_ERROR)):
            self.assertIsNone(cache_get('post_list:cuatro'))
            self.assertEqual(cache_get('post_list:cuatro', []), [])

    def test_cache_write_failure_returns_false(self):
        """Una escritura o un borrado fallidos devuelven False en lugar de levantar."""
        with patch.object(cache, 'set', side_effect=Exception(CACHE_WRITE_ERROR)):
            self.assertFalse(cache_set('post_list:cinco', []))

        with patch.object(cache, 'delete', side_effect=Exception(CACHE_WRITE_ERROR)):
            self.assertFalse(cache_delete('post_list:cinco'))

    def test_delete_pattern_never_raises_on_a_broken_cache(self):
        """La invalidacion por patron tampoco puede romper el request."""
        with patch('core.cache_utils.cache') as broken_cache:
            broken_cache.client.get_client.side_effect = Exception(CACHE_WRITE_ERROR)

            self.assertFalse(delete_pattern('post_list:*'))

    def test_cache_failures_are_reported_once_per_signature(self):
        """Un cache caido no puede inundar los logs en cada request."""
        # Firma unica: el aviso se emite una sola vez por mensaje de error y el
        # registro de avisos es del proceso, no de la prueba.
        failure = Exception(f"{CACHE_WRITE_ERROR} ({uuid.uuid4()})")

        with patch.object(cache, 'set', side_effect=failure):
            with self.assertLogs('core.cache_utils', level='WARNING') as captured:
                cache_set('post_list:tres', [])
                cache_set('post_list:tres', [])
                cache_set('post_list:tres', [])

        self.assertEqual(len(captured.records), 1)
