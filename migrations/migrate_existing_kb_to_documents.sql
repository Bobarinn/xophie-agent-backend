-- Migration: Migrate existing knowledge_base chunks to use documents table
-- Run this AFTER creating the knowledge_base_documents table
-- This groups existing chunks by file_name (for files) or creates individual documents for text entries

-- Step 1: Create documents for existing file uploads (grouped by file_name)
INSERT INTO knowledge_base_documents (
    organization_id,
    document_type,
    file_name,
    file_type,
    file_size,
    topic,
    chunk_count,
    status,
    created_at
)
SELECT DISTINCT ON (kb.organization_id, kb.file_name)
    kb.organization_id,
    'file'::text,
    kb.file_name,
    kb.file_type,
    MAX(kb.file_size)::bigint, -- Use max file_size (should be same for all chunks)
    MAX(kb.topic), -- Use max topic (should be same for all chunks)
    COUNT(*)::integer, -- Count chunks
    'active'::text,
    MIN(kb.created_at) -- Use earliest created_at as document creation time
FROM knowledge_base kb
WHERE kb.file_name IS NOT NULL
GROUP BY kb.organization_id, kb.file_name, kb.file_type;

-- Step 2: Update existing chunks to reference their document
UPDATE knowledge_base kb
SET document_id = (
    SELECT doc.document_id
    FROM knowledge_base_documents doc
    WHERE doc.organization_id = kb.organization_id
        AND doc.file_name = kb.file_name
        AND doc.document_type = 'file'
    LIMIT 1
)
WHERE kb.file_name IS NOT NULL
    AND kb.document_id IS NULL;

-- Step 3: For text entries (no file_name), create individual documents
-- Group by organization_id, topic, and approximate creation time window (same minute)
-- This is a heuristic - adjust as needed based on your data
INSERT INTO knowledge_base_documents (
    organization_id,
    document_type,
    original_text,
    topic,
    chunk_count,
    status,
    created_at
)
SELECT DISTINCT ON (kb.organization_id, kb.topic, DATE_TRUNC('minute', kb.created_at))
    kb.organization_id,
    'text'::text,
    STRING_AGG(kb.content, E'\n\n' ORDER BY kb.chunk_index NULLS LAST, kb.created_at) as original_text,
    kb.topic,
    COUNT(*)::integer,
    'active'::text,
    MIN(kb.created_at)
FROM knowledge_base kb
WHERE kb.file_name IS NULL
    AND kb.document_id IS NULL
GROUP BY kb.organization_id, kb.topic, DATE_TRUNC('minute', kb.created_at);

-- Step 4: Update text entry chunks to reference their document
-- Match by organization_id, topic, and creation time
UPDATE knowledge_base kb
SET document_id = (
    SELECT doc.document_id
    FROM knowledge_base_documents doc
    WHERE doc.organization_id = kb.organization_id
        AND doc.document_type = 'text'
        AND (doc.topic = kb.topic OR (doc.topic IS NULL AND kb.topic IS NULL))
        AND doc.created_at <= kb.created_at + INTERVAL '1 minute'
        AND doc.created_at >= kb.created_at - INTERVAL '1 minute'
    ORDER BY ABS(EXTRACT(EPOCH FROM (doc.created_at - kb.created_at)))
    LIMIT 1
)
WHERE kb.file_name IS NULL
    AND kb.document_id IS NULL;

-- Note: After running this migration, verify that all chunks have document_id set:
-- SELECT COUNT(*) FROM knowledge_base WHERE document_id IS NULL;
-- If there are NULLs, you may need to manually fix them or adjust the grouping logic

