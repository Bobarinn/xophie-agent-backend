"""Role to permissions mapping for RBAC system."""
from typing import Dict, List
from app.rbac.permissions import Permission, ALL_PERMISSIONS


# Role names
class Role:
    """Role constants."""
    OWNER = "owner"
    DENTIST = "dentist"
    RECEPTIONIST = "receptionist"


# Role to permissions mapping
# This is the single source of truth for role permissions
ROLE_PERMISSIONS: Dict[str, List[str]] = {
    Role.OWNER: ALL_PERMISSIONS,  # Owner has all permissions
    Role.DENTIST: [
        Permission.ORG_READ.value,
        Permission.AGENT_READ.value,
        Permission.PROVIDER_READ.value,
        Permission.PROVIDER_WRITE.value,
        Permission.PROVIDER_SCHEDULE_READ.value,  # Dentists can view schedules
        Permission.PROVIDER_SCHEDULE_WRITE.value,  # Dentists can edit schedules
        Permission.PATIENT_READ.value,
        Permission.PATIENT_WRITE.value,
        Permission.APPOINTMENT_READ.value,
        Permission.APPOINTMENT_WRITE.value,
        Permission.APPOINTMENT_CANCEL.value,
        Permission.KB_READ.value,
        Permission.CALL_READ.value,
        Permission.PHONE_NUMBER_READ.value,  # Dentists can view phone numbers
        Permission.SERVICE_TYPE_READ.value,  # Dentists can view service types
    ],
    Role.RECEPTIONIST: [
        Permission.ORG_READ.value,
        Permission.AGENT_READ.value,
        Permission.PROVIDER_READ.value,
        Permission.PROVIDER_WRITE.value,
        Permission.PROVIDER_SCHEDULE_READ.value,  # Receptionists can view schedules
        Permission.PROVIDER_SCHEDULE_WRITE.value,  # Receptionists can edit schedules
        Permission.PATIENT_READ.value,
        Permission.PATIENT_WRITE.value,
        Permission.APPOINTMENT_READ.value,
        Permission.APPOINTMENT_WRITE.value,
        Permission.APPOINTMENT_CANCEL.value,
        Permission.KB_READ.value,
        Permission.CALL_READ.value,
        Permission.PHONE_NUMBER_READ.value,  # Receptionists can view phone numbers
        Permission.SERVICE_TYPE_READ.value,  # Receptionists can view service types
        Permission.SERVICE_TYPE_WRITE.value,  # Receptionists can create/edit service types
    ],
}


def get_permissions_for_role(role: str) -> List[str]:
    """Get list of permissions for a given role."""
    return ROLE_PERMISSIONS.get(role, [])


def has_permission(role: str, permission: str) -> bool:
    """Check if a role has a specific permission."""
    permissions = get_permissions_for_role(role)
    return permission in permissions

