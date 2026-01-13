-- Migration: Create vector search function for knowledge base
-- Run this in Supabase SQL Editor after enabling pgvector extension

-- Function for vector similarity search in knowledge base
-- Uses cosine distance (<=>) for similarity search
CREATE OR REPLACE FUNCTION search_knowledge_base(
    query_embedding vector(1536),  -- Adjust dimension based on your embedding model
    org_id uuid,
    match_limit int DEFAULT 20
)
RETURNS TABLE (
    id uuid,
    content text,
    topic text,
    file_name text,
    chunk_index int,
    page_number int,
    similarity float
) AS $$
BEGIN
    RETURN QUERY
    SELECT 
        kb.id,
        kb.content,
        kb.topic,
        kb.file_name,
        kb.chunk_index,
        kb.page_number,
        1 - (kb.embedding <=> query_embedding) as similarity  -- Cosine similarity (1 - distance)
    FROM knowledge_base kb
    WHERE kb.organization_id = org_id
        AND kb.embedding IS NOT NULL
    ORDER BY kb.embedding <=> query_embedding  -- Order by cosine distance (ascending = most similar first)
    LIMIT match_limit;
END;
$$ LANGUAGE plpgsql STABLE;  -- STABLE because function doesn't modify data

-- Grant execute permission to authenticated users and service role
GRANT EXECUTE ON FUNCTION search_knowledge_base(vector, uuid, int) TO authenticated;
GRANT EXECUTE ON FUNCTION search_knowledge_base(vector, uuid, int) TO service_role;

-- Optional: Create function with additional metadata filtering
CREATE OR REPLACE FUNCTION search_knowledge_base_filtered(
    query_embedding vector(1536),
    org_id uuid,
    match_limit int DEFAULT 20,
    file_type_filter text DEFAULT NULL,
    topic_filter text DEFAULT NULL
)
RETURNS TABLE (
    id uuid,
    content text,
    topic text,
    file_name text,
    chunk_index int,
    page_number int,
    similarity float
) AS $$
BEGIN
    RETURN QUERY
    SELECT 
        kb.id,
        kb.content,
        kb.topic,
        kb.file_name,
        kb.chunk_index,
        kb.page_number,
        1 - (kb.embedding <=> query_embedding) as similarity
    FROM knowledge_base kb
    WHERE kb.organization_id = org_id
        AND kb.embedding IS NOT NULL
        AND (file_type_filter IS NULL OR kb.file_type = file_type_filter)
        AND (topic_filter IS NULL OR kb.topic = topic_filter)
    ORDER BY kb.embedding <=> query_embedding
    LIMIT match_limit;
END;
$$ LANGUAGE plpgsql STABLE;

GRANT EXECUTE ON FUNCTION search_knowledge_base_filtered(vector, uuid, int, text, text) TO authenticated;
GRANT EXECUTE ON FUNCTION search_knowledge_base_filtered(vector, uuid, int, text, text) TO service_role;

