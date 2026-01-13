-- Migration: Create knowledge_base_documents table for document-level metadata
-- This table stores the original documents (files or text entries) before chunking
-- Run this in Supabase SQL Editor

-- Create documents table (parent table)
CREATE TABLE IF NOT EXISTS knowledge_base_documents (
    document_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(organization_id) ON DELETE CASCADE,
    document_type TEXT NOT NULL CHECK (document_type IN ('file', 'text')), -- 'file' for uploaded files, 'text' for manual entries
    file_name TEXT, -- Original filename (for file uploads)
    file_type TEXT, -- 'pdf', 'docx', 'txt' (for file uploads)
    file_size BIGINT, -- File size in bytes (for file uploads)
    file_storage_url TEXT, -- URL to stored file (for future S3/Supabase Storage integration)
    original_text TEXT, -- Full original text (for text entries, or extracted text for files)
    topic TEXT, -- Topic/category
    metadata JSONB DEFAULT '{}'::jsonb, -- Additional metadata (author, tags, etc.)
    chunk_count INTEGER DEFAULT 0, -- Number of chunks created from this document
    status TEXT DEFAULT 'active' CHECK (status IN ('active', 'archived', 'processing', 'failed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_by UUID REFERENCES auth.users(id) ON DELETE SET NULL, -- Track who created it
    
    -- Constraints
    CONSTRAINT file_requires_name CHECK (
        (document_type = 'file' AND file_name IS NOT NULL) OR
        (document_type = 'text')
    ),
    CONSTRAINT text_requires_content CHECK (
        (document_type = 'text' AND original_text IS NOT NULL) OR
        (document_type = 'file')
    )
);

-- Add document_id foreign key to knowledge_base table (for existing chunks)
ALTER TABLE knowledge_base 
ADD COLUMN IF NOT EXISTS document_id UUID REFERENCES knowledge_base_documents(document_id) ON DELETE CASCADE;

-- Create indexes for efficient queries
CREATE INDEX IF NOT EXISTS idx_kb_docs_org ON knowledge_base_documents(organization_id);
CREATE INDEX IF NOT EXISTS idx_kb_docs_type ON knowledge_base_documents(document_type);
CREATE INDEX IF NOT EXISTS idx_kb_docs_status ON knowledge_base_documents(status);
CREATE INDEX IF NOT EXISTS idx_kb_docs_file_name ON knowledge_base_documents(file_name) WHERE file_name IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_kb_docs_created_at ON knowledge_base_documents(created_at DESC);

-- Index for knowledge_base chunks referencing documents
CREATE INDEX IF NOT EXISTS idx_kb_document_id ON knowledge_base(document_id) WHERE document_id IS NOT NULL;

-- RLS policies for documents table
ALTER TABLE knowledge_base_documents ENABLE ROW LEVEL SECURITY;

-- RLS Policy: Users can view documents in their organization
CREATE POLICY "Users can view documents in their organization"
    ON knowledge_base_documents FOR SELECT
    USING (organization_id IN (
        SELECT organization_id FROM profiles WHERE id = auth.uid()
    ));

-- RLS Policy: Users can create documents in their organization
CREATE POLICY "Users can create documents in their organization"
    ON knowledge_base_documents FOR INSERT
    WITH CHECK (organization_id IN (
        SELECT organization_id FROM profiles WHERE id = auth.uid()
    ));

-- RLS Policy: Users can update documents in their organization
CREATE POLICY "Users can update documents in their organization"
    ON knowledge_base_documents FOR UPDATE
    USING (organization_id IN (
        SELECT organization_id FROM profiles WHERE id = auth.uid()
    ))
    WITH CHECK (organization_id IN (
        SELECT organization_id FROM profiles WHERE id = auth.uid()
    ));

-- RLS Policy: Users can delete documents in their organization
CREATE POLICY "Users can delete documents in their organization"
    ON knowledge_base_documents FOR DELETE
    USING (organization_id IN (
        SELECT organization_id FROM profiles WHERE id = auth.uid()
    ));

-- Function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_knowledge_base_documents_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger to auto-update updated_at
CREATE TRIGGER update_knowledge_base_documents_updated_at
    BEFORE UPDATE ON knowledge_base_documents
    FOR EACH ROW
    EXECUTE FUNCTION update_knowledge_base_documents_updated_at();

-- Function to update chunk_count when chunks are added/removed
-- Note: This should be called after inserting/deleting chunks
-- Or use a trigger on knowledge_base table if needed

-- Migration note: For existing data, you may want to:
-- 1. Create document records for existing chunks grouped by file_name
-- 2. Update existing knowledge_base rows to set document_id
-- See migration script below if needed

