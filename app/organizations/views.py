"""
Views for organization management.
"""
from rest_framework import generics, status, filters
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from app.core.mixins import TenantQuerySetMixin
from app.core.permissions import (
    OrganizationPermission, 
    MembershipPermission
)
from .models import Organization, Membership, Invitation
from .serializers import (
    OrganizationSerializer,
    OrganizationCreateSerializer,
    MembershipSerializer,
    InvitationSerializer
)


class OrganizationListCreateView(generics.ListCreateAPIView):
    """List user's organizations or create a new one."""
    
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    ordering_fields = ['name', 'created_at']
    ordering = ['name']
    
    def get_queryset(self):
        return Organization.objects.filter(
            memberships__user=self.request.user,
            memberships__is_active=True
        ).distinct()
    
    def get_serializer_class(self):
        if self.request.method == 'POST':
            return OrganizationCreateSerializer
        return OrganizationSerializer


class OrganizationDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update or delete an organization."""
    
    serializer_class = OrganizationSerializer
    permission_classes = [IsAuthenticated, OrganizationPermission]
    
    def get_queryset(self):
        return Organization.objects.filter(
            memberships__user=self.request.user,
            memberships__is_active=True
        )
    
    def perform_destroy(self, instance):
        # Soft delete
        instance.delete()


class MembershipListView(generics.ListAPIView):
    """List organization memberships."""
    
    serializer_class = MembershipSerializer
    permission_classes = [IsAuthenticated, MembershipPermission]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['role', 'is_active']
    search_fields = ['user__email', 'user__first_name', 'user__last_name']
    ordering_fields = ['user__email', 'role', 'created_at']
    ordering = ['user__email']
    
    def get_queryset(self):
        organization_id = self.kwargs.get('organization_id')
        return Membership.objects.filter(
            organization_id=organization_id,
            is_active=True
        ).select_related('user', 'organization')


class MembershipDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update or delete a membership."""
    
    serializer_class = MembershipSerializer
    permission_classes = [IsAuthenticated, MembershipPermission]
    
    def get_queryset(self):
        organization_id = self.kwargs.get('organization_id')
        return Membership.objects.filter(
            organization_id=organization_id
        ).select_related('user', 'organization')
    
    def perform_destroy(self, instance):
        # Prevent owner from removing themselves if they're the only owner
        if instance.role == 'OWNER':
            owner_count = Membership.objects.filter(
                organization=instance.organization,
                role='OWNER',
                is_active=True
            ).count()
            if owner_count <= 1:
                return Response(
                    {"error": "Cannot remove the last owner of the organization."},
                    status=status.HTTP_400_BAD_REQUEST
                )
        
        instance.is_active = False
        instance.save()


class InvitationListCreateView(generics.ListCreateAPIView):
    """List or create organization invitations."""
    
    serializer_class = InvitationSerializer
    permission_classes = [IsAuthenticated, MembershipPermission]
    
    def get_queryset(self):
        organization_id = self.kwargs.get('organization_id')
        return Invitation.objects.filter(
            organization_id=organization_id,
            accepted_at__isnull=True
        ).select_related('invited_by', 'organization')
    
    def get_serializer_context(self):
        context = super().get_serializer_context()
        organization_id = self.kwargs.get('organization_id')
        context['organization'] = Organization.objects.get(id=organization_id)
        return context
    
    def perform_create(self, serializer):
        organization_id = self.kwargs.get('organization_id')
        organization = Organization.objects.get(id=organization_id)
        
        # Generate invitation token and expiry
        from django.utils import timezone
        from datetime import timedelta
        from app.core.utils import generate_token
        
        serializer.save(
            organization=organization,
            invited_by=self.request.user,
            token=generate_token(),
            expires_at=timezone.now() + timedelta(days=7)
        )


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def accept_invitation(request, token):
    """Accept an organization invitation."""
    try:
        invitation = Invitation.objects.get(token=token)
        
        if invitation.is_expired:
            return Response(
                {"error": "Invitation has expired."},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if invitation.is_accepted:
            return Response(
                {"error": "Invitation has already been accepted."},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Create membership
        from django.utils import timezone
        membership, created = Membership.objects.get_or_create(
            user=request.user,
            organization=invitation.organization,
            defaults={
                'role': invitation.role,
                'is_active': True,
                'joined_at': timezone.now()
            }
        )
        
        if not created:
            membership.is_active = True
            membership.role = invitation.role
            membership.joined_at = timezone.now()
            membership.save()
        
        # Mark invitation as accepted
        invitation.accepted_at = timezone.now()
        invitation.save()
        
        return Response({"message": "Invitation accepted successfully."})
        
    except Invitation.DoesNotExist:
        return Response(
            {"error": "Invalid invitation token."},
            status=status.HTTP_404_NOT_FOUND
        )