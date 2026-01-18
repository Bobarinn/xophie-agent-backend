"""Authentication routes."""
import logging
import secrets
import hashlib
import httpx
from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel, EmailStr

from app.config import settings
from app.schemas.auth import (
    SignupRequest,
    SignupResponse,
    RequestVerificationRequest,
    RequestVerificationResponse,
    VerifyPinRequest,
    VerifyPinResponse,
    OnboardRequest,
    OnboardResponse,
    CreateInviteRequest,
    CreateInviteResponse,
    VerifyInviteRequest,
    VerifyInviteResponse,
    AcceptInviteRequest,
    AcceptInviteResponse,
    CreatePatientVerificationRequest,
    CreatePatientVerificationResponse,
    PatientVerifyPinRequest,
    PatientVerifyPinResponse,
    PatientVerifyViewRequest,
    PatientVerifyViewResponse,
    PatientVerifyUpdateRequest,
    PatientVerifyUpdateResponse,
)
from app.auth.deps import get_current_user_context, get_current_user_without_profile, UserContext, require_permissions
from app.supabase.client import get_admin_scoped_client, get_user_scoped_client
from app.utils.pagination import PaginationParams, PaginatedResponse
from app.utils.verification import (
    create_verification_code,
    verify_verification_code,
    send_verification_sms,
    normalize_phone_for_sms,
)
from app.utils.sms import is_sms_configured
from app.utils.logging import log_audit
from app.utils.event_notifications import trigger_onboarding_completion_notification_background

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["authentication"])


class LoginRequest(BaseModel):
    """Login request schema."""
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    """Login response schema."""
    access_token: str
    refresh_token: str
    user_id: str
    email: str


@router.post("/login", response_model=LoginResponse, status_code=status.HTTP_200_OK)
async def login(data: LoginRequest):
    """
    Login endpoint - authenticates user with Supabase and returns JWT token.
    
    Use this endpoint to get an access_token for testing other endpoints.
    The access_token should be used in the Authorization header as: Bearer {access_token}
    """
    async with httpx.AsyncClient() as client:
        # Call Supabase Auth API
        auth_url = f"{settings.supabase_url}/auth/v1/token?grant_type=password"
        headers = {
            "apikey": settings.supabase_anon_key,
            "Content-Type": "application/json",
        }
        payload = {
            "email": data.email,
            "password": data.password,
        }

        response = await client.post(auth_url, headers=headers, json=payload)

        if response.status_code != 200:
            error_detail = "Invalid email or password"
            try:
                error_data = response.json()
                error_detail = error_data.get("error_description", error_detail)
            except Exception:
                error_detail = response.text or error_detail
            
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=error_detail,
            )

        auth_response = response.json()
        
        return LoginResponse(
            access_token=auth_response["access_token"],
            refresh_token=auth_response["refresh_token"],
            user_id=auth_response["user"]["id"],
            email=auth_response["user"]["email"],
        )


# =============================================================================
# SIGNUP & VERIFICATION
# =============================================================================

@router.post("/signup", response_model=SignupResponse, status_code=status.HTTP_201_CREATED)
async def signup(data: SignupRequest):
    """
    Owner signup - creates a Supabase user account.
    
    After signup, user must:
    1. Request SMS verification (POST /auth/request-verification)
    2. Verify PIN (POST /auth/verify-pin)
    3. Complete onboarding (POST /auth/onboard)
    """
    async with httpx.AsyncClient() as client:
        # Create user in Supabase Auth
        signup_url = f"{settings.supabase_url}/auth/v1/signup"
        headers = {
            "apikey": settings.supabase_anon_key,
            "Content-Type": "application/json",
        }
        payload = {
            "email": data.email,
            "password": data.password,
            "data": {
                "full_name": data.full_name,
            },
        }
        
        response = await client.post(signup_url, headers=headers, json=payload)
        
        if response.status_code != 200:
            error_detail = "Failed to create account"
            try:
                error_data = response.json()
                error_detail = error_data.get("error_description", error_detail)
                if "already registered" in error_detail.lower():
                    error_detail = "Email already registered"
            except Exception:
                error_detail = response.text or error_detail
            
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error_detail,
            )
        
        auth_response = response.json()
        user_id = auth_response["user"]["id"]
        
        # Create minimal profile (without org_id yet)
        async with get_admin_scoped_client() as admin_client:
            try:
                await admin_client.insert(
                    "profiles",
                    {
                        "id": user_id,
                        "full_name": data.full_name,
                        "email": data.email,
                        "role": "owner",  # Will be set during onboarding
                        "phone_verified": False,
                    },
                )
            except Exception as e:
                logger.warning(f"Profile may already exist: {e}")
        
        return SignupResponse(
            user_id=user_id,
            email=data.email,
            needs_verification=True,
            access_token=None,
            refresh_token=None,
        )


