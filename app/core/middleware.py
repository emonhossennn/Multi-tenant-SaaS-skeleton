"""
Middleware for handling organization resolution and request logging.
"""
import logging
import uuid
from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.utils.deprecation import MiddlewareMixin

logger = logging.getLogger(__name__)


class OrganizationResolverMiddleware(MiddlewareMixin):
    """
    Middleware to resolve the current organization for multi-tenant requests.
    
    Resolves organization by:
    1. X-Organization-ID header
    2. Subdomain mapping (if configured)
    3. Default membership (if user has only one org)
    """

    def process_request(self, request):
        request.organization = None
        request.organization_id = None

        # Skip for non-API requests and ops endpoints
        if not request.path.startswith('/api/') or request.path.startswith('/ops/'):
            return None

        # Skip for auth endpoints
        if request.path.startswith('/api/v1/auth/'):
            return None

        # Only process for authenticated users
        if not hasattr(request, 'user') or not request.user.is_authenticated:
            return None

        organization = self._resolve_organization(request)
        
        if organization:
            request.organization = organization
            request.organization_id = str(organization.id)
            
            # Set PostgreSQL session variable for RLS
            with connection.cursor() as cursor:
                cursor.execute(
                    "SET app.current_organization = %s", 
                    [str(organization.id)]
                )
        
        return None

    def _resolve_organization(self, request):
        """Resolve organization from various sources."""
        from app.organizations.models import Organization, Membership
        
        # 1. Try X-Organization-ID header
        org_header = settings.DEFAULT_ORGANIZATION_HEADER
        org_id = request.META.get(f'HTTP_{org_header.upper().replace("-", "_")}')
        
        if org_id:
            try:
                org_uuid = uuid.UUID(org_id)
                membership = Membership.objects.select_related('organization').get(
                    user=request.user,
                    organization_id=org_uuid
                )
                return membership.organization
            except (ValueError, Membership.DoesNotExist):
                pass

        # 2. Try subdomain mapping (placeholder for future implementation)
        # subdomain = self._extract_subdomain(request)
        # if subdomain:
        #     try:
        #         return Organization.objects.get(slug=subdomain)
        #     except Organization.DoesNotExist:
        #         pass

        # 3. Default to user's only organization if they have exactly one
        memberships = Membership.objects.filter(user=request.user).select_related('organization')
        if memberships.count() == 1:
            return memberships.first().organization

        return None

    def _extract_subdomain(self, request):
        """Extract subdomain from request (placeholder)."""
        # Implementation would depend on your domain structure
        # e.g., tenant.example.com -> tenant
        return None


class RequestLoggingMiddleware(MiddlewareMixin):
    """Middleware for structured request logging."""

    def process_request(self, request):
        # Generate request ID for tracing
        request.id = str(uuid.uuid4())
        
        # Log request start
        logger.info(
            "Request started",
            extra={
                "request_id": request.id,
                "method": request.method,
                "path": request.path,
                "user_id": getattr(request.user, 'id', None) if hasattr(request, 'user') else None,
                "organization_id": getattr(request, 'organization_id', None),
                "ip": self._get_client_ip(request),
                "user_agent": request.META.get('HTTP_USER_AGENT', ''),
            }
        )

    def process_response(self, request, response):
        # Log request completion
        if hasattr(request, 'id'):
            logger.info(
                "Request completed",
                extra={
                    "request_id": request.id,
                    "status_code": response.status_code,
                    "content_length": len(response.content) if hasattr(response, 'content') else 0,
                }
            )
        return response

    def _get_client_ip(self, request):
        """Get client IP address from request."""
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            return x_forwarded_for.split(',')[0].strip()
        return request.META.get('REMOTE_ADDR')