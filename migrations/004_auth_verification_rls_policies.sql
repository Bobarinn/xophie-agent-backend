-- Migration: RLS Policies for Auth and Verification Tables
-- Description: Adds Row Level Security policies for user_invites, sms_verification_codes, and patient_verification_tokens

-- =============================================================================
-- SMS Verification Codes Table
-- =============================================================================
-- NOTE: This table should NOT have RLS enabled because:
-- 1. It's accessed via public endpoints (no authentication required)
-- 2. Access is controlled via token_hash verification in application code
-- 3. Only the backend (service role) should access this table directly
-- 
-- RLS is DISABLED - access is controlled via application logic only

ALTER TABLE sms_verification_codes DISABLE ROW LEVEL SECURITY;

-- =============================================================================
-- User Invites Table
-- =============================================================================
-- RLS is ENABLED - users can only see invites for their organization
-- Public endpoints (verify/accept) use service role to bypass RLS

ALTER TABLE user_invites ENABLE ROW LEVEL SECURITY;

-- Policy: Users can view invites for their organization
CREATE POLICY "Users can view invites in their organization"
    ON user_invites
    FOR SELECT
    USING (
        organization_id IN (
            SELECT organization_id 
            FROM profiles 
            WHERE id = auth.uid()
        )
    );

-- Policy: Users with user:invite permission can create invites
-- (Owners and admins can create invites)
CREATE POLICY "Owners and admins can create invites"
    ON user_invites
    FOR INSERT
    WITH CHECK (
        organization_id IN (
            SELECT organization_id 
            FROM profiles 
            WHERE id = auth.uid()
            AND role IN ('owner', 'admin')
        )
    );

-- Policy: Users with user:invite permission can update invites
-- (Owners and admins can update invites)
CREATE POLICY "Owners and admins can update invites"
    ON user_invites
    FOR UPDATE
    USING (
        organization_id IN (
            SELECT organization_id 
            FROM profiles 
            WHERE id = auth.uid()
            AND role IN ('owner', 'admin')
        )
    );

-- Policy: Users with user:invite permission can delete invites
-- (Owners and admins can delete invites)
CREATE POLICY "Owners and admins can delete invites"
    ON user_invites
    FOR DELETE
    USING (
        organization_id IN (
            SELECT organization_id 
            FROM profiles 
            WHERE id = auth.uid()
            AND role IN ('owner', 'admin')
        )
    );

-- =============================================================================
-- Patient Verification Tokens Table
-- =============================================================================
-- NOTE: This table should NOT have RLS enabled because:
-- 1. It's accessed via public endpoints (no authentication required)
-- 2. Access is controlled via token_hash verification in application code
-- 3. Only the backend (service role) should access this table directly
-- 
-- RLS is DISABLED - access is controlled via application logic only

ALTER TABLE patient_verification_tokens DISABLE ROW LEVEL SECURITY;

-- =============================================================================
-- User Location Access Table
-- =============================================================================
-- NOTE: This table already has RLS policies from migration 001_add_multi_location_support.sql
-- No changes needed here, but documenting for reference:
-- 
-- Policies already exist:
-- - "Users can view their own location access"
-- - "Owners can view all location access in org"
-- - "Owners can insert location access"
-- - "Owners can update location access"
-- - "Owners can delete location access"
--
-- If this table doesn't exist yet, it should be created in a separate migration.

-- =============================================================================
-- Comments
-- =============================================================================
COMMENT ON POLICY "Users can view invites in their organization" ON user_invites IS 
    'Allows users to view invites for their organization';
COMMENT ON POLICY "Owners and admins can create invites" ON user_invites IS 
    'Allows owners and admins to create invites for their organization';
COMMENT ON POLICY "Owners and admins can update invites" ON user_invites IS 
    'Allows owners and admins to update invites for their organization';
COMMENT ON POLICY "Owners and admins can delete invites" ON user_invites IS 
    'Allows owners and admins to delete invites for their organization';
