"""Knowledge base routes with RAG support."""
import logging
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from uuid import UUID
from typing import Optional, List, Dict
from pydantic import BaseModel, Field
try:
    import numpy as np
except ImportError:
    # Fallback if numpy not available
    np = None

from app.auth.deps import get_current_user_context, UserContext, require_permissions
from app.auth.location_access import build_location_filters, ensure_location_access
from app.auth.api_key import verify_agent_api_key
from app.schemas.knowledge_base import (
    KnowledgeBase,
    KnowledgeBaseCreate,
    KnowledgeBaseUpdate,
    KnowledgeBaseSearchRequest,
    KnowledgeBaseSearchResult,
    KnowledgeBaseSearchResponse,
    FileUploadResponse,
    KnowledgeBaseFileInfo,
    KnowledgeBaseDocument,
    KnowledgeBaseDocumentUpdate,
)
from fastapi.responses import StreamingResponse, RedirectResponse
from io import BytesIO
from app.supabase.client import get_user_scoped_client, get_admin_scoped_client
from app.utils.logging import log_audit
from app.utils.pagination import PaginationParams, PaginatedResponse
from app.utils.websocket_manager import manager as ws_manager
from app.utils.document_processor import (
    extract_text_from_pdf,
    extract_text_from_docx,
    extract_text_from_txt
)
from app.utils.embeddings import generate_embeddings, generate_query_embedding
from app.utils.rag_search import hybrid_search, rerank_results
from app.utils.query_expansion import generate_multi_queries, generate_hypothetical_answer
from app.utils.answer_generation import generate_augmented_answer
from app.utils.s3 import upload_file_to_s3, delete_file_from_s3, generate_presigned_url_for_upload
from app.utils.cache import invalidate_knowledge_base_cache
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/knowledge-base", tags=["knowledge-base"])


# =============================================================================
# AGENT SCHEMAS & ENDPOINTS
# =============================================================================

class KnowledgeAgentSearchRequest(BaseModel):
    """Request for agent knowledge base search."""
    organization_id: str = Field(description="Organization UUID")
    location_id: str = Field(description="Location UUID")
    query: str = Field(min_length=1, max_length=1000, description="Search query")
    limit: int = Field(default=5, ge=1, le=20, description="Max results to return")


class KnowledgeAgentSearchResult(BaseModel):
    """Single search result for agent."""
    document_id: Optional[UUID] = None
    topic: Optional[str] = None
    content: str
    relevance_score: float


class KnowledgeAgentSearchResponse(BaseModel):
    """Response for agent knowledge search."""
    results: List[KnowledgeAgentSearchResult]
    total_count: int


@router.post(
    "/agent/search",
    response_model=KnowledgeAgentSearchResponse,
    dependencies=[Depends(verify_agent_api_key)],
    tags=["agent"],
)
async def search_knowledge_base_for_agent(data: KnowledgeAgentSearchRequest):
    """
    Search knowledge base for policy/FAQ information.
    
    **Authentication:** Requires X-API-Key header with valid agent API key.
    
    **Features:**
    - Vector similarity search using embeddings
    - Returns relevant chunks with relevance scores
    - Optimized for quick lookup during calls
    
    **Use Cases:**
    - "What insurance do we accept?"
    - "What are your office hours?"
    - "Do you offer payment plans?"
    """
    if not settings.openai_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OpenAI API key not configured for embeddings",
        )
    
    try:
        # Generate query embedding
        query_embedding = await generate_query_embedding(data.query)
        
        async with get_admin_scoped_client() as client:
            try:
                # Use the RPC function for vector search
                vector_results = await client.rpc(
                    "search_knowledge_base",
                    {
                        "query_embedding": query_embedding,
                        "org_id": data.organization_id,
                        "location_id": data.location_id,
                        "match_limit": data.limit * 2,  # Get extra for filtering
                    }
                )
                vector_results = [
                    r for r in vector_results
                    if str(r.get("location_id")) == data.location_id
                ]
            except Exception as e:
                logger.warning(f"RPC search failed, falling back: {str(e)}")
                # Fallback: Python-based search
                all_entries = await client.select(
                    "knowledge_base",
                    filters={"organization_id": data.organization_id, "location_id": data.location_id},
                )
                
                entries_with_embeddings = [e for e in all_entries if e.get("embedding")]
                
                if not entries_with_embeddings:
                    return KnowledgeAgentSearchResponse(results=[], total_count=0)
                
                if np is None:
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail="numpy required for vector search",
                    )
                
                vector_results = []
                for entry in entries_with_embeddings:
                    embedding = entry.get("embedding")
                    if embedding:
                        similarity = np.dot(query_embedding, embedding) / (
                            np.linalg.norm(query_embedding) * np.linalg.norm(embedding)
                        )
                        vector_results.append({
                            **entry,
                            "similarity": float(similarity)
                        })
                
                vector_results.sort(key=lambda x: x.get("similarity", 0), reverse=True)
        
        # Format results
        results = []
        for r in vector_results[:data.limit]:
            results.append(KnowledgeAgentSearchResult(
                document_id=UUID(r["document_id"]) if r.get("document_id") else None,
                topic=r.get("topic"),
                content=r.get("content", ""),
                relevance_score=round(r.get("similarity", 0.0), 3),
            ))
        
        return KnowledgeAgentSearchResponse(
            results=results,
            total_count=len(results),
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Agent KB search error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Search failed: {str(e)}",
        )


# =============================================================================
# USER ENDPOINTS
# =============================================================================

