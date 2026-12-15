import os
from pathlib import Path
from secrets import token_urlsafe

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or token_urlsafe(50)
DEBUG = os.getenv("DEBUG") == "1"
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
INSTALLED_APPS = ["planner"]
MIDDLEWARE = ["django.middleware.common.CommonMiddleware"]
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"], "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
}]
ROUTER = os.getenv("ROUTER_URL", "https://valhalla1.openstreetmap.de/route")
ROUTER_FALLBACK = os.getenv("ROUTER_FALLBACK_URL", "https://router.project-osrm.org/route/v1/driving")



ALLOWED_HOSTS += os.getenv("PLANNER_HOSTS", "").split(",") if os.getenv("PLANNER_HOSTS") else []
PLANNER_KEY = os.getenv("FUEL_PLANNER_KEY")
MIDDLEWARE.insert(0, "config.gateway.gateway")
REDIS_URL = os.getenv("REDIS_URL")
if REDIS_URL:
    CACHES = {"default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
        "KEY_PREFIX": "fuel-planner",
        "OPTIONS": {"socket_connect_timeout": 3, "socket_timeout": 3},
    }}
else:
    CACHES = {"default": {
        "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
        "LOCATION": BASE_DIR / ".cache",
    }}
