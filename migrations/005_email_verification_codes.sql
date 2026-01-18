-- Migration: Add email verification codes table
-- This table stores email-based verification codes for patient appointment access

-- Create email_verification_codes table
CREATE TABLE IF NOT EXISTS email_verification_codes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT NOT NULL,
    code_hash TEXT NOT NULL,
    context TEXT NOT NULL,
    entity_id UUID,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Create index for efficient lookups
CREATE INDEX IF NOT EXISTS idx_email_verification_codes_email_context 
ON email_verification_codes(email, context);

CREATE INDEX IF NOT EXISTS idx_email_verification_codes_entity_id 
ON email_verification_codes(entity_id);

CREATE INDEX IF NOT EXISTS idx_email_verification_codes_expires_at 
ON email_verification_codes(expires_at);

-- RLS disabled - access controlled in application logic
-- These are public verification endpoints that validate via code verification
ALTER TABLE email_verification_codes DISABLE ROW LEVEL SECURITY;

-- Add comment explaining the table
COMMENT ON TABLE email_verification_codes IS 'Email-based verification codes for patient appointment access and identity verification';
COMMENT ON COLUMN email_verification_codes.email IS 'Normalized email address (lowercase)';
COMMENT ON COLUMN email_verification_codes.code_hash IS 'SHA256 hash of the verification code with salt (format: hash:salt)';
COMMENT ON COLUMN email_verification_codes.context IS 'Verification context (e.g., appointment_view, patient_verify)';
COMMENT ON COLUMN email_verification_codes.entity_id IS 'Related entity ID (e.g., appointment_id, patient_id)';
COMMENT ON COLUMN email_verification_codes.expires_at IS 'Code expiration timestamp (10 minutes from creation)';
COMMENT ON COLUMN email_verification_codes.used_at IS 'Timestamp when code was used (null if unused)';
