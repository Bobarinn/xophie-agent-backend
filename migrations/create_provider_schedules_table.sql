-- Enable btree_gist extension for UUID support in GIST indexes
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- Create provider_schedules table
CREATE TABLE provider_schedules (
    schedule_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider_id UUID NOT NULL REFERENCES providers(provider_id) ON DELETE CASCADE,
    organization_id UUID NOT NULL REFERENCES organizations(organization_id) ON DELETE CASCADE,
    schedule_date DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    is_blocked BOOLEAN NOT NULL DEFAULT true, -- true = blocked/unavailable, false = explicitly available
    reason TEXT, -- Optional reason: "lunch", "out of office", "meeting", etc.
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    
    -- Ensure time range is valid
    CONSTRAINT valid_time_range CHECK (end_time > start_time),
    
    -- Prevent overlapping blocks for the same provider/date
    -- Note: This constraint allows multiple non-overlapping blocks per day
    -- btree_gist extension enables UUID support in GIST indexes
    CONSTRAINT no_overlapping_blocks EXCLUDE USING gist (
        provider_id WITH =,
        schedule_date WITH =,
        tsrange(
            (schedule_date + start_time)::timestamp,
            (schedule_date + end_time)::timestamp
        ) WITH &&
    ) WHERE (is_blocked = true)
);

-- Create index for efficient date range queries
CREATE INDEX idx_provider_schedules_provider_date ON provider_schedules(provider_id, schedule_date);
CREATE INDEX idx_provider_schedules_org_date ON provider_schedules(organization_id, schedule_date);

-- Enable RLS
ALTER TABLE provider_schedules ENABLE ROW LEVEL SECURITY;

-- RLS Policy: Users can only see schedules in their organization
CREATE POLICY "Users can view schedules in their organization"
    ON provider_schedules
    FOR SELECT
    USING (
        organization_id IN (
            SELECT organization_id FROM profiles WHERE id = auth.uid()
        )
    );

-- RLS Policy: Users can create schedules in their organization
CREATE POLICY "Users can create schedules in their organization"
    ON provider_schedules
    FOR INSERT
    WITH CHECK (
        organization_id IN (
            SELECT organization_id FROM profiles WHERE id = auth.uid()
        )
    );

-- RLS Policy: Users can update schedules in their organization
CREATE POLICY "Users can update schedules in their organization"
    ON provider_schedules
    FOR UPDATE
    USING (
        organization_id IN (
            SELECT organization_id FROM profiles WHERE id = auth.uid()
        )
    )
    WITH CHECK (
        organization_id IN (
            SELECT organization_id FROM profiles WHERE id = auth.uid()
        )
    );

-- RLS Policy: Users can delete schedules in their organization
CREATE POLICY "Users can delete schedules in their organization"
    ON provider_schedules
    FOR DELETE
    USING (
        organization_id IN (
            SELECT organization_id FROM profiles WHERE id = auth.uid()
        )
    );

-- Function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_provider_schedules_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger to auto-update updated_at
CREATE TRIGGER update_provider_schedules_updated_at
    BEFORE UPDATE ON provider_schedules
    FOR EACH ROW
    EXECUTE FUNCTION update_provider_schedules_updated_at();

