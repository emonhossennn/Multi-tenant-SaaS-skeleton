"""
Serializers for organization-related models.
"""
from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import Organization, Membership, Invitation

User = get_user_model()


class OrganizationSerializer(serializers.ModelSerializer):
    """Serializer for organization model."""
    
    member_count = serializers.SerializerMethodField()
    user_role = serializers.SerializerMethodField()
    
    class Meta:
        model = Organization
        fields = ('id', 'name', 'slug', 'description', 'billing_status', 
                 'member_count', 'user_role', 'created_at', 'updated_at')
        read_only_fields = ('id', 'slug', 'billing_status', 'created_at', 'updated_at')
    
    def get_member_count(self, obj):
        return obj.memberships.filter(is_active=True).count()
    
    def get_user_role(self, obj):
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            try:
                membership = Membership.objects.get(
                    user=request.user, 
                    organization=obj,
                    is_active=True
                )
                return membership.role
            except Membership.DoesNotExist:
                pass
        return None


class MembershipSerializer(serializers.ModelSerializer):
    """Serializer for membership model."""
    
    user_email = serializers.EmailField(source='user.email', read_only=True)
    user_name = serializers.CharField(source='user.full_name', read_only=True)
    organization_name = serializers.CharField(source='organization.name', read_only=True)
    
    class Meta:
        model = Membership
        fields = ('id', 'user', 'user_email', 'user_name', 'organization', 
                 'organization_name', 'role', 'is_active', 'joined_at', 'created_at')
        read_only_fields = ('id', 'user', 'organization', 'joined_at', 'created_at')


class InvitationSerializer(serializers.ModelSerializer):
    """Serializer for invitation model."""
    
    invited_by_name = serializers.CharField(source='invited_by.full_name', read_only=True)
    organization_name = serializers.CharField(source='organization.name', read_only=True)
    
    class Meta:
        model = Invitation
        fields = ('id', 'email', 'organization', 'organization_name', 'role', 
                 'invited_by', 'invited_by_name', 'expires_at', 'created_at')
        read_only_fields = ('id', 'invited_by', 'expires_at', 'created_at')
    
    def validate_email(self, value):
        organization = self.context.get('organization')
        if organization:
            # Check if user is already a member
            if User.objects.filter(email=value, memberships__organization=organization).exists():
                raise serializers.ValidationError("User is already a member of this organization.")
            
            # Check if invitation already exists
            if Invitation.objects.filter(
                email=value, 
                organization=organization,
                accepted_at__isnull=True
            ).exists():
                raise serializers.ValidationError("Invitation already sent to this email.")
        
        return value


class OrganizationCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating organizations."""
    
    class Meta:
        model = Organization
        fields = ('name', 'description')
    
    def create(self, validated_data):
        user = self.context['request'].user
        organization = Organization.objects.create(**validated_data)
        
        # Create owner membership
        Membership.objects.create(
            user=user,
            organization=organization,
            role='OWNER',
            is_active=True,
            joined_at=organization.created_at
        )
        
        return organization