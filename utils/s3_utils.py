import logging
from django.conf import settings
import boto3
from botocore.exceptions import ClientError
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

logger = logging.getLogger(__name__)

def generate_presigned_url(s3_client, client_method, method_parameters, expires_in):
    """
    Generate a presigned Amazon s3 URL that can be used to perfom an action.
    
    :param s3_client: Boto3 S3 client
    :param client_method: S3 the name of the client method that URL performs
    :param method_parameters: the paramaters of the specified client method
    :param expires_in: The number of seconds the presigned URL is valid for
    :return: Presigned URL as a string
    """

    try:
        url = s3_client.generate_presigned_url(
            ClientMethod=client_method,
            Params=method_parameters,
            ExpiresIn=expires_in
        )
        logger.info("Got presigned URL: %s", url)
    except ClientError:
        logger.error("Couldn't get a presigned URL for client method '%s'.", client_method)
        raise
    return url


def rsa_signer(message):
    privete_key = serialization.load_pem_private_key(
        settings.AWS_CLOUDFRONT_KEY,
        password=None,
        backend=default_backend()
    )

    signature = privete_key.sign(
        message,
        padding.PKCS1v15(),
        hashes.SHA1()
    )

    return signature
