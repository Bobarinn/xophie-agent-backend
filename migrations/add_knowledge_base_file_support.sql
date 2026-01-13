-- Migration: Add file upload support and chunking metadata to knowledge_base table
-- Run this in Supabase SQL Editor or via migration tool

-- Enable pgvector extension (if not already enabled)
CREATE EXTENSION IF NOT EXISTS vector;

-- Add columns for file management and chunking
ALTER TABLE knowledge_base 
ADD COLUMN IF NOT EXISTS file_name TEXT,
ADD COLUMN IF NOT EXISTS file_type TEXT, -- 'pdf', 'docx', 'txt'
ADD COLUMN IF NOT EXISTS file_size BIGINT,
ADD COLUMN IF NOT EXISTS file_storage_url TEXT, -- For future S3/Supabase Storage integration
ADD COLUMN IF NOT EXISTS chunk_index INTEGER, -- For multi-chunk documents
ADD COLUMN IF NOT EXISTS chunk_count INTEGER, -- Total chunks in document
ADD COLUMN IF NOT EXISTS page_number INTEGER, -- For PDFs (page number)
ADD COLUMN IF NOT EXISTS metadata JSONB DEFAULT '{}'::jsonb; -- Additional metadata (author, creation date, etc.)

-- Ensure embedding column exists and is vector type
-- Note: If embedding column doesn't exist, you'll need to create it separately:
-- ALTER TABLE knowledge_base ADD COLUMN embedding vector(1536);

-- Create indexes for efficient queries
CREATE INDEX IF NOT EXISTS idx_kb_org_created ON knowledge_base(organization_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_kb_file_type ON knowledge_base(file_type) WHERE file_type IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_kb_file_name ON knowledge_base(file_name) WHERE file_name IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_kb_chunk_index ON knowledge_base(chunk_index) WHERE chunk_index IS NOT NULL;

-- Create pgvector index for similarity search (IVFFlat for faster approximate search)
-- Adjust 'lists' parameter based on your data size (rule of thumb: lists = rows / 1000)
CREATE INDEX IF NOT EXISTS idx_kb_embedding ON knowledge_base 
USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 100)
WHERE embedding IS NOT NULL;

-- Note: For better accuracy with smaller datasets, you can use HNSW index instead:
-- CREATE INDEX IF NOT EXISTS idx_kb_embedding_hnsw ON knowledge_base 
-- USING hnsw (embedding vector_cosine_ops)
-- WITH (m = 16, ef_construction = 64)
-- WHERE embedding IS NOT NULL;

