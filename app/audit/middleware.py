from django.utils.deprecation import MiddlewareMixin
from .models import AuditLogManager


class AuditMiddleware(MiddlewareMixin):
    """
    Middleware to automatically log certain actions.
    """
    
    def process_request(self, request):
        # Store request in thread-local storage for access in models/views
        request._audit_manager = AuditLogManager()
        return None
    
    def process_response(self, request, response):
        # Log successful login/logout actions
        if hasattr(request, 'user') and request.user.is_authenticated:
            if request.path.endswith('/auth/login/') and response.status_code == 200:
                AuditLogManager.log(
                    action='LOGIN',
                    actor=request.user,
                    organization=getattr(request, 'organization', None),
                    request=request
                )
            elif request.path.endswith('/auth/logout/') and response.status_code == 200:
                AuditLogManager.log(
                    action='LOGOUT',
                    actor=request.user,
                    organization=getattr(request, 'organization', None),
                    request=request
                )
        
        return response