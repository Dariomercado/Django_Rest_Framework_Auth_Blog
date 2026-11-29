import datetime

from botocore.signers import CloudFrontSigner
from django.conf import settings
from django.utils import timezone

from utils.s3_utils import rsa_signer


def media_public_url(key):
    """Devuelve la URL pública de un objeto de media.

    Con USE_S3=False (desarrollo) apunta al disco local servido por Django.
    Con USE_S3=True firma la URL contra CloudFront, como en producción.
    """
    if not key:
        return None

    if not getattr(settings, "USE_S3", False):
        return f"{settings.MEDIA_URL}{key}"

    signer = CloudFrontSigner(str(settings.AWS_CLOUDFRONT_KEY_ID), rsa_signer)
    expire_date = timezone.now() + datetime.timedelta(seconds=60)
    obj_url = f"https://{settings.AWS_CLOUDFRONT_DOMAIN}/{key}"
    return signer.generate_presigned_url(obj_url, date_less_than=expire_date)
