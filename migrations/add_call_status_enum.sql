-- Migration: Add call_status enum type
-- Run this in your Supabase SQL editor to add type safety for call status

-- Create call_status enum type
CREATE TYPE call_status AS ENUM (
    'in_progress',
    'completed',
    'failed',
    'cancelled'
);

-- Alter the calls table to use the enum
ALTER TABLE calls 
  ALTER COLUMN status TYPE call_status USING status::call_status;

-- Add a default value
ALTER TABLE calls 
  ALTER COLUMN status SET DEFAULT 'in_progress';

-- Add a comment for documentation
COMMENT ON TYPE call_status IS 'Status of a call: in_progress, completed, failed, or cancelled';

