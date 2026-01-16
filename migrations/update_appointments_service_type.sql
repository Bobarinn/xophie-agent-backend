-- Migration: Update appointments table to reference service_types table
-- Changes service_type from text to service_type_id (UUID FK)

-- Step 1: Rename old column (keep for data migration)
ALTER TABLE appointments RENAME COLUMN service_type TO service_type_legacy;

-- Step 2: Add new column for service type ID
ALTER TABLE appointments ADD COLUMN service_type_id UUID;

-- Step 3: Add foreign key constraint (optional, for data integrity)
-- Note: We don't add FK constraint to allow flexibility during migration
-- ALTER TABLE appointments 
--   ADD CONSTRAINT fk_appointments_service_type 
--   FOREIGN KEY (service_type_id) REFERENCES service_types(service_type_id);

-- Step 4: Create index for efficient lookups
CREATE INDEX IF NOT EXISTS idx_appointments_service_type_id ON appointments(service_type_id);

-- Note: Data migration should be done after creating service_types entries
-- You can run this to migrate existing text values to IDs:
-- 
-- UPDATE appointments a
-- SET service_type_id = (
--     SELECT st.service_type_id
--     FROM service_types st
--     WHERE st.organization_id = a.organization_id
--     AND LOWER(st.name) = LOWER(a.service_type_legacy)
--     LIMIT 1
-- )
-- WHERE a.service_type_legacy IS NOT NULL;

-- Step 5: After verifying data migration is complete, drop the legacy column
-- ALTER TABLE appointments DROP COLUMN service_type_legacy;

-- Add comment
COMMENT ON COLUMN appointments.service_type_id IS 'UUID reference to service_types table';
COMMENT ON COLUMN appointments.service_type_legacy IS 'DEPRECATED: Legacy text-based service type. Migrate to service_type_id';



