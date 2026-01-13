"""Audit logging utility."""
import logging
from datetime import datetime
from typing import Optional
from app.auth.deps import UserContext


# Configure audit logger
audit_logger = logging.getLogger("audit")
audit_logger.setLevel(logging.INFO)

# Create handler if not exists
if not audit_logger.handlers:
    handler = logging.StreamHandler()
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    handler.setFormatter(formatter)
    audit_logger.addHandler(handler)


def log_audit(
    user: UserContext,
    route: str,
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    details: Optional[dict] = None,
):
    """
    Log audit event for create/update/delete operations.

    Args:
        user: UserContext from authenticated request
        route: API route (e.g., "/agents")
        action: Action performed (create, update, delete)
        entity_type: Type of entity (agent, patient, appointment, etc.)
        entity_id: ID of the entity (optional)
        details: Additional details (optional)
    """
    log_data = {
        "timestamp": datetime.utcnow().isoformat(),
        "user_id": user.user_id,
        "organization_id": user.organization_id,
        "role": user.role,
        "route": route,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
    }
    if details:
        log_data["details"] = details

    audit_logger.info(f"AUDIT: {log_data}")

