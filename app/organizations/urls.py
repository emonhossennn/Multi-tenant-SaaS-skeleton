"""
URL patterns for organization management.
"""
from django.urls import path
from . import views

app_name = 'organizations'

urlpatterns = [
    # Organizations
    path('', views.OrganizationListCreateView.as_view(), name='list-create'),
    path('<uuid:pk>/', views.OrganizationDetailView.as_view(), name='detail'),
    
    # Memberships
    path('<uuid:organization_id>/memberships/', 
         views.MembershipListView.as_view(), name='membership-list'),
    path('<uuid:organization_id>/memberships/<uuid:pk>/', 
         views.MembershipDetailView.as_view(), name='membership-detail'),
    
    # Invitations
    path('<uuid:organization_id>/invitations/', 
         views.InvitationListCreateView.as_view(), name='invitation-list-create'),
    path('invitations/<str:token>/accept/', 
         views.accept_invitation, name='accept-invitation'),
]