@router.get("", response_model=PaginatedResponse[KnowledgeBase])
async def list_knowledge_base_entries(
    topic: Optional[str] = None,
    file_name: Optional[str] = None,
    location_id: Optional[UUID] = None,
    pagination: PaginationParams = Depends(),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("kb:read")),
):
    """
    List all knowledge base entries for the organization with optional filtering.
    
    Supports filtering by topic and file_name. Returns paginated results.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    async with get_user_scoped_client(user.access_token) as client:
        location_filters = await build_location_filters(
            user,
            client,
            str(location_id) if location_id else None,
        )
        filters = {"organization_id": str(user.organization_id), **location_filters}
        
        # Add optional filters
        if topic:
            # Note: PostgREST doesn't support case-insensitive substring directly
            # For production, use full-text search or RPC function
            all_entries = await client.select(
                "knowledge_base",
                filters=filters,
                order="created_at.desc",
            )
            entries = [
                e for e in all_entries
                if topic.lower() in (e.get("topic") or "").lower()
            ]
            total = len(entries)
            # Apply pagination
            entries = entries[pagination.offset : pagination.offset + pagination.limit]
        elif file_name:
            # Filter by exact file name
            filters["file_name"] = file_name
            all_entries = await client.select(
                "knowledge_base",
                filters=filters,
                order="created_at.desc",
            )
            entries = all_entries
            total = len(entries)
            # Apply pagination
            entries = entries[pagination.offset : pagination.offset + pagination.limit]
        else:
            entries = await client.select(
                "knowledge_base",
                filters=filters,
                order="created_at.desc",
                limit=pagination.limit,
                offset=pagination.offset,
            )
            # Get total count (inefficient but works - consider adding count endpoint)
            all_entries = await client.select(
                "knowledge_base",
                filters=filters,
            )
            total = len(all_entries)

    return PaginatedResponse.create(
        [KnowledgeBase(**entry) for entry in entries], total, pagination.page, pagination.page_size
    )


@router.get("/documents", response_model=List[KnowledgeBaseFileInfo])
async def list_documents(
    document_type: Optional[str] = None,  # Filter: 'file' or 'text'
    topic: Optional[str] = None,  # Filter by topic
    location_id: Optional[UUID] = None,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("kb:read")),
):
    """
    List all documents (files and text entries) in the knowledge base.
    
    Returns document metadata including:
    - For files: file_name, file_type, file_size, file_storage_url
    - For text entries: original_text_preview (first 200 chars)
    - All: document_id, document_type, topic, chunk_count, created_at
    
    This queries the knowledge_base_documents table, which stores document-level
    metadata separate from chunks for better organization and listing.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )

    async with get_user_scoped_client(user.access_token) as client:
        location_filters = await build_location_filters(
            user,
            client,
            str(location_id) if location_id else None,
        )
        filters = {"organization_id": str(user.organization_id), "status": "active", **location_filters}
        
        if document_type and document_type in ['file', 'text']:
            filters["document_type"] = document_type
        
        # Get documents from the documents table
        documents = await client.select(
            "knowledge_base_documents",
            filters=filters,
            order="created_at.desc",
        )
        
        # If topic filter provided, filter in Python (PostgREST case-insensitive matching limitations)
        if topic:
            documents = [
                doc for doc in documents
                if topic.lower() in (doc.get("topic") or "").lower()
            ]
    
    # Format response with preview text for text entries
    formatted_docs = []
    for doc in documents:
        doc_info = {
            "document_id": UUID(doc["document_id"]),
            "document_type": doc["document_type"],
            "file_name": doc.get("file_name"),
            "file_type": doc.get("file_type"),
            "file_size": doc.get("file_size"),
            "file_storage_url": doc.get("file_storage_url"),
            "original_text_preview": None,
            "topic": doc.get("topic"),
            "location_id": doc.get("location_id"),
            "chunk_count": doc.get("chunk_count", 0),
            "created_at": doc["created_at"],
            "updated_at": doc["updated_at"],
        }
        
        # For text entries, include preview
        if doc["document_type"] == "text" and doc.get("original_text"):
            original_text = doc["original_text"]
            doc_info["original_text_preview"] = original_text[:200] + "..." if len(original_text) > 200 else original_text
        
        formatted_docs.append(KnowledgeBaseFileInfo(**doc_info))
    
    return formatted_docs


