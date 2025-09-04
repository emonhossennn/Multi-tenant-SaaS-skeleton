"""
Organization and membership models for multi-tenancy.
"""
from django.db import models
from django.contrib.auth import get_user_model
from django.utils.text import slugify
from app.core.models import BaseModel
from app.core.mixins import SoftDeleteMixin

User = get_user_model()


class Organization(BaseModel, SoftDeleteMixin):
    """Organization model representing a tenant."""
    
    BILLING_STATUS_CHOICES = [
        ('trial', 'Trial'),
        ('active', 'Active'),
        ('past_due', 'Past Due'),
        ('canceled', 'Canceled'),
    ]
    
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True)
    description = models.TextField(blank=True)
    billing_status = models.CharField(
        max_length=20, 
        choices=BILLING_STATUS_CHOICES, 
        default='trial'
    )
    
    # Billing information
    stripe_customer_id = models.CharField(max_length=255, blank=True)
    subscription_id = models.CharField(max_length=255, blank=True)
    trial_ends_at = models.DateTimeField(null=True, blank=True)
    
    # Settings
    settings = models.JSONField(default=dict, blank=True)
    
    class Meta:
        db_table = 'organizations'
        ordering = ['name']
        
    def __str__(self):
        return self.name
    
    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)
    
    @property
    def is_active(self):
        """Check if organization has active billing status."""
        return self.billing_status == 'active'


class Membership(BaseModel):
    """Membership model linking users to organizations with roles."""
    
    ROLE_CHOICES = [
        ('OWNER', 'Owner'),
        ('ADMIN', 'Admin'),
        ('MEMBER', 'Member'),
        ('BILLING', 'Billing'),
        ('READONLY', 'Read Only'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='memberships')
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='memberships')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    is_active = models.BooleanField(default=True)
    
    # Invitation tracking
    invited_by = models.ForeignKey(
        User, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True,
        related_name='sent_invitations'
    )
    invited_at = models.DateTimeField(null=True, blank=True)
    joined_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        db_table = 'memberships'
        unique_together = ['user', 'organization']
        ordering = ['organization__name', 'user__email']
        
    def __str__(self):
        return f"{self.user.email} - {self.organization.name} ({self.role})"


class Invitation(BaseModel):
    """Invitation model for pending organization invitations."""
    
    email = models.EmailField()
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='invitations')
    role = models.CharField(max_length=20, choices=Membership.ROLE_CHOICES)
    invited_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='invitations_sent')
    token = models.CharField(max_length=255, unique=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        db_table = 'invitations'
        unique_together = ['email', 'organization']
        
    def __str__(self):
        return f"Invitation for {self.email} to {self.organization.name}"
    
    @property
    def is_expired(self):
        from django.utils import timezone
        return timezone.now() > self.expires_at
    
    @property
    def is_accepted(self):
        return self.accepted_at is not None