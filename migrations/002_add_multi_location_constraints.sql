-- ============================================================================
-- MULTI-LOCATION SUPPORT - PHASE 5 & 6: CONSTRAINTS
-- ============================================================================
-- 
-- ⚠️  IMPORTANT: Only run this AFTER running 001_add_multi_location_support.sql
--     and verifying all data has been migrated!
--
-- Run verification query first:
--
-- SELECT 'agents' as table_name, COUNT(*) as null_count FROM agents WHERE location_id IS NULL
-- UNION ALL SELECT 'providers', COUNT(*) FROM providers WHERE location_id IS NULL
-- UNION ALL SELECT 'patients', COUNT(*) FROM patients WHERE location_id IS NULL
-- UNION ALL SELECT 'appointments', COUNT(*) FROM appointments WHERE location_id IS NULL
-- UNION ALL SELECT 'phone_numbers', COUNT(*) FROM phone_numbers WHERE location_id IS NULL
-- UNION ALL SELECT 'provider_schedules', COUNT(*) FROM provider_schedules WHERE location_id IS NULL
-- UNION ALL SELECT 'service_types', COUNT(*) FROM service_types WHERE location_id IS NULL
-- UNION ALL SELECT 'calls', COUNT(*) FROM calls WHERE location_id IS NULL;
--
-- ALL counts should be 0 before proceeding!
--
-- ============================================================================


-- ============================================================================
-- PHASE 5: ADD NOT NULL CONSTRAINTS
-- ============================================================================

-- 5.1 Agents - location_id NOT NULL
ALTER TABLE agents ALTER COLUMN location_id SET NOT NULL;

-- 5.2 Providers - location_id NOT NULL
ALTER TABLE providers ALTER COLUMN location_id SET NOT NULL;

-- 5.3 Patients - location_id NOT NULL
ALTER TABLE patients ALTER COLUMN location_id SET NOT NULL;

-- 5.4 Appointments - location_id NOT NULL
ALTER TABLE appointments ALTER COLUMN location_id SET NOT NULL;

-- 5.5 Phone Numbers - location_id NOT NULL
ALTER TABLE phone_numbers ALTER COLUMN location_id SET NOT NULL;

-- 5.6 Provider Schedules - location_id NOT NULL
ALTER TABLE provider_schedules ALTER COLUMN location_id SET NOT NULL;

-- 5.7 Service Types - location_id NOT NULL
ALTER TABLE service_types ALTER COLUMN location_id SET NOT NULL;

-- 5.8 Calls - location_id NOT NULL
ALTER TABLE calls ALTER COLUMN location_id SET NOT NULL;

-- Note: knowledge_base and knowledge_base_documents keep location_id nullable
-- This allows for organization-wide documents that aren't location-specific


-- ============================================================================
-- PHASE 6: UPDATE UNIQUE CONSTRAINTS
-- ============================================================================

-- 6.1 Appointments: Update unique constraint to be per-location
-- Drop existing constraint (try multiple possible names)
ALTER TABLE appointments DROP CONSTRAINT IF EXISTS appointments_provider_id_appointment_date_appointment_time_key;
ALTER TABLE appointments DROP CONSTRAINT IF EXISTS unique_appointment_slot;
ALTER TABLE appointments DROP CONSTRAINT IF EXISTS appointments_unique_slot;

-- Create new location-aware constraint
ALTER TABLE appointments ADD CONSTRAINT unique_appointment_slot 
    UNIQUE(location_id, provider_id, appointment_date, appointment_time);


-- 6.2 Provider Schedules: Update unique constraint to include location
-- Drop existing constraints
ALTER TABLE provider_schedules DROP CONSTRAINT IF EXISTS provider_schedules_provider_id_schedule_date_key;
ALTER TABLE provider_schedules DROP CONSTRAINT IF EXISTS unique_schedule_slot;
ALTER TABLE provider_schedules DROP CONSTRAINT IF EXISTS unique_schedule_block;
ALTER TABLE provider_schedules DROP CONSTRAINT IF EXISTS provider_schedules_unique_slot;

-- Create new location-aware constraint
ALTER TABLE provider_schedules ADD CONSTRAINT unique_schedule_block 
    UNIQUE(location_id, provider_id, schedule_date, start_time);


-- ============================================================================
-- VERIFICATION: Confirm constraints are in place
-- ============================================================================
-- 
-- Run this to verify constraints:
--
-- SELECT 
--     tc.table_name, 
--     tc.constraint_name, 
--     tc.constraint_type,
--     kcu.column_name
-- FROM information_schema.table_constraints tc
-- JOIN information_schema.key_column_usage kcu 
--     ON tc.constraint_name = kcu.constraint_name
-- WHERE tc.table_name IN ('appointments', 'provider_schedules')
--     AND tc.constraint_type = 'UNIQUE'
-- ORDER BY tc.table_name, tc.constraint_name;
--
-- ============================================================================

