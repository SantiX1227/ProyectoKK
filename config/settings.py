from pathlib import Path
import os

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(
    BASE_DIR / '.env'
)


# =========================================================
# SEGURIDAD (valores en .env)
# =========================================================

SECRET_KEY = os.getenv('SECRET_KEY')

if not SECRET_KEY:
    raise ImproperlyConfigured(
        'Falta SECRET_KEY en el archivo .env'
    )

# Solo se activa si en .env pone exactamente DEBUG=True
DEBUG = os.getenv('DEBUG', 'False') == 'True'

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv('ALLOWED_HOSTS', '').split(',')
    if host.strip()
]

# Código que se pide para crear una cuenta. Si falta en .env,
# nadie puede registrarse (mejor cerrado que abierto por olvido)
CODIGO_INVITACION = os.getenv('CODIGO_INVITACION', '').strip()

# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    "apps.usuarios",
    "apps.cagadas",
    "apps.ubicaciones",
    "apps.core",
    "apps.feed",
    "apps.analytics",
    "apps.salud",
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'


# Database
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.getenv('DB_NAME'),
        'USER': os.getenv('DB_USER'),
        'PASSWORD': os.getenv('DB_PASSWORD'),
        'HOST': os.getenv('DB_HOST'),
        'PORT': os.getenv('DB_PORT'),
    }
}

# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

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
# https://docs.djangoproject.com/en/6.1/topics/i18n/

LANGUAGE_CODE = 'es-co'

TIME_ZONE = 'America/Bogota'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATIC_URL = '/static/'
STATICFILES_DIRS = [
    BASE_DIR / 'static',
]


# Email
# https://docs.djangoproject.com/en/6.1/topics/email/#topic-email-configuration

MAILERS = {
    'default': {
        'BACKEND': 'django.core.mail.backends.console.EmailBackend',
    },
}

AUTH_USER_MODEL = 'usuarios.Usuario'

AUTHENTICATION_BACKENDS = [
    'apps.usuarios.backends.EmailBackend',
]

# Adónde manda @login_required cuando no hay sesión (por defecto sería
# /accounts/login/, que no existe en esta app)
LOGIN_URL = 'login'


MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
    },
}

# Con CLOUDINARY_URL, las fotos de perfil van a Cloudinary (producción).
# Sin ella, a media/ (desarrollo). El SDK lee la variable del entorno.
if os.getenv('CLOUDINARY_URL'):
    STORAGES['default']['BACKEND'] = 'apps.usuarios.almacenamiento.FotosCloudinary'


# =========================================================
# PRODUCCIÓN (Render)
# =========================================================

# Render define RENDER=true él solo; en local nada de esto se activa
if os.getenv('RENDER') == 'true':

    DEBUG = False

    # La dirección que Render le da a la app (algo.onrender.com)
    ALLOWED_HOSTS.append(
        os.environ['RENDER_EXTERNAL_HOSTNAME']
    )

    # Render recibe el HTTPS y avisa a Django con esta cabecera.
    # También pasa de http a https, así que aquí no hace falta
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30

    # Neon solo acepta conexiones cifradas. Se reutilizan un rato
    # y se comprueban antes, porque Neon se duerme sin uso
    DATABASES['default'].update({
        'OPTIONS': {
            'sslmode': 'require',
        },
        'CONN_MAX_AGE': 300,
        'CONN_HEALTH_CHECKS': True,
    })

    # WhiteNoise sirve el CSS y el JS. Cada archivo lleva su versión en
    # el nombre: al actualizar la app, nadie se queda con uno viejo
    STATIC_ROOT = BASE_DIR / 'staticfiles'
    STORAGES['staticfiles']['BACKEND'] = (
        'whitenoise.storage.CompressedManifestStaticFilesStorage'
    )
    MIDDLEWARE.insert(
        1,
        'whitenoise.middleware.WhiteNoiseMiddleware'
    )

    # Sin esto, los errores no se verían en los registros de Render
    LOGGING = {
        'version': 1,
        'disable_existing_loggers': False,
        'handlers': {
            'consola': {
                'class': 'logging.StreamHandler',
            },
        },
        'root': {
            'handlers': ['consola'],
            'level': 'WARNING',
        },
    }

    # Avisos de «check --deploy» que aquí no aplican
    SILENCED_SYSTEM_CHECKS = [
        'mail.E001',      # la app no envía correos
        'security.W005',  # el dominio onrender.com no es nuestro
        'security.W008',  # Render ya pasa de http a https
        'security.W021',  # igual que W005
    ]