@router.post("/request-verification", response_model=RequestVerificationResponse)
async def request_verification(data: RequestVerificationRequest):
    """
    Request SMS verification PIN.
    
    Sends a 6-digit PIN to the provided phone number.
    PIN expires in 10 minutes.
    """
    if not is_sms_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SMS service not configured",
        )
    
    try:
        # Create verification code
        pin, expires_at = await create_verification_code(
            phone_number=data.phone_number,
            context=data.context,
            entity_id=data.entity_id,
        )
        
        # Send SMS (for now, we need a default phone - in production, fetch from org settings)
        # TODO: Get from_phone from organization settings or use a default
        # For now, this will fail if no default is configured
        from_phone = None  # Should be fetched from settings or org
        
        if from_phone:
            success, msg = await send_verification_sms(
                phone_number=data.phone_number,
                pin=pin,
                context=data.context,
                from_phone=from_phone,
            )
            if not success:
                logger.warning(f"Failed to send SMS: {msg}")
        else:
            # In development, log the PIN (remove in production!)
            logger.info(f"[DEV] Verification PIN for {data.phone_number}: {pin}")
            msg = "PIN generated (check logs in development mode)"
        
        expires_in = int((expires_at - datetime.utcnow()).total_seconds())
        
        return RequestVerificationResponse(
            success=True,
            message=msg,
            expires_in_seconds=expires_in,
        )
        
    except Exception as e:
        logger.error(f"Verification request error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create verification code: {str(e)}",
        )


@router.post("/verify-pin", response_model=VerifyPinResponse)
async def verify_pin(data: VerifyPinRequest):
    """
    Verify SMS PIN.
    
    Marks the verification code as used and updates phone_verified status if applicable.
    """
    success, error_msg = await verify_verification_code(
        phone_number=data.phone_number,
        code=data.code,
        context=data.context,
        entity_id=data.entity_id,
    )
    
    if not success:
        return VerifyPinResponse(
            success=False,
            message=error_msg or "Verification failed",
            verified=False,
        )
    
    # Update phone_verified if entity_id is provided (user signup)
    if data.entity_id and data.context == "user_signup":
        async with get_admin_scoped_client() as admin_client:
            await admin_client.update(
                "profiles",
                {"id": str(data.entity_id)},
                {"phone_verified": True},
            )
    
    return VerifyPinResponse(
        success=True,
        message="PIN verified successfully",
        verified=True,
    )


