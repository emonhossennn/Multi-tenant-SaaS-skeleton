from django.db import models
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey
import uuid

User = get_user_model()


class AuditLog(models.Model):
    """
    Immutable audit log for tracking all mutating actions in the system.
    """
    ACTIONS = [
        ('CREATE', 'Create'),
        ('UPDATE', 'Update'),
        ('DELETE', 'Delete'),
        ('LOGIN', 'Login'),
        ('LOGOUT', 'Logout'),
        ('INVITE', 'Invite'),
        ('JOIN', 'Join'),
        ('LEAVE', 'Leave'),
        ('PROMOTE', 'Promote'),
        ('DEMOTE', 'Demote'),
        ('SUSPEND', 'Suspend'),
        ('ACTIVATE', 'Activate'),
        ('PAYMENT', 'Payment'),
        ('SUBSCRIPTION', 'Subscription'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    
    # Actor (who performed the action)
    actor = models.ForeignKey(
        User, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True,
        related_name='audit_logs_as_actor'
    )
    actor_ip = models.GenericIPAddressField(null=True, blank=True)
    actor_user_agent = models.TextField(blank=True)
    
    # Action
    action = models.CharField(max_length=20, choices=ACTIONS, db_index=True)
    
    # Target (what was acted upon)
    target_content_type = models.ForeignKey(
        ContentType, 
        on_delete=models.CASCADE,
        null=True,
        blank=True
    )
    target_object_id = models.CharField(max_length=255, null=True, blank=True)
    target_object = GenericForeignKey('target_content_type', 'target_object_id')
    target_representation = models.TextField(blank=True)
    
    # Organization context
    organization = models.ForeignKey(
        'organizations.Organization',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        db_index=True
    )
    
    # Metadata
    metadata = models.JSONField(default=dict, blank=True)
    changes = models.JSONField(default=dict, blank=True)  # Before/after values
    
    class Meta:
        db_table = 'audit_logs'
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['timestamp', 'organization']),
            models.Index(fields=['actor', 'timestamp']),
            models.Index(fields=['action', 'timestamp']),
        ]
    
    def __str__(self):
        actor_name = self.actor.email if self.actor else 'System'
        target_name = self.target_representation or f"{self.target_content_type} {self.target_object_id}"
        return f"{actor_name} {self.action} {target_name} at {self.timestamp}"
    
    def save(self, *args, **kwargs):
        # Ensure audit logs are immutable after creation
        if self.pk:
            raise ValueError("Audit logs cannot be modified after creation")
        super().save(*args, **kwargs)
    
    def delete(self, *args, **kwargs):
        # Prevent deletion of audit logs
        raise ValueError("Audit logs cannot be deleted")


class AuditLogManager:
    """
    Manager for creating audit log entries.
    """
    
    @staticmethod
    def log(action, actor=None, target=None, organization=None, 
            metadata=None, changes=None, request=None):
        """
        Create an audit log entry.
        
        Args:
            action: The action being performed
            actor: User performing the action
            target: Object being acted upon
            organization: Organization context
            metadata: Additional metadata
            changes: Before/after values for updates
            request: HTTP request object for IP/user agent
        """
        audit_data = {
            'action': action,
            'actor': actor,
            'organization': organization,
            'metadata': metadata or {},
            'changes': changes or {},
        }
        
        if target:
            audit_data.update({
                'target_content_type': ContentType.objects.get_for_model(target),
                'target_object_id': str(target.pk),
                'target_representation': str(target),
            })
        
        if request:
            audit_data.update({
                'actor_ip': get_client_ip(request),
                'actor_user_agent': request.META.get('HTTP_USER_AGENT', ''),
            })
        
        return AuditLog.objects.create(**audit_data)


def get_client_ip(request):
    """Extract client IP from request."""
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0]
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip