"""
Authentication and verification schemas.
"""
from pydantic import BaseModel, EmailStr, Field
from typing import Optional
from uuid import UUID
from datetime import datetime


# =============================================================================
# Signup Schemas
# =============================================================================

class SignupRequest(BaseModel):
    """Owner signup request."""
    email: EmailStr = Field(description="Owner email address")
    password: str = Field(min_length=8, description="Password (min 8 characters)")
    full_name: Optional[str] = Field(None, description="Owner full name")


class SignupResponse(BaseModel):
    """Signup response."""
    user_id: str = Field(description="Created user ID")
    email: str = Field(description="User email")
    needs_verification: bool = Field(description="Whether phone verification is required")
    access_token: Optional[str] = Field(None, description="Access token (if verification not required)")
    refresh_token: Optional[str] = Field(None, description="Refresh token (if verification not required)")


# =============================================================================
# SMS Verification Schemas
# =============================================================================

class RequestVerificationRequest(BaseModel):
    """Request SMS verification PIN."""
    phone_number: str = Field(description="Phone number in E.164 format (e.g., +1234567890)")
    context: str = Field(
        description="Verification context: 'user_signup', 'patient_verify', 'user_invite'"
    )
    entity_id: Optional[UUID] = Field(None, description="Optional: user_id or patient_id for linking")


class RequestVerificationResponse(BaseModel):
    """Response for verification request."""
    success: bool = Field(description="Whether request was successful")
    message: str = Field(description="Status message")
    expires_in_seconds: int = Field(description="PIN expiration time in seconds")


class VerifyPinRequest(BaseModel):
    """Verify SMS PIN."""
    phone_number: str = Field(description="Phone number in E.164 format")
    code: str = Field(min_length=4, max_length=8, description="Verification PIN")
    context: str = Field(description="Verification context")
    entity_id: Optional[UUID] = Field(None, description="Optional: user_id or patient_id")


class VerifyPinResponse(BaseModel):
    """Response for PIN verification."""
    success: bool = Field(description="Whether verification was successful")
    message: str = Field(description="Status message")
    verified: bool = Field(description="Whether entity is now verified")


# =============================================================================
# Onboarding Schemas
# =============================================================================

class OnboardRequest(BaseModel):
    """Complete onboarding after signup and verification."""
    org_name: str = Field(description="Organization name")
    location_name: str = Field(description="Default location name")
    timezone: str = Field(description="Timezone (e.g., 'America/New_York')")
    address: Optional[str] = Field(None, description="Organization address")
    phone: Optional[str] = Field(None, description="Organization phone number")


class OnboardResponse(BaseModel):
    """Onboarding response."""
    success: bool
    organization_id: str
    location_id: str
    message: str


# =============================================================================
# User Invite Schemas
# =============================================================================

class CreateInviteRequest(BaseModel):
    """Create user invite."""
    email: EmailStr = Field(description="Invitee email address")
    role: str = Field(description="Role: 'receptionist', 'dentist', 'manager', 'admin'")
    location_id: Optional[UUID] = Field(
        None, 
        description="Location ID (required for manager, dentist, receptionist; optional for admin/owner)"
    )
    full_name: Optional[str] = Field(None, description="Invitee full name (optional)")


class CreateInviteResponse(BaseModel):
    """Response for invite creation."""
    invite_id: UUID = Field(description="Invite ID")
    email: str = Field(description="Invitee email")
    role: str = Field(description="Assigned role")
    location_id: Optional[UUID] = Field(None, description="Assigned location ID")
    expires_at: datetime = Field(description="Invite expiration time")
    invite_link: str = Field(description="Invite acceptance link")
    status: Optional[str] = Field(None, description="Invite status: 'pending' or 'accepted'")


class VerifyInviteRequest(BaseModel):
    """Verify invite token."""
    token: str = Field(description="Invite token from email link")


class VerifyInviteResponse(BaseModel):
    """Response for invite verification."""
    valid: bool = Field(description="Whether invite is valid")
    invite_id: Optional[UUID] = Field(None, description="Invite ID if valid")
    email: Optional[str] = Field(None, description="Invitee email if valid")
    role: Optional[str] = Field(None, description="Assigned role if valid")
    location_id: Optional[UUID] = Field(None, description="Assigned location ID if valid")
    organization_name: Optional[str] = Field(None, description="Organization name if valid")
    message: str = Field(description="Status message")


class AcceptInviteRequest(BaseModel):
    """Accept invite and create account."""
    token: str = Field(description="Invite token")
    password: str = Field(min_length=8, description="Password (min 8 characters)")
    full_name: str = Field(description="User full name")


class AcceptInviteResponse(BaseModel):
    """Response for invite acceptance."""
    success: bool
    user_id: str
    email: str
    access_token: str
    refresh_token: str
    message: str


# =============================================================================
# Patient Verification Schemas
# =============================================================================

class CreatePatientVerificationRequest(BaseModel):
    """Create patient verification link."""
    patient_id: UUID = Field(description="Patient ID")
    appointment_id: Optional[UUID] = Field(None, description="Optional appointment ID")


class CreatePatientVerificationResponse(BaseModel):
    """Response for verification link creation."""
    success: bool
    verification_link: str = Field(description="Verification link to send to patient")
    token: str = Field(description="Verification token (for testing, remove in production)")
    expires_at: datetime = Field(description="Token expiration time")


class PatientVerifyPinRequest(BaseModel):
    """Verify PIN for patient verification."""
    phone_number: str = Field(description="Patient phone number")
    code: str = Field(min_length=4, max_length=8, description="Verification PIN")
    token: str = Field(description="Verification token from link")


class PatientVerifyPinResponse(BaseModel):
    """Response for patient PIN verification."""
    success: bool
    verified: bool
    patient_id: UUID
    message: str


class PatientVerifyViewRequest(BaseModel):
    """Request to view patient info (requires token)."""
    token: str = Field(description="Verification token from link")


class PatientVerifyViewResponse(BaseModel):
    """Response with masked patient info."""
    patient_id: UUID
    masked_name: str = Field(description="Masked name (e.g., 'J*** D**')")
    masked_phone: str = Field(description="Masked phone (e.g., '+1***-***-1234')")
    masked_email: Optional[str] = Field(None, description="Masked email (e.g., 'j***@example.com')")
    requires_pin: bool = Field(description="Whether PIN verification is required")
    appointment_date: Optional[str] = Field(None, description="Appointment date if linked")
    appointment_time: Optional[str] = Field(None, description="Appointment time if linked")


class PatientVerifyUpdateRequest(BaseModel):
    """Update patient info (requires token + verified PIN)."""
    token: str = Field(description="Verification token")
    full_name: Optional[str] = Field(None, description="Updated full name")
    email: Optional[EmailStr] = Field(None, description="Updated email")
    phone: Optional[str] = Field(None, description="Updated phone number")


class PatientVerifyUpdateResponse(BaseModel):
    """Response for patient info update."""
    success: bool
    patient_id: UUID
    message: str
