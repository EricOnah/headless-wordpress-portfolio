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



ALLOWED_HOSTS += os.getenv("PLANNER_HOSTS", "").split(",") if os.getenv("PLANNER_HOSTS") else []
PLANNER_KEY = os.getenv("FUEL_PLANNER_KEY")
MIDDLEWARE.insert(0, "config.gateway.gateway")
CACHES = {"default": {
    "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
    "LOCATION": BASE_DIR / ".cache",
}}
