import os
import environ
from datetime import timedelta

from django.core.exceptions import ImproperlyConfigured

from pathlib import Path

from core.storage_urls import (
    public_base_host,
    public_base_url,
    validate_provider_config,
)

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
environ.Env.read_env()


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/4.2/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = env("SECRET_KEY")
VALID_API_KEYS = env.str("VALID_API_KEYS").split(",")

# SECURITY WARNING: don't run with debug turned on in production!
# El default es el seguro: docker-compose lo pone en True para desarrollo local.
DEBUG = env.bool("DEBUG", default=False)

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS")
CORS_ORIGIN_WHITELIST = env.list("CORS_ORIGIN_WHITELIST")
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS")

SITE_ID = 1

# Dominio publico del sitio: el frontend, que es donde vive la pagina de
# activacion. `django.contrib.sites` arranca con `example.com` (dominio de
# reserva de la IANA) y Djoser arma el link absoluto del correo de activacion
# con `get_current_site(request).domain`, asi que sin esto el correo lleva a un
# dominio que no es nuestro. Lo aplica `python manage.py sync_site`, que corre
# en el arranque del contenedor.
SITE_DOMAIN = env.str("SITE_DOMAIN", default="")
SITE_NAME = env.str("SITE_NAME", default="")

DJANGO_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    "django.contrib.sites",
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
]

PROJECT_APPS = [
    'apps.authentication',
    'apps.user_profile',
    'apps.media',
    'apps.blog',
    'apps.newsletter',
]

THIRD_PARTY_APPS = [
    'corsheaders',
    'rest_framework',
    'rest_framework_api',
    'channels',
    'ckeditor',
    'ckeditor_uploader',
    'django_celery_results',
    'django_celery_beat',
    'djoser',
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    'axes',
    'storages'
]

INSTALLED_APPS = DJANGO_APPS + PROJECT_APPS + THIRD_PARTY_APPS

CKEDITOR_CONFIGS = {"default": {"toolbar": "full", "autoParagraph": False}}
CKEDITOR_UPLOAD_PATH = "media/"

AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = lambda request: timedelta(minutes=5)
AXES_LOCK_OUT_AT_FAILURE = True

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',

    # AxesMiddleware should be the last middleware in the MIDDLEWARE list.
    # It only formats user lockout messages and renders Axes lockout responses
    # on failed user authentication attempts from login views.
    # If you do not want Axes to override the authentication response
    # you can skip installing the middleware and use your own views.
    'axes.middleware.AxesMiddleware',
]

ROOT_URLCONF = 'core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [os.path.join(BASE_DIR, "templates")],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'core.wsgi.application'
ASGI_APPLICATION = 'core.asgi.application'

# Database
# https://docs.djangoproject.com/en/4.2/ref/settings/#databases

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': env("DATABASE_NAME"),
        'USER': env("DATABASE_USER"),
        'PASSWORD': env("DATABASE_PASSWORD"),
        'HOST': env("DATABASE_HOST"),
        'PORT': env.int("DATABASE_PORT", default=5432)
    }
}


# Password validation
# https://docs.djangoproject.com/en/4.2/ref/settings/#auth-password-validators


PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/4.2/topics/i18n/

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True


# # Static files (CSS, JavaScript, Images)
# # https://docs.djangoproject.com/en/4.2/howto/static-files/

# STATIC_LOCATION = "static"
# STATIC_URL = 'static/'
# STATIC_ROOT = os.path.join(BASE_DIR, "static")

# Default primary key field type
# https://docs.djangoproject.com/en/4.2/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticatedOrReadOnly"
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication"
    ]
}

AUTHENTICATION_BACKENDS = (
    # AxesStandaloneBackend should be the first backend in the AUTHENTICATION_BACKENDS list.
    'axes.backends.AxesStandaloneBackend',

    "django.contrib.auth.backends.ModelBackend",
)

AUTH_USER_MODEL = "authentication.UserAccount"

SIMPLE_JWT = {
    "AUTH_HEADER_TYPES": ("JWT",),
    "ACCESS_TOKEN_LIFETIME": timedelta(days=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=60),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_TOKEN_CLASSES": ("rest_framework_simplejwt.tokens.AccessToken",),
    "SIGNING_KEY": env("SECRET_KEY"),
}

