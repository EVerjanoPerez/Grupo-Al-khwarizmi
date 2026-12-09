"""
Configuración de Django para la aplicación de facturación y cobros de TurbineH.

Los secretos (clave de Django, clave de cifrado de las pasarelas) se leen de variables
de entorno o de un fichero .env que nunca se sube al repositorio (NFR17). Si no existen,
se usan valores de desarrollo y se avisa por consola.
"""
import os
import warnings
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _cargar_env(ruta):
    """Lee un .env sencillo (CLAVE=valor) sin dependencias externas."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding='utf-8').splitlines():
        linea = linea.strip()
        if not linea or linea.startswith('#') or '=' not in linea:
            continue
        clave, valor = linea.split('=', 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


_cargar_env(BASE_DIR / '.env')

SECRET_KEY = os.environ.get('TURBINEH_SECRET_KEY', '')
if not SECRET_KEY:
    SECRET_KEY = 'solo-desarrollo-no-usar-en-produccion-turbineh'
    warnings.warn('TURBINEH_SECRET_KEY no está definida: se usa una clave de desarrollo.')

DEBUG = os.environ.get('TURBINEH_DEBUG', '1') == '1'
ALLOWED_HOSTS = [h for h in os.environ.get('TURBINEH_HOSTS', 'localhost,127.0.0.1,testserver').split(',') if h]

INSTALLED_APPS = [
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
    'nucleo',
    'usuarios',
    'configuracion',
    'clientes',
    'facturacion',
    'cobros',
    'informes',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'nucleo.middleware.AccesoObligatorioMiddleware',
    'nucleo.middleware.PlanificadorMiddleware',
]

ROOT_URLCONF = 'turbineh.urls'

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
                'nucleo.context_processors.turbineh',
            ],
            'builtins': ['nucleo.templatetags.turbineh'],
        },
    },
]

WSGI_APPLICATION = 'turbineh.wsgi.application'

# Datos de la aplicación (base de datos, documentos, copias y correos simulados).
# Todo lo que se genera en ejecución va a var/, que no se sube al repositorio.
VAR_DIR = Path(os.environ.get('TURBINEH_VAR', BASE_DIR / 'var'))
VAR_DIR.mkdir(parents=True, exist_ok=True)

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': VAR_DIR / 'turbineh.sqlite3',
        'OPTIONS': {'timeout': 20},
    }
}

AUTH_USER_MODEL = 'usuarios.Usuario'
AUTHENTICATION_BACKENDS = ['django.contrib.auth.backends.ModelBackend']
LOGIN_URL = 'usuarios:login'
LOGIN_REDIRECT_URL = 'usuarios:inicio'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 12}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'nucleo.validadores.MayusculaYNumeroValidator'},
]
PASSWORD_RESET_TIMEOUT = 60 * 60  # el enlace de recuperación caduca en 1 hora (FR1)

# Sesión: se cierra tras 30 minutos de inactividad (FR1)
SESSION_COOKIE_AGE = 30 * 60
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False

LANGUAGE_CODE = 'es'
TIME_ZONE = 'Europe/Madrid'
USE_I18N = True
USE_TZ = True   # los instantes se guardan normalizados en UTC (NFR9)

STATIC_URL = 'static/'
VERSION_ESTATICOS = '1.0.0'   # súbela al cambiar CSS o JS para que los navegadores no usen la copia antigua
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = VAR_DIR / 'static'

# Los documentos NO se publican en una URL pública: se descargan a través de vistas
# que comprueban sesión y permisos, con enlaces firmados que caducan (NFR16).
MEDIA_ROOT = VAR_DIR / 'documentos'
MEDIA_URL = None

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Correo simulado: cada email se guarda como fichero en var/correos (FR35, NFR6)
EMAIL_BACKEND = 'django.core.mail.backends.filebased.EmailBackend'
EMAIL_FILE_PATH = VAR_DIR / 'correos'
DEFAULT_FROM_EMAIL = 'facturacion@turbineh.com'

# Dominios con los que el proveedor de email simulado "rebota" el envío (FR35.2)
DOMINIOS_REBOTE = ['rebote.test', 'invalido.test']

# Clave para cifrar las claves de las pasarelas de cobro (NFR17)
CLAVE_CIFRADO = os.environ.get('TURBINEH_CLAVE_CIFRADO', SECRET_KEY)
# Secreto del webhook de la pasarela simulada (si no se ha configurado en la aplicación)
WEBHOOK_SECRETO_DEFECTO = os.environ.get('TURBINEH_WEBHOOK_SECRETO', 'whsec_desarrollo')

# Planificador: ejecuta los procesos automáticos pendientes al recibir la primera petición
# del día (útil en desarrollo; en producción se usa `manage.py ejecutar_procesos` en un cron).
PLANIFICADOR_AUTOMATICO = os.environ.get('TURBINEH_PLANIFICADOR', '1') == '1'
# Las tareas largas se ejecutan en un hilo aparte; en los tests se ejecutan en el momento.
TAREAS_SINCRONAS = os.environ.get('TURBINEH_TAREAS_SINCRONAS', '0') == '1'

# Límites de los adjuntos (FR50)
ADJUNTOS_FORMATOS = ['pdf', 'csv', 'png', 'jpg', 'jpeg', 'zip']
ADJUNTOS_TAMANO_MAX = 10 * 1024 * 1024

X_FRAME_OPTIONS = 'SAMEORIGIN'   # la vista previa del PDF se muestra en un iframe de la propia aplicación

MESSAGE_TAGS = {10: 'azul', 20: 'azul', 25: 'verde', 30: 'ambar', 40: 'rojo'}

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'consola': {'class': 'logging.StreamHandler'}},
    'loggers': {'turbineh': {'handlers': ['consola'], 'level': 'INFO'}},
}

# En los tests todo se ejecuta en el momento y los correos se quedan en memoria
import sys  # noqa: E402
if 'test' in sys.argv:
    TAREAS_SINCRONAS = True
    PLANIFICADOR_AUTOMATICO = False
    EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
    PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
    MEDIA_ROOT = VAR_DIR / 'tests_documentos'
