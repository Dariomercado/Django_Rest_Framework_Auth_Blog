from django.conf import settings
from storages.backends.s3boto3 import S3Boto3Storage

#AWS_S3_CUSTOM_DOMAIN era el que usabamos antes en lugar de AWS_CLOUDFRONT_STATIC_DOMAIN

class StaticStorage(S3Boto3Storage):
    location = "static"
    custom_domain = settings.AWS_S3_CUSTOM_DOMAIN #para que se pueda acceder a los archivos de static desde la web

class PublicMediaStorage(S3Boto3Storage):
    location = "media" #define la carpeta principal de los archivos media
    default_acl = 'public-read' #permitir acceso publico a los archivos
    file_overwrite = False #evitar sobrescribir los archivos con el mismo nombre