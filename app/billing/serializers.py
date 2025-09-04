from rest_framework import serializers
from .models import SubscriptionPlan, Subscription, Invoice


class SubscriptionPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlan
        fields = [
            'id', 'name', 'plan_type', 'price_monthly', 'price_yearly',
            'max_users', 'max_projects', 'max_storage_gb', 'features'
        ]


class SubscriptionSerializer(serializers.ModelSerializer):
    plan = SubscriptionPlanSerializer(read_only=True)
    is_active = serializers.ReadOnlyField()
    is_trial = serializers.ReadOnlyField()
    
    class Meta:
        model = Subscription
        fields = [
            'id', 'plan', 'status', 'billing_cycle', 'is_active', 'is_trial',
            'current_period_start', 'current_period_end', 'trial_end',
            'created_at', 'updated_at'
        ]


class InvoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Invoice
        fields = [
            'id', 'stripe_invoice_id', 'stripe_invoice_url', 'status',
            'amount_due', 'amount_paid', 'currency', 'invoice_date',
            'due_date', 'paid_at', 'created_at'
        ]