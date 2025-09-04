from django.conf import settings
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.utils.decorators import method_decorator
from django.utils import timezone
from datetime import timedelta
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
import stripe
import json
import logging

from .models import Subscription, Invoice, WebhookEvent, SubscriptionPlan
from .serializers import SubscriptionSerializer, InvoiceSerializer, SubscriptionPlanSerializer
from app.core.permissions import BillingPermission

logger = logging.getLogger(__name__)
stripe.api_key = settings.STRIPE_SECRET_KEY


class SubscriptionPlanListView(APIView):
    """
    List available subscription plans.
    """
    
    def get(self, request):
        plans = SubscriptionPlan.objects.filter(is_active=True)
        serializer = SubscriptionPlanSerializer(plans, many=True)
        return Response(serializer.data)


class OrganizationSubscriptionView(APIView):
    """
    Manage organization subscription.
    """
    permission_classes = [IsAuthenticated, BillingPermission]
    
    def get(self, request):
        """Get current subscription details."""
        try:
            subscription = request.organization.subscription
            serializer = SubscriptionSerializer(subscription)
            return Response(serializer.data)
        except Subscription.DoesNotExist:
            return Response(
                {'detail': 'No active subscription found'}, 
                status=status.HTTP_404_NOT_FOUND
            )
    
    def post(self, request):
        """Create or update subscription."""
        plan_id = request.data.get('plan_id')
        billing_cycle = request.data.get('billing_cycle', 'MONTHLY')
        
        try:
            plan = SubscriptionPlan.objects.get(id=plan_id, is_active=True)
        except SubscriptionPlan.DoesNotExist:
            return Response(
                {'detail': 'Invalid subscription plan'}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Handle free plan
        if plan.plan_type == 'FREE':
            subscription, created = Subscription.objects.get_or_create(
                organization=request.organization,
                defaults={
                    'plan': plan,
                    'status': 'ACTIVE',
                    'billing_cycle': billing_cycle,
                    'current_period_start': timezone.now(),
                    'current_period_end': timezone.now() + timedelta(days=30),
                }
            )
            if not created:
                subscription.plan = plan
                subscription.save()
            
            serializer = SubscriptionSerializer(subscription)
            return Response(serializer.data)
        
        # Handle paid plans with Stripe
        try:
            # Create or retrieve Stripe customer
            customer = self._get_or_create_stripe_customer(request.organization, request.user)
            
            # Create Stripe subscription
            stripe_subscription = stripe.Subscription.create(
                customer=customer.id,
                items=[{
                    'price': plan.stripe_price_id,
                }],
                metadata={
                    'organization_id': str(request.organization.id),
                }
            )
            
            # Create or update local subscription
            subscription, created = Subscription.objects.get_or_create(
                organization=request.organization,
                defaults={
                    'plan': plan,
                    'stripe_subscription_id': stripe_subscription.id,
                    'stripe_customer_id': customer.id,
                    'status': stripe_subscription.status.upper(),
                    'billing_cycle': billing_cycle,
                    'current_period_start': timezone.datetime.fromtimestamp(
                        stripe_subscription.current_period_start, tz=timezone.utc
                    ),
                    'current_period_end': timezone.datetime.fromtimestamp(
                        stripe_subscription.current_period_end, tz=timezone.utc
                    ),
                }
            )
            
            serializer = SubscriptionSerializer(subscription)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
            
        except stripe.error.StripeError as e:
            logger.error(f"Stripe error creating subscription: {e}")
            return Response(
                {'detail': 'Payment processing error'}, 
                status=status.HTTP_400_BAD_REQUEST
            )
    
    def _get_or_create_stripe_customer(self, organization, user):
        """Get or create Stripe customer for organization."""
        try:
            # Try to find existing customer
            customers = stripe.Customer.list(
                email=user.email,
                limit=1
            )
            if customers.data:
                return customers.data[0]
        except stripe.error.StripeError:
            pass
        
        # Create new customer
        return stripe.Customer.create(
            email=user.email,
            name=organization.name,
            metadata={
                'organization_id': str(organization.id),
                'user_id': str(user.id),
            }
        )


class InvoiceListView(APIView):
    """
    List organization invoices.
    """
    permission_classes = [IsAuthenticated, BillingPermission]
    
    def get(self, request):
        try:
            subscription = request.organization.subscription
            invoices = subscription.invoices.all()
            serializer = InvoiceSerializer(invoices, many=True)
            return Response(serializer.data)
        except Subscription.DoesNotExist:
            return Response([])


@csrf_exempt
@require_POST
def stripe_webhook(request):
    """
    Handle Stripe webhook events.
    """
    payload = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')
    
    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
        )
    except ValueError:
        logger.error("Invalid payload in Stripe webhook")
        return HttpResponse(status=400)
    except stripe.error.SignatureVerificationError:
        logger.error("Invalid signature in Stripe webhook")
        return HttpResponse(status=400)
    
    # Log the webhook event
    webhook_event, created = WebhookEvent.objects.get_or_create(
        stripe_event_id=event['id'],
        defaults={
            'event_type': event['type'],
            'event_data': event['data'],
        }
    )
    
    if not created and webhook_event.processed:
        # Already processed this event
        return HttpResponse(status=200)
    
    try:
        # Handle different event types
        if event['type'] == 'customer.subscription.updated':
            _handle_subscription_updated(event['data']['object'])
        elif event['type'] == 'customer.subscription.deleted':
            _handle_subscription_deleted(event['data']['object'])
        elif event['type'] == 'invoice.payment_succeeded':
            _handle_invoice_payment_succeeded(event['data']['object'])
        elif event['type'] == 'invoice.payment_failed':
            _handle_invoice_payment_failed(event['data']['object'])
        
        webhook_event.processed = True
        webhook_event.processed_at = timezone.now()
        webhook_event.save()
        
    except Exception as e:
        logger.error(f"Error processing webhook {event['id']}: {e}")
        webhook_event.error_message = str(e)
        webhook_event.save()
        return HttpResponse(status=500)
    
    return HttpResponse(status=200)


