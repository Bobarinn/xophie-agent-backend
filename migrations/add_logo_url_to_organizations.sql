-- Migration: Add logo_url column to organizations table
-- Run this in Supabase SQL Editor

-- Add logo_url column to organizations table
ALTER TABLE organizations 
ADD COLUMN IF NOT EXISTS logo_url TEXT;

-- Add comment for documentation
COMMENT ON COLUMN organizations.logo_url IS 'Public URL to organization logo stored in S3 (logos/ prefix)';

-- Add index for logo_url queries (optional, but can help if filtering by logo existence)
CREATE INDEX IF NOT EXISTS idx_organizations_logo_url ON organizations(logo_url) WHERE logo_url IS NOT NULL;
