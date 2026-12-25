"""Production defaults for the same-origin Docker deployment."""
from pathlib import Path
from .settings import *  # noqa: F403
from .env import env, env_bool, env_int

DEBUG = False
ALLOWED_HOSTS = list(dict.fromkeys([*ALLOWED_HOSTS, 'localhost', '127.0.0.1']))
STATIC_ROOT = Path(env('DJANGO_STATIC_ROOT', '/var/lib/cms/static'))
PRIVATE_MEDIA_ROOT = Path(env('ERP_PRIVATE_MEDIA_ROOT', '/var/lib/cms/private_media'))
ERP_PLUGIN_STATE_FILE = Path(env('ERP_PLUGIN_STATE_FILE', '/var/lib/cms/state/plugin-state.json'))
ERP_FRONTEND_PLUGIN_ARTIFACT = BASE_DIR.parent / 'frontend/dist/plugin-contracts.json'
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SESSION_COOKIE_SECURE = env_bool('DJANGO_COOKIE_SECURE', env('CMS_PUBLIC_SCHEME', 'http') == 'https')
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
SECURE_SSL_REDIRECT = env_bool('DJANGO_SSL_REDIRECT', False)
SECURE_HSTS_SECONDS = env_int('DJANGO_HSTS_SECONDS', 0, minimum=0)
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
