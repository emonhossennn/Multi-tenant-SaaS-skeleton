try:
    from celery import shared_task
except ImportError:
    # Celery not available, create a dummy decorator
    def shared_task(*args, **kwargs):
        def decorator(func):
            return func
        return decorator
from django.core.mail import send_mail
from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone
import logging

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3)
def send_email_task(self, subject, message, recipient_list, html_message=None):
    """
    Send email asynchronously.
    """
    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=recipient_list,
            html_message=html_message,
            fail_silently=False
        )
        logger.info(f"Email sent successfully to {recipient_list}")
    except Exception as exc:
        logger.error(f"Email sending failed: {exc}")
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))


@shared_task
def send_invitation_email(invitation_id):
    """
    Send organization invitation email.
    """
    from app.organizations.models import OrganizationInvitation
    
    try:
        invitation = OrganizationInvitation.objects.get(id=invitation_id)
        
        context = {
            'invitation': invitation,
            'organization': invitation.organization,
            'invited_by': invitation.invited_by,
            'accept_url': f"{settings.FRONTEND_URL}/invitations/{invitation.token}/accept",
        }
        
        html_message = render_to_string('emails/invitation.html', context)
        plain_message = render_to_string('emails/invitation.txt', context)
        
        send_email_task.delay(
            subject=f"Invitation to join {invitation.organization.name}",
            message=plain_message,
            recipient_list=[invitation.email],
            html_message=html_message
        )
        
    except OrganizationInvitation.DoesNotExist:
        logger.error(f"Invitation {invitation_id} not found")


@shared_task
def cleanup_expired_invitations():
    """
    Clean up expired invitations.
    """
    from app.organizations.models import OrganizationInvitation
    
    expired_count = OrganizationInvitation.objects.filter(
        expires_at__lt=timezone.now(),
        status='PENDING'
    ).update(status='EXPIRED')
    
    logger.info(f"Marked {expired_count} invitations as expired")


@shared_task
def generate_usage_reports():
    """
    Generate usage reports for organizations.
    """
    from app.organizations.models import Organization
    from app.billing.models import Subscription
    
    for org in Organization.objects.filter(is_active=True):
        try:
            subscription = org.subscription
            
            # Calculate usage metrics
            user_count = org.members.count()
            project_count = org.projects.filter(status='ACTIVE').count()
            
            # Check limits
            if not subscription.usage_within_limits('users', user_count):
                logger.warning(f"Organization {org.name} exceeds user limit")
            
            if not subscription.usage_within_limits('projects', project_count):
                logger.warning(f"Organization {org.name} exceeds project limit")
                
        except Subscription.DoesNotExist:
            logger.warning(f"Organization {org.name} has no subscription")
        except Exception as e:
            logger.error(f"Error processing usage for {org.name}: {e}")


@shared_task
def backup_audit_logs():
    """
    Archive old audit logs to external storage.
    """
    from app.audit.models import AuditLog
    from datetime import timedelta
    
    # Archive logs older than 1 year
    cutoff_date = timezone.now() - timedelta(days=365)
    old_logs = AuditLog.objects.filter(timestamp__lt=cutoff_date)
    
    # In a real implementation, you would export these to S3 or similar
    count = old_logs.count()
    logger.info(f"Found {count} audit logs ready for archival")
    
    # For now, just log the count
    # old_logs.delete()  # Uncomment when archival is implemented