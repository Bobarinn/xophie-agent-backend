# Knowledge Base RAG System Documentation

## Overview

The Knowledge Base RAG (Retrieval-Augmented Generation) system enables semantic search over documents (PDF, DOCX, TXT) using advanced vector embeddings and hybrid search techniques. Documents are automatically chunked, embedded, and stored in a vector database (pgvector) for efficient similarity search.

## Storage Architecture

The system uses a **normalized two-table design** optimized for performance:

### `knowledge_base_documents` (Parent Table)
| Field | File Uploads | Text Entries |
|-------|--------------|--------------|
| `file_storage_url` | ✅ S3 URL to original file | `null` |
| `original_text` | `null` (not stored) | ✅ Full text content |
| `file_name` | ✅ Original filename | `null` |
| `file_type` | ✅ pdf/docx/txt | `null` |
| `file_size` | ✅ Bytes | `null` |
| `chunk_count` | ✅ Number of chunks | ✅ Number of chunks |

### `knowledge_base` (Chunks Table)
| Field | Description |
|-------|-------------|
| `content` | Chunk text (~1000 chars) |
| `embedding` | Vector embedding (1536 dims) |
| `chunk_index` | Position in document |
| `document_id` | FK to parent document |

### Why Not Store `original_text` for Files?

1. **Redundant** - The file is already in S3 (`file_storage_url`)
2. **Performance** - Storing MBs of text makes the table slow to query
3. **Extractable** - Text can be re-extracted from S3 file if needed
4. **No data loss** - Search uses chunks (which ARE stored with embeddings)

### Download Behavior

- **File uploads**: Redirects to S3 presigned URL (original file)
- **Text entries**: Returns `original_text` as downloadable `.txt`

## Features

- **File Upload**: Support for PDF, DOCX, and TXT files
- **Semantic Chunking**: Intelligent text chunking with overlap for context preservation
- **Vector Embeddings**: Automatic embedding generation using OpenAI's `text-embedding-3-small`
- **Query Expansion**: Multi-query and HyDE techniques to improve retrieval
- **Hybrid Search**: Combines vector similarity with BM25 keyword search
- **Reranking**: Cross-encoder reranking for improved relevance
- **Answer Generation**: LLM synthesizes retrieved documents into coherent, augmented answers
- **Multi-tenant**: Organization-scoped knowledge bases with RLS
- **Chunking Metadata**: Tracks file_name, chunk_index, page_number for source attribution

## Setup

### 1. Database Migrations

Run these SQL migrations in Supabase SQL Editor:

```bash
# 1. Add file support columns
psql -f migrations/add_knowledge_base_file_support.sql

# 2. Create vector search function
psql -f migrations/create_knowledge_base_search_function.sql
```

Or run directly in Supabase Dashboard → SQL Editor.

### 2. Environment Variables

Add to your `.env` file:

```env
OPENAI_API_KEY=sk-your-openai-api-key-here
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

## API Endpoints

### Base URL

All endpoints are prefixed with `/knowledge-base`

### Authentication

All endpoints require:
- `Authorization: Bearer <jwt_token>` header
- User must belong to an organization
- Appropriate permissions (`kb:read`, `kb:write`, `kb:delete`)

---

## Endpoints

### 1. Upload File

Upload a PDF, DOCX, or TXT file for processing.

**Endpoint**: `POST /knowledge-base/upload`

**Request**:
- Content-Type: `multipart/form-data`
- Body:
  - `file` (file, required): PDF, DOCX, or TXT file (max 10MB)
  - `topic` (string, optional): Topic/category for the document

**Response**:
```json
{
  "id": "uuid",
  "file_name": "handbook.pdf",
  "file_type": "pdf",
  "chunks_created": 15,
  "organization_id": "uuid",
  "created_at": "2024-01-15T10:30:00Z"
}
```

**Example (cURL)**:
```bash
curl -X POST "http://localhost:8000/knowledge-base/upload" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -F "file=@/path/to/handbook.pdf" \
  -F "topic=Dental Procedures"
