from rest_framework import serializers

from .models import Media
from .utils import media_public_url


class MediaSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = Media
        fields = "__all__"

    def get_url(self, obj):
        return media_public_url(obj.key)
