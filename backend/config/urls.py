from django.urls import path
from gateway.views import health

urlpatterns = [
    path("api/health", health, name="api-health"),
    path("django-api/health", health, name="django-health"),
]
