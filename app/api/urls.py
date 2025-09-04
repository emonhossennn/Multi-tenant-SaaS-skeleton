"""
API v1 URL configuration.
"""
from django.urls import include, path

urlpatterns = [
    # Authentication
    path("auth/", include("app.users.urls")),
    
    # Organizations
    path("", include("app.organizations.urls")),
    
    # Projects
    path("", include("app.projects.urls")),
    
    # Billing
    path("billing/", include("app.billing.urls")),
]