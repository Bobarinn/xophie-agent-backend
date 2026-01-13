# Knowledge Base Documents Table - Architecture Update

## Overview

This document describes the new normalized database design for the knowledge base system, introducing a `knowledge_base_documents` table to store document-level metadata separately from chunks.

## Problem Statement

Previously, the system stored chunks directly in the `knowledge_base` table, which made it difficult to:
- List unique documents (files and text entries) efficiently
- Store original file URLs or complete text entries
- Track document-level metadata (upload date, status, creator)
- Delete or replace entire documents cleanly
- Group related chunks back to their source document

## Solution: Two-Table Design

### Table Structure

**`knowledge_base_documents`** (Parent Table)
- Stores document-level metadata
- One row per document (file upload or text entry)
- Tracks: file metadata, original text, status, chunk count

**`knowledge_base`** (Child Table - Chunks)
- Stores individual chunks with embeddings
- Multiple rows per document (one per chunk)
- References `document_id` foreign key

### Benefits

1. **Better Organization**: Document metadata separated from chunk data
2. **Efficient Listing**: Query documents table directly (no grouping needed)
3. **Original Content Storage**: Store full text/files separately from chunks
4. **Cascading Deletes**: Delete document → automatically deletes all chunks
5. **File URL Support**: Ready for S3/Supabase Storage integration
6. **Status Tracking**: Track processing status at document level
7. **Audit Trail**: Track who created each document

## Schema

### knowledge_base_documents

```sql
CREATE TABLE knowledge_base_documents (
    document_id UUID PRIMARY KEY,
    organization_id UUID NOT NULL,
    document_type TEXT NOT NULL,  -- 'file' or 'text'
    file_name TEXT,               -- For file uploads
    file_type TEXT,               -- 'pdf', 'docx', 'txt'
    file_size BIGINT,             -- For file uploads
    file_storage_url TEXT,        -- Future: S3/Supabase Storage URL
    original_text TEXT,           -- Full text (for text entries or extracted from files)
    topic TEXT,
    metadata JSONB,
    chunk_count INTEGER DEFAULT 0,
    status TEXT DEFAULT 'active', -- 'active', 'archived', 'processing', 'failed'
    created_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ,
    created_by UUID,              -- Reference to auth.users
    FOREIGN KEY (organization_id) REFERENCES organizations(organization_id),
    FOREIGN KEY (created_by) REFERENCES auth.users(id)
);
```

### knowledge_base (Updated)

```sql
ALTER TABLE knowledge_base 
ADD COLUMN document_id UUID REFERENCES knowledge_base_documents(document_id) ON DELETE CASCADE;
```

## Migration Steps

### 1. Run Migration SQL

```bash
# In Supabase SQL Editor, run:
migrations/create_knowledge_base_documents_table.sql
```

This creates:
- `knowledge_base_documents` table
- Adds `document_id` column to `knowledge_base`
- Creates indexes and RLS policies
- Sets up cascade delete

### 2. Migrate Existing Data (Optional)

If you have existing data:

```bash
# Run in Supabase SQL Editor:
migrations/migrate_existing_kb_to_documents.sql
```

This migration:
- Groups existing chunks by `file_name` (for files)
- Groups text entries by `organization_id`, `topic`, and creation time
- Creates document records and links chunks via `document_id`

### 3. Update Application Code

The endpoints have been updated to:
- Create document record first
- Then create chunks with `document_id` reference
- Query documents table for listing
- Use cascade delete for cleanup

## API Changes

### New Endpoint

**GET `/knowledge-base/documents`**
- Lists all documents (files and text entries)
- Queries `knowledge_base_documents` table directly
- Returns document metadata with preview text

**Parameters:**
- `document_type` (optional): Filter by 'file' or 'text'
- `topic` (optional): Filter by topic