DJOSER = {
    'LOGIN_FIELD': "email",
    'USER_CREATE_PASSWORD_RETYPE': True,
    "USERNAME_CHANGED_EMAIL_CONFIRMATION": True,
    "PASSWORD_CHANGED_EMAIL_CONFIRMATION": True,
    "SEND_CONFIRMATION_EMAIL": True,
    "SEND_ACTIVATION_EMAIL": True,

    'PASSWORD_RESET_CONFIRM_URL': 'forgot-password-confirm/?uid={uid}&token={token}',
    'USERNAME_RESET_CONFIRM_URL': 'email/username_reset_confirm/{uid}/{token}',
    'ACTIVATION_URL': 'activate/?uid={uid}&token={token}',

    'SERIALIZERS': {
        "user_create": "apps.authentication.serializers.UserCreateSerializer",
        "user": "apps.authentication.serializers.UserSerializer",
        "current_user": "apps.authentication.serializers.UserSerializer",
        "user_delete": "djoser.serializers.UserDeleteSerializer"
    },

    'TEMPLATES': {
        "activation": "email/auth/activation.html",
        "confirmation": "email/auth/confirmation.html",
        "password_reset": "email/auth/password_reset.html",
        "password_changed_confirmation": "email/auth/password_changed_confirmation.html",
        "username_changed_confirmation": "email/auth/username_changed_confirmation.html",
        "username_reset": "email/auth/username_reset.html",
    }
}

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {
            "hosts": [env("REDIS_URL")]
        }
    }
}

REDIS_HOST = env("REDIS_HOST")
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": env("REDIS_URL"),
        "OPTIONS": {
            "CLIENT_CLASS": "django_redis.client.DefaultClient"
        }
    }
}

CHANNELS_ALLOWED_ORIGINS = "http://localhost:3000"

CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "America/Lima"

CELERY_BROKER_URL = env("REDIS_URL")
CELERY_BROKER_TRANSPORT_OPTIONS = {
    'visibility_timeout': 3600,
    'socket_timeout': 5,
    'retry_on_timeout': True
}

CELERY_RESULT_BACKEND = 'django-db'
CELERY_CACHE_BACKEND = 'default'

CELERY_IMPORTS = (
    'core.tasks',
    'apps.blog.tasks'
)

CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"
CELERY_BEAT_SCHEDULE = {}

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Endurecimiento para producción. En local (DEBUG=True) no aplica, así el
# runserver y los tests no redirigen a HTTPS ni exigen cookies seguras.
if not DEBUG:
    # Fly.io y Vercel terminan TLS y reenvían por HTTP al contenedor.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    USE_X_FORWARDED_HOST = True
    # El healthcheck de Fly entra por HTTP a la máquina: queda exento del
    # redirect a HTTPS para no romper el chequeo de salud.
    SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
    SECURE_REDIRECT_EXEMPT = [r"^healthz/?$"]
    SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=3600)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# Configuracion del CDN (CloudFront, dominio publico de R2, MinIO...)
AWS_CLOUDFRONT_DOMAIN = env.str("AWS_CLOUDFRONT_DOMAIN", default="").strip()

# Configuraciones de AWS
AWS_ACCESS_KEY_ID = env("AWS_ACCESS_KEY_ID", default="")
AWS_SECRET_ACCESS_KEY = env("AWS_SECRET_ACCESS_KEY", default="")
AWS_STORAGE_BUCKET_NAME = env("AWS_STORAGE_BUCKET_NAME", default="")
AWS_S3_REGION_NAME = env("AWS_S3_REGION_NAME", default="")

# Proveedor compatible con S3 (R2, B2, MinIO...). Vacio = AWS.
# Ej.: AWS_S3_ENDPOINT_URL=https://<account>.r2.cloudflarestorage.com
AWS_S3_ENDPOINT_URL = env.str("AWS_S3_ENDPOINT_URL", default="").strip() or None
AWS_S3_ADDRESSING_STYLE = env.str("AWS_S3_ADDRESSING_STYLE", default="").strip() or None
AWS_S3_SIGNATURE_VERSION = env.str("AWS_S3_SIGNATURE_VERSION", default="").strip() or None

AWS_S3_CUSTOM_DOMAIN = env.str(
    "AWS_S3_CUSTOM_DOMAIN",
    default=(
        f"{AWS_STORAGE_BUCKET_NAME}.s3.{AWS_S3_REGION_NAME}.amazonaws.com"
        if AWS_STORAGE_BUCKET_NAME
        else ""
    ),
)

# URL base publica de los archivos, sin barra final. Si queda vacia se usa el
# CDN o el host del bucket que corresponda.
#   AWS + CloudFront: https://d111111abcdef8.cloudfront.net
#   R2:               https://pub-abc123.r2.dev
#   MinIO local:      http://localhost:9000/blog-media
MEDIA_PUBLIC_BASE_URL = env.str("MEDIA_PUBLIC_BASE_URL", default="").strip().rstrip("/")
STATIC_PUBLIC_BASE_URL = env.str("STATIC_PUBLIC_BASE_URL", default="").strip().rstrip("/")

