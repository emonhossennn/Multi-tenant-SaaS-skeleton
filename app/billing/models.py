from django.db import models
from django.utils import timezone
import uuid


class SubscriptionPlan(models.Model):
    """
    Available subscription plans.
    """
    PLAN_TYPES = [
        ('FREE', 'Free'),
        ('STARTER', 'Starter'),
        ('PROFESSIONAL', 'Professional'),
        ('ENTERPRISE', 'Enterprise'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    plan_type = models.CharField(max_length=20, choices=PLAN_TYPES, unique=True)
    stripe_price_id = models.CharField(max_length=100, blank=True)
    
    # Pricing
    price_monthly = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    price_yearly = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    
    # Limits
    max_users = models.IntegerField(default=1)
    max_projects = models.IntegerField(default=1)
    max_storage_gb = models.IntegerField(default=1)
    
    # Features
    features = models.JSONField(default=list)
    
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'subscription_plans'
        ordering = ['price_monthly']
    
    def __str__(self):
        return f"{self.name} - ${self.price_monthly}/month"


class Subscription(models.Model):
    """
    Organization subscription to a plan.
    """
    STATUS_CHOICES = [
        ('ACTIVE', 'Active'),
        ('PAST_DUE', 'Past Due'),
        ('CANCELED', 'Canceled'),
        ('UNPAID', 'Unpaid'),
        ('TRIALING', 'Trialing'),
    ]
    
    BILLING_CYCLES = [
        ('MONTHLY', 'Monthly'),
        ('YEARLY', 'Yearly'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.OneToOneField(
        'organizations.Organization',
        on_delete=models.CASCADE,
        related_name='subscription'
    )
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT)
    
    # Stripe integration
    stripe_subscription_id = models.CharField(max_length=100, blank=True)
    stripe_customer_id = models.CharField(max_length=100, blank=True)
    
    # Subscription details
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='ACTIVE')
    billing_cycle = models.CharField(max_length=10, choices=BILLING_CYCLES, default='MONTHLY')
    
    # Dates
    current_period_start = models.DateTimeField()
    current_period_end = models.DateTimeField()
    trial_end = models.DateTimeField(null=True, blank=True)
    canceled_at = models.DateTimeField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'subscriptions'
    
    def __str__(self):
        return f"{self.organization.name} - {self.plan.name} ({self.status})"
    
    @property
    def is_active(self):
        """Check if subscription is currently active."""
        return self.status in ['ACTIVE', 'TRIALING'] and self.current_period_end > timezone.now()
    
    @property
    def is_trial(self):
        """Check if subscription is in trial period."""
        return (
            self.status == 'TRIALING' and 
            self.trial_end and 
            self.trial_end > timezone.now()
        )
    
    def can_access_feature(self, feature):
        """Check if subscription plan includes a specific feature."""
        return feature in self.plan.features
    
    def usage_within_limits(self, usage_type, current_usage):
        """Check if current usage is within plan limits."""
        limits = {
            'users': self.plan.max_users,
            'projects': self.plan.max_projects,
            'storage_gb': self.plan.max_storage_gb,
        }
        
        limit = limits.get(usage_type)
        if limit is None:
            return True
        
        return current_usage <= limit


class Invoice(models.Model):
    """
    Billing invoices from Stripe.
    """
    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('OPEN', 'Open'),
        ('PAID', 'Paid'),
        ('VOID', 'Void'),
        ('UNCOLLECTIBLE', 'Uncollectible'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    subscription = models.ForeignKey(Subscription, on_delete=models.CASCADE, related_name='invoices')
    
    # Stripe data
    stripe_invoice_id = models.CharField(max_length=100, unique=True)
    stripe_invoice_url = models.URLField(blank=True)
    
    # Invoice details
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    amount_due = models.DecimalField(max_digits=10, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default='USD')
    
    # Dates
    invoice_date = models.DateTimeField()
    due_date = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'invoices'
        ordering = ['-invoice_date']
    
    def __str__(self):
        return f"Invoice {self.stripe_invoice_id} - ${self.amount_due}"


class WebhookEvent(models.Model):
    """
    Log of Stripe webhook events for debugging and audit.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    stripe_event_id = models.CharField(max_length=100, unique=True)
    event_type = models.CharField(max_length=100)
    processed = models.BooleanField(default=False)
    error_message = models.TextField(blank=True)
    
    # Raw event data
    event_data = models.JSONField()
    
    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        db_table = 'webhook_events'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.event_type} - {self.stripe_event_id}"