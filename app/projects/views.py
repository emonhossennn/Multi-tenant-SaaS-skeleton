from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet
from rest_framework.permissions import IsAuthenticated

from .models import Project, ProjectMember
from .serializers import ProjectSerializer, ProjectMemberSerializer
from app.core.permissions import ProjectPermission
from app.core.mixins import TenantQuerySetMixin
from app.audit.models import AuditLogManager


class ProjectViewSet(TenantQuerySetMixin, ModelViewSet):
    """
    ViewSet for managing projects within an organization.
    """
    serializer_class = ProjectSerializer
    permission_classes = [IsAuthenticated, ProjectPermission]
    filterset_fields = ['status', 'is_public']
    search_fields = ['name', 'description']
    ordering_fields = ['name', 'created_at', 'updated_at']
    ordering = ['name']
    
    def get_queryset(self):
        return Project.objects.filter(
            organization=self.request.organization,
            status__in=['ACTIVE', 'ARCHIVED']
        ).select_related('created_by', 'organization')
    
    def perform_create(self, serializer):
        project = serializer.save()
        
        # Add creator as project owner
        ProjectMember.objects.create(
            project=project,
            user=self.request.user,
            role='OWNER'
        )
        
        # Log the action
        AuditLogManager.log(
            action='CREATE',
            actor=self.request.user,
            target=project,
            organization=self.request.organization,
            request=self.request
        )
    
    def perform_update(self, serializer):
        old_data = {
            'name': serializer.instance.name,
            'description': serializer.instance.description,
            'status': serializer.instance.status,
            'is_public': serializer.instance.is_public,
        }
        
        project = serializer.save()
        
        new_data = {
            'name': project.name,
            'description': project.description,
            'status': project.status,
            'is_public': project.is_public,
        }
        
        # Log the action
        AuditLogManager.log(
            action='UPDATE',
            actor=self.request.user,
            target=project,
            organization=self.request.organization,
            changes={'before': old_data, 'after': new_data},
            request=self.request
        )
    
    def perform_destroy(self, instance):
        # Soft delete
        instance.status = 'DELETED'
        instance.save()
        
        # Log the action
        AuditLogManager.log(
            action='DELETE',
            actor=self.request.user,
            target=instance,
            organization=self.request.organization,
            request=self.request
        )
    
    @action(detail=True, methods=['get', 'post'])
    def members(self, request, pk=None):
        """Manage project members."""
        project = self.get_object()
        
        if request.method == 'GET':
            members = project.members.select_related('user').all()
            serializer = ProjectMemberSerializer(members, many=True)
            return Response(serializer.data)
        
        elif request.method == 'POST':
            serializer = ProjectMemberSerializer(
                data=request.data,
                context={'request': request}
            )
            if serializer.is_valid():
                member = serializer.save(project=project)
                
                # Log the action
                AuditLogManager.log(
                    action='INVITE',
                    actor=request.user,
                    target=project,
                    organization=request.organization,
                    metadata={
                        'invited_user': member.user.email,
                        'role': member.role
                    },
                    request=request
                )
                
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['patch', 'delete'], url_path='members/(?P<member_id>[^/.]+)')
    def member_detail(self, request, pk=None, member_id=None):
        """Update or remove project member."""
        project = self.get_object()
        
        try:
            member = project.members.get(id=member_id)
        except ProjectMember.DoesNotExist:
            return Response(
                {'detail': 'Member not found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
        
        if request.method == 'PATCH':
            serializer = ProjectMemberSerializer(
                member, 
                data=request.data, 
                partial=True,
                context={'request': request}
            )
            if serializer.is_valid():
                old_role = member.role
                member = serializer.save()
                
                # Log the action
                AuditLogManager.log(
                    action='UPDATE',
                    actor=request.user,
                    target=project,
                    organization=request.organization,
                    metadata={
                        'user': member.user.email,
                        'old_role': old_role,
                        'new_role': member.role
                    },
                    request=request
                )
                
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        elif request.method == 'DELETE':
            user_email = member.user.email
            member.delete()
            
            # Log the action
            AuditLogManager.log(
                action='LEAVE',
                actor=request.user,
                target=project,
                organization=request.organization,
                metadata={'removed_user': user_email},
                request=request
            )
            
            return Response(status=status.HTTP_204_NO_CONTENT)