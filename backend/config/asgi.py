"""
Django ASGI entry point with a compatibility mount for the existing MGU API.

Django/DRF owns the ASGI application. The original FastAPI routes remain mounted
under /api to preserve the supplied React UI and its existing API contracts.
"""
import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from django.core.asgi import get_asgi_application

django_application = get_asgi_application()

# Import after Django initialization; the existing API loads backend/.env.
from app.main import app as legacy_api


async def application(scope, receive, send):
    if scope["type"] == "http":
        path = scope.get("path", "")
        # Keep every existing frontend API route, including /api/health,
        # on the original API implementation. This avoids changing the UI
        # contract while Django is introduced as the ASGI host.
        if path == "/api" or path.startswith("/api/"):
            await legacy_api(scope, receive, send)
            return
    await django_application(scope, receive, send)
