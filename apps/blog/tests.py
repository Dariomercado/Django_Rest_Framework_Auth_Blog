from django.test import TestCase
from unittest.mock import patch
from django.core.cache import cache
from django.urls import reverse
from django.conf import settings
from .models import Post, Heading, PostAnalytics, Category
from rest_framework.test import APIClient
from rest_framework import status

# Create your tests here.

#MODEL TESTS

class TestCategoryModel(TestCase):
    def setUp(self):
        self.category = Category.objects.create(
            name="Tech",
            title="Technology",
            description="all about technology",
            slug="tech"
        )
    def test_category_creation(self):
        self.assertEqual(str(self.category), "Tech")
        self.assertEqual(str(self.category.title), "Technology")


class TestPostModel(TestCase):
    def setUp(self):
        self.category = Category.objects.create(
            name="Tech",
            title="Technology",
            description="all about technology",
            slug="tech"
        )

        self.post = Post.objects.create(
            title="Post 1",
            description="A test post",
            content="Content for the test post",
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
        self.assertTrue(Post.postsobjects.filter(status="published").exists())


class TestPostAnalyticsModel(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="analytics", slug="analytics")
        self.post = Post.objects.create(
            title="Analytics Post",
            description="post for analytics",
            content="Analytics Content",
            slug="analytics-post",
            category=self.category,
        )
        self.analytics = PostAnalytics.objects.create(post=self.post)

    def test_click_through_rate_update(self):
        self.analytics.increment_impression()
        self.analytics.increment_click()
        self.analytics.refresh_from_db()
        self.assertEqual(self.analytics.click_through_rate, 100.0)


class TestHeadingModel(TestCase):

    def setUp(self):
        self.category = Category.objects.create(name="Heading", slug="heading")
        self.post = Post.objects.create(
            title="Post with Headings",
            description="Post containing headings",
            content="Content with headings",
            slug="post-with-headings",
            category=self.category,
        )
        self.heading = Heading.objects.create(
            post=self.post,
            title="Heading 1",
            slug="heading-1",
            level=1,
            order=1,
        )

    def test_heading_creation(self):
        self.assertEqual(self.heading.slug, "heading-1")
        self.assertEqual(self.heading.level, 1)

#VIEWS TESTS
class PostListViewTest(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.category = Category.objects.create(name="API", slug="api")
        self.api_key = settings.VALID_API_KEYS[0]  # Assuming you have a valid API key in your settings
        self.post = Post.objects.create(
            title="Api Post",
            description="Test Post Description",
            content="Api Content",
            thumbnail=None,
            keywords="test, post",
            slug="api-post",
            category=self.category,
            status="published"
        )

    def tearDown(self):
        cache.clear()

    def test_post_list(self):
        url = reverse('post-list')
        response = self.client.get(
            url,
            HTTP_API_KEY= self.api_key
        )

        print(response.json())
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
        cache.clear()
        self.client = APIClient()
        cache.clear()

        #configuracion de la api key de prueba
        self.api_key = settings.VALID_API_KEYS[0]

        #crear datos de prueba
        self.category = Category.objects.create(name="Detail", slug="detail")
        self.post = Post.objects.create(
            title="Detail Post",
            description="Test Post Description",
            content="Detail Content",
            slug="detail-post",
            category=self.category,
            status="published"
        )

    def tearDown(self):
        cache.clear()

    @patch('apps.blog.tasks.increment_post_views_task.delay')
    def test_get_post_detail_succeses(self, mock_increment_views):
        """"
        test para verificar que se obtienen los detalles de un post existente y que la tarea de incremento de vistas se ejecuta correctamente
        """
        url = reverse('post-detail') + f'?slug={self.post.slug}'

        #simula una solicitud get con encabezado de api key
        response = self.client.get(
            url,
            HTTP_API_KEY=self.api_key
        )

        #verifica el estado de la respuesta
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        #decofnstruye la respuesta json
        data = response.json()

        #verfica el formato de la respuesta
        
        self.assertIn('success', data)
        self.assertTrue(data['success'])
        self.assertIn('status', data)
        self.assertEqual(data['status'], 200)
        self.assertIn('results', data)

        post_data = data['results']
        print(post_data)

        self.assertEqual(post_data['id'], str(self.post.id))
        self.assertEqual(post_data['title'], self.post.title)
        self.assertEqual(post_data['description'], self.post.description)
        self.assertIsNone(post_data['thumbnail'])
        self.assertEqual(post_data['slug'], self.post.slug)

        #verifica los datos de la categoria
        category_data = post_data['category']
        self.assertEqual(category_data['name'], self.category.name)
        self.assertEqual(category_data['slug'], self.category.slug)

        #verifica que el conteo de vistas sea inicialmente 0
        self.assertEqual(post_data['view_count'], 0)

        mock_increment_views.assert_called_once_with(self.post.slug, '127.0.0.1') #IP predeterminada que se pide como paramentro en el task

    @patch('apps.blog.tasks.increment_post_views_task.delay')
    def test_get_post_detail_not_found(self, mock_increment_views):
        """
        test para verificar que se devuelve un error 404 si se solicita un post que no existe
        """
        #ruta hacia la vista con slug de un post inexistente
        url = reverse('post-detail') + '?slug=non-existent-post'

        #simula una solicitud get con encabezado de api key
        response = self.client.get(
            url,
            HTTP_API_KEY=self.api_key
        )

        #verifica que la respuesta sea 404
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        #decodifica la respuesta json
        data = response.json()

        #verifica el mensaje de error
        self.assertIn('detail', data)
        self.assertEqual(data['detail'], 'the requested post does not exist')


class PostHeadingsViewTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        cache.clear()
        #conficuracion de la api key de prueba
        self.api_key = settings.VALID_API_KEYS[0]

        #crear datos de prueba
        self.category = Category.objects.create(name="Test Category", slug="test-category")
        self.post = Post.objects.create(
            title="Post with Headings",
            description="Post containing headings",
            content="Content with headings",
            slug="post-with-headings",
            category=self.category,
            status="published"
        )
        self.heading1 = Heading.objects.create(
            post=self.post,
            title="Heading 1",
            slug="heading-1",
            level=1,
            order=1,
        )

        self.heading2 = Heading.objects.create(
            post=self.post,
            title="Heading 2",
            slug="heading-2",
            level=1,
            order=1,
        )

    def tearDown(self):
        cache.clear()

    def test_get_post_headings_success(self):
        """
        test para verificar que se obtienen los encabezados de un post existente
        """
        url = reverse('post-headings') + f'?slug={self.post.slug}'

        #simula una solicitud get con encabezado de api key
        response = self.client.get(
            url,
            HTTP_API_KEY=self.api_key
        )

        #verifica el estado de la respuesta
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        #decodifica la respuesta json
        data = response.json()

        #verifica el formato de la respuesta
        self.assertTrue(data['success'])
        self.assertEqual(data['status'], 200)
        self.assertIn('results', data)

        #verificar los encabezados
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
        test para verificar que no se encuentran los encabezados para un slug inexistente
        """
        url = reverse('post-headings') + '?slug=non-existent-post'

        #simula una solicitud get con encabezado de api key
        response = self.client.get(
            url,
            HTTP_API_KEY=self.api_key
        )

        #verifica que la respuesta sea 404
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        #decodifica la respuesta json
        data = response.json()

        self.assertTrue(data['success'])
        self.assertEqual(data['status'], 200)
        self.assertEqual(len(data['results']), 0)


class IncrementPostClickViewTest(TestCase):
    def setUp(self):
        self.client = APIClient()
        cache.clear()

        #configuracion de la api key de prueba
        self.api_key = settings.VALID_API_KEYS[0]

        #crear datos de prueba
        self.category = Category.objects.create(name="Analytics Category", slug="analytics-category")
        self.post = Post.objects.create(
            title="Post for analytics",
            description="Test Post Description",
            content="Click Content",
            slug="post-for-analytics",
            category=self.category,
            status="published"
        )

    def tearDown(self):
        cache.clear()

    def test_increment_post_click_success(self):
        """
        test para verificar que se incrementa el conteo de clics de un post existente
        """
        url = reverse('increment-post-click')

        #simula una solicitud post con encabezado de api key
        response = self.client.post(
            url,
            {"slug": self.post.slug},
            HTTP_API_KEY=self.api_key,
            format='json',
        )

        #verifica el estado de la respuesta
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        #decodifica la respuesta json
        data = response.json()

        #verifica el formato de la respuesta
        self.assertIn('success', data)
        self.assertTrue(data['success'])
        self.assertIn('status', data)
        self.assertEqual(data['status'], 200)
        self.assertIn('results', data)

        #verifica el contenido de los resultados
        results = data['results']
        self.assertIn('message', results)
        self.assertEqual(results['message'], "Click incremented successfully.")
        self.assertIn('clicks', results)

        #verifica que los clicks han incrementado correctamente
        self.assertEqual(results['clicks'], 1)

        #verifica el estado del modelo PostAnalytics
        from apps.blog.models import PostAnalytics
        post_analytics = PostAnalytics.objects.get(post=self.post)
        self.assertEqual(post_analytics.clicks, 1)
