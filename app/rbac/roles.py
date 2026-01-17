"""Role to permissions mapping for RBAC system."""
from typing import Dict, List
from app.rbac.permissions import Permission, ALL_PERMISSIONS


# Role names
class Role:
    """Role constants."""
    OWNER = "owner"
    ADMIN = "admin"
    MANAGER = "manager"
    DENTIST = "dentist"
    RECEPTIONIST = "receptionist"


# Role to permissions mapping
# This is the single source of truth for role permissions
ROLE_PERMISSIONS: Dict[str, List[str]] = {
    Role.OWNER: ALL_PERMISSIONS,  # Owner has all permissions
    Role.ADMIN: [
        Permission.ORG_READ.value,
        Permission.ORG_UPDATE.value,
        Permission.LOCATION_READ.value,
        Permission.LOCATION_WRITE.value,
        Permission.LOCATION_DELETE.value,
        Permission.LOCATION_ASSIGN.value,
        Permission.USER_INVITE.value,
        Permission.USER_ROLE_UPDATE.value,
        Permission.USER_LIST.value,
        Permission.USER_LOCATION_ASSIGN.value,
        Permission.AGENT_READ.value,
        Permission.AGENT_WRITE.value,
        Permission.PROVIDER_READ.value,
        Permission.PROVIDER_WRITE.value,
        Permission.PROVIDER_DELETE.value,
        Permission.PROVIDER_SCHEDULE_READ.value,
        Permission.PROVIDER_SCHEDULE_WRITE.value,
        Permission.PATIENT_READ.value,
        Permission.PATIENT_WRITE.value,
        Permission.APPOINTMENT_READ.value,
        Permission.APPOINTMENT_WRITE.value,
        Permission.APPOINTMENT_CANCEL.value,
        Permission.KB_READ.value,
        Permission.KB_WRITE.value,
        Permission.KB_DELETE.value,
        Permission.CALL_READ.value,
        Permission.CALL_WRITE.value,
        Permission.PHONE_NUMBER_READ.value,
        Permission.PHONE_NUMBER_WRITE.value,
        Permission.SERVICE_TYPE_READ.value,
        Permission.SERVICE_TYPE_WRITE.value,
        Permission.SERVICE_TYPE_DELETE.value,
        Permission.ANALYTICS_READ.value,
        Permission.ANALYTICS_ORG_WIDE.value,
    ],
    Role.MANAGER: [
        Permission.ORG_READ.value,
        Permission.LOCATION_READ.value,
        Permission.USER_LIST.value,
        Permission.AGENT_READ.value,
        Permission.AGENT_WRITE.value,
        Permission.PROVIDER_READ.value,
        Permission.PROVIDER_WRITE.value,
        Permission.PROVIDER_SCHEDULE_READ.value,
        Permission.PROVIDER_SCHEDULE_WRITE.value,
        Permission.PATIENT_READ.value,
        Permission.PATIENT_WRITE.value,
        Permission.APPOINTMENT_READ.value,
        Permission.APPOINTMENT_WRITE.value,
        Permission.APPOINTMENT_CANCEL.value,
        Permission.KB_READ.value,
        Permission.KB_WRITE.value,
        Permission.CALL_READ.value,
        Permission.PHONE_NUMBER_READ.value,
        Permission.PHONE_NUMBER_WRITE.value,
        Permission.SERVICE_TYPE_READ.value,
        Permission.SERVICE_TYPE_WRITE.value,
        Permission.ANALYTICS_READ.value,
    ],
    Role.DENTIST: [
        Permission.ORG_READ.value,
        Permission.LOCATION_READ.value,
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
        Permission.LOCATION_READ.value,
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

