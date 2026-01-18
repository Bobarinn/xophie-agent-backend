"""Organization routes."""
import logging
import httpx
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from typing import Optional
from app.auth.deps import (
    get_current_user_context,
    get_current_user_without_profile,
    UserContext,
    require_permissions,
)
from app.schemas.organization import (
    Organization,
    OrganizationCreate,
)
from app.supabase.client import get_user_scoped_client, get_admin_scoped_client
from app.utils.logging import log_audit
from app.utils.websocket_manager import manager as ws_manager
from app.utils.cache import _cache
from app.utils.s3 import upload_logo_to_s3, delete_logo_from_s3
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/org", tags=["organization"])

# Cache TTL: 10 minutes for organization data
ORG_CACHE_TTL_SECONDS = 600


@router.post("/onboard", response_model=Organization, status_code=status.HTTP_201_CREATED)
async def onboard_organization(
    data: OrganizationCreate,
    user_info: tuple[str, str] = Depends(get_current_user_without_profile),
):
    """
    Create a new organization and assign the caller as owner.

    This endpoint allows first-time onboarding.
    It will create the user profile if it doesn't exist.
    """
    user_id, access_token = user_info

    # Check if user already has an organization (need to check profile first)
    # Use admin client to check profile
    async with get_admin_scoped_client() as admin_client:
        existing_profiles = await admin_client.select(
            "profiles",
            filters={"id": user_id},
        )
        
        if existing_profiles and existing_profiles[0].get("organization_id"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User already belongs to an organization",
            )

    # Use admin client to create org (privileged operation)
    async with get_admin_scoped_client() as admin_client:
        # Create organization
        org_data = {
            "name": data.name,
            "timezone": data.timezone,
        }
        # Add transfer_number if provided
        if data.transfer_number:
            org_data["transfer_number"] = data.transfer_number
        
        orgs = await admin_client.insert(
            "organizations",
            org_data,
        )
        if not orgs:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create organization",
            )
        org = orgs[0]
        org_id = org["organization_id"]

        # Ensure user profile exists before updating with org_id
        # Check if profile exists (we already checked above, but need to check again here)
        existing_profiles = await admin_client.select(
            "profiles",
            filters={"id": user_id},
        )

        # Fetch user email from Supabase Auth
        user_email = None
        async with httpx.AsyncClient() as http_client:
            auth_url = f"{settings.supabase_url}/auth/v1/admin/users/{user_id}"
            headers = {
                "apikey": settings.supabase_service_role_key,
                "Authorization": f"Bearer {settings.supabase_service_role_key}",
            }
            try:
                response = await http_client.get(auth_url, headers=headers)
                if response.status_code == 200:
                    auth_user = response.json()
                    user_email = auth_user.get("email")
            except Exception:
                # If fetching fails, continue without email
                pass

        # Prepare profile update data
        profile_update_data = {
            "organization_id": org_id,
            "role": "owner",
        }
        # If full_name was provided on onboarding, store it on the profile
        if data.full_name:
            profile_update_data["full_name"] = data.full_name
        # Set email from authenticated user (from Supabase Auth)
        if user_email:
            profile_update_data["email"] = user_email

        # Create default location
        location_name = f"{data.name} - Main Location"
        locations = await admin_client.insert(
            "locations",
            {
                "organization_id": org_id,
                "name": location_name,
                "timezone": data.timezone,
                "is_active": True,
                "is_default": True,
            },
        )
        if not locations:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create default location",
            )
        default_location = locations[0]
        default_location_id = default_location["location_id"]

        # Store default_location_id on profile
        profile_update_data["default_location_id"] = default_location_id

        if existing_profiles:
            # Update existing profile with org_id and role
            await admin_client.update(
                "profiles",
                {"id": user_id},
                profile_update_data,
            )
        else:
            # Profile doesn't exist - create it with org_id and role = owner
            profile_insert_data = {
                "id": user_id,
                **profile_update_data,
            }
            await admin_client.insert("profiles", profile_insert_data)

        # Create default agent for the default location
        # Generate agent_id (format: org_id-random-hex)
        import uuid
        agent_id = f"{org_id}-{uuid.uuid4().hex[:8]}"
        agent_name = f"{location_name} Assistant"
        default_voice_id = "alloy"  # Default voice ID
        
        await admin_client.insert(
            "agents",
            {
                "agent_id": agent_id,
                "organization_id": org_id,
                "location_id": default_location_id,
                "agent_name": agent_name,
                "office_name": data.name,
                "system_prompt": "You are a helpful dental office assistant. Be friendly and professional. Help patients schedule appointments and answer questions about services.",
                "first_message": "Hello! Thank you for calling. How can I help you today?",
                "voice_id": default_voice_id,
            },
        )

    # Audit log - create minimal context for logging
    # Note: Profile might not have existed before, so we log with user_id directly
    from app.utils.logging import audit_logger
    from datetime import datetime
    log_data = {
        "timestamp": datetime.utcnow().isoformat(),
        "user_id": user_id,
        "organization_id": str(org_id),
        "route": "/org/onboard",
        "action": "create",
        "entity_type": "organization",
        "entity_id": str(org_id),
    }
    audit_logger.info(f"AUDIT: {log_data}")

    # Send onboarding completion notification (background task)
    from app.utils.event_notifications import trigger_onboarding_completion_notification_background
    trigger_onboarding_completion_notification_background(
        organization_id=str(org_id),
        organization_name=data.name,
        owner_email=user_email or "",
        owner_name=data.full_name,
        location_name=location_name,
    )

    return Organization(**org)


