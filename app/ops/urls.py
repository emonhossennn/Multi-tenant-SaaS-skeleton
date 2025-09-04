"""
Operations URL configuration for health checks and monitoring.
"""
from django.urls import include, path

urlpatterns = [
    # Health checks
    path("health/", include("app.health.urls")),
]