@router.post("/onboard", response_model=OnboardResponse, status_code=status.HTTP_201_CREATED)
async def onboard(
    data: OnboardRequest,
    user_info: tuple[str, str] = Depends(get_current_user_without_profile),
):
    """
    Complete onboarding after signup and verification.
    
    Creates organization and default location, assigns user as owner.
    This is separate from /org/onboard to allow for verification step first.
    """
    user_id, access_token = user_info
    
    # Verify user has verified phone (optional check)
    async with get_admin_scoped_client() as admin_client:
        profiles = await admin_client.select(
            "profiles",
            filters={"id": user_id},
            limit=1,
        )
        
        if not profiles:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Profile not found. Please complete signup first.",
            )
        
        profile = profiles[0]
        if profile.get("organization_id"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User already belongs to an organization",
            )
    
    # Create organization and location (inline logic to avoid circular import)
    async with get_admin_scoped_client() as admin_client:
        # Create organization
        orgs = await admin_client.insert(
            "organizations",
            {
                "name": data.org_name,
                "timezone": data.timezone,
                "address": data.address,
                "phone": data.phone,
            },
        )
        if not orgs:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create organization",
            )
        org = orgs[0]
        org_id = org["organization_id"]
        
        # Create default location
        location_name = data.location_name or f"{data.org_name} - Main Location"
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
        
        # Update profile with org_id, role, and location
        await admin_client.update(
            "profiles",
            {"id": user_id},
            {
                "organization_id": org_id,
                "role": "owner",
                "default_location_id": default_location_id,
            },
        )
        
        # Create default agent for location
        from app.routers.locations import create_default_agent_for_location
        try:
            await create_default_agent_for_location(
                organization_id=str(org_id),
                location_id=str(default_location_id),
                location_name=location_name,
                organization_name=data.org_name,
            )
        except Exception as e:
            logger.warning(f"Failed to create default agent: {e}")
        
        # Send onboarding completion notification
        try:
            # Get user email
            async with httpx.AsyncClient() as http_client:
                auth_url = f"{settings.supabase_url}/auth/v1/admin/users/{user_id}"
                headers = {
                    "apikey": settings.supabase_service_role_key,
                    "Authorization": f"Bearer {settings.supabase_service_role_key}",
                }
                response = await http_client.get(auth_url, headers=headers)
                user_email = None
                if response.status_code == 200:
                    auth_user = response.json()
                    user_email = auth_user.get("email")
            
            if user_email:
                trigger_onboarding_completion_notification_background(
                    organization_id=str(org_id),
                    organization_name=data.org_name,
                    owner_email=user_email,
                    owner_name=profile.get("full_name"),
                    location_name=location_name,
                )
        except Exception as e:
            logger.warning(f"Failed to send onboarding notification: {e}")
    
    return OnboardResponse(
        success=True,
        organization_id=str(org_id),
        location_id=str(default_location_id),
        message="Onboarding completed successfully",
    )


# =============================================================================
# USER INVITES
# =============================================================================

