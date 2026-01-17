"""Permission constants for RBAC system."""
from enum import Enum


class Permission(str, Enum):
    """Permission enum for role-based access control."""

    # Organization permissions
    ORG_READ = "org:read"
    ORG_UPDATE = "org:update"

    # Location permissions
    LOCATION_READ = "location:read"
    LOCATION_WRITE = "location:write"
    LOCATION_DELETE = "location:delete"
    LOCATION_ASSIGN = "location:assign"

    # User permissions
    USER_INVITE = "user:invite"
    USER_ROLE_UPDATE = "user:role:update"
    USER_LIST = "user:list"
    USER_LOCATION_ASSIGN = "user:location:assign"

    # Agent permissions
    AGENT_READ = "agent:read"
    AGENT_WRITE = "agent:write"

    # Provider permissions
    PROVIDER_READ = "provider:read"
    PROVIDER_WRITE = "provider:write"
    PROVIDER_DELETE = "provider:delete"
    PROVIDER_SCHEDULE_READ = "provider:schedule:read"
    PROVIDER_SCHEDULE_WRITE = "provider:schedule:write"

    # Patient permissions
    PATIENT_READ = "patient:read"
    PATIENT_WRITE = "patient:write"

    # Appointment permissions
    APPOINTMENT_READ = "appointment:read"
    APPOINTMENT_WRITE = "appointment:write"
    APPOINTMENT_CANCEL = "appointment:cancel"

    # Knowledge Base permissions
    KB_READ = "kb:read"
    KB_WRITE = "kb:write"
    KB_DELETE = "kb:delete"
    
    # Call permissions
    CALL_READ = "call:read"
    CALL_WRITE = "call:write"
    
    # Phone number permissions
    PHONE_NUMBER_READ = "phone_number:read"
    PHONE_NUMBER_WRITE = "phone_number:write"
    
    # Service type permissions
    SERVICE_TYPE_READ = "service_type:read"
    SERVICE_TYPE_WRITE = "service_type:write"
    SERVICE_TYPE_DELETE = "service_type:delete"

    # Analytics permissions
    ANALYTICS_READ = "analytics:read"
    ANALYTICS_ORG_WIDE = "analytics:org_wide"


# All permissions list (useful for owner role)
ALL_PERMISSIONS = [perm.value for perm in Permission]

