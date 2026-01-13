-- Create phone_numbers table for managing Twilio phone numbers and LiveKit integration
CREATE TABLE phone_numbers (
    phone_number_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(organization_id) ON DELETE CASCADE,
    agent_id TEXT REFERENCES agents(agent_id) ON DELETE SET NULL,
    phone_number TEXT NOT NULL UNIQUE, -- E.164 format: +1234567890
    twilio_phone_number_sid TEXT NOT NULL UNIQUE, -- Twilio's SID for this number
    twilio_trunk_sid TEXT, -- Twilio SIP trunk SID
    twilio_account_sid TEXT NOT NULL, -- Your Twilio account SID
    country_code TEXT NOT NULL, -- e.g., "US"
    region TEXT, -- e.g., "California"
    locality TEXT, -- City name
    capabilities JSONB DEFAULT '{"voice": true, "sms": false, "mms": false}'::jsonb,
    livekit_inbound_trunk_id TEXT, -- LiveKit inbound trunk ID
    livekit_dispatch_rule_id TEXT, -- LiveKit dispatch rule ID
    status TEXT DEFAULT 'active', -- 'active', 'inactive', 'pending', 'failed'
    monthly_cost DECIMAL(10, 2), -- Monthly cost in USD
    purchased_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    
    -- Ensure phone number is unique per organization (optional constraint)
    CONSTRAINT unique_phone_per_org UNIQUE (organization_id, phone_number)
);

-- Indexes for efficient queries
CREATE INDEX idx_phone_numbers_org ON phone_numbers(organization_id);
CREATE INDEX idx_phone_numbers_agent ON phone_numbers(agent_id);
CREATE INDEX idx_phone_numbers_status ON phone_numbers(status);
CREATE INDEX idx_phone_numbers_phone_number ON phone_numbers(phone_number);

-- RLS policies
ALTER TABLE phone_numbers ENABLE ROW LEVEL SECURITY;

-- RLS Policy: Users can view phone numbers in their organization
CREATE POLICY "Users can view phone numbers in their organization"
    ON phone_numbers FOR SELECT
    USING (organization_id IN (
        SELECT organization_id FROM profiles WHERE id = auth.uid()
    ));

-- RLS Policy: Users can create phone numbers in their organization
CREATE POLICY "Users can create phone numbers in their organization"
    ON phone_numbers FOR INSERT
    WITH CHECK (organization_id IN (
        SELECT organization_id FROM profiles WHERE id = auth.uid()
    ));

-- RLS Policy: Users can update phone numbers in their organization
CREATE POLICY "Users can update phone numbers in their organization"
    ON phone_numbers FOR UPDATE
    USING (organization_id IN (
        SELECT organization_id FROM profiles WHERE id = auth.uid()
    ))
    WITH CHECK (organization_id IN (
        SELECT organization_id FROM profiles WHERE id = auth.uid()
    ));

-- RLS Policy: Users can delete phone numbers in their organization
CREATE POLICY "Users can delete phone numbers in their organization"
    ON phone_numbers FOR DELETE
    USING (organization_id IN (
        SELECT organization_id FROM profiles WHERE id = auth.uid()
    ));

-- Function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_phone_numbers_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger to auto-update updated_at
CREATE TRIGGER update_phone_numbers_updated_at
    BEFORE UPDATE ON phone_numbers
    FOR EACH ROW
    EXECUTE FUNCTION update_phone_numbers_updated_at();


