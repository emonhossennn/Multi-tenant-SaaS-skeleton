from rest_framework import serializers
from .models import Project, ProjectMember
from app.users.serializers import UserSerializer


class ProjectSerializer(serializers.ModelSerializer):
    created_by = UserSerializer(read_only=True)
    member_count = serializers.SerializerMethodField()
    
    class Meta:
        model = Project
        fields = [
            'id', 'name', 'description', 'status', 'is_public',
            'settings', 'created_by', 'member_count', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_by', 'created_at', 'updated_at']
    
    def get_member_count(self, obj):
        return obj.members.count()
    
    def create(self, validated_data):
        validated_data['organization'] = self.context['request'].organization
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)


class ProjectMemberSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    user_id = serializers.UUIDField(write_only=True)
    
    class Meta:
        model = ProjectMember
        fields = ['id', 'user', 'user_id', 'role', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']
    
    def validate_user_id(self, value):
        """Ensure user is a member of the organization."""
        request = self.context['request']
        if not request.organization.members.filter(user_id=value).exists():
            raise serializers.ValidationError(
                "User must be a member of the organization"
            )
        return value