@router.post("/upload", response_model=FileUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_file(
    file: UploadFile = File(...),
    topic: Optional[str] = Form(None),
    location_id: Optional[str] = Form(None),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("kb:write")),
):
    """
    Upload PDF, DOCX, or TXT file and process into knowledge base with embeddings.
    
    Files are automatically:
    1. Extracted and chunked semantically with overlap
    2. Converted to embeddings using OpenAI
    3. Stored in database with vector embeddings for search
    
    Supported formats: PDF, DOCX, TXT
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    # Validate file type
    file_ext = file.filename.split('.')[-1].lower() if '.' in file.filename else ''
    if file_ext not in ['pdf', 'docx', 'txt', 'doc']:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Supported: PDF, DOCX, TXT"
        )
    
    # Read file content (keep original for S3 upload)
    file_bytes = await file.read()
    file_size = len(file_bytes)
    
    # Validate file size (e.g., max 10MB)
    max_size = 10 * 1024 * 1024  # 10MB
    if file_size > max_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File too large. Maximum size: {max_size / 1024 / 1024}MB"
        )
    
    if file_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File is empty"
        )
    
    try:
        async with get_user_scoped_client(user.access_token) as client:
            if location_id:
                await ensure_location_access(user, client, location_id)
        # Process file based on type (using file_bytes for text extraction)
        logger.info(f"Processing {file_ext} file: {file.filename} ({file_size} bytes)")
        
        if file_ext == 'pdf':
            chunks = await extract_text_from_pdf(file_bytes)
        elif file_ext in ['docx', 'doc']:
            chunks = await extract_text_from_docx(file_bytes)
        else:  # txt
            text_content = file_bytes.decode('utf-8')
            chunks = extract_text_from_txt(text_content)
        
        if not chunks:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No text content extracted from file"
            )
        
        # Generate embeddings for all chunks
        if not settings.openai_api_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OpenAI API key not configured. Embeddings cannot be generated."
            )
        
        # For file uploads, we DON'T store original_text in the database
        # Reasons:
        # 1. The original file is stored in S3 (file_storage_url)
        # 2. Text can be re-extracted from S3 file if needed
        # 3. Storing large text makes the documents table slow to query
        # 4. Text entries (/text endpoint) DO store original_text as they have no file backup
        
        chunk_texts = [chunk.content for chunk in chunks]
        chunk_count = len(chunks)
        
        logger.info(f"Generating embeddings for {len(chunk_texts)} chunks")
        embeddings = await generate_embeddings(chunk_texts)
        
        # Store document and chunks in database
        async with get_admin_scoped_client() as client:
            # Step 1: Create document record first (to get document_id for S3 path)
            # Note: original_text is NULL for file uploads - text is extracted and chunked,
            # but original file is in S3 for download. This keeps the table fast.
            document_data = {
                "organization_id": str(user.organization_id),
                "document_type": "file",
                "file_name": file.filename,
                "file_type": file_ext,
                "file_size": file_size,
                "original_text": None,  # Don't store extracted text - file is in S3
                "topic": topic,
                "chunk_count": chunk_count,
                "status": "active",
                "created_by": str(user.user_id) if user.user_id else None,
                "location_id": location_id,
                # file_storage_url will be set after S3 upload
            }
            
            documents = await client.insert("knowledge_base_documents", document_data)
            if not documents:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to create document record"
                )
            
            document = documents[0]
            document_id = document["document_id"]
            
            # Step 1.5: Upload file to S3 and update document with storage URL
            file_storage_url = None
            try:
                if settings.aws_s3_bucket and settings.aws_access_key_id:
                    # Determine content type
                    content_type_map = {
                        'pdf': 'application/pdf',
                        'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                        'doc': 'application/msword',
                        'txt': 'text/plain',
                    }
                    content_type = content_type_map.get(file_ext, 'application/octet-stream')
                    
                    # Upload to S3
                    s3_url = upload_file_to_s3(
                        file_content=file_bytes,
                        file_name=file.filename,
                        organization_id=str(user.organization_id),
                        document_id=str(document_id),
                        content_type=content_type,
                    )
                    file_storage_url = s3_url
                    logger.info(f"✅ File uploaded to S3: {s3_url}")
                    
                    # Update document with S3 URL
                    await client.update(
                        "knowledge_base_documents",
                        {"document_id": str(document_id)},
                        {"file_storage_url": s3_url},
                    )
                else:
                    logger.warning("S3 upload credentials not configured. File will not be stored in S3.")
            except Exception as s3_error:
                logger.error(f"Failed to upload file to S3: {str(s3_error)}. Continuing without S3 storage.", exc_info=True)
                # Continue without S3 storage - document record already created
                # User can still access extracted text
            
            # Step 2: Create chunks with document_id reference
            # Batch inserts in smaller chunks to avoid timeout (10-20 chunks per batch)
            BATCH_SIZE = 15  # Insert 15 chunks at a time
            created_entries = []
            
            try:
                for batch_start in range(0, chunk_count, BATCH_SIZE):
                    batch_end = min(batch_start + BATCH_SIZE, chunk_count)
                    batch_chunks = chunks[batch_start:batch_end]
                    batch_embeddings = embeddings[batch_start:batch_end]
                    
                    batch_data = []
                    for idx, (chunk, embedding) in enumerate(zip(batch_chunks, batch_embeddings)):
                        entry_data = {
                            "organization_id": str(user.organization_id),
                            "document_id": str(document_id),  # Link to document
                            "topic": topic,
                            "content": chunk.content,
                            "file_name": file.filename,  # Keep for backward compatibility
                            "file_type": file_ext,
                            "file_size": file_size,
                            "chunk_index": batch_start + idx,
                            "chunk_count": chunk_count,
                            "page_number": chunk.metadata.get("page_number"),
                            "embedding": embedding,
                            "location_id": location_id,
                        }
                        batch_data.append(entry_data)
                    
                    logger.info(f"Inserting batch {batch_start//BATCH_SIZE + 1} ({len(batch_data)} chunks)")
                    batch_entries = await client.insert("knowledge_base", batch_data)
                    
                    if not batch_entries:
                        raise Exception(f"Failed to insert batch starting at chunk {batch_start}")
                    
                    created_entries.extend(batch_entries)
                    logger.debug(f"✓ Inserted {len(batch_entries)} chunks (total: {len(created_entries)}/{chunk_count})")
                
                if len(created_entries) != chunk_count:
                    raise Exception(f"Mismatch: created {len(created_entries)} chunks but expected {chunk_count}")
                    
            except Exception as batch_error:
                # Rollback: delete S3 file and document if chunks failed
                logger.error(f"Error inserting chunks: {str(batch_error)}. Rolling back document creation and S3 upload.")
                
                # Delete S3 file if it was uploaded
                if file_storage_url:
                    try:
                        delete_file_from_s3(file_storage_url)
                        logger.info(f"Deleted S3 file during rollback: {file_storage_url}")
                    except Exception as s3_delete_error:
                        logger.error(f"Failed to delete S3 file during rollback: {str(s3_delete_error)}")
                
                # Delete document record
                try:
                    await client.delete("knowledge_base_documents", {"document_id": str(document_id)})
                except Exception as delete_error:
                    logger.error(f"Failed to rollback document: {str(delete_error)}")
                
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Failed to store knowledge base chunks: {str(batch_error)}"
                )
            
            first_entry = created_entries[0]
            
            log_audit(
                user,
                "/knowledge-base/upload",
                "create",
                "knowledge_base",
                str(first_entry["id"]),
                {"file_name": file.filename, "chunks_created": chunk_count}
            )
            
            # Invalidate cache
            await invalidate_knowledge_base_cache(str(user.organization_id))
            
            # Broadcast WebSocket event for real-time updates
            await ws_manager.broadcast_event(
                organization_id=str(user.organization_id),
                event_type="knowledge_base_file_uploaded",
                data={
                    "file_name": file.filename,
                    "file_type": file_ext,
                    "chunks_created": chunk_count,
                },
                entity_type="knowledge_base",
                entity_id=str(first_entry["id"]),
            )
            
            logger.info(f"✅ Successfully uploaded {file.filename}: {chunk_count} chunks created, document_id: {document_id}")
            
            return FileUploadResponse(
                document_id=UUID(document_id),
                file_name=file.filename,
                file_type=file_ext,
                chunks_created=chunk_count,
                organization_id=UUID(document["organization_id"]),
                status=document["status"],
                created_at=document["created_at"]
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing file upload: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process file: {str(e)}"
        )


@router.post("/text", response_model=KnowledgeBase, status_code=status.HTTP_201_CREATED)
async def create_text_entry(
    data: KnowledgeBaseCreate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("kb:write")),
):
    """
    Create a knowledge base entry from plain text (manual entry).
    
    Text is chunked and embedded automatically.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    if not settings.openai_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OpenAI API key not configured. Embeddings cannot be generated."
        )
    
    # Chunk the text
    from app.utils.document_processor import extract_text_from_txt
    chunks = extract_text_from_txt(data.content)
    
    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No content provided"
        )
    
    chunk_count = len(chunks)
    chunk_texts = [chunk.content for chunk in chunks]
    
    # Limit original_text size for storage
    original_text = data.content
    MAX_TEXT_SIZE = 1024 * 1024  # 1MB
    if len(original_text) > MAX_TEXT_SIZE:
        logger.warning(f"Original text exceeds {MAX_TEXT_SIZE} bytes, truncating for storage")
        original_text = original_text[:MAX_TEXT_SIZE] + "\n\n[Text truncated for storage...]"
    
    # Generate embeddings
    embeddings = await generate_embeddings(chunk_texts)
    
    # Store document and chunks in database
    async with get_user_scoped_client(user.access_token) as client:
        if data.location_id:
            await ensure_location_access(user, client, str(data.location_id))
    async with get_admin_scoped_client() as client:
        # Step 1: Create document record first
        document_data = {
            "organization_id": str(user.organization_id),
            "document_type": "text",
            "original_text": original_text,  # Store (possibly truncated) original text
            "topic": data.topic,
            "chunk_count": chunk_count,
            "status": "active",
            "created_by": str(user.user_id) if user.user_id else None,
            "location_id": str(data.location_id) if data.location_id else None,
        }
        
        documents = await client.insert("knowledge_base_documents", document_data)
        if not documents:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create document record"
            )
        
        document = documents[0]
        document_id = document["document_id"]
        
        # Step 2: Create chunks with document_id reference
        # Batch inserts to avoid timeout
        BATCH_SIZE = 15
        created_entries = []
        
        try:
            if chunk_count == 1:
                # Single chunk - simple insert
                entry_data = {
                    "organization_id": str(user.organization_id),
                    "document_id": str(document_id),
                    "topic": data.topic,
                    "content": chunks[0].content,
                    "chunk_index": 0,
                    "chunk_count": 1,
                    "embedding": embeddings[0],
                    "location_id": str(data.location_id) if data.location_id else None,
                }
                entries = await client.insert("knowledge_base", entry_data)
                if entries:
                    created_entries = entries
            else:
                # Multiple chunks - batch insert
                for batch_start in range(0, chunk_count, BATCH_SIZE):
                    batch_end = min(batch_start + BATCH_SIZE, chunk_count)
                    batch_chunks = chunks[batch_start:batch_end]
                    batch_embeddings = embeddings[batch_start:batch_end]
                    
                    batch_data = []
                    for idx, (chunk, embedding) in enumerate(zip(batch_chunks, batch_embeddings)):
                        entry_data = {
                            "organization_id": str(user.organization_id),
                            "document_id": str(document_id),
                            "topic": data.topic,
                            "content": chunk.content,
                            "chunk_index": batch_start + idx,
                            "chunk_count": chunk_count,
                            "embedding": embedding,
                            "location_id": str(data.location_id) if data.location_id else None,
                        }
                        batch_data.append(entry_data)
                    
                    logger.info(f"Inserting batch {batch_start//BATCH_SIZE + 1} ({len(batch_data)} chunks)")
                    batch_entries = await client.insert("knowledge_base", batch_data)
                    
                    if not batch_entries:
                        raise Exception(f"Failed to insert batch starting at chunk {batch_start}")
                    
                    created_entries.extend(batch_entries)
                    logger.debug(f"✓ Inserted {len(batch_entries)} chunks (total: {len(created_entries)}/{chunk_count})")
                
                if len(created_entries) != chunk_count:
                    raise Exception(f"Mismatch: created {len(created_entries)} chunks but expected {chunk_count}")
        
        except Exception as batch_error:
            # Rollback: delete document if chunks failed
            logger.error(f"Error inserting chunks: {str(batch_error)}. Rolling back document creation.")
            try:
                await client.delete("knowledge_base_documents", {"document_id": str(document_id)})
            except Exception as delete_error:
                logger.error(f"Failed to rollback document: {str(delete_error)}")
            
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to create knowledge base chunks: {str(batch_error)}"
            )
        
        if not created_entries:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create knowledge base chunks"
            )
        
        first_entry = created_entries[0]
        log_audit(
            user,
            "/knowledge-base/text",
            "create",
            "knowledge_base",
            str(first_entry["id"])
        )
        
        return KnowledgeBase(**first_entry)