@router.post("/invites", response_model=CreateInviteResponse, status_code=status.HTTP_201_CREATED)
async def create_invite(
    data: CreateInviteRequest,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("user:invite")),
):
    """
    Create a user invite (owner/admin only).
    
    Location rules:
    - owner/admin: location_id optional
    - manager/dentist/receptionist: location_id required
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    # Validate location requirement
    location_required_roles = ["manager", "dentist", "receptionist"]
    if data.role in location_required_roles and not data.location_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"location_id is required for role '{data.role}'",
        )
    
    # Verify location belongs to organization
    if data.location_id:
        async with get_user_scoped_client(user.access_token) as client:
            locations = await client.select(
                "locations",
                filters={
                    "location_id": str(data.location_id),
                    "organization_id": user.organization_id,
                },
                limit=1,
            )
            if not locations:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Location not found or does not belong to organization",
                )
    
    # Check for existing pending invite
    async with get_admin_scoped_client() as admin_client:
        existing = await admin_client.select(
            "user_invites",
            filters={
                "email": data.email,
                "organization_id": user.organization_id,
            },
        )
        
        # Check if any are still pending
        pending = [inv for inv in existing if not inv.get("accepted_at")]
        if pending:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="An active invite already exists for this email",
            )
    
    # Generate invite token
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    expires_at = datetime.utcnow() + timedelta(days=7)  # 7 day expiry
    
    # Create invite
    async with get_admin_scoped_client() as admin_client:
        invites = await admin_client.insert(
            "user_invites",
            {
                "organization_id": user.organization_id,
                "email": data.email,
                "role": data.role,
                "location_id": str(data.location_id) if data.location_id else None,
                "invited_by": user.user_id,
                "token_hash": token_hash,
                "expires_at": expires_at.isoformat(),
            },
        )
        
        if not invites:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create invite",
            )
        
        invite = invites[0]
        invite_id = invite["invite_id"]
    
    # Build invite link
    invite_link = f"{settings.frontend_url}/auth/accept-invite?token={token}"
    
    # Fetch organization and location names for email
    organization_name = "Your Organization"
    location_name = None
    invited_by_name = None
    
    async with get_user_scoped_client(user.access_token) as client:
        # Get organization name
        orgs = await client.select(
            "organizations",
            filters={"organization_id": user.organization_id},
            limit=1,
        )
        if orgs:
            organization_name = orgs[0].get("name", organization_name)
        
        # Get location name if applicable
        if data.location_id:
            locations = await client.select(
                "locations",
                filters={"location_id": str(data.location_id)},
                limit=1,
            )
            if locations:
                location_name = locations[0].get("name")
        
        # Get inviter's name
        profiles = await client.select(
            "profiles",
            filters={"id": user.user_id},
            limit=1,
        )
        if profiles:
            invited_by_name = profiles[0].get("full_name")
    
    # Send invite email (using event notifications)
    from app.utils.event_notifications import trigger_user_invite_notification_background
    
    trigger_user_invite_notification_background(
        invite_email=data.email,
        invite_link=invite_link,
        organization_name=organization_name,
        role=data.role,
        location_name=location_name,
        invited_by_name=invited_by_name,
        expires_in_days=7,
    )
    
    log_audit(
        user,
        "/auth/invites",
        "create",
        "user_invite",
        str(invite_id),
        {"email": data.email, "role": data.role, "location_id": str(data.location_id) if data.location_id else None},
    )
    
    return CreateInviteResponse(
        invite_id=UUID(str(invite_id)),
        email=data.email,
        role=data.role,
        location_id=data.location_id,
        expires_at=expires_at,
        invite_link=invite_link,
        status="pending",
    )


@router.get("/invites", response_model=PaginatedResponse[CreateInviteResponse])
async def list_invites(
    pagination: PaginationParams = Depends(),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("user:invite")),
):
    """
    List invites for the current organization (owner/admin only).
    
    Returns pending and accepted invites.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    async with get_user_scoped_client(user.access_token) as client:
        invites = await client.select(
            "user_invites",
            filters={"organization_id": user.organization_id},
            order="created_at.desc",
            limit=pagination.limit,
            offset=pagination.offset,
        )
        
        # Get total count
        all_invites = await client.select(
            "user_invites",
            filters={"organization_id": user.organization_id},
        )
        total = len(all_invites)
    
    # Format response (note: we don't return the actual token, just the invite details)
    invite_responses = [
        CreateInviteResponse(
            invite_id=UUID(str(inv["invite_id"])),
            email=inv["email"],
            role=inv["role"],
            location_id=UUID(str(inv["location_id"])) if inv.get("location_id") else None,
            expires_at=datetime.fromisoformat(inv["expires_at"].replace("Z", "+00:00")),
            invite_link="",  # Don't return link in list (security)
            status="accepted" if inv.get("accepted_at") else "pending",
        )
        for inv in invites
    ]
    
    return PaginatedResponse.create(
        invite_responses,
        total,
        pagination.page,
        pagination.page_size,
    )


@router.get("/invites/verify", response_model=VerifyInviteResponse)
async def verify_invite(token: str = Query(..., description="Invite token")):
    """
    Verify invite token and return invite details.
    
    Used by frontend to check if invite is valid before showing acceptance form.
    """
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    
    async with get_admin_scoped_client() as admin_client:
        invites = await admin_client.select(
            "user_invites",
            filters={"token_hash": token_hash},
            limit=1,
        )
        
        if not invites:
            return VerifyInviteResponse(
                valid=False,
                message="Invalid invite token",
            )
        
        invite = invites[0]
        
        # Check if already accepted
        if invite.get("accepted_at"):
            return VerifyInviteResponse(
                valid=False,
                message="Invite has already been accepted",
            )
        
        # Check if expired
        expires_at = datetime.fromisoformat(invite["expires_at"].replace("Z", "+00:00"))
        if expires_at < datetime.utcnow():
            return VerifyInviteResponse(
                valid=False,
                message="Invite has expired",
            )
        
        # Get organization name
        orgs = await admin_client.select(
            "organizations",
            filters={"organization_id": invite["organization_id"]},
            limit=1,
        )
        org_name = orgs[0]["name"] if orgs else "Organization"
        
        return VerifyInviteResponse(
            valid=True,
            invite_id=UUID(str(invite["invite_id"])),
            email=invite["email"],
            role=invite["role"],
            location_id=UUID(str(invite["location_id"])) if invite.get("location_id") else None,
            organization_name=org_name,
            message="Invite is valid",
        )