**Response:**
```json
[
  {
    "document_id": "uuid",
    "document_type": "file",
    "file_name": "handbook.pdf",
    "file_type": "pdf",
    "file_size": 2048576,
    "file_storage_url": null,
    "original_text_preview": null,
    "topic": "Dental Procedures",
    "chunk_count": 15,
    "created_at": "2024-01-15T10:30:00Z",
    "updated_at": "2024-01-15T10:30:00Z"
  },
  {
    "document_id": "uuid",
    "document_type": "text",
    "file_name": null,
    "file_type": null,
    "file_size": null,
    "file_storage_url": null,
    "original_text_preview": "This is a manual text entry...",
    "topic": "Office Policies",
    "chunk_count": 3,
    "created_at": "2024-01-15T11:00:00Z",
    "updated_at": "2024-01-15T11:00:00Z"
  }
]
```

### Updated Endpoints

**POST `/knowledge-base/upload`**
- Now creates a document record first
- Then creates chunks with `document_id`
- Returns `document_id` in response

**POST `/knowledge-base/text`**
- Creates a document record of type 'text'
- Stores original text in `original_text` field
- Creates chunks with `document_id` reference

**DELETE `/knowledge-base/document/{document_id}`** (New)
- Deletes document by `document_id`
- Cascades to all associated chunks

**DELETE `/knowledge-base/file/{file_name}`** (Legacy)
- Still works for backward compatibility
- Finds document by `file_name` and deletes

**POST `/knowledge-base/document/{document_id}/replace`** (New)
- Replaces document by `document_id`

**POST `/knowledge-base/file/{file_name}/replace`** (Legacy)
- Still works for backward compatibility

### Backward Compatibility

- Old endpoints still work (`/file/{file_name}`)
- Chunks still have `file_name` field for backward compatibility
- Existing queries continue to work

## Workflow Examples

### Upload File

```python
# 1. User uploads file
POST /knowledge-base/upload
  file: handbook.pdf
  topic: "Dental Procedures"

# 2. Backend creates document record
INSERT INTO knowledge_base_documents (
  document_type: 'file',
  file_name: 'handbook.pdf',
  file_type: 'pdf',
  file_size: 2048576,
  original_text: <extracted text>,
  chunk_count: 15,
  status: 'active'
)

# 3. Backend creates chunks
INSERT INTO knowledge_base (
  document_id: <document_id>,
  content: <chunk_text>,
  embedding: <vector>,
  chunk_index: 0,
  ...
)
# ... 15 chunks total

# 4. Returns document_id
Response: {
  "document_id": "uuid",
  "file_name": "handbook.pdf",
  "chunks_created": 15,
  ...
}
```

### List Documents

```python
# Query documents table directly
GET /knowledge-base/documents?document_type=file

# Returns list of documents (not chunks)
# Each document shows chunk_count, not individual chunks
```

### Delete Document

```python
# Delete by document_id
DELETE /knowledge-base/document/{document_id}

# Cascades to delete all chunks automatically
# No need to delete chunks manually
```

## Benefits Summary

| Feature | Before | After |
|---------|--------|-------|
| List documents | Group chunks by file_name | Query documents table |
| Store original text | Not stored | Stored in `original_text` |
| File URL support | Not possible | `file_storage_url` field ready |
| Delete document | Delete multiple chunks | Delete one document record |
| Status tracking | No status | Document-level status |
| Audit trail | No creator tracking | `created_by` field |
| Text entries | Hard to list | Easy to list with preview |

## Future Enhancements

With this structure, we can now easily add:
- File storage integration (S3/Supabase Storage URLs)
- Document versioning
- Document processing status tracking
- Bulk document operations
- Document-level search/filtering
- Document metadata editing
- Document sharing/permissions

## Migration Checklist

- [x] Create migration SQL for documents table
- [x] Create migration SQL for existing data
- [x] Update schemas to include document models
- [x] Update upload endpoint to create documents
- [x] Update text entry endpoint to create documents
- [x] Update list endpoint to query documents table
- [x] Update delete endpoints to use documents table
- [x] Update replace endpoints
- [ ] Run migrations in production
- [ ] Verify existing data migrated correctly
- [ ] Update frontend to use new endpoints
- [ ] Test document operations end-to-end

## Notes

- Chunks still retain `file_name` field for backward compatibility
- Search endpoints continue to work with chunks (no changes needed)
- The old `/files` endpoint is now `/documents` but `/files` still works as alias
- Document deletion cascades to chunks automatically (handled by FK constraint)

