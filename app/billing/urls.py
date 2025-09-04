from django.urls import path
from . import views

app_name = 'billing'

urlpatterns = [
    path('plans/', views.SubscriptionPlanListView.as_view(), name='plans'),
    path('subscription/', views.OrganizationSubscriptionView.as_view(), name='subscription'),
    path('invoices/', views.InvoiceListView.as_view(), name='invoices'),
    path('webhooks/stripe/', views.stripe_webhook, name='stripe_webhook'),
]