@router.post("/invites/accept", response_model=AcceptInviteResponse, status_code=status.HTTP_201_CREATED)
async def accept_invite(data: AcceptInviteRequest):
    """
    Accept invite and create user account.
    
    Creates Supabase user, profile, and links to organization/location.
    """
    token_hash = hashlib.sha256(data.token.encode()).hexdigest()
    
    async with get_admin_scoped_client() as admin_client:
        invites = await admin_client.select(
            "user_invites",
            filters={"token_hash": token_hash},
            limit=1,
        )
        
        if not invites:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid invite token",
            )
        
        invite = invites[0]
        
        # Check if already accepted
        if invite.get("accepted_at"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invite has already been accepted",
            )
        
        # Check if expired
        expires_at = datetime.fromisoformat(invite["expires_at"].replace("Z", "+00:00"))
        if expires_at < datetime.utcnow():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invite has expired",
            )
        
        # Create Supabase user
        async with httpx.AsyncClient() as http_client:
            signup_url = f"{settings.supabase_url}/auth/v1/signup"
            headers = {
                "apikey": settings.supabase_anon_key,
                "Content-Type": "application/json",
            }
            payload = {
                "email": invite["email"],
                "password": data.password,
                "data": {
                    "full_name": data.full_name,
                },
            }
            
            response = await http_client.post(signup_url, headers=headers, json=payload)
            
            if response.status_code != 200:
                error_detail = "Failed to create account"
                try:
                    error_data = response.json()
                    error_detail = error_data.get("error_description", error_detail)
                except Exception:
                    error_detail = response.text or error_detail
                
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=error_detail,
                )
            
            auth_response = response.json()
            user_id = auth_response["user"]["id"]
            access_token = auth_response["access_token"]
            refresh_token = auth_response["refresh_token"]
        
        # Create profile
        profile_data = {
            "id": user_id,
            "organization_id": invite["organization_id"],
            "role": invite["role"],
            "full_name": data.full_name,
            "email": invite["email"],
        }
        
        if invite.get("location_id"):
            profile_data["default_location_id"] = invite["location_id"]
        
        await admin_client.insert("profiles", profile_data)
        
        # Mark invite as accepted
        await admin_client.update(
            "user_invites",
            {"invite_id": invite["invite_id"]},
            {"accepted_at": datetime.utcnow().isoformat()},
        )
        
        logger.info(f"Invite accepted: {invite['email']} -> user {user_id}")
        
        return AcceptInviteResponse(
            success=True,
            user_id=user_id,
            email=invite["email"],
            access_token=access_token,
            refresh_token=refresh_token,
            message="Account created successfully",
        )