def _handle_subscription_updated(stripe_subscription):
    """Handle subscription update from Stripe."""
    try:
        subscription = Subscription.objects.get(
            stripe_subscription_id=stripe_subscription['id']
        )
        subscription.status = stripe_subscription['status'].upper()
        subscription.current_period_start = timezone.datetime.fromtimestamp(
            stripe_subscription['current_period_start'], tz=timezone.utc
        )
        subscription.current_period_end = timezone.datetime.fromtimestamp(
            stripe_subscription['current_period_end'], tz=timezone.utc
        )
        subscription.save()
    except Subscription.DoesNotExist:
        logger.warning(f"Subscription not found for Stripe ID: {stripe_subscription['id']}")


def _handle_subscription_deleted(stripe_subscription):
    """Handle subscription cancellation from Stripe."""
    try:
        subscription = Subscription.objects.get(
            stripe_subscription_id=stripe_subscription['id']
        )
        subscription.status = 'CANCELED'
        subscription.canceled_at = timezone.now()
        subscription.save()
    except Subscription.DoesNotExist:
        logger.warning(f"Subscription not found for Stripe ID: {stripe_subscription['id']}")


def _handle_invoice_payment_succeeded(stripe_invoice):
    """Handle successful invoice payment from Stripe."""
    try:
        subscription = Subscription.objects.get(
            stripe_subscription_id=stripe_invoice['subscription']
        )
        
        invoice, created = Invoice.objects.get_or_create(
            stripe_invoice_id=stripe_invoice['id'],
            defaults={
                'subscription': subscription,
                'status': stripe_invoice['status'].upper(),
                'amount_due': stripe_invoice['amount_due'] / 100,  # Convert from cents
                'amount_paid': stripe_invoice['amount_paid'] / 100,
                'currency': stripe_invoice['currency'].upper(),
                'invoice_date': timezone.datetime.fromtimestamp(
                    stripe_invoice['created'], tz=timezone.utc
                ),
                'paid_at': timezone.datetime.fromtimestamp(
                    stripe_invoice['status_transitions']['paid_at'], tz=timezone.utc
                ) if stripe_invoice['status_transitions']['paid_at'] else None,
            }
        )
        
        if not created:
            invoice.status = stripe_invoice['status'].upper()
            invoice.amount_paid = stripe_invoice['amount_paid'] / 100
            invoice.paid_at = timezone.datetime.fromtimestamp(
                stripe_invoice['status_transitions']['paid_at'], tz=timezone.utc
            ) if stripe_invoice['status_transitions']['paid_at'] else None
            invoice.save()
            
    except Subscription.DoesNotExist:
        logger.warning(f"Subscription not found for Stripe invoice: {stripe_invoice['id']}")


def _handle_invoice_payment_failed(stripe_invoice):
    """Handle failed invoice payment from Stripe."""
    try:
        subscription = Subscription.objects.get(
            stripe_subscription_id=stripe_invoice['subscription']
        )
        
        invoice, created = Invoice.objects.get_or_create(
            stripe_invoice_id=stripe_invoice['id'],
            defaults={
                'subscription': subscription,
                'status': stripe_invoice['status'].upper(),
                'amount_due': stripe_invoice['amount_due'] / 100,
                'amount_paid': stripe_invoice['amount_paid'] / 100,
                'currency': stripe_invoice['currency'].upper(),
                'invoice_date': timezone.datetime.fromtimestamp(
                    stripe_invoice['created'], tz=timezone.utc
                ),
            }
        )
        
        if not created:
            invoice.status = stripe_invoice['status'].upper()
            invoice.save()
            
    except Subscription.DoesNotExist:
        logger.warning(f"Subscription not found for Stripe invoice: {stripe_invoice['id']}")