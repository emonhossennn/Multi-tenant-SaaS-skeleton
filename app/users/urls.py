"""
URL patterns for user management.
"""
from django.urls import path
from . import views

app_name = 'users'

urlpatterns = [
    path('register/', views.UserRegistrationView.as_view(), name='register'),
    path('profile/', views.UserProfileView.as_view(), name='profile'),
    path('profile/details/', views.UserProfileDetailView.as_view(), name='profile-details'),
    path('change-password/', views.change_password, name='change-password'),
]