async def _search_with_query(
    query: str,
    org_id: UUID,
    access_token: str,
    limit: int,
    use_hybrid_search: bool,
    alpha: float,
    location_id: Optional[str] = None,
) -> List[Dict]:
    """
    Internal helper: Perform vector search with a single query.
    
    Returns list of documents with similarity scores.
    """
    query_embedding = await generate_query_embedding(query)
    
    async with get_admin_scoped_client() as client:
        try:
            # Call the Postgres RPC function for efficient vector search
            vector_results = await client.rpc(
                "search_knowledge_base",
                {
                    "query_embedding": query_embedding,
                    "org_id": str(org_id),
                    "match_limit": limit * 3,  # Get more for reranking
                }
            )
            if location_id:
                vector_results = [
                    r for r in vector_results
                    if str(r.get("location_id")) == location_id
                ]
            logger.debug(f"Vector search for '{query[:50]}' returned {len(vector_results)} results")
        except Exception as e:
            logger.warning(f"RPC function call failed, falling back to Python search: {str(e)}")
            # Fallback: fetch all and do vector search in Python (less efficient)
            filters = {"organization_id": str(org_id)}
            if location_id:
                filters["location_id"] = location_id
            all_entries = await client.select(
                "knowledge_base",
                filters=filters,
            )
            
            entries_with_embeddings = [e for e in all_entries if e.get("embedding")]
            if data.location_id:
                entries_with_embeddings = [
                    e for e in entries_with_embeddings if str(e.get("location_id")) == data.location_id
                ]
            
            if not entries_with_embeddings:
                return []
            
            # Calculate cosine similarity in Python
            if np is None:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="numpy is required for vector search. Install with: pip install numpy"
                )
            
            vector_results = []
            for entry in entries_with_embeddings:
                embedding = entry.get("embedding")
                if embedding:
                    # Cosine similarity
                    similarity = np.dot(query_embedding, embedding) / (
                        np.linalg.norm(query_embedding) * np.linalg.norm(embedding)
                    )
                    vector_results.append({
                        **entry,
                        "similarity": float(similarity)
                    })

            # Sort by similarity
            vector_results.sort(key=lambda x: x.get("similarity", 0), reverse=True)
            vector_results = vector_results[:limit * 3]
    
    if not vector_results:
        return []
    
    # Apply hybrid search if enabled
    if use_hybrid_search:
        async with get_user_scoped_client(access_token) as client:
            filters = {"organization_id": str(org_id)}
            if request.location_id:
                filters["location_id"] = str(request.location_id)
            all_documents = await client.select(
                "knowledge_base",
                filters=filters,
            )
        
        candidates = await hybrid_search(
            query,
            vector_results,
            all_documents,
            top_k=limit * 2,
            alpha=alpha
        )
        return candidates
    
    # Return vector results only
    return [
        {
            "doc": r,
            "hybrid_score": r.get("similarity", 0.0),
            "vector_score": r.get("similarity", 0.0),
            "bm25_score": None
        }
        for r in vector_results
    ]