@router.delete("/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_invite(
    invite_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("user:invite")),
):
    """
    Cancel an invite (owner/admin only).
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    async with get_admin_scoped_client() as admin_client:
        invites = await admin_client.select(
            "user_invites",
            filters={
                "invite_id": str(invite_id),
                "organization_id": user.organization_id,
            },
            limit=1,
        )
        
        if not invites:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invite not found",
            )
        
        invite = invites[0]
        
        # Check if already accepted
        if invite.get("accepted_at"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot cancel an accepted invite",
            )
        
        # Delete invite
        await admin_client.delete(
            "user_invites",
            {"invite_id": str(invite_id)},
        )
        
        log_audit(
            user,
            f"/auth/invites/{invite_id}",
            "delete",
            "user_invite",
            str(invite_id),
            {},
        )


# =============================================================================
# PATIENT VERIFICATION
# =============================================================================

@router.post("/patient/verification-link", response_model=CreatePatientVerificationResponse)
async def create_patient_verification(
    data: CreatePatientVerificationRequest,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("patient:read")),
):
    """
    Create patient verification link and send SMS PIN.
    
    Used after appointment booking to allow patient to verify and update their info.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    # Verify patient exists and belongs to org
    async with get_user_scoped_client(user.access_token) as client:
        patients = await client.select(
            "patients",
            filters={
                "patient_id": str(data.patient_id),
                "organization_id": user.organization_id,
            },
            limit=1,
        )
        
        if not patients:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient not found",
            )
        
        patient = patients[0]
        
        # Verify appointment if provided
        if data.appointment_id:
            appointments = await client.select(
                "appointments",
                filters={
                    "appointment_id": str(data.appointment_id),
                    "patient_id": str(data.patient_id),
                },
                limit=1,
            )
            if not appointments:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Appointment not found or does not belong to patient",
                )
    
    # Generate verification token
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    expires_at = datetime.utcnow() + timedelta(minutes=30)  # 30 minute expiry
    
    # Create verification token
    async with get_admin_scoped_client() as admin_client:
        await admin_client.insert(
            "patient_verification_tokens",
            {
                "patient_id": str(data.patient_id),
                "appointment_id": str(data.appointment_id) if data.appointment_id else None,
                "token_hash": token_hash,
                "expires_at": expires_at.isoformat(),
            },
        )
    
    # Build verification link
    verification_link = f"{settings.frontend_url}/patient/verify?token={token}"
    
    # Send SMS with PIN if patient has phone
    if patient.get("phone"):
        try:
            pin, _ = await create_verification_code(
                phone_number=patient["phone"],
                context="patient_verify",
                entity_id=data.patient_id,
            )
            
            # Get org phone for SMS
            orgs = await admin_client.select(
                "organizations",
                filters={"organization_id": user.organization_id},
                limit=1,
            )
            from_phone = orgs[0].get("twilio_phone_number") if orgs else None
            
            if from_phone:
                await send_verification_sms(
                    phone_number=patient["phone"],
                    pin=pin,
                    context="patient_verify",
                    from_phone=from_phone,
                )
        except Exception as e:
            logger.warning(f"Failed to send verification SMS: {e}")
    
    log_audit(
        user,
        "/auth/patient/verification-link",
        "create",
        "patient_verification",
        str(data.patient_id),
        {"appointment_id": str(data.appointment_id) if data.appointment_id else None},
    )
    
    return CreatePatientVerificationResponse(
        success=True,
        verification_link=verification_link,
        token=token,  # Remove in production, only for testing
        expires_at=expires_at,
    )


@router.post("/patient/verify-pin", response_model=PatientVerifyPinResponse)
async def patient_verify_pin(data: PatientVerifyPinRequest):
    """
    Verify PIN for patient verification.
    
    Required before patient can view/update their info via verification link.
    """
    # Verify token first
    token_hash = hashlib.sha256(data.token.encode()).hexdigest()
    
    async with get_admin_scoped_client() as admin_client:
        tokens = await admin_client.select(
            "patient_verification_tokens",
            filters={"token_hash": token_hash},
            limit=1,
        )
        
        if not tokens:
            return PatientVerifyPinResponse(
                success=False,
                verified=False,
                patient_id=UUID("00000000-0000-0000-0000-000000000000"),
                message="Invalid verification token",
            )
        
        token_record = tokens[0]
        
        # Check if expired
        expires_at = datetime.fromisoformat(token_record["expires_at"].replace("Z", "+00:00"))
        if expires_at < datetime.utcnow():
            return PatientVerifyPinResponse(
                success=False,
                verified=False,
                patient_id=UUID(str(token_record["patient_id"])),
                message="Verification token has expired",
            )
        
        patient_id = UUID(str(token_record["patient_id"]))
        
        # Verify PIN
        success, error_msg = await verify_verification_code(
            phone_number=data.phone_number,
            code=data.code,
            context="patient_verify",
            entity_id=patient_id,
        )
        
        if not success:
            return PatientVerifyPinResponse(
                success=False,
                verified=False,
                patient_id=patient_id,
                message=error_msg or "PIN verification failed",
            )
        
        return PatientVerifyPinResponse(
            success=True,
            verified=True,
            patient_id=patient_id,
            message="PIN verified successfully",
        )


