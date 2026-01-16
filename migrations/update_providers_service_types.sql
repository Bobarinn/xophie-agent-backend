-- Migration: Update providers table to reference service_types table
-- Changes service_types from text[] to uuid[] (array of service_type_id references)

-- Step 1: Rename old column (keep for data migration)
ALTER TABLE providers RENAME COLUMN service_types TO service_types_legacy;

-- Step 2: Add new column for service type IDs
ALTER TABLE providers ADD COLUMN service_type_ids UUID[] DEFAULT '{}';

-- Step 3: Create index for efficient lookups
CREATE INDEX IF NOT EXISTS idx_providers_service_type_ids ON providers USING GIN(service_type_ids);

-- Note: Data migration should be done after creating service_types entries
-- You can run this to migrate existing text values to IDs:
-- 
-- UPDATE providers p
-- SET service_type_ids = (
--     SELECT ARRAY_AGG(st.service_type_id)
--     FROM service_types st
--     WHERE st.organization_id = p.organization_id
--     AND st.name = ANY(p.service_types_legacy)
-- )
-- WHERE p.service_types_legacy IS NOT NULL AND array_length(p.service_types_legacy, 1) > 0;

-- Step 4: After verifying data migration is complete, drop the legacy column
-- ALTER TABLE providers DROP COLUMN service_types_legacy;

-- Add comment
COMMENT ON COLUMN providers.service_type_ids IS 'Array of service_type_id UUIDs from service_types table';



