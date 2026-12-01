from datetime import datetime, timedelta

from rest_framework import permissions, status
from rest_framework_api.views import StandardAPIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.conf import settings
from django.utils import timezone

from core.permissions import HasValidAPIKey
from .models import UserProfile
from apps.media.keys import clean_metadata, clean_upload_key
from apps.media.models import Media
from apps.authentication.serializers import UserPublicSerializer
from .serializers import UserProfileSerializer
from apps.media.utils import media_public_url
from utils.string_utils import sanitize_string, sanitize_html, sanitize_url

User = get_user_model()


class MyUserProfileView(StandardAPIView):
    permission_classes = [HasValidAPIKey, permissions.IsAuthenticated]
    authentication_classes = [JWTAuthentication]

    def get(self, request):
        user = request.user
        user_profile = UserProfile.objects.get(user=user)
        serialized_user_profile = UserProfileSerializer(user_profile).data
        return self.response(serialized_user_profile)


class DetailUserProfileView(StandardAPIView):
    permission_classes = [HasValidAPIKey]

    def get(self, request):
        username = request.query_params.get("username", None)
        if not username:
            return self.error("A valid username must be provided")
        
        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist:
            return self.response("User does not exist", status=status.HTTP_404_NOT_FOUND)

        serialized_user = UserPublicSerializer(user).data

        user_profile = UserProfile.objects.get(user=user)
        serialized_user_profile = UserProfileSerializer(user_profile).data

        return self.response({
            "user":serialized_user,
            "profile":serialized_user_profile
        })



class GetMyProfilePictureView(StandardAPIView):
    permission_classes = [HasValidAPIKey, permissions.IsAuthenticated]
    authentication_classes = [JWTAuthentication]

    def get(self, request):
        user = request.user
        profile = UserProfile.objects.get(user=user)

        # Ensure user exists and has a profile picture
        if not profile.profile_picture:
            return self.response(
                "No profile picture found.", status=status.HTTP_404_NOT_FOUND
            )
        
        # Genera la URL de la imagen segun el almacenamiento activo
        url = media_public_url(profile.profile_picture.key)
        if url:
            return self.response(url)
        return self.error('Error fetching image from aws')


class GetMyBannerPictureView(StandardAPIView):
    permission_classes = [HasValidAPIKey, permissions.IsAuthenticated]
    authentication_classes = [JWTAuthentication]

    def get(self, request):
        user = request.user
        profile = UserProfile.objects.get(user=user)

        # Ensure user exists and has a banner picture
        if not profile.banner_picture:
            return self.response(
                "No banner picture found.", status=status.HTTP_404_NOT_FOUND
            )
        
        # Genera la URL de la imagen segun el almacenamiento activo
        url = media_public_url(profile.banner_picture.key)
        if url:
            return self.response(url)
        return self.error('Error fetching image from aws')


class UploadedPictureView(StandardAPIView):
    """Registra como imagen de perfil un archivo que el cliente ya subio al bucket.

    La clave la elige el cliente al pedir la URL prefirmada, asi que se valida
    que caiga en la carpeta de su propio usuario: sin eso se podia publicar en
    el perfil cualquier objeto del bucket, incluida media ajena.
    """

    permission_classes = [HasValidAPIKey, permissions.IsAuthenticated]
    authentication_classes = [JWTAuthentication]

    upload_kind = None
    profile_field = None
    success_message = None

    def post(self, request):
        user = request.user

        try:
            key = clean_upload_key(
                request.data.get("key"), user.username, self.upload_kind
            )
            name = clean_metadata(request.data.get("title"))
            size = clean_metadata(request.data.get("size"))
            file_type = clean_metadata(request.data.get("type"))
        except ValueError as error:
            return self.error(str(error), status=status.HTTP_400_BAD_REQUEST)

        profile = UserProfile.objects.get(user=user)

        picture = Media.objects.create(
            order=0,
            name=name,
            size=size,
            type=file_type,
            key=key,
            media_type="image",
        )

        setattr(profile, self.profile_field, picture)
        profile.save()

        return self.response(self.success_message)


class UploadProfilePictureView(UploadedPictureView):
    upload_kind = "pictures"
    profile_field = "profile_picture"
    success_message = "Profile picture has been updated."


class UploadBannerPictureView(UploadedPictureView):
    upload_kind = "banners"
    profile_field = "banner_picture"
    success_message = "Banner picture has been updated."

class GetMyProfilePicture(StandardAPIView):
    permission_classes = [HasValidAPIKey, permissions.IsAuthenticated]
    authentication_classes = [JWTAuthentication]

    def get(self, request):
        user = request.user
        profile = UserProfile.objects.get(user=user)


class UpdateUserProfileView(StandardAPIView):
    permission_classes = [HasValidAPIKey, permissions.IsAuthenticated]
    authentication_classes = [JWTAuthentication]

    def put(self, request):
        user = request.user
        profile = UserProfile.objects.get(user=user)
        
        biography = request.data.get("biography", None)
        birthday = request.data.get("birthday", None)
        website = request.data.get("website", None)
        instagram = request.data.get("instagram", None)
        facebook = request.data.get("facebook", None)
        threads = request.data.get("threads", None)
        linkedin = request.data.get("linkedin", None)
        youtube = request.data.get("youtube", None)
        tiktok = request.data.get("tiktok", None)
        github = request.data.get("github", None)
        gitlab = request.data.get("gitlab", None)

        try:
            if biography:
                profile.biography = sanitize_html(biography)
            if birthday:
                # Validar y transformar el formato de la fecha
                try:
                    formatted_birthday = datetime.strptime(birthday, "%Y-%m-%d").date()
                    profile.birthday = formatted_birthday
                except ValueError:
                    raise ValidationError("Invalid date format. Use YYYY-MM-DD.")
            if instagram:
                profile.instagram = sanitize_url(instagram)
            if facebook:
                profile.facebook = sanitize_url(facebook)
            if threads:
                profile.threads = sanitize_url(threads)
            if linkedin:
                profile.linkedin = sanitize_url(linkedin)
            if youtube:
                profile.youtube = sanitize_url(youtube)
            if tiktok:
                profile.tiktok = sanitize_url(tiktok)
            if github:
                profile.github = sanitize_url(github)
            if gitlab:
                profile.gitlab = sanitize_url(gitlab)
            if website:
                profile.website = sanitize_url(website)

            profile.save()

            return self.response("Profile has been updated successfully.")
        except ValidationError as e:
            return self.error(str(e))

