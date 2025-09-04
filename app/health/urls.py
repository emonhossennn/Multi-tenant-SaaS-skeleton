from django.urls import path
from . import views

app_name = 'health'

urlpatterns = [
    path('', views.health_check, name='basic'),
    path('detailed/', views.health_detailed, name='detailed'),
]