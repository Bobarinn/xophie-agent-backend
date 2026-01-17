-- ============================================================================
-- MULTI-LOCATION SUPPORT MIGRATION
-- ============================================================================
-- 
-- This migration adds multi-location support to the dental platform.
-- 
-- IMPORTANT: Run this migration in the following order:
-- 1. Run Phase 1-3 (tables, columns, roles)
-- 2. Run Phase 4 (data migration)
-- 3. VERIFY all data is migrated correctly
-- 4. Run Phase 5 (NOT NULL constraints) - UNCOMMENT FIRST
-- 5. Run Phase 6 (unique constraints)
--
-- ============================================================================


-- ============================================================================
-- PHASE 1: CREATE NEW TABLES
-- ============================================================================

-- 1.1 Create locations table
CREATE TABLE IF NOT EXISTS locations (
    location_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(organization_id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    address TEXT,
    city TEXT,
    state TEXT,
    zip_code TEXT,
    country TEXT DEFAULT 'US',
    phone_number TEXT,
    email TEXT,
    timezone TEXT DEFAULT 'UTC',
    is_active BOOLEAN DEFAULT TRUE,
    is_default BOOLEAN DEFAULT FALSE,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT unique_location_name_per_org UNIQUE(organization_id, name)
);

-- 1.2 Create indexes for locations
CREATE INDEX IF NOT EXISTS idx_locations_org ON locations(organization_id);
CREATE INDEX IF NOT EXISTS idx_locations_org_active ON locations(organization_id, is_active);
CREATE INDEX IF NOT EXISTS idx_locations_default ON locations(organization_id, is_default) WHERE is_default = TRUE;

-- 1.3 Create updated_at trigger function for locations
CREATE OR REPLACE FUNCTION update_locations_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 1.4 Create trigger for locations updated_at
DROP TRIGGER IF EXISTS locations_updated_at ON locations;
CREATE TRIGGER locations_updated_at
    BEFORE UPDATE ON locations
    FOR EACH ROW
    EXECUTE FUNCTION update_locations_updated_at();

-- 1.5 Enable RLS on locations
ALTER TABLE locations ENABLE ROW LEVEL SECURITY;

-- 1.6 RLS Policies for locations (drop first if exist to avoid conflicts)
DROP POLICY IF EXISTS "Users can view locations in their organization" ON locations;
CREATE POLICY "Users can view locations in their organization"
    ON locations FOR SELECT
    USING (organization_id IN (
        SELECT organization_id FROM profiles WHERE id = auth.uid()
    ));

DROP POLICY IF EXISTS "Owners can insert locations" ON locations;
CREATE POLICY "Owners can insert locations"
    ON locations FOR INSERT
    WITH CHECK (organization_id IN (
        SELECT organization_id FROM profiles 
        WHERE id = auth.uid() AND role = 'owner'
    ));

DROP POLICY IF EXISTS "Owners can update locations" ON locations;
CREATE POLICY "Owners can update locations"
    ON locations FOR UPDATE
    USING (organization_id IN (
        SELECT organization_id FROM profiles 
        WHERE id = auth.uid() AND role = 'owner'
    ));

DROP POLICY IF EXISTS "Owners can delete locations" ON locations;
CREATE POLICY "Owners can delete locations"
    ON locations FOR DELETE
    USING (organization_id IN (
        SELECT organization_id FROM profiles 
        WHERE id = auth.uid() AND role = 'owner'
    ));


-- 1.7 Create user_location_access table
CREATE TABLE IF NOT EXISTS user_location_access (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    location_id UUID NOT NULL REFERENCES locations(location_id) ON DELETE CASCADE,
    can_manage BOOLEAN DEFAULT FALSE,
    granted_by UUID REFERENCES profiles(id) ON DELETE SET NULL,
    granted_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT unique_user_location UNIQUE(user_id, location_id)
);

-- 1.8 Create indexes for user_location_access
CREATE INDEX IF NOT EXISTS idx_user_location_access_user ON user_location_access(user_id);
CREATE INDEX IF NOT EXISTS idx_user_location_access_location ON user_location_access(location_id);

-- 1.9 Create unique index for manager single location constraint
-- Managers can only be assigned to ONE location
DROP INDEX IF EXISTS idx_manager_single_location;
CREATE UNIQUE INDEX idx_manager_single_location 
    ON user_location_access(user_id) 
    WHERE can_manage = TRUE;

-- 1.10 Enable RLS on user_location_access
ALTER TABLE user_location_access ENABLE ROW LEVEL SECURITY;

-- 1.11 RLS Policies for user_location_access
DROP POLICY IF EXISTS "Users can view their own location access" ON user_location_access;
CREATE POLICY "Users can view their own location access"
    ON user_location_access FOR SELECT
    USING (user_id = auth.uid());

DROP POLICY IF EXISTS "Owners can view all location access in org" ON user_location_access;
CREATE POLICY "Owners can view all location access in org"
    ON user_location_access FOR SELECT
    USING (
        location_id IN (
            SELECT l.location_id FROM locations l
            JOIN profiles p ON p.organization_id = l.organization_id
            WHERE p.id = auth.uid() AND p.role = 'owner'
        )
    );

DROP POLICY IF EXISTS "Owners can insert location access" ON user_location_access;
CREATE POLICY "Owners can insert location access"
    ON user_location_access FOR INSERT
    WITH CHECK (
        location_id IN (
            SELECT l.location_id FROM locations l
            JOIN profiles p ON p.organization_id = l.organization_id
            WHERE p.id = auth.uid() AND p.role = 'owner'
        )
    );

DROP POLICY IF EXISTS "Owners can update location access" ON user_location_access;
CREATE POLICY "Owners can update location access"
    ON user_location_access FOR UPDATE
    USING (
        location_id IN (
            SELECT l.location_id FROM locations l
            JOIN profiles p ON p.organization_id = l.organization_id
            WHERE p.id = auth.uid() AND p.role = 'owner'
        )
    );

DROP POLICY IF EXISTS "Owners can delete location access" ON user_location_access;
CREATE POLICY "Owners can delete location access"
    ON user_location_access FOR DELETE
    USING (
        location_id IN (
            SELECT l.location_id FROM locations l
            JOIN profiles p ON p.organization_id = l.organization_id
            WHERE p.id = auth.uid() AND p.role = 'owner'
        )
    );


-- ============================================================================
-- PHASE 2: ADD location_id TO EXISTING TABLES
-- ============================================================================

-- 2.1 Add location_id to agents
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name = 'agents' AND column_name = 'location_id') THEN
        ALTER TABLE agents ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS idx_agents_location ON agents(location_id);