@router.post("/search", response_model=KnowledgeBaseSearchResponse)
async def search_knowledge_base_advanced(
    request: KnowledgeBaseSearchRequest,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("kb:read")),
):
    """
    Advanced RAG search with query expansion, hybrid search, reranking, and answer generation.
    
    Enhanced RAG pipeline:
    1. **Query Expansion** (optional): Multi-query or HyDE to improve retrieval
    2. **Vector Similarity Search**: Semantic search using embeddings
    3. **Hybrid Search** (optional): Combines vector + BM25 keyword search
    4. **Reranking** (optional): Uses cross-encoder for better accuracy
    5. **Answer Generation** (optional): LLM synthesizes retrieved documents into coherent answer
    
    Parameters:
    - query: Search query text
    - limit: Number of source documents (1-100, default: 10)
    - use_hybrid_search: Enable hybrid search (default: true)
    - use_reranking: Enable reranking (default: true)
    - alpha: Vector search weight in hybrid (0-1, default: 0.7)
    - use_query_expansion: Enable query expansion (default: true)
    - expansion_method: "multi_query" or "hyde" (default: "multi_query")
    - generate_answer: Generate LLM-synthesized answer (default: true)
    - answer_model: Model for answer generation (default: "gpt-4o-mini")
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    if not settings.openai_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OpenAI API key not configured"
        )

    if request.location_id:
        async with get_user_scoped_client(user.access_token) as client:
            await ensure_location_access(user, client, str(request.location_id))
    
    try:
        logger.info(f"🔍 Advanced RAG search for query: {request.query[:100]}")
        
        # Step 1: Query Expansion (optional)
        queries_to_search = [request.query]
        expansion_method_used = "original"
        expanded_queries_list = None
        
        if request.use_query_expansion:
            if request.expansion_method == "multi_query":
                # Multi-query expansion: Generate related queries
                expanded_queries = await generate_multi_queries(request.query, num_queries=3)
                if expanded_queries:
                    queries_to_search = [request.query] + expanded_queries
                    expansion_method_used = "multi_query"
                    expanded_queries_list = expanded_queries
                    logger.info(f"✓ Multi-query expansion: {len(queries_to_search)} queries")
            
            elif request.expansion_method == "hyde":
                # HyDE: Generate hypothetical answer and concatenate with query
                hypothetical_answer = await generate_hypothetical_answer(request.query)
                if hypothetical_answer:
                    queries_to_search = [f"{request.query} {hypothetical_answer}"]
                    expansion_method_used = "hyde"
                    logger.info("✓ HyDE expansion: hypothetical answer generated")
        
        # Step 2: Search with all queries and collect results
        all_candidates = []
        seen_doc_ids = set()
        
        for query in queries_to_search:
            candidates = await _search_with_query(
                query=query,
                org_id=user.organization_id,
                access_token=user.access_token,
                limit=request.limit,
                use_hybrid_search=request.use_hybrid_search,
                alpha=request.alpha,
                location_id=str(request.location_id) if request.location_id else None,
            )
            
            # Deduplicate by document ID while preserving best scores
            for candidate in candidates:
                doc_id = str(candidate.get("doc", {}).get("id", ""))
                if doc_id and doc_id not in seen_doc_ids:
                    seen_doc_ids.add(doc_id)
                    all_candidates.append(candidate)
                elif doc_id:
                    # If duplicate, keep the one with higher score
                    existing_idx = next(
                        (i for i, c in enumerate(all_candidates) 
                         if str(c.get("doc", {}).get("id", "")) == doc_id),
                        None
                    )
                    if existing_idx is not None:
                        existing_score = all_candidates[existing_idx].get("hybrid_score", 0.0)
                        new_score = candidate.get("hybrid_score", 0.0)
                        if new_score > existing_score:
                            all_candidates[existing_idx] = candidate
        
        logger.info(f"✓ Collected {len(all_candidates)} unique candidates from {len(queries_to_search)} queries")
        
        if not all_candidates:
            return KnowledgeBaseSearchResponse(
                answer="I couldn't find any relevant information to answer your question.",
                sources=[],
                expanded_queries=expanded_queries_list,
                query_method=expansion_method_used
            )
        
        # Step 3: Reranking (optional)
        if request.use_reranking and all_candidates:
            # Use original query for reranking
            final_results = await rerank_results(request.query, all_candidates, request.limit)
            logger.info(f"✓ Reranking: {len(final_results)} final results")
        else:
            # Sort by hybrid score and take top_k
            final_results = sorted(
                all_candidates,
                key=lambda x: x.get("hybrid_score", 0.0),
                reverse=True
            )[:request.limit]
        
        # Step 4: Format source documents
        source_documents = []
        retrieved_docs_for_answer = []
        
        for result in final_results:
            doc = result.get("doc", result) if "doc" in result else result
            source_result = KnowledgeBaseSearchResult(
                id=UUID(doc["id"]),
                content=doc.get("content", ""),
                topic=doc.get("topic"),
                file_name=doc.get("file_name"),
                page_number=doc.get("page_number"),
                chunk_index=doc.get("chunk_index"),
                similarity_score=result.get("final_score", result.get("hybrid_score", result.get("similarity", 0.0))),
                vector_score=result.get("vector_score"),
                bm25_score=result.get("bm25_score"),
                rerank_score=result.get("rerank_score")
            )
            source_documents.append(source_result)
            retrieved_docs_for_answer.append(doc)
        
        # Step 5: Generate augmented answer (optional)
        answer = None
        if request.generate_answer and retrieved_docs_for_answer:
            try:
                answer = await generate_augmented_answer(
                    query=request.query,
                    retrieved_documents=retrieved_docs_for_answer,
                    model=request.answer_model
                )
                logger.info(f"✓ Generated augmented answer ({len(answer)} chars)")
            except Exception as e:
                logger.warning(f"Answer generation failed: {str(e)}")
                # Continue without answer - return sources only
        
        logger.info(f"✅ Search complete: {len(source_documents)} sources, answer: {'generated' if answer else 'skipped'}")
        
        return KnowledgeBaseSearchResponse(
            answer=answer,
            sources=source_documents,
            expanded_queries=expanded_queries_list,
            query_method=expansion_method_used
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in knowledge base search: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Search failed: {str(e)}"
        )


@router.get("/document/{document_id}", response_model=KnowledgeBaseDocument)
async def get_document(
    document_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("kb:read")),
):
    """
    Get a specific document by document_id.
    
    Returns full document metadata including original_text for text entries
    or extracted text for file uploads. Use this to view the complete document.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    async with get_user_scoped_client(user.access_token) as client:
        documents = await client.select(
            "knowledge_base_documents",
            filters={
                "document_id": str(document_id),
                "organization_id": str(user.organization_id),
            },
        )
    
    if not documents:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found",
        )
    
    return KnowledgeBaseDocument(**documents[0])