# Configuración de seguridad y permisos
AWS_QUERYSTRING_AUTH = False # Deshabilita las firmas en las URLs (archivos públicos)
AWS_FILE_OVERWRITE = False # Evita sobrescribir archivos con el mismo nombre
# None = no enviar ACL por objeto. Los buckets privados con CloudFront + OAC y
# los proveedores como R2 lo rechazan; "public-read" sólo si el bucket lo exige.
AWS_DEFAULT_ACL = env.str("AWS_DEFAULT_ACL", default="").strip() or None
AWS_QUERYSTRING_EXPIRE = 5 # Tiempo de expiración de las URLs firmadas
# False para endpoints servidos por HTTP plano (MinIO local).
# django-storages >= 1.14 no lee AWS_S3_SECURE_URLS: usa AWS_S3_URL_PROTOCOL
# para `.url()` y AWS_S3_USE_SSL para el cliente, asi que se derivan de aca
# para dejar una sola perilla booleana.
AWS_S3_SECURE_URLS = env.bool("AWS_S3_SECURE_URLS", default=True)
AWS_S3_URL_PROTOCOL = env.str(
    "AWS_S3_URL_PROTOCOL", default="https:" if AWS_S3_SECURE_URLS else "http:"
)
AWS_S3_USE_SSL = env.bool("AWS_S3_USE_SSL", default=AWS_S3_SECURE_URLS)

# Parámetros adicionales para los objetos de S3
AWS_S3_OBJECT_PARAMETERS = {
    "CacheControl": "max-age=86400" # Habilita el almacenamiento en caché por un día
}

# Almacenamiento: S3/CloudFront en producción, disco local en desarrollo.
# USE_S3=False permite levantar el proyecto sin credenciales de AWS.
USE_S3 = env.bool("USE_S3", default=False)

STATIC_LOCATION = "static"
MEDIA_LOCATION = "media"

# La raíz local se usa siempre para collectstatic y para servir medios en DEBUG
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_ROOT = BASE_DIR / "media"

# La media pública vive en el object store; los estáticos del admin los sirve
# WhiteNoise desde la imagen. Subirlos al bucket en cada arranque demoraba más
# de un minuto y el healthcheck del despliegue lo castiga; `STATIC_USE_S3=True`
# vuelve al CDN si algún día hace falta.
STATIC_USE_S3 = env.bool("STATIC_USE_S3", default=False)

if USE_S3:
    MEDIA_URL = public_base_url(
        MEDIA_PUBLIC_BASE_URL, AWS_CLOUDFRONT_DOMAIN, AWS_S3_CUSTOM_DOMAIN, MEDIA_LOCATION
    )
    DEFAULT_FILE_STORAGE = "core.storage_backends.PublicMediaStorage"
else:
    MEDIA_URL = "/media/"
    DEFAULT_FILE_STORAGE = "django.core.files.storage.FileSystemStorage"

if USE_S3 and STATIC_USE_S3:
    STATIC_URL = public_base_url(
        STATIC_PUBLIC_BASE_URL, AWS_CLOUDFRONT_DOMAIN, AWS_S3_CUSTOM_DOMAIN, STATIC_LOCATION
    )
    STATICFILES_STORAGE = "core.storage_backends.StaticStorage"
else:
    # CompressedStaticFilesStorage no usa manifest: si falta una referencia no
    # rompe el arranque, solo sirve el archivo sin comprimir.
    STATIC_URL = "/static/"
    STATICFILES_STORAGE = "whitenoise.storage.CompressedStaticFilesStorage"

# Host que django-storages usa para `.url()` de los storage: sale de la base
# pública ya compuesta, así un proveedor con endpoint propio (R2, MinIO) no
# filtra el host AWS con forma `bucket.s3.<region>.amazonaws.com`.
STATIC_CUSTOM_DOMAIN = public_base_host(STATIC_URL, STATIC_LOCATION)
MEDIA_CUSTOM_DOMAIN = public_base_host(MEDIA_URL, MEDIA_LOCATION)

_provider_problem = validate_provider_config(
    USE_S3,
    AWS_STORAGE_BUCKET_NAME,
    AWS_S3_REGION_NAME,
    MEDIA_PUBLIC_BASE_URL,
    AWS_CLOUDFRONT_DOMAIN,
)
if _provider_problem:
    raise ImproperlyConfigured(_provider_problem)


if not DEBUG:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = env("EMAIL_HOST")
    EMAIL_PORT = env.int("EMAIL_PORT", default=587)
    EMAIL_HOST_USER = env("EMAIL_HOST_USER")
    EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD")
    EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
    EMAIL_USE_SSL = env.bool("EMAIL_USE_SSL", default=False)
    DEFAULT_FROM_EMAIL = env.str("DEFAULT_FROM_EMAIL", default=EMAIL_HOST_USER)