```

**Example (JavaScript/TypeScript)**:
```typescript
async function uploadFile(file: File, topic?: string) {
  const formData = new FormData();
  formData.append('file', file);
  if (topic) {
    formData.append('topic', topic);
  }

  const response = await fetch('http://localhost:8000/knowledge-base/upload', {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${token}`,
    },
    body: formData,
  });

  if (!response.ok) {
    throw new Error('Upload failed');
  }

  return await response.json();
}

// Usage
const fileInput = document.querySelector('input[type="file"]');
const file = fileInput.files[0];
const result = await uploadFile(file, 'Dental Procedures');
console.log(`Uploaded ${result.chunks_created} chunks`);
```

**React Example**:
```tsx
import { useState } from 'react';

function FileUpload() {
  const [file, setFile] = useState<File | null>(null);
  const [topic, setTopic] = useState('');
  const [loading, setLoading] = useState(false);

  const handleUpload = async () => {
    if (!file) return;

    setLoading(true);
    try {
      const formData = new FormData();
      formData.append('file', file);
      if (topic) {
        formData.append('topic', topic);
      }

      const response = await fetch('/api/knowledge-base/upload', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${token}`,
        },
        body: formData,
      });

      if (!response.ok) throw new Error('Upload failed');

      const result = await response.json();
      alert(`Uploaded successfully! ${result.chunks_created} chunks created.`);
    } catch (error) {
      console.error('Upload error:', error);
      alert('Upload failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <input
        type="file"
        accept=".pdf,.docx,.txt"
        onChange={(e) => setFile(e.target.files?.[0] || null)}
      />
      <input
        type="text"
        placeholder="Topic (optional)"
        value={topic}
        onChange={(e) => setTopic(e.target.value)}
      />
      <button onClick={handleUpload} disabled={!file || loading}>
        {loading ? 'Uploading...' : 'Upload'}
      </button>
    </div>
  );
}
```

---

### 2. Create Text Entry

Create a knowledge base entry from plain text (alternative to file upload).

**Endpoint**: `POST /knowledge-base/text`

**Request**:
```json
{
  "topic": "Office Policies",
  "content": "Full text content here..."
}
```

**Response**: `KnowledgeBase` object

**Example**:
```typescript
async function createTextEntry(topic: string, content: string) {
  const response = await fetch('http://localhost:8000/knowledge-base/text', {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ topic, content }),
  });
  return await response.json();
}
```

---

### 3. Advanced Search (RAG with Query Expansion & Answer Generation)

Search the knowledge base using advanced RAG techniques with query expansion and LLM-generated answers.

**Endpoint**: `POST /knowledge-base/search`

**Request**:
```json
{
  "query": "What is the procedure for root canal?",
  "limit": 10,
  "use_hybrid_search": true,
  "use_reranking": true,
  "alpha": 0.7,
  "use_query_expansion": true,
  "expansion_method": "multi_query",
  "generate_answer": true,
  "answer_model": "gpt-4o-mini"
}
```

**Parameters**:
- `query` (string, required): Search query text
- `limit` (int, optional): Number of source documents (1-100, default: 10)
- `use_hybrid_search` (bool, optional): Enable hybrid search (vector + BM25), default: true
- `use_reranking` (bool, optional): Enable cross-encoder reranking, default: true
- `alpha` (float, optional): Vector search weight in hybrid (0-1, default: 0.7)
- `use_query_expansion` (bool, optional): Enable query expansion, default: true
- `expansion_method` (string, optional): Expansion technique - `"multi_query"` or `"hyde"`, default: `"multi_query"`
  - `"multi_query"`: Generates multiple related queries to improve retrieval
  - `"hyde"`: Generates a hypothetical answer and searches with query + answer
- `generate_answer` (bool, optional): Generate LLM-synthesized answer from retrieved documents, default: true
- `answer_model` (string, optional): Model for answer generation, default: `"gpt-4o-mini"`

**Response**:
```json
{
  "answer": "A root canal procedure involves removing the infected or damaged pulp from the tooth's interior, cleaning and disinfecting the root canals, then filling and sealing them. According to [Source: handbook.pdf, page 42], the procedure typically takes 1-2 hours and is performed under local anesthesia...",
  "sources": [
    {
      "id": "uuid",
      "content": "Root canal procedure involves...",
      "topic": "Dental Procedures",
      "file_name": "handbook.pdf",
      "page_number": 42,
      "chunk_index": 5,
      "similarity_score": 0.89,
      "vector_score": 0.85,
      "bm25_score": 0.78,
      "rerank_score": 8.2
    }
  ],
  "expanded_queries": [
    "How is a root canal performed?",
    "What are the steps in root canal treatment?",
    "What happens during a root canal procedure?"
  ],
  "query_method": "multi_query"
}
```

**Example (TypeScript)**:
```typescript
interface SearchRequest {
  query: string;
  limit?: number;
  use_hybrid_search?: boolean;
  use_reranking?: boolean;
  alpha?: number;
  use_query_expansion?: boolean;
  expansion_method?: "multi_query" | "hyde";
  generate_answer?: boolean;
  answer_model?: string;
}

interface SearchResult {
  id: string;
  content: string;
  topic?: string;
  file_name?: string;
  page_number?: number;
  chunk_index?: number;
  similarity_score: number;
  vector_score?: number;
  bm25_score?: number;
  rerank_score?: number;
}

interface SearchResponse {
  answer: string | null;
  sources: SearchResult[];
  expanded_queries?: string[];
  query_method: string;
}