-- 2.2 Add location_id to providers
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name = 'providers' AND column_name = 'location_id') THEN
        ALTER TABLE providers ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS idx_providers_location ON providers(location_id);

-- 2.3 Add location_id to patients
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name = 'patients' AND column_name = 'location_id') THEN
        ALTER TABLE patients ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS idx_patients_location ON patients(location_id);

-- 2.4 Add location_id to appointments
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name = 'appointments' AND column_name = 'location_id') THEN
        ALTER TABLE appointments ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS idx_appointments_location ON appointments(location_id);
CREATE INDEX IF NOT EXISTS idx_appointments_location_date ON appointments(location_id, appointment_date);

-- 2.5 Add location_id to phone_numbers
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name = 'phone_numbers' AND column_name = 'location_id') THEN
        ALTER TABLE phone_numbers ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS idx_phone_numbers_location ON phone_numbers(location_id);

-- 2.6 Add location_id to provider_schedules
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name = 'provider_schedules' AND column_name = 'location_id') THEN
        ALTER TABLE provider_schedules ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS idx_provider_schedules_location ON provider_schedules(location_id);

-- 2.7 Add location_id to service_types
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name = 'service_types' AND column_name = 'location_id') THEN
        ALTER TABLE service_types ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS idx_service_types_location ON service_types(location_id);

