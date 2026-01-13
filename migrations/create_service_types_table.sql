-- Migration: Create service_types table
-- Provides structured service type definitions for each organization

CREATE TABLE IF NOT EXISTS service_types (
    -- Primary key
    service_type_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    
    -- Organization reference
    organization_id UUID NOT NULL REFERENCES organizations(organization_id) ON DELETE CASCADE,
    
    -- Core fields
    name VARCHAR(100) NOT NULL,
    description VARCHAR(500),  -- For AI agent context, 500 char limit
    duration_minutes INTEGER NOT NULL DEFAULT 30 CHECK (duration_minutes >= 5 AND duration_minutes <= 480),
    
    -- Status and ordering
    is_active BOOLEAN NOT NULL DEFAULT true,
    display_order INTEGER DEFAULT 0,
    
    -- Visual customization
    color VARCHAR(7) CHECK (color IS NULL OR color ~ '^#[0-9A-Fa-f]{6}$'),  -- Hex color validation
    
    -- Booking rules
    requires_consultation BOOLEAN NOT NULL DEFAULT false,  -- Must have initial consultation first
    min_notice_hours INTEGER DEFAULT 0 CHECK (min_notice_hours >= 0),  -- Minimum advance booking time
    max_per_day INTEGER CHECK (max_per_day IS NULL OR max_per_day > 0),  -- Optional limit per day
    
    -- Patient instructions
    preparation_instructions TEXT,  -- "Don't eat 2 hours before" etc.
    follow_up_days INTEGER CHECK (follow_up_days IS NULL OR follow_up_days > 0),  -- Suggested follow-up interval
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraints
    UNIQUE(organization_id, name)  -- No duplicate names per organization
);

-- Indexes for common queries
CREATE INDEX IF NOT EXISTS idx_service_types_organization ON service_types(organization_id);
CREATE INDEX IF NOT EXISTS idx_service_types_active ON service_types(organization_id, is_active);
CREATE INDEX IF NOT EXISTS idx_service_types_display_order ON service_types(organization_id, display_order);

-- Enable Row Level Security
ALTER TABLE service_types ENABLE ROW LEVEL SECURITY;

-- RLS Policies
-- Read: Users can read service types for their organization
CREATE POLICY "Users can read own org service types" ON service_types
    FOR SELECT
    USING (
        organization_id IN (
            SELECT organization_id FROM profiles WHERE id = auth.uid()
        )
    );

-- Insert: Owners and receptionists can create service types
CREATE POLICY "Owners and receptionists can create service types" ON service_types
    FOR INSERT
    WITH CHECK (
        organization_id IN (
            SELECT organization_id FROM profiles 
            WHERE id = auth.uid() AND role IN ('owner', 'receptionist')
        )
    );

-- Update: Owners and receptionists can update service types
CREATE POLICY "Owners and receptionists can update service types" ON service_types
    FOR UPDATE
    USING (
        organization_id IN (
            SELECT organization_id FROM profiles 
            WHERE id = auth.uid() AND role IN ('owner', 'receptionist')
        )
    );

-- Delete: Only owners can delete service types
CREATE POLICY "Owners can delete service types" ON service_types
    FOR DELETE
    USING (
        organization_id IN (
            SELECT organization_id FROM profiles 
            WHERE id = auth.uid() AND role = 'owner'
        )
    );

-- Trigger to update updated_at on changes
CREATE OR REPLACE FUNCTION update_service_types_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_service_types_updated_at
    BEFORE UPDATE ON service_types
    FOR EACH ROW
    EXECUTE FUNCTION update_service_types_updated_at();

-- Comments for documentation
COMMENT ON TABLE service_types IS 'Defines available service types for each organization with duration, booking rules, and AI context';
COMMENT ON COLUMN service_types.description IS 'Description for AI agent context - helps agent understand and recommend services (max 500 chars)';
COMMENT ON COLUMN service_types.duration_minutes IS 'Service duration in minutes (5-480), used for slot calculation';
COMMENT ON COLUMN service_types.requires_consultation IS 'If true, patient must have initial consultation before booking this service';
COMMENT ON COLUMN service_types.min_notice_hours IS 'Minimum hours in advance required to book (e.g., 24 for surgery)';
COMMENT ON COLUMN service_types.max_per_day IS 'Optional limit on how many of this service can be booked per day';
COMMENT ON COLUMN service_types.preparation_instructions IS 'Instructions for patient before appointment (e.g., fasting requirements)';
COMMENT ON COLUMN service_types.follow_up_days IS 'Suggested number of days until follow-up appointment';

