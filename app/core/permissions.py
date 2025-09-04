"""
Centralized permissions system for multi-tenant RBAC.
"""
from enum import Enum
from rest_framework import permissions
from rest_framework.exceptions import PermissionDenied


class Role(Enum):
    """User roles within an organization."""
    OWNER = "OWNER"
    ADMIN = "ADMIN"
    MEMBER = "MEMBER"
    BILLING = "BILLING"
    READONLY = "READONLY"


class Action(Enum):
    """Actions that can be performed on resources."""
    CREATE = "CREATE"
    READ = "READ"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    INVITE = "INVITE"
    REMOVE = "REMOVE"
    MANAGE_BILLING = "MANAGE_BILLING"


class Resource(Enum):
    """Resources in the system."""
    ORGANIZATION = "ORGANIZATION"
    MEMBERSHIP = "MEMBERSHIP"
    PROJECT = "PROJECT"
    ITEM = "ITEM"
    AUDIT_LOG = "AUDIT_LOG"
    BILLING = "BILLING"


# Permissions matrix: {(resource, action): [allowed_roles]}
PERMISSIONS_MATRIX = {
    # Organization settings
    (Resource.ORGANIZATION, Action.READ): [Role.OWNER, Role.ADMIN, Role.BILLING, Role.READONLY],
    (Resource.ORGANIZATION, Action.UPDATE): [Role.OWNER, Role.ADMIN],
    (Resource.ORGANIZATION, Action.DELETE): [Role.OWNER],
    
    # Memberships
    (Resource.MEMBERSHIP, Action.READ): [Role.OWNER, Role.ADMIN],
    (Resource.MEMBERSHIP, Action.INVITE): [Role.OWNER, Role.ADMIN],
    (Resource.MEMBERSHIP, Action.UPDATE): [Role.OWNER, Role.ADMIN],
    (Resource.MEMBERSHIP, Action.REMOVE): [Role.OWNER, Role.ADMIN],
    
    # Projects
    (Resource.PROJECT, Action.CREATE): [Role.OWNER, Role.ADMIN, Role.MEMBER],
    (Resource.PROJECT, Action.READ): [Role.OWNER, Role.ADMIN, Role.MEMBER, Role.BILLING, Role.READONLY],
    (Resource.PROJECT, Action.UPDATE): [Role.OWNER, Role.ADMIN, Role.MEMBER],
    (Resource.PROJECT, Action.DELETE): [Role.OWNER, Role.ADMIN, Role.MEMBER],
    
    # Items
    (Resource.ITEM, Action.CREATE): [Role.OWNER, Role.ADMIN, Role.MEMBER],
    (Resource.ITEM, Action.READ): [Role.OWNER, Role.ADMIN, Role.MEMBER, Role.BILLING, Role.READONLY],
    (Resource.ITEM, Action.UPDATE): [Role.OWNER, Role.ADMIN, Role.MEMBER],
    (Resource.ITEM, Action.DELETE): [Role.OWNER, Role.ADMIN, Role.MEMBER],
    
    # Audit logs
    (Resource.AUDIT_LOG, Action.READ): [Role.OWNER, Role.ADMIN],
    
    # Billing
    (Resource.BILLING, Action.READ): [Role.OWNER, Role.BILLING],
    (Resource.BILLING, Action.MANAGE_BILLING): [Role.OWNER, Role.BILLING],
}


def has_permission(user_role: str, resource: Resource, action: Action) -> bool:
    """Check if a user role has permission for a resource action."""
    try:
        role = Role(user_role)
        allowed_roles = PERMISSIONS_MATRIX.get((resource, action), [])
        return role in allowed_roles
    except ValueError:
        return False


class BaseOrganizationPermission(permissions.BasePermission):
    """Base permission class for organization-scoped resources."""
    
    resource = None  # Override in subclasses
    
    def has_permission(self, request, view):
        """Check if user has permission to access the resource."""
        if not request.user.is_authenticated:
            return False
            
        if not request.organization:
            return False
            
        # Get user's role in the current organization
        from app.organizations.models import Membership
        try:
            membership = Membership.objects.get(
                user=request.user,
                organization=request.organization
            )
            user_role = membership.role
        except Membership.DoesNotExist:
            return False
        
        # Map HTTP methods to actions
        action_map = {
            'GET': Action.READ,
            'POST': Action.CREATE,
            'PUT': Action.UPDATE,
            'PATCH': Action.UPDATE,
            'DELETE': Action.DELETE,
        }
        
        action = action_map.get(request.method)
        if not action:
            return False
            
        return has_permission(user_role, self.resource, action)
    
    def has_object_permission(self, request, view, obj):
        """Check if user has permission to access a specific object."""
        # Ensure object belongs to the current organization
        if hasattr(obj, 'organization') and obj.organization != request.organization:
            return False
            
        return self.has_permission(request, view)


class OrganizationPermission(BaseOrganizationPermission):
    """Permission class for organization resources."""
    resource = Resource.ORGANIZATION


class MembershipPermission(BaseOrganizationPermission):
    """Permission class for membership resources."""
    resource = Resource.MEMBERSHIP


class ProjectPermission(BaseOrganizationPermission):
    """Permission class for project resources."""
    resource = Resource.PROJECT


class ItemPermission(BaseOrganizationPermission):
    """Permission class for item resources."""
    resource = Resource.ITEM


class AuditLogPermission(BaseOrganizationPermission):
    """Permission class for audit log resources."""
    resource = Resource.AUDIT_LOG


class BillingPermission(BaseOrganizationPermission):
    """Permission class for billing resources."""
    resource = Resource.BILLING


class RequireActiveSubscription(permissions.BasePermission):
    """Permission that requires an active subscription for write operations."""
    
    def has_permission(self, request, view):
        # Only check for write operations
        if request.method in permissions.SAFE_METHODS:
            return True
            
        if not request.organization:
            return False
            
        # Check if organization has active billing status
        return request.organization.billing_status == 'active'