@router.get("/document/{document_id}/download")
async def download_document(
    document_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("kb:read")),
):
    """
    Download a document.
    
    - For **text entries**: Returns the original_text as a `.txt` file
    - For **file uploads**: Redirects to presigned S3 URL for the original file
    
    Note: File uploads store the original file in S3 (file_storage_url).
    The extracted text is NOT stored in original_text to keep the table fast.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    async with get_user_scoped_client(user.access_token) as client:
        documents = await client.select(
            "knowledge_base_documents",
            filters={
                "document_id": str(document_id),
                "organization_id": str(user.organization_id),
            },
        )
    
    if not documents:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found",
        )
    
    document = documents[0]
    document_type = document.get("document_type")
    file_storage_url = document.get("file_storage_url")
    
    # For file uploads: redirect to S3 presigned URL
    if document_type == "file":
        if not file_storage_url:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="File storage URL not available. The file may not have been uploaded to S3.",
            )
        
        try:
            # Generate presigned URL for S3 file (valid for 1 hour)
            presigned_url = generate_presigned_url_for_upload(
                s3_url=file_storage_url,
                expiration=3600  # 1 hour
            )
            logger.info(f"Generated presigned URL for download: {file_storage_url}")
            # Redirect to presigned URL - browser will download the original file
            return RedirectResponse(url=presigned_url, status_code=302)
        except Exception as presign_error:
            logger.error(f"Failed to generate presigned URL: {str(presign_error)}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to generate download URL for file",
            )
    
    # For text entries: return original_text as downloadable .txt file
    original_text = document.get("original_text", "")
    
    if not original_text:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document content not available",
        )
    
    filename = f"text-entry-{document_id}.txt"
    file_content = BytesIO(original_text.encode('utf-8'))
    
    return StreamingResponse(
        file_content,
        media_type="text/plain",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        }
    )


@router.get("/{id}", response_model=KnowledgeBase)
async def get_knowledge_base_entry(
    id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("kb:read")),
):
    """Get a specific knowledge base chunk entry by ID (not document-level)."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    async with get_user_scoped_client(user.access_token) as client:
        entries = await client.select(
            "knowledge_base",
            filters={"id": str(id), "organization_id": str(user.organization_id)},
        )
    
    if not entries:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge base entry not found",
        )
    
    return KnowledgeBase(**entries[0])