-- 2.8 Add location_id to calls
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name = 'calls' AND column_name = 'location_id') THEN
        ALTER TABLE calls ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS idx_calls_location ON calls(location_id);

-- 2.9 Add location_id to knowledge_base_documents (optional - can be org-wide)
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name = 'knowledge_base_documents' AND column_name = 'location_id') THEN
        ALTER TABLE knowledge_base_documents ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS idx_kb_documents_location ON knowledge_base_documents(location_id);

-- 2.10 Add location_id to knowledge_base (chunks)
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name = 'knowledge_base' AND column_name = 'location_id') THEN
        ALTER TABLE knowledge_base ADD COLUMN location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS idx_kb_location ON knowledge_base(location_id);


-- ============================================================================
-- PHASE 3: UPDATE PROFILES TABLE & ROLES
-- ============================================================================

-- 3.1 Add new roles to user_role enum
-- Note: ALTER TYPE ADD VALUE cannot be run inside a transaction in some PG versions
-- If this fails, run these statements separately outside the migration
DO $$ 
BEGIN
    -- Add 'admin' role if it doesn't exist
    IF NOT EXISTS (SELECT 1 FROM pg_enum WHERE enumlabel = 'admin' 
                   AND enumtypid = (SELECT oid FROM pg_type WHERE typname = 'user_role')) THEN
        ALTER TYPE user_role ADD VALUE 'admin';
    END IF;
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

DO $$ 
BEGIN
    -- Add 'manager' role if it doesn't exist
    IF NOT EXISTS (SELECT 1 FROM pg_enum WHERE enumlabel = 'manager' 
                   AND enumtypid = (SELECT oid FROM pg_type WHERE typname = 'user_role')) THEN
        ALTER TYPE user_role ADD VALUE 'manager';
    END IF;
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

-- 3.2 Add default_location_id to profiles
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns 
                   WHERE table_name = 'profiles' AND column_name = 'default_location_id') THEN
        ALTER TABLE profiles ADD COLUMN default_location_id UUID REFERENCES locations(location_id) ON DELETE SET NULL;
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS idx_profiles_default_location ON profiles(default_location_id);


-- ============================================================================
-- PHASE 4: DATA MIGRATION
-- ============================================================================

-- 4.1 Create default location for each existing organization
INSERT INTO locations (organization_id, name, timezone, is_active, is_default)
SELECT 
    organization_id,
    name || ' - Main Location',
    COALESCE(timezone, 'UTC'),
    TRUE,
    TRUE
FROM organizations
WHERE NOT EXISTS (
    SELECT 1 FROM locations l WHERE l.organization_id = organizations.organization_id
)
ON CONFLICT (organization_id, name) DO NOTHING;

-- 4.2 Backfill location_id for agents
UPDATE agents a
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = a.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE a.location_id IS NULL;

-- 4.3 Backfill location_id for providers
UPDATE providers p
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = p.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE p.location_id IS NULL;

-- 4.4 Backfill location_id for patients
UPDATE patients p
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = p.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE p.location_id IS NULL;

-- 4.5 Backfill location_id for appointments
UPDATE appointments a
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = a.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE a.location_id IS NULL;

-- 4.6 Backfill location_id for phone_numbers
UPDATE phone_numbers pn
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = pn.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE pn.location_id IS NULL;

-- 4.7 Backfill location_id for provider_schedules
UPDATE provider_schedules ps
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = ps.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE ps.location_id IS NULL;

-- 4.8 Backfill location_id for service_types
UPDATE service_types st
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = st.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE st.location_id IS NULL;

-- 4.9 Backfill location_id for calls
UPDATE calls c
SET location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = c.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE c.location_id IS NULL;

-- 4.10 Set default_location_id for existing users
UPDATE profiles p
SET default_location_id = (
    SELECT location_id 
    FROM locations l 
    WHERE l.organization_id = p.organization_id 
    AND l.is_default = TRUE
    LIMIT 1
)
WHERE p.default_location_id IS NULL AND p.organization_id IS NOT NULL;


