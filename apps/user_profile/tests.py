from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.media.models import Media

from .models import UserProfile

User = get_user_model()

PROFILE_PICTURE_URL = "/api/profile/upload_profile_picture/"
BANNER_PICTURE_URL = "/api/profile/upload_banner_picture/"


class UploadPictureAuthorizationTest(TestCase):
    """El `key` que manda el cliente decide a qué objeto del bucket apunta el perfil.

    Sin validación, un usuario autenticado puede publicar como foto de perfil
    cualquier clave del bucket (por ejemplo el QR del secreto TOTP de otro
    usuario, o el archivo de un tercero).
    """

    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="dario",
            email="dario@example.com",
            password="x",
            first_name="Dario",
            last_name="Perez",
        )
        self.other = User.objects.create_user(
            username="otro",
            email="otro@example.com",
            password="x",
            first_name="Otro",
            last_name="Usuario",
        )
        self.client.force_authenticate(user=self.user)
        self.api_key = settings.VALID_API_KEYS[0]

    def upload(self, url, key, **extra):
        payload = {"key": key, "title": "foto.png", "size": 2048, "type": "image/png"}
        payload.update(extra)
        return self.client.post(
            url, payload, format="json", HTTP_API_KEY=self.api_key
        )

    def assert_rejected(self, url, key, **extra):
        before = Media.objects.count()
        response = self.upload(url, key, **extra)
        self.assertEqual(
            response.status_code, 400, f"{key} debería rechazarse con 400"
        )
        self.assertEqual(
            Media.objects.count(), before, "un key rechazado no debe crear Media"
        )

    def test_rejects_key_belonging_to_another_user(self):
        self.assert_rejected(PROFILE_PICTURE_URL, "media/users/pictures/otro/foto.png")
        self.assert_rejected(BANNER_PICTURE_URL, "media/users/banners/otro/foto.jpg")

    def test_rejects_key_outside_the_user_namespace(self):
        for key in [
            "media/profiles/default/user_default_profile.png",
            "media/qrcode/secreto.png",
            "media/blog/posts/dario/slug/foto.png",
            "/media/users/pictures/dario/foto.png",
            "media/users/pictures/dario/../../../otro/foto.png",
            "media/users/pictures/dario",
            "",
        ]:
            self.assert_rejected(PROFILE_PICTURE_URL, key)

    def test_rejects_oversized_metadata_instead_of_raising(self):
        before = Media.objects.count()
        response = self.upload(
            PROFILE_PICTURE_URL,
            "media/users/pictures/dario/foto.png",
            title="x" * 300,
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Media.objects.count(), before)

    def test_accepts_the_caller_own_picture_key(self):
        response = self.upload(
            PROFILE_PICTURE_URL, "media/users/pictures/dario/foto.png"
        )
        self.assertEqual(response.status_code, 200)
        profile = UserProfile.objects.get(user=self.user)
        self.assertEqual(profile.profile_picture.key, "media/users/pictures/dario/foto.png")

    def test_accepts_the_caller_own_banner_key(self):
        response = self.upload(
            BANNER_PICTURE_URL, "media/users/banners/dario/portada.jpg"
        )
        self.assertEqual(response.status_code, 200)
        profile = UserProfile.objects.get(user=self.user)
        self.assertEqual(profile.banner_picture.key, "media/users/banners/dario/portada.jpg")