async function searchKnowledgeBase(request: SearchRequest): Promise<SearchResponse> {
  const response = await fetch('http://localhost:8000/knowledge-base/search', {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    throw new Error('Search failed');
  }

  return await response.json();
}

// Usage
const result = await searchKnowledgeBase({
  query: 'What is the procedure for root canal?',
  limit: 5,
  use_hybrid_search: true,
  use_reranking: true,
  use_query_expansion: true,
  expansion_method: 'multi_query',
  generate_answer: true,
  alpha: 0.7,
});

// Display generated answer
if (result.answer) {
  console.log('Generated Answer:', result.answer);
}

// Display sources
console.log(`\nFound ${result.sources.length} source(s):`);
result.sources.forEach((source) => {
  console.log(`\nScore: ${source.similarity_score.toFixed(2)}`);
  console.log(`Source: ${source.file_name} (page ${source.page_number})`);
  console.log(`Content: ${source.content.substring(0, 200)}...`);
});

// Display expanded queries if used
if (result.expanded_queries) {
  console.log(`\nExpanded queries used: ${result.expanded_queries.length}`);
  result.expanded_queries.forEach((q) => console.log(`  - ${q}`));
}
```

**React Component Example - Document Management**:
```tsx
import { useState, useEffect } from 'react';

interface Document {
  document_id: string;
  document_type: 'file' | 'text';
  file_name?: string;
  original_text_preview?: string;
  topic?: string;
  chunk_count: number;
  created_at: string;
}

function DocumentList() {
  const [documents, setDocuments] = useState<Document[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedDoc, setSelectedDoc] = useState<Document | null>(null);
  const [docContent, setDocContent] = useState<string>('');

  // List all documents
  useEffect(() => {
    async function fetchDocuments() {
      setLoading(true);
      try {
        const response = await fetch('/api/knowledge-base/documents', {
          headers: { 'Authorization': `Bearer ${token}` },
        });
        const data = await response.json();
        setDocuments(data);
      } catch (error) {
        console.error('Failed to fetch documents:', error);
      } finally {
        setLoading(false);
      }
    }
    fetchDocuments();
  }, []);

  // View document details and full text
  const handleViewDocument = async (documentId: string) => {
    try {
      const response = await fetch(`/api/knowledge-base/document/${documentId}`, {
        headers: { 'Authorization': `Bearer ${token}` },
      });
      const doc = await response.json();
      setSelectedDoc(doc);
      setDocContent(doc.original_text || '');
    } catch (error) {
      console.error('Failed to fetch document:', error);
    }
  };

  // Download document
  const handleDownload = async (documentId: string, fileName?: string) => {
    try {
      const response = await fetch(`/api/knowledge-base/document/${documentId}/download`, {
        headers: { 'Authorization': `Bearer ${token}` },
      });
      
      if (!response.ok) throw new Error('Download failed');
      
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = fileName || 'document.txt';
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (error) {
      console.error('Download failed:', error);
    }
  };

  // Update text entry
  const handleUpdateText = async (documentId: string, newText: string) => {
    try {
      const response = await fetch(`/api/knowledge-base/document/${documentId}`, {
        method: 'PATCH',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ original_text: newText }),
      });
      
      if (response.ok) {
        alert('Document updated successfully! It will be re-chunked and re-embedded.');
        // Refresh document view
        handleViewDocument(documentId);
      }
    } catch (error) {
      console.error('Update failed:', error);
    }
  };

  return (
    <div className="document-manager">
      <h2>Knowledge Base Documents</h2>
      
      {loading ? (
        <div>Loading...</div>
      ) : (
        <div className="documents-list">
          {documents.map((doc) => (
            <div key={doc.document_id} className="document-card">
              <div className="doc-header">
                <h3>
                  {doc.document_type === 'file' ? '📄' : '📝'} 
                  {doc.file_name || 'Text Entry'}
                </h3>
                <span className="doc-type">{doc.document_type}</span>
              </div>
              
              <div className="doc-meta">
                <p><strong>Topic:</strong> {doc.topic || 'N/A'}</p>
                <p><strong>Chunks:</strong> {doc.chunk_count}</p>
                {doc.original_text_preview && (
                  <p className="preview">{doc.original_text_preview}...</p>
                )}
              </div>
              
              <div className="doc-actions">
                <button onClick={() => handleViewDocument(doc.document_id)}>
                  View
                </button>
                <button onClick={() => handleDownload(doc.document_id, doc.file_name)}>
                  Download
                </button>
                {doc.document_type === 'text' && (
                  <button onClick={() => setSelectedDoc(doc)}>
                    Edit
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {selectedDoc && (
        <div className="document-viewer">
          <h3>Viewing: {selectedDoc.file_name || 'Text Entry'}</h3>
          
          {selectedDoc.document_type === 'text' ? (
            <div>
              <textarea
                value={docContent}
                onChange={(e) => setDocContent(e.target.value)}
                rows={20}
                style={{ width: '100%' }}
              />
              <button onClick={() => handleUpdateText(selectedDoc.document_id, docContent)}>
                Save Changes (will re-chunk)
              </button>
            </div>
          ) : (
            <div>
              <pre>{docContent}</pre>
              <p><em>Note: This is extracted text. Original file binary not stored.</em></p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
```

**React Hook Example with Answer Generation**:
```tsx
import { useState, useCallback } from 'react';

interface SearchResponse {
  answer: string | null;
  sources: SearchResult[];
  expanded_queries?: string[];
  query_method: string;
}

interface SearchResult {
  id: string;
  content: string;
  topic?: string;
  file_name?: string;
  page_number?: number;
  similarity_score: number;
}

function useKnowledgeBaseSearch() {
  const [response, setResponse] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const search = useCallback(async (query: string, options?: {
    limit?: number;
    use_hybrid_search?: boolean;
    use_reranking?: boolean;
    use_query_expansion?: boolean;
    expansion_method?: "multi_query" | "hyde";
    generate_answer?: boolean;
    alpha?: number;
  }) => {
    setLoading(true);
    setError(null);

    try {
      const response = await fetch('/api/knowledge-base/search', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ 
          query, 
          use_query_expansion: true,
          generate_answer: true,
          ...options 
        }),
      });

      if (!response.ok) {
        throw new Error('Search failed');
      }

      const data = await response.json();
      setResponse(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error');
      setResponse(null);
    } finally {
      setLoading(false);
    }
  }, []);

  return { response, loading, error, search };
}

// Usage in component
function SearchComponent() {
  const { response, loading, error, search } = useKnowledgeBaseSearch();
  const [query, setQuery] = useState('');

  const handleSearch = () => {
    search(query, { 
      limit: 10, 
      use_hybrid_search: true, 
      use_reranking: true,
      use_query_expansion: true,
      expansion_method: 'multi_query',
      generate_answer: true,
    });
  };

  return (
    <div>
      <input
        type="text"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Search knowledge base..."
        onKeyPress={(e) => e.key === 'Enter' && handleSearch()}
      />
      <button onClick={handleSearch} disabled={loading || !query}>
        {loading ? 'Searching...' : 'Search'}
      </button>

      {error && <div className="error">{error}</div>}

      {response && (
        <div>
          {/* Display generated answer */}
          {response.answer && (
            <div className="answer-section">
              <h3>Answer</h3>
              <p>{response.answer}</p>
            </div>
          )}

          {/* Display expanded queries if used */}
          {response.expanded_queries && response.expanded_queries.length > 0 && (
            <div className="expanded-queries">
              <h4>Related queries used:</h4>
              <ul>
                {response.expanded_queries.map((q, idx) => (
                  <li key={idx}>{q}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Display source documents */}
          <div className="sources-section">
            <h3>Sources ({response.sources.length})</h3>
            {response.sources.map((source) => (
              <div key={source.id} className="source-card">
                <div className="source-header">
                  <span className="score">Score: {source.similarity_score.toFixed(2)}</span>
                  <span className="source-name">
                    {source.file_name}
                    {source.page_number && ` (page ${source.page_number})`}
                  </span>
                </div>
                <div className="source-content">{source.content}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
```

---

### 4. List Documents

Get a list of all documents (files and text entries) in the knowledge base.

**Endpoint**: `GET /knowledge-base/documents`

**Query Parameters**:
- `document_type` (optional): Filter by `"file"` or `"text"`
- `topic` (optional): Filter by topic

**Response**:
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
    "original_text_preview": "This is a manual text entry that was added to the knowledge base...",
    "topic": "Office Policies",
    "chunk_count": 3,
    "created_at": "2024-01-15T11:00:00Z",
    "updated_at": "2024-01-15T11:00:00Z"
  }
]
```

**Note**: This endpoint queries the `knowledge_base_documents` table, which stores document-level metadata separately from chunks. This allows efficient listing of all documents (files and text entries) without needing to group chunks.

**Example**:
```typescript
async function listDocuments(documentType?: 'file' | 'text') {
  const params = new URLSearchParams();
  if (documentType) {
    params.append('document_type', documentType);
  }
  
  const response = await fetch(
    `http://localhost:8000/knowledge-base/documents?${params}`,
    {
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    }
  );
  return await response.json();
}

// List only files
const files = await listDocuments('file');

// List only text entries
const textEntries = await listDocuments('text');

// List all documents
const allDocuments = await listDocuments();
```

---

### 5. List Entries (Paginated)

List all knowledge base entries with pagination and optional filtering.

**Endpoint**: `GET /knowledge-base?topic=...&file_name=...&page=1&page_size=20`

**Query Parameters**:
- `topic` (string, optional): Filter by topic
- `file_name` (string, optional): Filter by file name
- `page` (int, optional): Page number (default: 1)
- `page_size` (int, optional): Items per page (default: 20)

**Response**:
```json
{
  "items": [...],
  "total": 100,
  "page": 1,
  "page_size": 20,
  "total_pages": 5
}
```

---

### 6. Get Document by ID

Get a specific document (file or text entry) with full metadata and original text.

**Endpoint**: `GET /knowledge-base/document/{document_id}`

**Response**:
```json
{
  "document_id": "uuid",
  "organization_id": "uuid",
  "document_type": "text",
  "file_name": null,
  "file_type": null,
  "file_size": null,
  "file_storage_url": null,
  "original_text": "Full original text content here...",
  "topic": "Office Policies",
  "metadata": {},
  "chunk_count": 3,
  "status": "active",
  "created_at": "2024-01-15T11:00:00Z",
  "updated_at": "2024-01-15T11:00:00Z",
  "created_by": "uuid"
}
```

**Example**:
```typescript
async function getDocument(documentId: string) {
  const response = await fetch(
    `http://localhost:8000/knowledge-base/document/${documentId}`,
    {
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    }
  );
  return await response.json();
}
```

---

### 7. Download Document

Download a document as a file.

**Endpoint**: `GET /knowledge-base/document/{document_id}/download`

**Response**: 
- For **text entries**: Downloads as `.txt` file with original text
- For **file uploads**: Downloads extracted text as `.txt` file (actual file binary not stored currently)
- Content-Type: `text/plain`
- Content-Disposition: `attachment; filename="..."`

**Note**: Currently, only extracted text is available for file uploads. When file storage (S3/Supabase Storage) is integrated, actual file binaries will be downloadable.

**Example**:
```typescript
async function downloadDocument(documentId: string) {
  const response = await fetch(
    `http://localhost:8000/knowledge-base/document/${documentId}/download`,
    {
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    }
  );
  
  if (!response.ok) throw new Error('Download failed');
  
  // Get filename from Content-Disposition header
  const contentDisposition = response.headers.get('Content-Disposition');
  const filenameMatch = contentDisposition?.match(/filename="(.+)"/);
  const filename = filenameMatch ? filenameMatch[1] : 'document.txt';
  
  // Download file
  const blob = await response.blob();
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  window.URL.revokeObjectURL(url);
  document.body.removeChild(a);
}
```

---

### 8. Update Document

Update a document's metadata or content.

**Endpoint**: `PATCH /knowledge-base/document/{document_id}`

**Request**:
```json
{
  "topic": "Updated Topic",
  "original_text": "Updated full text content...",  // Only for text entries
  "metadata": {"key": "value"}
}
```

**Response**: Updated `KnowledgeBaseDocument` object

**Important Notes**:
- For **text entries**: Updating `original_text` will automatically:
  - Delete old chunks
  - Re-chunk the new text
  - Regenerate embeddings
  - Update chunk_count
- For **file uploads**: Only `topic` and `metadata` can be updated. To replace file content, use the replace endpoint.

**Example**:
```typescript
async function updateDocument(documentId: string, updates: {
  topic?: string;
  original_text?: string;  // Only for text entries
  metadata?: Record<string, any>;
}) {
  const response = await fetch(
    `http://localhost:8000/knowledge-base/document/${documentId}`,
    {
      method: 'PATCH',
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(updates),
    }
  );
  return await response.json();
}
```

---

### 9. Get Chunk Entry by ID

Get a specific knowledge base chunk entry (not document-level).

**Endpoint**: `GET /knowledge-base/{id}`

**Response**: `KnowledgeBase` object (single chunk)

---

### 10. Update Chunk Entry

Update a single chunk entry. If content is updated, embeddings are regenerated automatically.

**Endpoint**: `PATCH /knowledge-base/{id}`

**Request**:
```json
{
  "topic": "Updated Topic",
  "content": "Updated chunk content..."
}
```

**Response**: Updated `KnowledgeBase` object

---

### 11. Delete Chunk Entry

Delete a specific knowledge base entry (single chunk).

**Endpoint**: `DELETE /knowledge-base/{id}`

**Response**: `204 No Content`

---

### 12. Delete Document

Delete a document and all its chunks.

**Endpoint**: `DELETE /knowledge-base/document/{document_id}`

**Response**: `204 No Content`

**Note**: This cascades to delete all associated chunks automatically.

---

### 9. Delete File

Delete all chunks for a specific file.

**Endpoint**: `DELETE /knowledge-base/file/{file_name}`

**Example**:
```typescript
async function deleteFile(fileName: string) {
  const response = await fetch(
    `http://localhost:8000/knowledge-base/file/${encodeURIComponent(fileName)}`,
    {
      method: 'DELETE',
      headers: {
        'Authorization': `Bearer ${token}`,
      },
    }
  );
  return response.ok;
}
```

---

### 10. Replace File

Replace an existing file (deletes old chunks, processes new file).

**Endpoint**: `POST /knowledge-base/file/{file_name}/replace`

**Request**: Same as upload (multipart/form-data with `file` and optional `topic`)

**Response**: `FileUploadResponse`

**Example**:
```typescript
async function replaceFile(fileName: string, newFile: File, topic?: string) {
  const formData = new FormData();
  formData.append('file', newFile);
  if (topic) {
    formData.append('topic', topic);
  }

  const response = await fetch(
    `http://localhost:8000/knowledge-base/file/${encodeURIComponent(fileName)}/replace`,
    {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${token}`,
      },
      body: formData,
    }
  );

  return await response.json();
}
```

---

## Agent Workflow Integration

### Using Knowledge Base in LiveKit Agent

The knowledge base can be used as a tool in your LiveKit agent workflow to answer questions using RAG.

#### Example: Agent Tool for Knowledge Base Search

```python
from typing import TypedDict, Annotated
from livekit.agents import (
    JobContext,
    WorkerOptions,
    cli,
    llm,
)
from livekit.agents import function_context
from livekit import agents, rtc
import httpx
import asyncio

# Tool definition for agent
class KnowledgeBaseSearch(TypedDict):
    """Search the knowledge base for relevant information."""
    query: str  # The search query


async def search_knowledge_base(query: str, org_id: str, access_token: str) -> str:
    """
    Search the knowledge base using RAG with query expansion and answer generation.
    
    Returns the generated answer (if available) or formatted search results for the agent to use.
    """
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://your-api-url/knowledge-base/search",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            json={
                "query": query,
                "limit": 5,  # Top 5 source documents
                "use_hybrid_search": True,
                "use_reranking": True,
                "use_query_expansion": True,
                "expansion_method": "multi_query",  # or "hyde"
                "generate_answer": True,  # Generate LLM-synthesized answer
                "answer_model": "gpt-4o-mini",
                "alpha": 0.7,
            },
            timeout=30.0,  # Longer timeout for LLM calls
        )
        response.raise_for_status()
        search_response = response.json()
    
    # If answer was generated, use it directly (recommended for agents)
    if search_response.get("answer"):
        answer = search_response["answer"]
        
        # Optionally append source citations
        sources = search_response.get("sources", [])
        if sources:
            answer += "\n\nSources:"
            for i, source in enumerate(sources[:3], 1):  # Limit to top 3 sources
                source_info = f"{source.get('file_name', 'Unknown')}"
                if source.get('page_number'):
                    source_info += f" (page {source['page_number']})"
                answer += f"\n{i}. {source_info}"
        
        return answer
    
    # Fallback: format raw results if answer generation was disabled or failed
    sources = search_response.get("sources", [])
    if not sources:
        return "No relevant information found in the knowledge base."
    
    formatted = "Knowledge Base Search Results:\n\n"
    for i, result in enumerate(sources, 1):
        formatted += f"{i}. {result['content']}\n"
        if result.get('file_name'):
            formatted += f"   Source: {result['file_name']}"
            if result.get('page_number'):
                formatted += f" (page {result['page_number']})"
            formatted += "\n"
        formatted += f"   Relevance Score: {result['similarity_score']:.2f}\n\n"
    
    return formatted


async def entrypoint(ctx: JobContext):
    """Agent entrypoint."""
    await ctx.connect()
    
    # Get organization_id and access_token from job context/metadata
    org_id = ctx.job.attributes.get("organization_id")
    # Note: You'll need to handle authentication appropriately
    # This is a simplified example
    
    @ctx.agent.on("user_speech_committed")
    async def on_user_speech(msg: rtc.Transcription):
        """Handle user speech and search knowledge base when needed."""
        user_text = msg.alternatives[0].text
        
        # Use LLM to determine if knowledge base search is needed
        # Or use pattern matching, keyword detection, etc.
        
        # Example: If user asks a question, search knowledge base
        if "?" in user_text or any(keyword in user_text.lower() for keyword in ["how", "what", "why", "procedure", "policy"]):
            # Search knowledge base
            kb_results = await search_knowledge_base(user_text, org_id, access_token)
            
            # Use LLM to generate response based on knowledge base results
            chat_ctx = ctx.agent.llm.chat_ctx(
                system_instructions=(
                    "You are a helpful dental office assistant. "
                    "Use the knowledge base search results to answer questions accurately. "
                    "If the knowledge base doesn't have relevant information, say so."
                ),
            )
            
            # If answer was generated, use it directly (already synthesized)
            # Otherwise, let the agent synthesize it
            if kb_results.startswith("According to") or len(kb_results) > 500:
                # Looks like a generated answer - use it directly
                await ctx.agent.say(kb_results, allow_interruptions=True)
            else:
                # Raw results - let agent synthesize
                chat_ctx = ctx.agent.llm.chat_ctx(
                    system_instructions=(
                        "You are a helpful dental office assistant. "
                        "Use the knowledge base search results to answer questions accurately. "
                        "Synthesize the information into a clear, natural response."
                    ),
                )
                chat_ctx.messages.append(
                    llm.ChatMessage(
                        role="user",
                        content=f"User question: {user_text}\n\nKnowledge base results:\n{kb_results}\n\nPlease answer based on the knowledge base results above."
                    )
                )
                response = await chat_ctx.acreate()
                assistant_message = response.choices[0].message.content
                await ctx.agent.say(assistant_message, allow_interruptions=True)
        else:
            # Handle other interactions normally
            pass
```

#### Using as a Tool Function (Recommended)

For better integration with agent tool calling:

```python
from livekit.agents import function_context

# Register knowledge base search as a tool
@function_context.call_tool("search_knowledge_base")
async def tool_search_knowledge_base(ctx, query: str) -> str:
    """
    Search the knowledge base for information.
    
    Use this tool when the user asks questions about:
    - Procedures, policies, or protocols
    - Office information
    - Appointment scheduling rules
    - Any question that might be in the knowledge base
    """
    org_id = ctx.job.attributes.get("organization_id")
    access_token = ctx.job.attributes.get("access_token")  # Or get from auth system
    
    results = await search_knowledge_base(query, org_id, access_token)
    return results


# In your agent entrypoint
async def entrypoint(ctx: JobContext):
    await ctx.connect()
    
    # Agent will automatically use the tool when appropriate
    # based on LLM function calling capabilities
    ctx.agent.on("user_speech_committed", handle_user_speech)
```

#### Full Agent Example with Tool Calling

```python
from livekit.agents import (
    JobContext,
    WorkerOptions,
    cli,
    llm,
)
from livekit import agents, rtc
import httpx

# Knowledge base search function with answer generation
async def search_kb(query: str, org_id: str, token: str) -> str:
    """
    Search knowledge base and return generated answer.
    
    Uses query expansion and answer generation for best results.
    """
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://api.example.com/knowledge-base/search",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "query": query,
                "limit": 5,
                "use_hybrid_search": True,
                "use_reranking": True,
                "use_query_expansion": True,
                "expansion_method": "multi_query",
                "generate_answer": True,  # Get LLM-generated answer
                "answer_model": "gpt-4o-mini",
            },
            timeout=30.0,
        )
        resp.raise_for_status()
        search_response = resp.json()
    
    # Return generated answer if available (preferred)
    if search_response.get("answer"):
        return search_response["answer"]
    
    # Fallback: format sources if answer generation failed
    sources = search_response.get("sources", [])
    if not sources:
        return "No information found in the knowledge base."
    
    formatted = "Knowledge Base Results:\n"
    for r in sources:
        formatted += f"- {r['content']}\n  (Source: {r.get('file_name', 'Unknown')})\n"
    
    return formatted


async def entrypoint(ctx: JobContext):
    await ctx.connect()
    
    org_id = ctx.job.attributes.get("organization_id")
    token = ctx.job.metadata.get("access_token")
    
    # Define tool for agent
    tools = [
        llm.Function(
            name="search_knowledge_base",
            description="Search the knowledge base for information about procedures, policies, or office information.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query"
                    }
                },
                "required": ["query"]
            },
        )
    ]
    
    # Create chat context with tools
    chat_ctx = ctx.agent.llm.chat_ctx(
        system_instructions=(
            "You are a helpful dental office assistant. "
            "When asked questions about procedures, policies, or office information, "
            "use the search_knowledge_base tool to find accurate information."
        ),
        fnc_ctx=function_context.FunctionContext(
            functions=tools,
            on_tool_call=async (tool_call) => {
                if tool_call.name == "search_knowledge_base":
                    query = tool_call.args.get("query")
                    result = await search_kb(query, org_id, token)
                    return result
                return None
            }
        ),
    )
    
    @ctx.agent.on("user_speech_committed")
    async def on_speech(msg: rtc.Transcription):
        chat_ctx.messages.append(
            llm.ChatMessage(role="user", content=msg.alternatives[0].text)
        )
        
        response = await chat_ctx.acreate()
        
        # Handle tool calls if any
        if response.choices[0].message.tool_calls:
            # Tool calls are handled automatically by fnc_ctx
            # Get final response
            response = await chat_ctx.acreate()
        
        await ctx.agent.say(
            response.choices[0].message.content,
            allow_interruptions=True
        )


if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))
```

---

## Cost Optimization

### Cost Breakdown

**Embedding Costs**:
- **Model**: `text-embedding-3-small` (1536 dimensions)
- **Cost**: ~$0.02 per 1M tokens
- **Typical file**: ~10-50 chunks × ~500 tokens/chunk = 5K-25K tokens per file (~$0.0001-0.0005 per file)

**Query Expansion Costs** (if enabled):
- **Multi-Query**: 1 LLM call to generate 3 queries (~500 tokens input, ~100 tokens output)
- **HyDE**: 1 LLM call to generate hypothetical answer (~200 tokens input, ~150 tokens output)
- **Cost**: ~$0.00001-0.00005 per search (gpt-4o-mini)

**Answer Generation Costs** (if enabled):
- **Input**: Query + ~3-5 retrieved documents (~2000-5000 tokens)
- **Output**: Generated answer (~200-500 tokens)
- **Cost**: ~$0.0003-0.001 per search (gpt-4o-mini)
- **With gpt-4o**: ~$0.002-0.005 per search (better quality, higher cost)

**Total per Search** (with all features enabled):
- Embeddings: ~$0.0001
- Query expansion: ~$0.00005
- Answer generation: ~$0.001
- **Total**: ~$0.001-0.002 per search (very cost-effective!)

### Best Practices

1. **Batch Embeddings**: Upload multiple files in batch to reduce API calls
2. **Cache Embeddings**: Don't regenerate embeddings if content hasn't changed
3. **Chunk Size**: Current chunk size (1000 chars) balances context vs. cost
4. **Hybrid Search**: BM25 is free, use it to reduce reliance on vector search
5. **Reranking**: Only rerank top candidates (already implemented)
6. **Query Expansion**: Disable for high-volume, low-latency use cases
7. **Answer Generation**: Disable if you're doing custom answer synthesis
8. **Model Selection**: Use `gpt-4o-mini` for cost-effectiveness (default)

### Cost Optimization Strategies

**For High Volume**:
- Disable query expansion (`use_query_expansion: false`)
- Disable answer generation (`generate_answer: false`)
- Use smaller `limit` values (5 instead of 10)
- Cache frequent queries

**For Best Quality**:
- Enable all features (default settings)
- Use `gpt-4o` for answer generation (better quality)
- Increase `limit` for more context
- Use `hyde` expansion for specific queries

**Balanced** (default):
- Multi-query expansion enabled
- Answer generation enabled with `gpt-4o-mini`
- Hybrid search + reranking enabled
- ~$0.001-0.002 per search

### Monitoring

Track API usage:
- Monitor OpenAI API dashboard for embedding and chat completion usage
- Log API calls in application logs
- Consider rate limiting for large uploads
- Set up alerts for unexpected cost spikes

---

## Performance Tips

1. **Use Postgres RPC Function**: The `search_knowledge_base` function is much faster than Python-side search
2. **Index Optimization**: Ensure pgvector indexes are created (migration handles this)
3. **Pagination**: Use pagination for large result sets
4. **Caching**: Cache frequently searched queries
5. **Batch Operations**: Upload/delete files in batches when possible

---

## Troubleshooting

### Embedding Generation Fails

- Check `OPENAI_API_KEY` is set correctly
- Verify OpenAI API quota/credits
- Check network connectivity

### Vector Search Returns No Results

- Ensure embeddings were generated (check `embedding IS NOT NULL`)
- Verify pgvector extension is enabled
- Check vector dimension matches (1536 for text-embedding-3-small)
- Try increasing `match_limit` in search

### RPC Function Not Found

- Run migration: `migrations/create_knowledge_base_search_function.sql`
- Check function exists: `SELECT * FROM pg_proc WHERE proname = 'search_knowledge_base';`
- Verify permissions are granted

### File Processing Fails

- Check file format (PDF, DOCX, TXT only)
- Verify file size (max 10MB)
- Check file is not corrupted
- Review logs for specific extraction errors

---

## Architecture

```
┌─────────────┐
│   Client    │ (Frontend/Agent)
└──────┬──────┘
       │
       ▼
┌─────────────────────┐
│   FastAPI Backend   │
│  /knowledge-base/*  │
└──────┬──────────────┘
       │
       │  [UPLOAD FLOW]
       ├──► Document Processor (Chunking)
       │         │
       │         ▼
       │    ┌──────────┐
       │    │ Chunks   │
       │    └────┬─────┘
       │         │
       ├─────────┴──► Embeddings (OpenAI)
       │                │
       │                ▼
       │           ┌─────────┐
       │           │ Vectors │
       │           └────┬────┘
       │                │
       └────────────────┴──► Supabase/Postgres
                                  │
                                  ├──► pgvector (Storage)
                                  │
       │  [SEARCH FLOW]           │
       ├──► Query Expansion (LLM) │
       │    ├──► Multi-Query      │
       │    └──► HyDE             │
       │         │                 │
       │         ▼                 │
       └────────► RPC Function (Vector Search)
                            │
                            ├──► Hybrid Search (Vector + BM25)
                            │
                            ├──► Reranking (Cross-Encoder)
                            │
                            └──► Answer Generation (LLM)
                                     │
                                     ▼
                                  Final Answer + Sources
```

---

## Advanced Usage

### Custom Chunking

Adjust chunk size and overlap in `app/utils/document_processor.py`:
- `chunk_size`: Default 1000 characters
- `overlap`: Default 200 characters

### Alternative Embedding Models

In `app/utils/embeddings.py`, change model:
- `text-embedding-3-small`: 1536 dims, cost-effective (default)
- `text-embedding-3-large`: 3072 dims, better quality, more expensive

### Hybrid Search Tuning

Adjust `alpha` parameter in search requests:
- Higher `alpha` (0.8-1.0): More semantic, less keyword-focused
- Lower `alpha` (0.3-0.5): More keyword-focused, less semantic
- Default (0.7): Balanced

### Query Expansion Methods

Two expansion techniques are available:

**1. Multi-Query Expansion** (`expansion_method: "multi_query"`):
- Generates 3 related queries from the original query
- Searches with all queries and deduplicates results
- Captures different phrasings and aspects of the topic
- Best for: General queries, ambiguous questions, improving recall

**2. HyDE (Hypothetical Document Embeddings)** (`expansion_method: "hyde"`):
- Generates a hypothetical answer to the query
- Searches using query + hypothetical answer concatenated
- Better for finding documents similar to ideal answers
- Best for: Specific technical questions, fact-finding queries

**Usage Tips**:
- Use `multi_query` for general, exploratory queries
- Use `hyde` for specific, factual queries
- Both methods improve retrieval quality at the cost of extra LLM calls
- Disable expansion (`use_query_expansion: false`) for faster, cheaper searches

### Answer Generation

The `generate_answer` parameter enables LLM-based answer synthesis:

- **Enabled** (default): Returns a coherent, synthesized answer based on retrieved documents
- **Disabled**: Returns raw document chunks only (faster, cheaper)
- **Model Selection**: Use `gpt-4o-mini` (default) for cost-effectiveness, or `gpt-4o` for better quality
- **Cost**: ~$0.15 per 1M input tokens, ~$0.60 per 1M output tokens (gpt-4o-mini)

**When to Enable**:
- ✅ User-facing search interfaces (better UX)
- ✅ Agent workflows (already synthesized)
- ✅ Q&A systems

**When to Disable**:
- ✅ You want raw chunks for custom processing
- ✅ Cost optimization is critical
- ✅ You're doing your own answer synthesis

---

## Security Considerations

1. **RLS Policies**: All queries are filtered by `organization_id` via RLS
2. **Authentication**: JWT tokens required for all endpoints
3. **File Size Limits**: 10MB max file size enforced
4. **Input Validation**: All inputs validated via Pydantic schemas
5. **API Key Security**: OpenAI API key stored in environment, never exposed

---

## Future Enhancements

- [ ] Support for images in PDFs (OCR)
- [ ] Automatic topic extraction from documents
- [ ] Multi-language support
- [ ] Document versioning
- [ ] Integration with Supabase Storage for file storage
- [ ] Webhook notifications for processing completion
- [ ] Document preview/rendering
- [ ] Citation/attribution in search results

---

## Support

For issues or questions:
1. Check logs: `app/logs/` or application logs
2. Review Supabase logs: Dashboard → Logs
3. Verify migrations are applied
4. Test with a simple text file first

---

## License

Part of the Dental AI Operations Platform.