-- ============================================================================
-- PHASE 5: ADD NOT NULL CONSTRAINTS
-- ============================================================================
-- 
-- ⚠️  IMPORTANT: Only run this AFTER verifying all data is migrated!
--     Check with: SELECT COUNT(*) FROM agents WHERE location_id IS NULL;
--                 SELECT COUNT(*) FROM providers WHERE location_id IS NULL;
--                 etc.
-- 
-- Uncomment the following lines when ready:
--

-- ALTER TABLE agents ALTER COLUMN location_id SET NOT NULL;
-- ALTER TABLE providers ALTER COLUMN location_id SET NOT NULL;
-- ALTER TABLE patients ALTER COLUMN location_id SET NOT NULL;
-- ALTER TABLE appointments ALTER COLUMN location_id SET NOT NULL;
-- ALTER TABLE phone_numbers ALTER COLUMN location_id SET NOT NULL;
-- ALTER TABLE provider_schedules ALTER COLUMN location_id SET NOT NULL;
-- ALTER TABLE service_types ALTER COLUMN location_id SET NOT NULL;
-- ALTER TABLE calls ALTER COLUMN location_id SET NOT NULL;

-- Note: knowledge_base tables keep location_id nullable (org-wide docs allowed)


-- ============================================================================
-- PHASE 6: UPDATE UNIQUE CONSTRAINTS
-- ============================================================================
-- 
-- ⚠️  IMPORTANT: Only run this AFTER Phase 5 constraints are applied!
--     These constraints depend on location_id being NOT NULL.
--

-- 6.1 Update appointments unique constraint to be per-location
-- ALTER TABLE appointments DROP CONSTRAINT IF EXISTS appointments_provider_id_appointment_date_appointment_time_key;
-- ALTER TABLE appointments ADD CONSTRAINT unique_appointment_slot 
--     UNIQUE(location_id, provider_id, appointment_date, appointment_time);

-- 6.2 Update provider_schedules unique constraint
-- ALTER TABLE provider_schedules DROP CONSTRAINT IF EXISTS provider_schedules_provider_id_schedule_date_key;
-- ALTER TABLE provider_schedules DROP CONSTRAINT IF EXISTS unique_schedule_slot;
-- ALTER TABLE provider_schedules ADD CONSTRAINT unique_schedule_block 
--     UNIQUE(location_id, provider_id, schedule_date, start_time);


-- ============================================================================
-- VERIFICATION QUERIES (Run these to verify migration)
-- ============================================================================
-- 
-- Check for NULL location_ids (should return 0 for all after migration):
--
-- SELECT 'agents' as table_name, COUNT(*) as null_count FROM agents WHERE location_id IS NULL
-- UNION ALL
-- SELECT 'providers', COUNT(*) FROM providers WHERE location_id IS NULL
-- UNION ALL
-- SELECT 'patients', COUNT(*) FROM patients WHERE location_id IS NULL
-- UNION ALL
-- SELECT 'appointments', COUNT(*) FROM appointments WHERE location_id IS NULL
-- UNION ALL
-- SELECT 'phone_numbers', COUNT(*) FROM phone_numbers WHERE location_id IS NULL
-- UNION ALL
-- SELECT 'provider_schedules', COUNT(*) FROM provider_schedules WHERE location_id IS NULL
-- UNION ALL
-- SELECT 'service_types', COUNT(*) FROM service_types WHERE location_id IS NULL
-- UNION ALL
-- SELECT 'calls', COUNT(*) FROM calls WHERE location_id IS NULL;
--
-- Check locations were created:
--
-- SELECT o.name as org_name, l.name as location_name, l.is_default
-- FROM organizations o
-- LEFT JOIN locations l ON l.organization_id = o.organization_id
-- ORDER BY o.name;
--
-- ============================================================================

