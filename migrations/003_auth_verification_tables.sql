-- Migration: Auth and Verification Tables
-- Description: Creates tables for SMS verification, user invites, and patient verification

-- =============================================================================
-- SMS Verification Codes Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS sms_verification_codes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    phone_number TEXT NOT NULL,
    code_hash TEXT NOT NULL,  -- Hashed PIN (bcrypt or sha256+salt)
    context TEXT NOT NULL,  -- 'user_signup', 'patient_verify', 'user_invite', etc.
    entity_id UUID,  -- user_id or patient_id (optional, for linking)
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Unique partial index for unused verification codes
-- Note: Expiration is checked in application code, not in index predicate
-- (NOW() is not immutable and cannot be used in index predicates)
CREATE UNIQUE INDEX IF NOT EXISTS idx_sms_verification_codes_phone_context_unique 
    ON sms_verification_codes(phone_number, context, entity_id) 
    WHERE used_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_sms_verification_codes_phone 
    ON sms_verification_codes(phone_number);
CREATE INDEX IF NOT EXISTS idx_sms_verification_codes_expires 
    ON sms_verification_codes(expires_at);
CREATE INDEX IF NOT EXISTS idx_sms_verification_codes_entity 
    ON sms_verification_codes(entity_id) WHERE entity_id IS NOT NULL;

-- =============================================================================
-- User Invites Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS user_invites (
    invite_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(organization_id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    role TEXT NOT NULL,  -- 'receptionist', 'dentist', 'manager', 'admin'
    location_id UUID REFERENCES locations(location_id) ON DELETE CASCADE,  -- Required for location-specific roles
    invited_by UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL,  -- Hashed invite token
    expires_at TIMESTAMPTZ NOT NULL,
    accepted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraints
    CONSTRAINT user_invites_location_required 
        CHECK (
            (role IN ('owner', 'admin') AND location_id IS NULL) OR
            (role IN ('manager', 'dentist', 'receptionist') AND location_id IS NOT NULL)
        )
);

-- Unique partial index for pending invites
CREATE UNIQUE INDEX IF NOT EXISTS idx_user_invites_email_org_unique 
    ON user_invites(email, organization_id) 
    WHERE accepted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_user_invites_org 
    ON user_invites(organization_id);
CREATE INDEX IF NOT EXISTS idx_user_invites_email 
    ON user_invites(email);
CREATE INDEX IF NOT EXISTS idx_user_invites_token_hash 
    ON user_invites(token_hash);
CREATE INDEX IF NOT EXISTS idx_user_invites_expires 
    ON user_invites(expires_at);
CREATE INDEX IF NOT EXISTS idx_user_invites_location 
    ON user_invites(location_id) WHERE location_id IS NOT NULL;

-- =============================================================================
-- Patient Verification Tokens Table
-- =============================================================================
CREATE TABLE IF NOT EXISTS patient_verification_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_id UUID NOT NULL REFERENCES patients(patient_id) ON DELETE CASCADE,
    appointment_id UUID REFERENCES appointments(appointment_id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,  -- Hashed token for verification link
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Unique partial index for unused verification tokens
-- Note: Expiration is checked in application code, not in index predicate
-- (NOW() is not immutable and cannot be used in index predicates)
CREATE UNIQUE INDEX IF NOT EXISTS idx_patient_verification_tokens_patient_appt_unique 
    ON patient_verification_tokens(patient_id, appointment_id) 
    WHERE used_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_patient_verification_tokens_token_hash 
    ON patient_verification_tokens(token_hash);
CREATE INDEX IF NOT EXISTS idx_patient_verification_tokens_patient 
    ON patient_verification_tokens(patient_id);
CREATE INDEX IF NOT EXISTS idx_patient_verification_tokens_expires 
    ON patient_verification_tokens(expires_at);

-- =============================================================================
-- Add phone_verified to profiles table
-- =============================================================================
ALTER TABLE profiles 
    ADD COLUMN IF NOT EXISTS phone_verified BOOLEAN DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS idx_profiles_phone_verified 
    ON profiles(phone_verified) WHERE phone_verified = TRUE;

-- =============================================================================
-- Add profile_id to providers table (for dentist linking)
-- =============================================================================
ALTER TABLE providers 
    ADD COLUMN IF NOT EXISTS profile_id UUID REFERENCES profiles(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_providers_profile_id 
    ON providers(profile_id) WHERE profile_id IS NOT NULL;

-- =============================================================================
-- Add provider_id to profiles table (bidirectional link)
-- =============================================================================
ALTER TABLE profiles 
    ADD COLUMN IF NOT EXISTS provider_id UUID REFERENCES providers(provider_id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_profiles_provider_id 
    ON profiles(provider_id) WHERE provider_id IS NOT NULL;

-- =============================================================================
-- Add auth_provider to profiles (for future OAuth support)
-- =============================================================================
ALTER TABLE profiles 
    ADD COLUMN IF NOT EXISTS auth_provider TEXT DEFAULT 'email';  -- 'email', 'google', etc.

CREATE INDEX IF NOT EXISTS idx_profiles_auth_provider 
    ON profiles(auth_provider);

-- =============================================================================
-- Comments
-- =============================================================================
COMMENT ON TABLE sms_verification_codes IS 'Stores SMS verification PINs for user signup, patient verification, etc.';
COMMENT ON TABLE user_invites IS 'Tracks email invitations for staff members. Invites are pending until accepted.';
COMMENT ON TABLE patient_verification_tokens IS 'Short-lived tokens for patient verification links (no password required)';
COMMENT ON COLUMN profiles.phone_verified IS 'Whether the user has verified their phone number via SMS';
COMMENT ON COLUMN profiles.provider_id IS 'Bidirectional link: if profile is linked to a provider (dentist account)';
COMMENT ON COLUMN providers.profile_id IS 'Bidirectional link: if provider has a linked profile (dentist account)';
COMMENT ON COLUMN profiles.auth_provider IS 'Authentication provider: email, google, etc. (for future OAuth)';