@router.patch("/{id}", response_model=KnowledgeBase)
async def update_knowledge_base_entry(
    id: UUID,
    data: KnowledgeBaseUpdate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("kb:write")),
):
    """
    Update a knowledge base entry.
    
    If content is updated, embeddings will be regenerated automatically.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    async with get_user_scoped_client(user.access_token) as client:
        # Check if entry exists
        entries = await client.select(
            "knowledge_base",
            filters={"id": str(id), "organization_id": str(user.organization_id)},
        )
        
        if not entries:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base entry not found",
            )
        
        update_data = data.model_dump(exclude_unset=True)
        if "location_id" in update_data and update_data["location_id"]:
            await ensure_location_access(user, client, str(update_data["location_id"]))
        
        # If content was updated, regenerate embeddings
        if "content" in update_data and settings.openai_api_key:
            try:
                embedding = (await generate_embeddings([update_data["content"]]))[0]
                update_data["embedding"] = embedding
                logger.info(f"Regenerated embedding for entry {id}")
            except Exception as e:
                logger.warning(f"Failed to regenerate embedding: {str(e)}")
                # Continue without embedding update
        
        # Update entry
        updated_entries = await client.update(
            "knowledge_base",
            {"id": str(id), "organization_id": str(user.organization_id)},
            update_data,
        )
    
    if not updated_entries:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge base entry not found",
        )
    
    log_audit(
        user,
        f"/knowledge-base/{id}",
        "update",
        "knowledge_base",
        str(id),
        {"updated_fields": list(update_data.keys())},
    )
    
    # Invalidate cache
    await invalidate_knowledge_base_cache(str(user.organization_id), str(id))
    
    # Broadcast WebSocket event for real-time updates
    kb_data = updated_entries[0]
    await ws_manager.broadcast_event(
        organization_id=str(user.organization_id),
        event_type="knowledge_base_updated",
        data={
            "id": str(kb_data["id"]),
            "topic": kb_data.get("topic"),
            "changes": list(update_data.keys()),
        },
        entity_type="knowledge_base",
        entity_id=str(id),
    )
    
    return KnowledgeBase(**updated_entries[0])


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_knowledge_base_entry(
    id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("kb:delete")),
):
    """Delete a specific knowledge base entry (single chunk)."""
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    async with get_user_scoped_client(user.access_token) as client:
        # Check if entry exists
        entries = await client.select(
            "knowledge_base",
            filters={"id": str(id), "organization_id": str(user.organization_id)},
        )
        
        if not entries:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base entry not found",
            )
        
        # Delete entry
        await client.delete(
            "knowledge_base",
            {"id": str(id), "organization_id": str(user.organization_id)},
        )
    
    log_audit(user, f"/knowledge-base/{id}", "delete", "knowledge_base", str(id))
    
    # Invalidate cache
    await invalidate_knowledge_base_cache(str(user.organization_id), str(id))
    
    # Broadcast WebSocket event for real-time updates
    await ws_manager.broadcast_event(
        organization_id=str(user.organization_id),
        event_type="knowledge_base_deleted",
        data={"id": str(id)},
        entity_type="knowledge_base",
        entity_id=str(id),
    )
    
    return None


@router.delete("/document/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: UUID,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("kb:delete")),
):
    """
    Delete a document and all its chunks.
    
    This removes the document record from knowledge_base_documents, which will
    cascade delete all associated chunks via the foreign key constraint.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    async with get_user_scoped_client(user.access_token) as client:
        # Find document to verify it exists and get metadata
        documents = await client.select(
            "knowledge_base_documents",
            filters={
                "document_id": str(document_id),
                "organization_id": str(user.organization_id),
            },
        )
        
        if not documents:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found",
            )
        
        document = documents[0]
        if document.get("location_id"):
            await ensure_location_access(user, client, str(document.get("location_id")))
        chunk_count = document.get("chunk_count", 0)
        file_storage_url = document.get("file_storage_url")
        
        # Delete S3 file if it exists
        if file_storage_url:
            try:
                delete_file_from_s3(file_storage_url)
                logger.info(f"Deleted S3 file: {file_storage_url}")
            except Exception as s3_error:
                logger.error(f"Failed to delete S3 file: {str(s3_error)}. Continuing with document deletion.", exc_info=True)
                # Continue with document deletion even if S3 deletion fails
        
        # Delete document (cascades to chunks via FK constraint)
        await client.delete(
            "knowledge_base_documents",
            {
                "document_id": str(document_id),
                "organization_id": str(user.organization_id),
            },
        )
    
    log_audit(
        user,
        f"/knowledge-base/document/{document_id}",
        "delete",
        "knowledge_base_document",
        str(document_id),
        {"document_type": document.get("document_type"), "chunks_deleted": chunk_count}
    )
    
    # Invalidate cache
    await invalidate_knowledge_base_cache(str(user.organization_id), str(document_id))
    
    logger.info(f"Deleted document {document_id}: {chunk_count} chunks removed (cascaded)")
    
    # Broadcast WebSocket event for real-time updates
    await ws_manager.broadcast_event(
        organization_id=str(user.organization_id),
        event_type="knowledge_base_document_deleted",
        data={
            "document_id": str(document_id),
            "document_type": document.get("document_type"),
            "file_name": document.get("file_name"),
            "chunks_deleted": chunk_count,
        },
        entity_type="knowledge_base_document",
        entity_id=str(document_id),
    )
    
    return None


@router.delete("/file/{file_name:path}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_file_by_name(
    file_name: str,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("kb:delete")),
):
    """
    Delete a document by file name (legacy endpoint for backward compatibility).
    
    Finds the document by file_name and deletes it (which cascades to chunks).
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    async with get_user_scoped_client(user.access_token) as client:
        # Find document by file_name
        documents = await client.select(
            "knowledge_base_documents",
            filters={
                "organization_id": str(user.organization_id),
                "file_name": file_name,
                "document_type": "file",
            },
        )
        
        if not documents:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"File '{file_name}' not found in knowledge base",
            )
        
        document = documents[0]
        document_id = document["document_id"]
        chunk_count = document.get("chunk_count", 0)
        file_storage_url = document.get("file_storage_url")
        
        # Delete S3 file if it exists
        if file_storage_url:
            try:
                delete_file_from_s3(file_storage_url)
                logger.info(f"Deleted S3 file: {file_storage_url}")
            except Exception as s3_error:
                logger.error(f"Failed to delete S3 file: {str(s3_error)}. Continuing with document deletion.", exc_info=True)
                # Continue with document deletion even if S3 deletion fails
        
        # Delete document (cascades to chunks)
        await client.delete(
            "knowledge_base_documents",
            {
                "document_id": str(document_id),
                "organization_id": str(user.organization_id),
            },
        )
    
    log_audit(
        user,
        f"/knowledge-base/file/{file_name}",
        "delete",
        "knowledge_base_document",
        str(document_id),
        {"file_name": file_name, "chunks_deleted": chunk_count}
    )
    
    logger.info(f"Deleted file '{file_name}': {chunk_count} chunks removed")
    
    await ws_manager.broadcast_event(
        organization_id=str(user.organization_id),
        event_type="knowledge_base_file_deleted",
        data={"file_name": file_name, "chunks_deleted": chunk_count},
        entity_type="knowledge_base_document",
        entity_id=str(document_id),
    )
    
    return None


@router.post("/document/{document_id}/replace", response_model=FileUploadResponse, status_code=status.HTTP_200_OK)
async def replace_document(
    document_id: UUID,
    file: UploadFile = File(...),
    topic: Optional[str] = Form(None),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("kb:write")),
):
    """
    Replace an existing document in the knowledge base.
    
    This deletes the old document (and all its chunks via cascade) and
    processes the new file, creating a new document record.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    # Verify old document exists and delete it (delete_document handles S3 deletion)
    try:
        async with get_user_scoped_client(user.access_token) as client:
            old_documents = await client.select(
                "knowledge_base_documents",
                filters={
                    "document_id": str(document_id),
                    "organization_id": str(user.organization_id),
                },
            )
        
        if not old_documents:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found",
            )
        
        # Delete old document (this will also delete S3 file via delete_document)
        await delete_document(document_id, user, None)
        logger.info(f"Deleted old document {document_id} before replacement")
    except HTTPException as e:
        if e.status_code == status.HTTP_404_NOT_FOUND:
            raise
        raise
    
    # Now upload the new file (creates new document)
    return await upload_file(file, topic, user, None)