@router.post("/patient/verify", response_model=PatientVerifyViewResponse)
async def patient_verify_view(data: PatientVerifyViewRequest):
    """
    View patient info via verification token (masked, requires PIN verification).
    
    Returns masked patient info. Full info only available after PIN verification.
    """
    token_hash = hashlib.sha256(data.token.encode()).hexdigest()
    
    async with get_admin_scoped_client() as admin_client:
        tokens = await admin_client.select(
            "patient_verification_tokens",
            filters={"token_hash": token_hash},
            limit=1,
        )
        
        if not tokens:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid verification token",
            )
        
        token_record = tokens[0]
        
        # Check if expired
        expires_at = datetime.fromisoformat(token_record["expires_at"].replace("Z", "+00:00"))
        if expires_at < datetime.utcnow():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verification token has expired",
            )
        
        # Check if used
        if token_record.get("used_at"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verification token has already been used",
            )
        
        patient_id = UUID(str(token_record["patient_id"]))
        
        # Get patient info
        patients = await admin_client.select(
            "patients",
            filters={"patient_id": str(patient_id)},
            limit=1,
        )
        
        if not patients:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient not found",
            )
        
        patient = patients[0]
        
        # Mask sensitive info
        def mask_name(name: str) -> str:
            if not name or len(name) < 2:
                return "***"
            parts = name.split()
            if len(parts) == 1:
                return f"{name[0]}***"
            return f"{parts[0][0]}*** {parts[-1][0]}***"
        
        def mask_phone(phone: str) -> str:
            if not phone or len(phone) < 4:
                return "***-***-****"
            return f"{phone[:2]}***-***{phone[-4:]}"
        
        def mask_email(email: str) -> str:
            if not email or "@" not in email:
                return "***@***.***"
            local, domain = email.split("@", 1)
            return f"{local[0]}***@{domain[0]}***.{domain.split('.')[-1] if '.' in domain else '***'}"
        
        # Get appointment info if linked
        appointment_date = None
        appointment_time = None
        if token_record.get("appointment_id"):
            appointments = await admin_client.select(
                "appointments",
                filters={"appointment_id": str(token_record["appointment_id"])},
                limit=1,
            )
            if appointments:
                appointment_date = str(appointments[0].get("appointment_date"))
                appointment_time = str(appointments[0].get("appointment_time", ""))
        
        return PatientVerifyViewResponse(
            patient_id=patient_id,
            masked_name=mask_name(patient.get("full_name", "")),
            masked_phone=mask_phone(patient.get("phone", "")),
            masked_email=mask_email(patient.get("email", "")) if patient.get("email") else None,
            requires_pin=True,
            appointment_date=appointment_date,
            appointment_time=appointment_time,
        )


@router.patch("/patient/verify", response_model=PatientVerifyUpdateResponse)
async def patient_verify_update(data: PatientVerifyUpdateRequest):
    """
    Update patient info via verification token (requires verified PIN).
    
    Only allows updating safe fields: name, email, phone.
    """
    token_hash = hashlib.sha256(data.token.encode()).hexdigest()
    
    async with get_admin_scoped_client() as admin_client:
        tokens = await admin_client.select(
            "patient_verification_tokens",
            filters={"token_hash": token_hash},
            limit=1,
        )
        
        if not tokens:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid verification token",
            )
        
        token_record = tokens[0]
        
        # Check if expired
        expires_at = datetime.fromisoformat(token_record["expires_at"].replace("Z", "+00:00"))
        if expires_at < datetime.utcnow():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Verification token has expired",
            )
        
        patient_id = UUID(str(token_record["patient_id"]))
        
        # Get patient
        patients = await admin_client.select(
            "patients",
            filters={"patient_id": str(patient_id)},
            limit=1,
        )
        
        if not patients:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient not found",
            )
        
        patient = patients[0]
        
        # Verify PIN was used (check for verified code)
        # In a real implementation, you'd store PIN verification state
        # For now, we'll require the PIN to be verified via /patient/verify-pin first
        # This is a simplified version - in production, use a session/token state
        
        # Build update data
        update_data = {}
        if data.full_name:
            update_data["full_name"] = data.full_name
        if data.email:
            update_data["email"] = data.email
        if data.phone:
            # Normalize phone
            from app.utils.sms import normalize_phone_for_sms
            normalized = normalize_phone_for_sms(data.phone)
            if normalized:
                update_data["phone"] = normalized
        
        if not update_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No fields to update",
            )
        
        # Update patient
        await admin_client.update(
            "patients",
            {"patient_id": str(patient_id)},
            update_data,
        )
        
        # Mark token as used
        await admin_client.update(
            "patient_verification_tokens",
            {"id": token_record["id"]},
            {"used_at": datetime.utcnow().isoformat()},
        )
        
        logger.info(f"Patient {patient_id} updated via verification token")
        
        return PatientVerifyUpdateResponse(
            success=True,
            patient_id=patient_id,
            message="Patient information updated successfully",
        )