async def _fetch_organization_from_db(client, organization_id: str) -> Optional[dict]:
    """Fetch organization from database (helper for caching)."""
    orgs = await client.select(
        "organizations",
        filters={"organization_id": organization_id},
    )
    return orgs[0] if orgs else None


@router.get("", response_model=Organization)
async def get_organization(
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("org:read")),
):
    """
    Get current user's organization.
    
    Response includes logo_url (public URL) if logo is uploaded.
    Cached for 10 minutes to reduce server load.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id_str = str(user.organization_id)
    cache_key = f"get_organization:{org_id_str}"
    
    # Try to get from cache
    cached_org = await _cache.get(cache_key)
    if cached_org is not None:
        logger.debug(f"Cache hit for organization {org_id_str}")
        return Organization(**cached_org)

    # Cache miss - fetch from database
    logger.debug(f"Cache miss for organization {org_id_str}")
    async with get_user_scoped_client(user.access_token) as client:
        org_data = await _fetch_organization_from_db(client, org_id_str)

    if not org_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found"
        )

    # Cache the result
    await _cache.set(cache_key, org_data, ORG_CACHE_TTL_SECONDS)

    return Organization(**org_data)


@router.patch("", response_model=Organization)
async def update_organization(
    name: Optional[str] = Form(None),
    timezone: Optional[str] = Form(None),
    transfer_number: Optional[str] = Form(None),
    logo: Optional[UploadFile] = File(None),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("org:update")),
):
    """
    Update current user's organization.
    
    Supports updating:
    - Regular fields: name, timezone, transfer_number (via Form data)
    - Logo: Upload image file (PNG, JPG, JPEG, SVG, WEBP) - max 10MB
    
    Logo will be uploaded to S3 with public-read ACL (publicly accessible URL).
    If logo is uploaded, old logo will be deleted and replaced.
    To remove logo, set transfer_number to empty string or omit logo field and set logo_url to null via direct API call.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    org_id_str = str(user.organization_id)
    update_data = {}

    # Handle regular fields
    if name is not None:
        update_data["name"] = name
    if timezone is not None:
        update_data["timezone"] = timezone
    if transfer_number is not None:
        # Normalize empty string to None
        transfer_number = transfer_number.strip() if transfer_number.strip() else None
        # Validate E.164 format if provided
        if transfer_number and not transfer_number.startswith('+'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='Transfer number must be in E.164 format (start with +), e.g., +1234567890'
            )
        update_data["transfer_number"] = transfer_number

    # Handle logo upload
    old_logo_url = None
    if logo:
        # Validate file type
        if logo.filename:
            file_ext = logo.filename.split('.')[-1].lower() if '.' in logo.filename else ''
            allowed_extensions = {'png', 'jpg', 'jpeg', 'svg', 'webp', 'gif'}
            if file_ext not in allowed_extensions:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid file type. Allowed: {', '.join(allowed_extensions)}"
                )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Logo file must have a filename"
            )

        # Validate file size (max 10MB)
        MAX_LOGO_SIZE = 10 * 1024 * 1024  # 10MB
        logo_content = await logo.read()
        if len(logo_content) > MAX_LOGO_SIZE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Logo file too large. Maximum size: {MAX_LOGO_SIZE / 1024 / 1024}MB"
            )

        # Get old logo URL before updating (for deletion)
        async with get_user_scoped_client(user.access_token) as client:
            current_orgs = await client.select(
                "organizations",
                filters={"organization_id": org_id_str},
            )
            if current_orgs:
                old_logo_url = current_orgs[0].get("logo_url")

        # Upload new logo to S3
        try:
            logo_url = upload_logo_to_s3(
                file_content=logo_content,
                organization_id=org_id_str,
                file_extension=file_ext,
            )
            update_data["logo_url"] = logo_url
            logger.info(f"✅ Uploaded logo for organization {org_id_str}")
        except Exception as e:
            logger.error(f"Failed to upload logo: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to upload logo: {str(e)}"
            )

    # Update organization in database
    async with get_user_scoped_client(user.access_token) as client:
        if not update_data:
            # No updates provided
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No fields to update"
            )

        orgs = await client.update(
            "organizations",
            {"organization_id": org_id_str},
            update_data,
        )

        if not orgs:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found"
            )

        # Delete old logo from S3 if new logo was uploaded
        if logo and old_logo_url:
            try:
                delete_logo_from_s3(old_logo_url)
                logger.info(f"✅ Deleted old logo: {old_logo_url}")
            except Exception as e:
                logger.warning(f"Failed to delete old logo: {str(e)}. Continuing...", exc_info=True)
                # Continue even if old logo deletion fails

        org_data = orgs[0]

    # Invalidate cache
    cache_key = f"get_organization:{org_id_str}"
    await _cache.delete(cache_key)
    logger.debug(f"Cache invalidated for organization {org_id_str}")

    log_audit(
        user,
        "/org",
        "update",
        "organization",
        org_id_str,
        {"updated_fields": list(update_data.keys())},
    )

    # Broadcast WebSocket event
    await ws_manager.broadcast_event(
        organization_id=org_id_str,
        event_type="organization_updated",
        data={
            "organization_id": org_id_str,
            "name": org_data.get("name"),
            "timezone": org_data.get("timezone"),
            "transfer_number": org_data.get("transfer_number"),
            "logo_url": org_data.get("logo_url"),
            "changes": list(update_data.keys()),
        },
        entity_type="organization",
        entity_id=org_id_str,
    )

    return Organization(**org_data)

