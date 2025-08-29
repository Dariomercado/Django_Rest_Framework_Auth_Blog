from rest_framework import permissions
from django.conf import settings

class HasValidAPIKey(permissions.BasePermission):
    """
    Custom permission to check ir a valid API key is provided in the request.
    """
    def has_permission(self, request, view):
        api_key = request.headers.get('API-key')
        return api_key in getattr(settings, 'VALID_API_KEYS', [])