@router.post("/file/{file_name:path}/replace", response_model=FileUploadResponse, status_code=status.HTTP_200_OK)
async def replace_file_by_name(
    file_name: str,
    file: UploadFile = File(...),
    topic: Optional[str] = Form(None),
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("kb:write")),
):
    """
    Replace an existing file by file name (legacy endpoint).
    
    Finds the document by file_name, deletes it, and uploads the new file.
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    # Find and delete old file (delete_file_by_name handles S3 deletion)
    try:
        await delete_file_by_name(file_name, user, None)
        logger.info(f"Deleted old file '{file_name}' before replacement")
    except HTTPException as e:
        if e.status_code != status.HTTP_404_NOT_FOUND:
            raise
        # File doesn't exist, that's okay - we'll create it
    
    # Upload new file
    return await upload_file(file, topic, user, None)


@router.patch("/document/{document_id}", response_model=KnowledgeBaseDocument)
async def update_document(
    document_id: UUID,
    data: KnowledgeBaseDocumentUpdate,
    user: UserContext = Depends(get_current_user_context),
    _: None = Depends(require_permissions("kb:write")),
):
    """
    Update a document's metadata or content.
    
    - For **text entries**: If `original_text` is updated, the document will be re-chunked
      and embeddings regenerated automatically.
    - For **file uploads**: Only metadata (topic, metadata) can be updated.
      To replace file content, use the replace endpoint.
    
    Updates to `original_text` for text entries will:
    1. Delete old chunks
    2. Re-chunk the new text
    3. Regenerate embeddings
    4. Update the document record
    """
    if not user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User does not belong to an organization",
        )
    
    async with get_user_scoped_client(user.access_token) as client:
        # Get existing document
        documents = await client.select(
            "knowledge_base_documents",
            filters={
                "document_id": str(document_id),
                "organization_id": str(user.organization_id),
            },
        )
        
        if not documents:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found",
            )
        
        existing_doc = documents[0]
        if existing_doc.get("location_id"):
            await ensure_location_access(user, client, str(existing_doc.get("location_id")))
        document_type = existing_doc.get("document_type")
        
        # Prepare update data
        update_data = data.model_dump(exclude_unset=True)
        
        # Validate: file uploads cannot have original_text updated
        if document_type == "file" and "original_text" in update_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot update original_text for file uploads. Use replace endpoint to upload a new file."
            )
        
        # If original_text is being updated for text entries, re-chunk and re-embed
        if document_type == "text" and "original_text" in update_data and settings.openai_api_key:
            new_text = update_data["original_text"]
            
            # Limit text size (same as during creation)
            MAX_TEXT_SIZE = 1024 * 1024  # 1MB
            if len(new_text) > MAX_TEXT_SIZE:
                logger.warning(f"Updated text exceeds {MAX_TEXT_SIZE} bytes, truncating for storage")
                new_text = new_text[:MAX_TEXT_SIZE] + "\n\n[Text truncated for storage...]"
                update_data["original_text"] = new_text
            
            # Chunk the new text
            from app.utils.document_processor import extract_text_from_txt
            chunks = extract_text_from_txt(new_text)
            
            if not chunks:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Updated text produced no chunks"
                )
            
            chunk_count = len(chunks)
            chunk_texts = [chunk.content for chunk in chunks]
            
            # Generate new embeddings
            logger.info(f"Regenerating embeddings for {chunk_count} chunks after text update")
            embeddings = await generate_embeddings(chunk_texts)
            
            # Delete old chunks
            async with get_admin_scoped_client() as admin_client:
                # Delete all chunks for this document
                await admin_client.delete(
                    "knowledge_base",
                    {
                        "document_id": str(document_id),
                        "organization_id": str(user.organization_id),
                    }
                )
                
                # Create new chunks
                BATCH_SIZE = 15
                created_entries = []
                
                try:
                    for batch_start in range(0, chunk_count, BATCH_SIZE):
                        batch_end = min(batch_start + BATCH_SIZE, chunk_count)
                        batch_chunks = chunks[batch_start:batch_end]
                        batch_embeddings = embeddings[batch_start:batch_end]
                        
                        batch_data = []
                        for idx, (chunk, embedding) in enumerate(zip(batch_chunks, batch_embeddings)):
                            entry_data = {
                                "organization_id": str(user.organization_id),
                                "document_id": str(document_id),
                                "topic": update_data.get("topic", existing_doc.get("topic")),
                                "content": chunk.content,
                                "chunk_index": batch_start + idx,
                                "chunk_count": chunk_count,
                                "embedding": embedding,
                            }
                            batch_data.append(entry_data)
                        
                        logger.info(f"Inserting batch {batch_start//BATCH_SIZE + 1} ({len(batch_data)} chunks)")
                        batch_entries = await admin_client.insert("knowledge_base", batch_data)
                        
                        if not batch_entries:
                            raise Exception(f"Failed to insert batch starting at chunk {batch_start}")
                        
                        created_entries.extend(batch_entries)
                    
                    # Update chunk_count in document
                    update_data["chunk_count"] = chunk_count
                    logger.info(f"✓ Re-chunked document: {chunk_count} new chunks created")
                    
                except Exception as batch_error:
                    logger.error(f"Error re-chunking document: {str(batch_error)}")
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail=f"Failed to re-chunk document: {str(batch_error)}"
                    )
        
        # Update document metadata
        updated_documents = await client.update(
            "knowledge_base_documents",
            {
                "document_id": str(document_id),
                "organization_id": str(user.organization_id),
            },
            update_data,
        )
        
        if not updated_documents:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found or update failed",
            )
        
        updated_doc = updated_documents[0]
        
        log_audit(
            user,
            f"/knowledge-base/document/{document_id}",
            "update",
            "knowledge_base_document",
            str(document_id),
            {"updated_fields": list(update_data.keys())},
        )
        
        # Broadcast WebSocket event
        await ws_manager.broadcast_event(
            organization_id=str(user.organization_id),
            event_type="knowledge_base_document_updated",
            data={
                "document_id": str(document_id),
                "document_type": updated_doc.get("document_type"),
                "updated_fields": list(update_data.keys()),
            },
            entity_type="knowledge_base_document",
            entity_id=str(document_id),
        )
        
        return KnowledgeBaseDocument(**updated_doc)
